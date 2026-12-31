"""The paths cars actually drove through turns, fused from every pass: 'turn' features for the live map.

The roads of roadmap.py cannot describe a turn. Their axis has a point every 4-8 m and its curvature is smoothed over
20 m, so on 15 RDX drives the map's peak curvature in turns tighter than 20 m was 28 % of what was driven, and a turn
from one road onto another belongs to neither. So turns get their own layer:

  1. Passes. Every stretch of a drive that turns by TURN_MIN tighter than CURV_MIN, with LEAD_IN / LEAD_OUT metres of road
     either side.
  2. Places. Passes that enter and leave by the same lanes (PLACE_TOL sideways, PLACE_ALONG along) are one turn. A left and
     a right from the same lane, or the two lanes of a double turn, are different ones.
  3. Path. The passes' sideways offsets from the pass most like the others, as a weighted median per STEP. A pass the
     driver steered, or corrected, counts for HUMAN_WEIGHT; one the car drove on its own only for ENGAGED_WEIGHT, so that
     the map does not learn the car's own understeer.
  4. Curbs. The road edges every pass saw, as offsets from that path.
  5. Oncoming lane. On the way out, the painted line between the path and where drives came the other way. Both are needed:
     without a line people drive down the middle of the street (on 20 drives, half of the unlined exits), and there is no
     lane to keep to. Where the path itself, a person's, goes over that line, it is moved back to its own side.

The path is the rear axle's (geometry.LEVER behind the device): its direction is the car's heading and its curvature is
yaw rate over speed, which is what steering is asked for. It is also the part of the car that cuts closest to an inside
curb.
"""
from dataclasses import dataclass, replace

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree

from openpilot.starpilot.lane_map.geometry import LEVER, StationPath, project, sample_weights
from openpilot.tools.lane_map import parallel

STEP = 1.0                  # m between points of a turn path
GRID = 0.5                  # m, passes are resampled to this
CURV_MIN = 1.0 / 120        # 1/m, a curve gentler than this is the road layer's business
TURN_MIN = np.radians(25)   # rad turned in all
BRIDGE = 4.0                # m a turn may straighten for without ending
LEAD_IN, LEAD_OUT = 30.0, 20.0
MIN_LEAD = 6.0              # m of drive needed either side
HEADING_SIGMA = 1.0         # m, smoothing of a pass's heading before its curvature is taken
PLACE_TOL = 1.8             # m sideways, at the start and the end of the turn: half a lane
PLACE_ALONG = 15.0          # m along the road: passes begin to turn at different points
PLACE_HEADING = np.radians(20)
OUTLIER = 1.5               # m: a pass further than this from the others' median in the turn itself is left out
HUMAN_WEIGHT, UNKNOWN_WEIGHT, ENGAGED_WEIGHT = 1.0, 0.6, 0.25
PATH_SIGMA = 2.0            # m, smoothing of the fused offset
MAX_TIME_GAP = 0.5          # s without model frames
MIN_SPEED = 0.5             # m/s
AGAINST_COS = np.cos(np.radians(30))  # moving further than this from where the car points, it is backing up, not turning
EDGE_REACH = 9.0            # m from the path
EDGE_WINDOW = 2.0           # m either side of a station
EDGE_MIN = 4                # samples
EDGE_MAX_STD = 0.7          # m
DRIVEN_OVER = 0.75          # m from the path: half a car less the camera's error. Nearer, it is no curb there ...
CURB_SLOPE = 0.1            # m per m ... nor is what slopes down to it by more than this
ONCOMING_COS = 0.97         # facing the other way within 14 degrees
ONCOMING_REACH = 12.0       # m left of the path
LINE_FROM_ONCOMING = (0.8, 3.0)  # m, the line dividing the directions from the middle of an oncoming car
LINE_OVER = 0.7             # m a path may be over the line and it still be that one
LINE_STEP = 0.3             # m it may move sideways per point; more, and it is another line
LINE_MIN_RUN = 6            # points; of several lines the longest is kept
LINE_MIN_PROB, LINE_MAX_STD, LINE_MAX_MAD = 0.5, 0.4, 0.3
LINE_BRIDGE = 6             # points without it between two with it
KEEP_CLEAR = 1.2            # m from the path to that line: half a car and 0.25 m ...
KEEP_SHIFT, KEEP_SIGMA = 0.5, 3.0  # m ... for which the path is moved this much at most, smoothed over this
CURB_CLEAR = 1.25           # m from the path to the right curb that has to be left
SINGLE_SPREAD = 0.6         # m, the spread given to a path only one pass drove


@dataclass
class Pass:
  drive: int
  xy: np.ndarray       # (n, 2) m, the rear axle, every GRID m
  psi: np.ndarray      # rad, unwrapped
  core: tuple[int, int]  # the turn itself
  turned: float        # rad, left-positive
  weight: float
  human: bool
  frames: np.ndarray   # model frames within it

  def leg(self, at_start: bool):
    if at_start:
      a, b = self.core[0], min(self.core[0] + 6, self.core[1])
    else:
      a, b = max(self.core[0], self.core[1] - 6), self.core[1]
    i = self.core[0] if at_start else self.core[1] - 1
    return self.xy[i], float(np.median(self.psi[a:b]))


@dataclass
class Turn:
  xy: np.ndarray       # (n, 2) m, the rear axle's path, every STEP m
  heading: np.ndarray  # rad, ENU, unwrapped
  curv: np.ndarray     # 1/m, left-positive
  edges: np.ndarray    # (n, 2) m, left and right road edge from the path, right-positive; NaN unseen
  core: tuple[int, int]  # indices of the turn itself
  turned: float        # rad, left-positive
  n: int               # passes behind it
  human: int           # of them, steered or corrected by the driver
  spread: float        # m, how far passes typically lie from the path
  oncoming: np.ndarray | None = None  # (n,) m, the line to the oncoming lane from the path (negative: left); NaN unknown


def wrap(a):
  return (a + np.pi) % (2 * np.pi) - np.pi


def _driver(d: dict, t: np.ndarray) -> np.ndarray | None:
  """Per frame, whether the driver was steering (1.0 yes, 0.0 no, NaN unknown); None for extracts without it."""
  if 'cs_lat_active' not in d or not np.isfinite(d['cs_lat_active']).any():
    return None
  i = np.clip(np.searchsorted(d['cs_t'], t), 0, len(d['cs_t']) - 1)
  la = np.asarray(d['cs_lat_active'], dtype=float)[i]
  sp = np.asarray(d['cs_steer_pressed'], dtype=float)[i]
  known = np.isfinite(la) & np.isfinite(sp)
  return np.where(known, ((la < 0.5) | (sp > 0.5)).astype(float), np.nan)


def find(drive, index: int = 0) -> list[Pass]:
  """The turns of one merge.Drive."""
  d = drive.d
  t = d['mv_t']
  v = np.interp(t, d['cs_t'], d['cs_v'])
  ok = np.flatnonzero((v > MIN_SPEED) & np.all(np.isfinite(drive.xy), axis=1) & np.isfinite(drive.s) & np.isfinite(drive.psi))
  if len(ok) < 10:
    return []
  s, keep = np.unique(drive.s[ok], return_index=True)
  ok = ok[keep]
  psi_f = np.unwrap(drive.psi[ok])
  driver = _driver(d, t[ok])
  # hole intervals (s_start, s_end) that the car drove through while moving
  hole_idx = np.flatnonzero((np.diff(t[ok]) > MAX_TIME_GAP) & (np.diff(s) > 2.0))
  hole_starts = s[hole_idx]
  hole_ends = s[hole_idx + 1]

  g = np.arange(s[0], s[-1], GRID)
  if len(g) < 10:
    return []
  psi = np.interp(g, s, psi_f)
  xy = np.c_[np.interp(g, s, drive.xy[ok, 0]), np.interp(g, s, drive.xy[ok, 1])] - LEVER * np.c_[np.cos(psi), np.sin(psi)]
  # backing up is a hole too: the speed has no sign, so the path doubles back on itself in a spike no car could follow
  step = np.gradient(xy, axis=0)
  against = np.sum(step * np.c_[np.cos(psi), np.sin(psi)], axis=1) < AGAINST_COS * np.hypot(*step.T)
  hole_starts = np.r_[hole_starts, g[against] - GRID]
  hole_ends = np.r_[hole_ends, g[against] + GRID]
  curv = np.gradient(gaussian_filter1d(psi, HEADING_SIGMA / GRID), GRID)
  bridge = int(BRIDGE / GRID)
  out = []
  for sign in (1.0, -1.0):
    on = np.flatnonzero(sign * curv > CURV_MIN)
    if not len(on):
      continue
    for run in np.split(on, np.flatnonzero(np.diff(on) > bridge) + 1):
      a, b = int(run[0]), int(run[-1]) + 1
      turned = float(psi[b - 1] - psi[a])
      lo, hi = max(a - int(LEAD_IN / GRID), 0), min(b + int(LEAD_OUT / GRID), len(g))
      hit = (hole_ends > g[lo]) & (hole_starts < g[hi - 1])
      hs, he = hole_starts[hit], hole_ends[hit]
      # any hole overlapping the turn core itself rejects the pass
      if np.any((he > g[a]) & (hs < g[b - 1])) or abs(turned) < TURN_MIN:
        continue
      before_end = he[he <= g[a]]
      after_start = hs[hs >= g[b - 1]]
      if len(before_end):
        lo = int(np.searchsorted(g, before_end.max()))
      if len(after_start):
        hi = int(np.searchsorted(g, after_start.min()))
      if (a - lo) * GRID < MIN_LEAD or (hi - b) * GRID < MIN_LEAD:
        continue
      inside = (s >= g[a]) & (s <= g[b - 1])
      if driver is None or not inside.any() or not np.isfinite(driver[inside]).any():
        human = False
        weight = UNKNOWN_WEIGHT
      else:
        human = bool(np.nanmean(driver[inside]) > 0.15)
        weight = HUMAN_WEIGHT if human else ENGAGED_WEIGHT
      out.append(Pass(index, xy[lo:hi], psi[lo:hi], (a - lo, b - lo), turned, weight, human,
                      ok[(s >= g[lo]) & (s <= g[hi - 1])]))
  return out


def _same(a: Pass, b: Pass) -> bool:
  if a.turned * b.turned < 0:
    return False
  for at_start in (True, False):
    (pa, ha), (pb, hb) = a.leg(at_start), b.leg(at_start)
    e = pb - pa
    if abs(wrap(hb - ha)) > PLACE_HEADING or abs(e @ [np.cos(ha), np.sin(ha)]) > PLACE_ALONG or \
       abs(e @ [np.sin(ha), -np.cos(ha)]) > PLACE_TOL:
      return False
  return True


def places(passes: list[Pass]) -> list[list[Pass]]:
  """Passes grouped by turn. Driver-steered passes seed the groups, being the ones the path should follow."""
  if not passes:
    return []
  ordered = sorted(passes, key=lambda p: -p.weight)
  groups: list[list[Pass]] = []
  seeds: list[np.ndarray] = []
  reach = float(np.hypot(PLACE_ALONG, PLACE_TOL)) + 1.0
  tree: cKDTree | None = None
  for p in ordered:
    pos = p.leg(True)[0]
    matched = None
    if len(seeds):
      if tree is None or len(seeds) - tree.n >= 32:
        tree = cKDTree(np.asarray(seeds))
      cand = tree.query_ball_point(pos, reach)
      for gi in sorted(cand):
        if _same(groups[gi][0], p):
          matched = gi
          break
      if matched is None:
        # also check any seeds added since the last tree rebuild
        for gi in range(tree.n, len(seeds)):
          if np.hypot(*(seeds[gi] - pos)) <= reach and _same(groups[gi][0], p):
            matched = gi
            break
    if matched is not None:
      groups[matched].append(p)
    else:
      groups.append([p])
      seeds.append(pos)
  return groups


def weighted_median(v: np.ndarray, w: np.ndarray) -> np.ndarray:
  """Per column of v (passes, stations), NaN where no pass is; between two passes it interpolates by weight."""
  out = np.full(v.shape[1], np.nan)
  for j in range(v.shape[1]):
    ok = np.isfinite(v[:, j])
    if ok.any():
      o = np.argsort(v[ok, j])
      x, ww = v[ok, j][o], w[ok][o]
      out[j] = np.interp(0.5, (np.cumsum(ww) - 0.5 * ww) / ww.sum(), x)
  return out


def _path(p: Pass) -> StationPath:
  return StationPath(p.xy, p.psi, np.arange(len(p.xy)) * GRID, np.ones(len(p.xy), bool))


def _offsets(ref: StationPath, st: np.ndarray, p: Pass) -> np.ndarray:
  """The pass's sideways offset (right-positive) from ref at stations st; NaN where it is not beside them."""
  # nearest pass point to each station, then the crossing of the station's normal between its neighbours
  qx, qy, qp = ref.at(st)
  dx, dy = p.xy[None, :, 0] - qx[:, None], p.xy[None, :, 1] - qy[:, None]
  ahead = dx * np.cos(qp)[:, None] + dy * np.sin(qp)[:, None]
  side = dx * np.sin(qp)[:, None] - dy * np.cos(qp)[:, None]
  facing = np.cos(p.psi[None, :] - qp[:, None]) > 0.5
  out = np.full(len(st), np.nan)
  for i in range(len(st)):
    k = np.flatnonzero((ahead[i, :-1] <= 0) & (ahead[i, 1:] > 0) & facing[i, :-1])
    if len(k):
      k = k[np.argmin(np.abs(side[i, k]))]
      f = -ahead[i, k] / (ahead[i, k + 1] - ahead[i, k])
      out[i] = side[i, k] + f * (side[i, k + 1] - side[i, k])
  return out


def fuse(group: list[Pass], drives: list) -> Turn | None:
  """One turn's passes as a path."""
  w = np.array([p.weight for p in group])
  # reference: the pass closest to all the others, by weight
  best, ref_i = np.inf, 0
  if len(group) > 1:
    for i in range(min(len(group), 8)):
      core = np.arange(*group[i].core)[::4] * GRID
      ref = _path(group[i])
      total = sum(wj * np.nan_to_num(np.nanmean(np.abs(o)) if np.isfinite(o := _offsets(ref, core, p)).any() else 3.0)
                  for j, (p, wj) in enumerate(zip(group, w, strict=True)) if j != i) / w[i] ** 0.5
      if total < best:
        best, ref_i = total, i
  r = group[ref_i]
  ref = _path(r)
  st = np.arange(0.0, (len(r.xy) - 1) * GRID, STEP)
  core = (st >= r.core[0] * GRID) & (st < r.core[1] * GRID)
  off = np.array([_offsets(ref, st, p) if i != ref_i else np.zeros(len(st)) for i, p in enumerate(group)])
  med = weighted_median(off, w)
  far = np.array([np.nanmedian(np.abs(o[core] - med[core])) if np.isfinite(o[core]).any() else np.inf for o in off])
  keep = far < OUTLIER
  if not keep.any():
    return None
  members = [p for p, k in zip(group, keep, strict=True) if k]
  off, w = off[keep], w[keep]
  med = weighted_median(off, w)
  good = np.isfinite(med)
  if not good.any():
    return None
  med = gaussian_filter1d(np.interp(st, st[good], med[good]), PATH_SIGMA / STEP, mode='nearest')
  qx, qy, qp = ref.at(st)
  xy = np.c_[qx + med * np.sin(qp), qy - med * np.cos(qp)]
  # the offset is right-positive: growing, the path bears right of the reference. Moved sideways, it also gets longer or
  # shorter by the curvature
  scale = np.maximum(1.0 + med * np.gradient(qp, STEP), 0.2)
  heading = gaussian_filter1d(qp - np.arctan2(np.gradient(med, STEP), scale), HEADING_SIGMA / STEP, mode='nearest')
  ds = np.r_[0.0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
  even = np.arange(0.0, ds[-1], STEP)
  xy = np.c_[np.interp(even, ds, xy[:, 0]), np.interp(even, ds, xy[:, 1])]
  heading = np.interp(even, ds, heading)
  curv = np.gradient(heading, STEP)
  inner = np.flatnonzero(np.interp(even, ds, core.astype(float)) > 0.5)
  if len(even) < 10 or len(inner) < 2:
    return None
  spread = SINGLE_SPREAD
  if len(members) > 1:
    dev = np.abs(off[:, core] - med[None, core])
    spread = float(np.nanmedian(np.nanmax(np.where(np.isfinite(dev), dev, 0.0), axis=0))) if len(members) == 2 else \
      float(1.4826 * np.nanmedian(dev))
  turn = Turn(xy, heading, curv, np.full((len(even), 2), np.nan), (int(inner[0]), int(inner[-1]) + 1),
              float(np.sum(w * [p.turned for p in members]) / w.sum()), len(members), sum(p.human for p in members), spread)
  turn.edges = _edges(turn, members, drives)
  return turn


def drop_driven_over(dist: np.ndarray) -> np.ndarray:
  """A curb's distance from the path (m per STEP, negative beyond it) without the parts the path runs over.

  Ahead of a turn the model draws the curb of the road being left straight on, across the corner. The path turns over
  it: the distance slopes down from where the curb really is, to nothing."""
  out = dist.copy()
  over = np.isfinite(dist) & (dist < DRIVEN_OVER)
  for i in np.flatnonzero(over):
    out[i] = np.nan
    for way in (-1, 1):
      j = i + way
      while 0 <= j < len(dist) and dist[j] - dist[j - way] > CURB_SLOPE * STEP:      # not so where it is unknown
        out[j] = np.nan
        j += way
  return out


def _edges(turn: Turn, members: list[Pass], drives: list) -> np.ndarray:
  """Left and right road edge from the path per point: the weighted median of what the passes saw, those that saw it
  under the path or beyond it too, or what is left would pass for a curb close by. NaN where it is driven over."""
  n = len(turn.xy)
  path = StationPath(turn.xy, turn.heading, np.arange(n) * STEP, np.ones(n, bool))
  st_all, lat_all, w_all, side_all = [], [], [], []
  for p in members:
    drv = drives[p.drive]
    d, f = drv.d, p.frames
    x = np.asarray(d['mv_x'], dtype=float)
    near = x <= 10.0
    off, std = np.asarray(d['mv_edges'][f], dtype=float)[:, :, near], np.asarray(d['mv_edge_stds'][f], dtype=float)
    w = sample_weights(x[near], off, std, std < EDGE_MAX_STD)
    # weight by distance each frame covers so slow creeping passes don't dominate curbs
    ds_f = np.clip(np.gradient(drv.s), 0.0, 2.0)[f]
    w = w * ds_f[:, None, None]
    c, sn = np.cos(drv.psi[f])[:, None, None], np.sin(drv.psi[f])[:, None, None]
    y = np.nan_to_num(off)
    px = drv.xy[f, 0][:, None, None] + x[near] * c + y * sn
    py = drv.xy[f, 1][:, None, None] + x[near] * sn - y * c
    side = np.broadcast_to(np.arange(2)[None, :, None], px.shape)
    good = (w > 0) & np.isfinite(px)
    px, py, w, side = px[good], py[good], w[good], side[good]
    if not len(px):
      continue
    # first guess: the nearest path point, not the frame's own station, which is wrong for a curb around the corner
    st0 = np.argmin((px[:, None] - turn.xy[None, :, 0]) ** 2 + (py[:, None] - turn.xy[None, :, 1]) ** 2, axis=1) * STEP
    st, lat = project(path, px, py, st0)
    good = ((st >= path.s[0]) & (st <= path.s[-1]) & (np.abs(st - st0) < 2 * STEP) &
            (np.abs(lat) < EDGE_REACH))
    st_all.append(st[good])
    lat_all.append(lat[good])
    w_all.append(w[good])
    side_all.append(side[good])
  out = np.full((n, 2), np.nan)
  if not st_all:
    return out
  st, lat, w, side = (np.concatenate(a) for a in (st_all, lat_all, w_all, side_all))
  for k in (0, 1):
    o = np.flatnonzero(side == k)
    o = o[np.argsort(st[o])]
    for i in range(n):
      a, b = np.searchsorted(st[o], (i * STEP - EDGE_WINDOW, i * STEP + EDGE_WINDOW))
      if b - a >= EDGE_MIN:
        out[i, k] = weighted_median(lat[o[a:b], None], w[o[a:b]])[0]
    outward = 1.0 if k else -1.0
    out[:, k] = outward * drop_driven_over(outward * out[:, k])
  return out


class Traffic:
  """Every drive's frames, to look up who drove past a place and which lines they saw there."""

  def __init__(self, drives: list):
    self.drives = drives
    frames = [np.flatnonzero(d.ok & np.all(np.isfinite(d.xy), axis=1) & np.isfinite(d.psi)) for d in drives]
    self.frame = np.concatenate(frames)
    self.drive = np.concatenate([np.full(len(f), i) for i, f in enumerate(frames)])
    self.xy = np.concatenate([d.xy[f] for d, f in zip(drives, frames, strict=True)]) if len(self.frame) else np.zeros((0, 2))
    self.psi = np.concatenate([d.psi[f] for d, f in zip(drives, frames, strict=True)]) if len(self.frame) else np.zeros(0)
    self.tree = cKDTree(self.xy) if len(self.xy) else None

  def lines(self, near: np.ndarray) -> np.ndarray:
    """(k, 2) m, the lane line points up to 10 m ahead of these frames."""
    out = [np.zeros((0, 2))]
    for i in np.unique(self.drive[near]):
      d, f = self.drives[i].d, self.frame[near[self.drive[near] == i]]
      if 'mv_lanes' not in d:
        continue
      x = np.asarray(d['mv_x'], dtype=float)
      ahead = x <= 10.0
      y = np.asarray(d['mv_lanes'][f], dtype=float)[:, :, ahead]
      good = ((np.asarray(d['mv_lane_probs'][f]) > LINE_MIN_PROB) & (np.asarray(d['mv_lane_stds'][f]) < LINE_MAX_STD))[:, :, None] & np.isfinite(y)
      xy, psi = self.drives[i].xy[f], self.drives[i].psi[f][:, None, None]
      px = xy[:, 0][:, None, None] + x[ahead] * np.cos(psi) + y * np.sin(psi)
      py = xy[:, 1][:, None, None] + x[ahead] * np.sin(psi) - y * np.cos(psi)
      out.append(np.c_[px[good], py[good]])
    return np.concatenate(out)


def oncoming(turn: Turn, traffic: Traffic) -> np.ndarray:
  """Per point on the way out, the offset of the line between the path and the nearest oncoming lane; NaN where no drive came
  the other way or no line was seen between. Before the car is in line
  with the road it turns onto it is NaN: a left turn has to cross both roads' oncoming lanes."""
  n = len(turn.xy)
  out = np.full(n, np.nan)
  exit_ = np.flatnonzero((np.arange(n) > np.mean(turn.core)) & (np.cos(turn.heading - turn.heading[-1]) > ONCOMING_COS))
  if not len(exit_) or traffic.tree is None:
    return out
  near = np.unique(np.concatenate([np.asarray(a, dtype=int) for a in traffic.tree.query_ball_point(turn.xy[exit_], ONCOMING_REACH + 3.0)]))
  if not len(near):
    return out
  # only project lines from frames travelling roughly parallel to the exit road (excludes cross-street lines)
  aligned_near = near[np.abs(np.cos(traffic.psi[near] - turn.heading[-1])) > ONCOMING_COS]
  if not len(aligned_near):
    return out
  points = traffic.lines(aligned_near)
  for i in exit_:
    fwd = np.array([np.cos(turn.heading[i]), np.sin(turn.heading[i])])
    right = np.array([fwd[1], -fwd[0]])
    v = traffic.xy[near] - turn.xy[i]
    lat = v @ right
    here = (np.abs(v @ fwd) < EDGE_WINDOW) & (np.cos(traffic.psi[near] - turn.heading[i]) < -ONCOMING_COS) & (lat > -ONCOMING_REACH) & \
           (lat < LINE_OVER - LINE_FROM_ONCOMING[0])
    w = points - turn.xy[i]
    lines = (w @ right)[np.abs(w @ fwd) < EDGE_WINDOW]
    drives = traffic.drive[near]
    for center in sorted((float(np.median(lat[here & (drives == k)])) for k in np.unique(drives[here])), reverse=True):
      between = lines[(lines > center + LINE_FROM_ONCOMING[0]) & (lines < min(center + LINE_FROM_ONCOMING[1], LINE_OVER))]
      if len(between) >= EDGE_MIN:
        y = float(np.median(between))
        if np.median(np.abs(between - y)) < LINE_MAX_MAD:
          out[i] = y
          break
  known = np.flatnonzero(np.isfinite(out))
  if not len(known):
    return out
  gap = np.diff(known)
  runs = np.split(known, np.flatnonzero((gap > LINE_BRIDGE) | (np.abs(np.diff(out[known])) > LINE_STEP * gap)) + 1)
  known = max(runs, key=len)
  out[np.setdiff1d(np.arange(n), known)] = np.nan
  if len(known) < LINE_MIN_RUN:
    return np.full(n, np.nan)
  for a, b in zip(known[:-1], known[1:], strict=True):
    out[a:b + 1] = np.interp(np.arange(a, b + 1), [a, b], out[[a, b]])
  return out


def keep_right(turn: Turn) -> Turn:
  """The turn with its path KEEP_CLEAR of the oncoming lane's line, as far as KEEP_SHIFT and the right curb allow."""
  short = np.clip(np.nan_to_num(turn.oncoming + KEEP_CLEAR, nan=0.0), 0.0, KEEP_SHIFT)
  curb_room = np.maximum(np.nan_to_num(turn.edges[:, 1] - CURB_CLEAR, nan=KEEP_SHIFT), 0.0)
  short = np.minimum(short, curb_room)
  if not short.any():
    return turn
  # re-clamp after smoothing so Gaussian bleed cannot push into a narrow right curb
  shift = np.minimum(gaussian_filter1d(short, KEEP_SIGMA / STEP, mode='nearest'), curb_room)
  if not shift.any():
    return turn
  xy = turn.xy + shift[:, None] * np.c_[np.sin(turn.heading), -np.cos(turn.heading)]
  scale = np.maximum(1.0 + shift * turn.curv, 0.2)
  heading = turn.heading - np.arctan2(np.gradient(shift, STEP), scale)
  edges = turn.edges - shift[:, None]
  oncoming_arr = turn.oncoming - shift
  return replace(turn, xy=xy, heading=heading, curv=np.gradient(heading, STEP) / scale, edges=edges, oncoming=oncoming_arr)


def build(drives: list) -> list[Turn]:
  """The turn paths of aligned merge.Drives (one UTM zone)."""
  passes = [p for ps in parallel.run(lambda i: find(drives[i], i), range(len(drives))) for p in ps]
  turns = [t for t in parallel.run(lambda g: fuse(g, drives), places(passes), chunk=4) if t is not None]
  if not turns:
    return []
  traffic = Traffic(drives)
  return parallel.run(lambda t: keep_right(replace(t, oncoming=oncoming(t, traffic))), turns, chunk=4)


def _r(a, nd):
  return [None if not np.isfinite(v) else round(float(v), nd) for v in a]


def features(turns: list[Turn], to_latlon, epsg: int | None = None) -> list[dict]:
  """'turn' features, a point every STEP m along the rear axle's path:
    p  latitude, longitude                         h  heading, degrees clockwise from north
    c  curvature, 1/m, left-positive               e  [left, right] road edges from the path, right-positive, m
    o  the line to the oncoming lane from the path, right-positive, m; only on the way out, and left out where none is known
  with n passes, nh of them the driver's, sd their spread (m), a the degrees turned (left-positive) and ap the first and
  last index of the turn itself."""
  out = []
  for t in turns:
    lat, lon = to_latlon(t.xy[:, 0], t.xy[:, 1])
    h_enu = t.heading
    if epsg is not None:
      from openpilot.tools.lane_map.odometry import utm_convergence
      h_enu = h_enu - utm_convergence(lat, lon, epsg)
    known = t.oncoming is not None and np.isfinite(t.oncoming).any()
    out.append({'k': 'turn', 'i': 0, 'n': t.n, 'nh': t.human, 'sd': round(t.spread, 2), 'a': round(float(np.degrees(t.turned)), 1),
                'ap': [t.core[0], t.core[1] - 1],
                'p': np.round(np.c_[lat, lon], 7).tolist(),       # 1 cm
                'h': _r((90.0 - np.degrees(h_enu)) % 360.0, 2), 'c': _r(t.curv, 5), 'e': [_r(e, 2) for e in t.edges],
                **({'o': _r(t.oncoming, 2)} if known else {})})
  return out
