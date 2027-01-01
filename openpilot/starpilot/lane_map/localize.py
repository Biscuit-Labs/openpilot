"""The live drive matched to the downloaded lane map, and the map's lines ahead in the model's frame. Pure numpy.

lane_map_live (live.py) runs this on every modelV2 while driving; the result (starpilotLaneMapState) is what the
Lane Map options use: logging map against model (shadow), the onroad overlay, and Blendful's gap filling and blending
(assist.py). Nothing downstream may use the lines unless `valid` is set.

Map. The tiles' 'road' features (tools/lane_map/roadmap.py): a road axis every 8 m with its heading, curvature and
lane lines and road edges as offsets from the axis (right-positive). export.py cuts them at tile edges keeping the
crossing point in both pieces, so pieces whose ends meet are joined back into one road here.

The car is carried by its own kinematics (Pose): wheel speed along a heading integrated from the yaw rate, every
frame. GPS only trims that, a fraction of each fix's error (taken against where the car was when the fix was measured)
let in smoothly, because fixes come once a second and step by 0.2-0.7 m against the wheels; placing the car at the
latest fix put those steps on the drawn lines. While lines hold the car, GPS moves it along the road only.
Along the road GPS is good enough: a few metres along a lane line moves it little.
Across the road it is not (a few metres is a lane), so the car's lateral place comes from its own lane lines, as
tools/lane_map/mapmatch.py does for whole drives: the model's lines and edges near the car are compared with the
map's at every GPS correction across the road within LAT_SEARCH, the costs summed over the last LAT_WINDOW metres
driven (exponentially forgotten). A correction is decided only when it fits (mean cost under LAT_MAX_COST) and no
correction more than LAT_EXCLUDE away fits nearly as well (LAT_AMBIGUOUS): lines repeat every lane, so on a road
with several lanes and no edge in view the answer is often "ambiguous", and then nothing is valid. A correction once
decided is kept through ambiguous stretches for HOLD_DIST, its confidence fading: the kinematics know the car has not
moved a lane over.

Once decided, the heading is refined from the slope between the model's confident lines and the map's over the near
field, which matters most far ahead (1 degree is 3 m at 190 m). On a street without paint the road edges do it.
"""
import json
import math
import os
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from openpilot.starpilot.lane_map.geometry import GPS_POS_LAG, enu_to_latlon, latlon_to_enu, side_step
from openpilot.starpilot.lane_map.place import Place
from openpilot.starpilot.lane_map.preview import GPS_LAG
from openpilot.starpilot.lane_map.turns import READ_SIGMA, SIGMA_MAX, TurnIndex, TurnPath, TurnState, parse as parse_turns

X_IDXS = np.array([192.0 * (i / 32) ** 2 for i in range(33)])  # ModelConstants.X_IDXS
VERSION = 1

# map
MAX_LINES = 8
JOIN_DIST = 1.0            # m: a piece starting this close to another's end continues it
JOIN_HEADING = math.radians(30)
# position
GPS_MAX_AGE = 1.5          # s, older fixes are not used
GPS_COAST = 10.0           # s the kinematics carry the car without a usable fix
MAX_DT = 0.5               # s between frames; past it the pose starts over
MAX_HACC = 15.0            # m
MIN_GPS_SPEED = 4.0        # m/s, below which the GPS bearing is ignored
POS_GAIN = 0.1             # share of a fix's position error let in, once settled (the first fixes average: 1, 1/2, 1/3...)
HEADING_GAIN = 0.15        # the same for the GPS bearing, up to HEADING_GAIN_MAX as the error passes HEADING_ERR
HEADING_GAIN_MAX = 0.5
HEADING_ERR = math.radians(3)
TURN_SIGMA = math.radians(3)  # the bearing lags in turns (by up to 30 degrees): its gain falls with the turning around the fix
TRIM_TAU = 1.0             # s over which it is let in
GPS_JUMP = 20.0            # m: this far off for JUMP_FIXES fixes running, the pose is wrong and starts over
JUMP_FIXES = 3
LINES_HOLD = 1.0           # s after the lines last gave the heading, or the place across the road, that GPS leaves it alone
HEADING_FIX_TAU = 5.0      # s in which the lines' heading correction fades while no lines renew it
MIN_SPEED = 3.0            # m/s: no evidence gathered, nothing valid, below this
TURN_MIN_SPEED = 0.5       # m/s, the same for turns, which the kinematics alone carry the car through
# road match
MATCH_RADIUS = 20.0        # m, plus the current GPS correction
MATCH_HEADING = math.radians(30)
# lateral search (tools/lane_map/mapmatch.py's values)
LAT_SEARCH = 12.0
LAT_STEP = 0.05
LAT_WINDOW = 200.0
TURN_FORGET = 0.3          # rad the road turns while what the lines said fades to 1/e: it was about another direction. On 20
                           # drives 15% of the 60 m past a corner were matched a lane off without it, 0.5% elsewhere
LAT_EXCLUDE = 1.2
LAT_AMBIGUOUS = 0.5
LAT_MAX_COST = 2.0
LAT_PRIOR = 8.0            # m, a weak pull toward where the car is thought to be (GPS, or Place), only to break ties
PLACE_SIGMA = 1.5          # m, Place's across the road, up to which it is asked where that is
PRIOR_WEIGHT = 0.05        # per term at LAT_PRIOR; a line a lane off costs up to (LINE_CAP / LINE_SIGMA)^2 = 9
NOISE_FLOOR = 0.05         # per term, added to both sides of the ambiguity ratio so two perfect fits tie
LINE_SIGMA, LINE_CAP = 0.3, 0.9
EDGE_SIGMA, EDGE_CAP = 1.0, 3.0
MIN_TERMS = 10.0
DRIFT_STEPS = 1             # grid steps the correction may move per frame (0.05 m at 20 Hz: 1 m/s; GPS's moves ~0.2 m/s)
DRIFT_PENALTY = 0.5        # per step moved, so following GPS's drift is cheap but sliding a lane over in a second is not
FINE_RANGE = 0.6           # m about the decided correction in which one frame's lines place the car
FINE_TAU = 0.3             # s
HOLD_DIST = 200.0          # m a decided correction is kept without being decided again
HOLD_CONFIDENCE = 0.25     # its most confidence: under assist.MIN_CONFIDENCE, so it is drawn but never steered by
HOLD_SWITCH = 0.5          # but not when another fits this much better
REGISTER_MAX_AGE = 3.0     # s without a frame that placed the car before the result stops being valid
MIN_LINE_PROB = 0.5
MAX_LINE_STD = 0.5
MAX_EDGE_STD = 1.0
# refinement
REFINE_X = (5.0, 40.0)     # m ahead
REFINE_PROB = 0.7
REFINE_NEAR = 12.0         # m ahead within which lines are paired: farther out a heading error parts the same line
REFINE_TOL = 0.5           # m: a model line this close to a map line there is the same line
REFINE_TAU = 1.0           # s
MAX_HEADING_FIX = math.radians(5)
# ... and from the road edges where no painted line is sure: they are seen less exactly, so nearer, slower, and only where
# they are straight against each other
EDGE_REFINE_X = (4.0, 25.0)    # m ahead
EDGE_REFINE_STD = 0.6          # m
EDGE_REFINE_NEAR = 0.8         # m
EDGE_REFINE_MISFIT = 0.25      # m rms about the slope: past it one of them turns off (a driveway, a corner)
EDGE_REFINE_AGREE = 0.05       # rad between what the two edges say
EDGE_REFINE_TAU = 2.0          # s
# which map lines are the car's own lane's. The map has false lines inside a lane (2 % of its points) and lacks real ones, so the
# nearest line on each side is not always it
EGO_PROB, EGO_STD = 0.7, 0.3   # a model line surer than this says where the lane's line is
EGO_TOL = 0.6                  # m at the car: the map's line has to be this close to it
EGO_WIDTH = (2.5, 4.8)         # m, what a lane can be where the model is not sure of both lines
# output
TRACK_STEP = 0.6           # m a map line may move sideways from one road point to the next
MIN_COVERAGE = 40.0        # m of map ahead for the result to be valid
DISAGREE_X = (10.0, 30.0)  # m ahead where map and model are compared
HIST_STEP = 0.05           # m, shadow histogram of |map - model|, last bin open-ended
HIST_BINS = np.arange(0.0, 3.0 + HIST_STEP / 2, HIST_STEP)


def wrap(a):
  return (a + np.pi) % (2 * np.pi) - np.pi


@dataclass
class Road:
  xy: np.ndarray        # (n, 2) m, ENU
  s: np.ndarray         # (n,) m, station
  heading: np.ndarray   # (n,) rad, ENU (counterclockwise from east), unwrapped
  curv: np.ndarray      # (n,) 1/m, left-positive
  lines: np.ndarray     # (n, MAX_LINES) m from the axis, right-positive, left to right, NaN padded
  edges: np.ndarray     # (n, 2) m from the axis, [left, right], NaN unknown
  lanes: np.ndarray     # (n,) int

  @property
  def right(self) -> np.ndarray:
    return np.c_[np.sin(self.heading), -np.cos(self.heading)]


def _floats(values, n=None) -> np.ndarray:
  out = np.array([np.nan if v is None else float(v) for v in (values or [])], dtype=np.float64)
  return out if n is None else np.r_[out, np.full(max(n - len(out), 0), np.nan)][:n]


def _piece(f: dict, ref_lat: float, ref_lon: float) -> dict | None:
  p = np.asarray(f.get('p') or [], dtype=np.float64).reshape(-1, 2)
  n = len(p)
  if n < 2 or any(len(f.get(k) or []) != n for k in ('h', 'y')) or not np.isfinite(p).all():
    return None
  h_arr = _floats(f['h'])
  if not np.isfinite(h_arr).all():
    return None
  e, nn = latlon_to_enu(p[:, 0], p[:, 1], ref_lat, ref_lon)
  lines = np.full((n, MAX_LINES), np.nan)
  for i, ys in enumerate(f['y']):
    ys = np.sort(_floats(ys)[:MAX_LINES])
    lines[i, :len(ys)] = ys
  e_raw = f.get('e') if isinstance(f.get('e'), list) and len(f['e']) == n else [None] * n
  edges = np.array([_floats(v, 2) if isinstance(v, list) else [np.nan, np.nan] for v in e_raw])
  nl = f.get('nl') if isinstance(f.get('nl'), list) and len(f['nl']) == n else [0] * n
  return {'xy': np.c_[e, nn], 'h': np.radians(90.0 - h_arr), 'c': _floats(f.get('c') or [0.0] * n, n),
          'lines': lines, 'edges': edges.reshape(n, 2), 'nl': np.array([int(v or 0) for v in nl])}


def join_roads(features: list[dict], ref_lat: float, ref_lon: float) -> list[Road]:
  """'road' features as Roads in ENU about the reference, pieces that continue each other joined."""
  pieces = [pc for f in features if f.get('k') == 'road' for pc in [_piece(f, ref_lat, ref_lon)] if pc is not None]
  if not pieces:
    return []
  starts = np.array([pc['xy'][0] for pc in pieces])
  cands = []
  for a, pc in enumerate(pieces):
    d = np.hypot(*(starts - pc['xy'][-1]).T)
    for b in np.argsort(d)[:4]:
      if b != a and d[b] < JOIN_DIST and abs(wrap(pieces[b]['h'][0] - pc['h'][-1])) < JOIN_HEADING:
        cands.append((float(d[b]), a, int(b)))
  # Join closest pairs first globally so exact 0 m tile-seam joins win over near branches
  cands.sort()
  nxt: dict[int, int] = {}
  has_prev = set()
  for _, a, b in cands:
    if a not in nxt and b not in has_prev:
      nxt[a] = b
      has_prev.add(b)
  roads, used = [], set()
  for first in [i for i in range(len(pieces)) if i not in has_prev] + list(range(len(pieces))):
    if first in used:
      continue
    chain, i = [], first
    while i is not None and i not in used:
      used.add(i)
      chain.append(pieces[i])
      i = nxt.get(i)
    cat = {k: np.concatenate([c[k][(1 if j else 0):] for j, c in enumerate(chain)]) for k in ('xy', 'h', 'c', 'lines', 'edges', 'nl')}
    s = np.r_[0.0, np.cumsum(np.hypot(*np.diff(cat['xy'], axis=0).T))]
    roads.append(Road(cat['xy'], s, np.unwrap(cat['h']), np.nan_to_num(cat['c']), cat['lines'], cat['edges'], cat['nl']))
  return roads


@dataclass
class RoadMatch:
  road: int
  k: int                # nearest point
  s: float              # station of the car's projection
  d: float              # m, the GPS position from the axis, right-positive
  heading: float        # rad, the road's at s


class MapIndex:
  """The roads of the loaded tiles, and the nearest one to a pose."""

  def __init__(self, roads: list[Road], ref: tuple[float, float], version: str = '', keys: frozenset = frozenset(),
               turns: list[TurnPath] | None = None):
    self.roads = roads
    self.turns = TurnIndex(turns or [])
    self.ref = ref
    self.version = version
    self.keys = keys
    if roads:
      self.pts = np.concatenate([r.xy for r in roads])
      self.hdg = np.concatenate([r.heading for r in roads])
      self.rid = np.concatenate([np.full(len(r.s), i) for i, r in enumerate(roads)])
      self.kid = np.concatenate([np.arange(len(r.s)) for r in roads])
    else:
      self.pts = np.zeros((0, 2))

  def match(self, p: np.ndarray, psi: float, radius: float) -> list[RoadMatch]:
    """Roads under p heading within MATCH_HEADING of psi, nearest first."""
    if not len(self.pts):
      return []
    r_pad = radius + 10.0
    dx = np.abs(self.pts[:, 0] - p[0])
    dy = np.abs(self.pts[:, 1] - p[1])
    box = np.flatnonzero((dx < r_pad) & (dy < r_pad))
    if not len(box):
      return []
    sub_d2 = dx[box] ** 2 + dy[box] ** 2
    keep = (sub_d2 < r_pad * r_pad) & (np.cos(self.hdg[box] - psi) > math.cos(MATCH_HEADING))
    idx = box[keep]
    if not len(idx):
      return []
    d2 = sub_d2[keep]
    rids = self.rid[idx]
    out = []
    for rid in np.unique(rids):
      sel = np.flatnonzero(rids == rid)
      k = int(self.kid[idx[sel[np.argmin(d2[sel])]]])
      m = self._project(int(rid), k, p)
      if m is not None and abs(m.d) < radius:
        out.append(m)
    return sorted(out, key=lambda m: abs(m.d))

  def _project(self, rid: int, k: int, p: np.ndarray) -> RoadMatch | None:
    r = self.roads[rid]
    best = None
    for a in (k - 1, k):
      if a < 0 or a + 1 >= len(r.s):
        continue
      seg = r.xy[a + 1] - r.xy[a]
      L = float(np.hypot(*seg))
      if L < 1e-3:
        continue
      u = float(np.dot(p - r.xy[a], seg) / L)
      t = min(max(u / L, 0.0), 1.0)
      foot = r.xy[a] + t * seg
      dist = float(np.hypot(*(p - foot)))
      if best is None or dist < best[0]:
        h = r.heading[a] + t * (r.heading[a + 1] - r.heading[a])
        d = float(np.dot(p - foot, [math.sin(h), -math.cos(h)]))
        best = (dist, RoadMatch(rid, k, float(r.s[a] + t * L), d, float(h)), u, L)
    if best is None:
      return None
    _, m, u, L = best
    if (m.s <= 0.0 and u < -5.0) or (m.s >= r.s[-1] and u > L + 5.0):   # beyond the road's ends
      return None
    return m


def tile_keys(lat: float, lon: float, deg: float, radius: int = 1) -> frozenset:
  i, j = int(math.floor(lat / deg)), int(math.floor(lon / deg))
  return frozenset(f'{i + a}_{j + b}' for a in range(-radius, radius + 1) for b in range(-radius, radius + 1))


def load_index(map_dir: str, lat: float, lon: float) -> MapIndex:
  """The downloaded tiles around (lat, lon) as a MapIndex about the center of the tile under it."""
  try:
    with open(os.path.join(map_dir, 'index.json')) as f:
      index = json.load(f)
    deg = float(index.get('tile_deg', 0.05))
    version = str(index.get('version', ''))
  except (OSError, ValueError, TypeError, AttributeError):
    return MapIndex([], (lat, lon))
  keys = tile_keys(lat, lon, deg)
  ref = ((math.floor(lat / deg) + 0.5) * deg, (math.floor(lon / deg) + 0.5) * deg)
  features = []
  for key in keys:
    try:
      with open(os.path.join(map_dir, 'tiles', key + '.json')) as f:
        features += [ft for ft in json.load(f).get('features', []) if isinstance(ft, dict) and ft.get('k') in ('road', 'turn')]
    except (OSError, ValueError, AttributeError):
      continue
  return MapIndex(join_roads(features, *ref), ref, version, keys, parse_turns([f for f in features if f['k'] == 'turn'], *ref))


@dataclass
class ModelLines:
  """The model's lane lines and road edges at X_IDXS (modelV2), y right-positive."""
  lines: np.ndarray            # (4, 33)
  line_probs: np.ndarray       # (4,)
  line_stds: np.ndarray        # (4,)
  edges: np.ndarray            # (2, 33)
  edge_stds: np.ndarray        # (2,)


@dataclass
class Fix:
  lat: float
  lon: float
  bearing_deg: float
  speed: float
  hacc: float
  t: float                     # s, logMonoTime of the fix


@dataclass
class Result:
  status: str = 'off'
  valid: bool = False
  confidence: float = 0.0
  gps_bias: float = 0.0
  axis_offset: float = 0.0
  heading_error: float = 0.0
  matched_distance: float = 0.0
  coverage: float = 0.0
  lines: np.ndarray = field(default_factory=lambda: np.full((4, len(X_IDXS)), np.nan))
  edges: np.ndarray = field(default_factory=lambda: np.full((2, len(X_IDXS)), np.nan))
  lanes: int = 0
  curvature: float = 0.0
  disagreement: np.ndarray = field(default_factory=lambda: np.full(4, np.nan))
  turns: list[TurnState] = field(default_factory=list)
  place_sigma: float = math.nan     # m, how well the car's place on the map is known, in the worst direction


def drift(cost: np.ndarray, steps: int, penalty: float) -> np.ndarray:
  """Each correction's cost as the cheapest within `steps` grid steps, plus `penalty` a step: lets the decided correction
  follow GPS's drift (a path through the grid, as Viterbi)."""
  out = cost.copy()
  for k in range(1, steps + 1):
    out[k:] = np.minimum(out[k:], cost[:-k] + k * penalty)
    out[:-k] = np.minimum(out[:-k], cost[k:] + k * penalty)
  return out


def local_minima(cost: np.ndarray, half: int) -> np.ndarray:
  """Indices that are the lowest within `half` steps either side."""
  padded = np.r_[np.full(half, np.inf), cost, np.full(half, np.inf)]
  window = np.lib.stride_tricks.sliding_window_view(padded, 2 * half + 1).min(axis=1)
  return np.flatnonzero(cost <= window)


def refined_min(B: np.ndarray, cost: np.ndarray, idx: np.ndarray) -> float:
  """The minimum of cost over B[idx], refined between grid steps by a parabola."""
  i = int(idx[np.argmin(cost[idx])])
  b = float(B[i])
  if 0 < i < len(B) - 1:
    den = cost[i - 1] - 2 * cost[i] + cost[i + 1]
    if den > 0:
      b += float(np.clip(0.5 * (cost[i - 1] - cost[i + 1]) / den, -0.5, 0.5)) * (B[1] - B[0])
  return b


def _tracks(lines: np.ndarray, k0: int) -> list[np.ndarray]:
  """Map lines followed from point k0 onward: per line (including lines starting within k0..k0+2), 1-to-1 matching."""
  n = len(lines)
  seed_end = min(k0 + 3, n)
  tracks_out: list[np.ndarray] = []
  alive: list[bool] = []
  for k in range(k0, n):
    cand = lines[k][np.isfinite(lines[k])]
    used_c: set[int] = set()
    if len(cand) and tracks_out:
      # 1-to-1 greedy assignment by distance so two tracks cannot collapse onto the same candidate line
      pairs = []
      for ti in range(len(tracks_out)):
        if not alive[ti]:
          continue
        prev = tracks_out[ti][k - 1]
        for ci, cv in enumerate(cand):
          dist = abs(cv - prev)
          if dist < TRACK_STEP:
            pairs.append((dist, ti, ci))
      pairs.sort()
      matched_t: set[int] = set()
      for _, ti, ci in pairs:
        if ti in matched_t or ci in used_c:
          continue
        matched_t.add(ti)
        used_c.add(ci)
        tracks_out[ti][k] = cand[ci]
      for ti in range(len(tracks_out)):
        if alive[ti] and ti not in matched_t:
          alive[ti] = False
    else:
      for ti in range(len(tracks_out)):
        alive[ti] = False
    if k < seed_end:
      for ci, cv in enumerate(cand):
        if ci not in used_c:
          row = np.full(n, np.nan)
          row[k] = cv
          tracks_out.append(row)
          alive.append(True)
    elif not any(alive):
      break
  return tracks_out


def ego_lines(y: np.ndarray, model: ModelLines) -> tuple[int | None, int | None]:
  """Which of the map's lines (y, m from the car, right-positive) are the left and right one of the car's lane.

  A line the model is sure of picks the map's at the same place, or none. The other side then has to make a lane with it. A sure
  line the map does not have leaves nothing to go by on either side; without any, the nearest two count if they make a lane."""
  if not len(y):
    return None, None
  seen = model.lines[1:3, 0]
  sure = [bool(np.isfinite(seen[i]) and model.line_probs[i + 1] > EGO_PROB and model.line_stds[i + 1] < EGO_STD) for i in range(2)]
  pick: list[int | None] = [None, None]
  for i in range(2):
    if sure[i]:
      j = int(np.argmin(np.abs(y - seen[i])))
      pick[i] = j if abs(y[j] - seen[i]) < EGO_TOL else None
  if all(sure):
    return (pick[0], pick[1]) if pick[0] is None or pick[0] != pick[1] else (None, None)
  if any(sure):
    i = sure.index(True)
    if pick[i] is not None:
      width = (y - y[pick[i]]) * (1 if i == 0 else -1)
      fits = np.flatnonzero((width >= EGO_WIDTH[0]) & (width <= EGO_WIDTH[1]))
      if len(fits):
        other = seen[1 - i]
        pick[1 - i] = int(fits[np.argmin(np.abs(y[fits] - other) if np.isfinite(other) else width[fits])])
    return pick[0], pick[1]
  left, right = np.flatnonzero(y < 0), np.flatnonzero(y >= 0)
  a = int(left[np.argmax(y[left])]) if len(left) else None
  b = int(right[np.argmin(y[right])]) if len(right) else None
  if a is not None and b is not None and not EGO_WIDTH[0] <= y[b] - y[a] <= EGO_WIDTH[1]:
    return None, None
  return a, b


def _to_car(q: np.ndarray, p: np.ndarray, psi: float) -> tuple[np.ndarray, np.ndarray]:
  dq = q - p
  return dq @ np.array([math.cos(psi), math.sin(psi)]), dq @ np.array([math.sin(psi), -math.cos(psi)])


def _at_x(x: np.ndarray, y: np.ndarray) -> np.ndarray:
  """y at X_IDXS from a polyline (x, y) running forward; NaN outside it."""
  ok = np.isfinite(x) & np.isfinite(y)
  x, y = x[ok], y[ok]
  if len(x) < 2:
    return np.full(len(X_IDXS), np.nan)
  keep = np.r_[True, np.diff(np.maximum.accumulate(x)) > 0.05]   # forward only
  x, y = x[keep], y[keep]
  out = np.interp(X_IDXS, x, y)
  out[(X_IDXS < x[0] - 1.0) | (X_IDXS > x[-1])] = np.nan
  return out


class Pose:
  """The car in ENU about `ref`, by dead reckoning trimmed to GPS."""

  def __init__(self):
    self.reset()

  def reset(self):
    self.ref = None
    self.p = None                  # m, ENU
    self.psi = None                # rad, ENU, without the lines' correction
    self.trim_p = np.zeros(2)      # GPS corrections not yet let in
    self.trim_psi = 0.0
    self.n_pos = self.n_psi = 0
    self.fix_t = -math.inf         # the last fix looked at
    self.good_t = -math.inf        # and the last one used
    self.jumps = 0
    self.track = deque()           # (t, e, n, psi) back past the oldest usable fix

  def rebase(self, ref: tuple[float, float]):
    """Move to the ENU frame of another reference (the car entered another tile)."""
    if self.p is not None and self.ref != ref:
      e, n = latlon_to_enu(*enu_to_latlon(self.p[0], self.p[1], *self.ref), *ref)
      d = np.array([float(e), float(n)]) - self.p
      self.p = self.p + d
      self.track = deque((t, a + d[0], b + d[1], h) for t, a, b, h in self.track)
    self.ref = ref

  def predict(self, t: float, dt: float, v: float, yaw_rate: float, heading_fix: float) -> tuple[np.ndarray, float]:
    """One frame of motion. Returns the part of it that was GPS's trim (m, rad) and not the car's own."""
    if self.psi is None or not (math.isfinite(v) and math.isfinite(yaw_rate) and math.isfinite(dt)):
      return np.zeros(2), 0.0
    turn_rate = 0.0 if abs(v) < 0.05 else yaw_rate
    mid = self.psi + heading_fix + 0.5 * turn_rate * dt
    self.psi += turn_rate * dt
    share = min(1.0, dt / TRIM_TAU)
    dp, dpsi = self.trim_p * share, self.trim_psi * share
    self.trim_p, self.trim_psi = self.trim_p - dp, self.trim_psi - dpsi
    # Snap tiny exponential tails to zero so _shift does not rebuild the track deque every frame
    if abs(self.trim_p[0]) < 1e-5:
      self.trim_p[0] = 0.0
    if abs(self.trim_p[1]) < 1e-5:
      self.trim_p[1] = 0.0
    if abs(self.trim_psi) < 1e-6:
      self.trim_psi = 0.0
    if abs(dp[0]) < 1e-5 and abs(dp[1]) < 1e-5:
      dp = np.zeros(2)
    if abs(dpsi) < 1e-6:
      dpsi = 0.0
    self.psi += dpsi
    if self.p is not None:
      side = side_step(v, turn_rate * dt)    # p is the device, ahead of the axle that v and the yaw rate describe
      self.p = self.p + v * dt * np.array([math.cos(mid), math.sin(mid)]) + side * np.array([-math.sin(mid), math.cos(mid)]) + dp
      self._shift(dp, dpsi)
      self.track.append((t, self.p[0], self.p[1], self.psi))
      while self.track and t - self.track[0][0] > GPS_MAX_AGE + GPS_POS_LAG + 0.5:
        self.track.popleft()
    return dp, dpsi

  def _shift(self, dp, dpsi):
    """Trim the past too, so a later fix is not charged for a correction already made."""
    if len(self.track) and (dpsi or dp.any()):
      self.track = deque((t, e + dp[0], n + dp[1], h + dpsi) for t, e, n, h in self.track)

  def _at(self, t: float) -> tuple[np.ndarray, float]:
    a = np.array(self.track)
    return np.array([np.interp(t, a[:, 0], a[:, 1]), np.interp(t, a[:, 0], a[:, 2])]), float(np.interp(t, a[:, 0], a[:, 3]))

  def correct(self, t: float, v: float, fix: Fix) -> bool:
    """Take in a new fix. True when the pose started over from it."""
    if fix.t == self.fix_t:
      return False
    if not (math.isfinite(fix.lat) and math.isfinite(fix.lon) and math.isfinite(fix.bearing_deg) and
            math.isfinite(fix.speed) and math.isfinite(fix.hacc) and math.isfinite(v)):
      return False
    self.fix_t = fix.t
    e, n = latlon_to_enu(fix.lat, fix.lon, *self.ref)
    z = np.array([float(e), float(n)])
    bearing = math.radians(90.0 - fix.bearing_deg)
    moving = fix.speed > MIN_GPS_SPEED
    if self.psi is None:
      if not moving:
        return False
      self.psi = bearing
      self.n_psi = 1
    if self.p is None or not self.track:
      self.p = z + v * ((t - fix.t) + GPS_POS_LAG) * np.array([math.cos(self.psi), math.sin(self.psi)])
      self.trim_p = np.zeros(2)
      self.n_pos, self.jumps, self.good_t = 1, 0, fix.t
      self.track = deque([(t, self.p[0], self.p[1], self.psi)])
      return True
    measured = fix.t - GPS_LAG
    if fix.t - GPS_POS_LAG < self.track[0][0]:   # from before the pose began
      self.good_t = fix.t
      return False
    past, past_psi = self._at(fix.t - GPS_POS_LAG)[0], self._at(measured)[1]
    err = z - past - self.trim_p
    if not (math.hypot(*err) <= GPS_JUMP):
      self.jumps += 1
      if self.jumps >= JUMP_FIXES:
        self.p, self.psi, self.n_psi = None, bearing if moving else self.psi, 1
        self.trim_psi = 0.0
        return self._restart(t, v, fix)
      return False
    self.jumps, self.good_t = 0, fix.t
    if moving:                        # parked, GPS wanders and the wheels do not
      self.n_pos += 1
      self.trim_p = self.trim_p + err * max(POS_GAIN, 1.0 / self.n_pos)
      derr = wrap(bearing - past_psi - self.trim_psi)
      psis = [a[3] for a in self.track if a[0] >= measured - 1.0]
      if psis:
        steady = 1.0 / (1.0 + ((max(psis) - min(psis)) / TURN_SIGMA) ** 2)
        self.n_psi += steady
        gain = min(max(HEADING_GAIN * abs(derr) / HEADING_ERR, HEADING_GAIN), HEADING_GAIN_MAX)
        self.trim_psi += derr * steady * max(gain, 1.0 / self.n_psi)
    return False

  def _restart(self, t: float, v: float, fix: Fix) -> bool:
    self.fix_t = -math.inf
    return self.correct(t, v, fix)


class Localizer:
  def __init__(self):
    self.B = np.arange(-LAT_SEARCH, LAT_SEARCH + LAT_STEP / 2, LAT_STEP)
    self.reset()
    self.hist = np.zeros(len(HIST_BINS) - 1)

  def reset(self):
    self.t = None
    self.pose = Pose()
    self.place = Place()
    self._forget()

  def _forget(self):
    """Drop what the lines said, e.g. when the pose they were matched from was wrong."""
    self.heading_fix = 0.0
    self.refined_t = -math.inf
    self.cost = np.zeros(len(self.B))
    self.terms = 0.0
    self.bias = None
    self.fine = None
    self.fine_t = -math.inf
    self.across = None             # rad, the road's heading that the evidence and the correction are across
    self.matched_distance = 0.0
    self.undecided = 0.0           # m since the correction was last decided
    self.held_confidence = 0.0
    self.off_map_dist = 0.0
    self.last_road = None

  def shadow_stats(self) -> tuple[int, float, float]:
    n = int(self.hist.sum())
    if n == 0:
      return 0, math.nan, math.nan
    mids = (HIST_BINS[:-1] + HIST_BINS[1:]) / 2
    cdf = np.cumsum(self.hist) / n
    return n, float(np.sum(mids * self.hist) / n), float(mids[min(np.searchsorted(cdf, 0.9), len(mids) - 1)])

  def update(self, t: float, v: float, yaw_rate: float, fix: Fix | None, model: ModelLines, index: MapIndex | None,
             route: frozenset[int] = frozenset()) -> Result:
    """route: the mapped turns (in index.turns.paths) that the navigation route takes (route.MapRoute)."""
    dt = 0.0 if self.t is None else max(t - self.t, 0.0)
    self.t = t
    if dt > MAX_DT:
      self.pose.reset()
      self.place.reset()
      self._forget()
      dt = 0.0
    pose = self.pose
    if index is not None:
      pose.rebase(index.ref)
    elif pose.ref is None and fix is not None:
      pose.rebase((fix.lat, fix.lon))
    if pose.ref is not None:
      self.place.rebase(pose.ref, lambda e, n, old=self.place.ref: latlon_to_enu(*enu_to_latlon(e, n, *old), *pose.ref))
    self.place.predict(t, dt, v, yaw_rate)
    if fix is not None and pose.ref is not None and -MAX_DT <= t - fix.t <= GPS_MAX_AGE and fix.hacc < MAX_HACC:
      z = np.array(latlon_to_enu(fix.lat, fix.lon, *pose.ref), dtype=np.float64)
      self.place.fix(t, v, z, math.radians(90.0 - fix.bearing_deg), fix.speed, fix.t)
    dp, dpsi = pose.predict(t, dt, v, yaw_rate, self.heading_fix)
    # a fix can carry a slightly later time than the model frame it is used with
    if fix is not None and -MAX_DT <= t - fix.t <= GPS_MAX_AGE and fix.hacc < MAX_HACC and pose.correct(t, v, fix):
      self._forget()
      dp, dpsi = np.zeros(2), 0.0
    if pose.p is None or t - pose.good_t > GPS_COAST:
      self._forget()
      if pose.p is not None:
        pose.reset()
      return Result('noGps')
    if index is None or not index.roads:
      self.off_map_dist += v * dt
      if self.off_map_dist > 30.0:
        self._forget()
      return Result('noMap')

    # GPS's trim is not the car moving: what the lines hold right now stays where it was. What they do not hold is
    # GPS's to correct, or an error there would never be.
    if t - self.refined_t < LINES_HOLD:
      self.heading_fix -= dpsi
    else:
      self.heading_fix *= math.exp(-dt / HEADING_FIX_TAU)
    psi = pose.psi + self.heading_fix
    res = self._on_road(t, dt, v, psi, dp, model, index)
    res.place_sigma = self.place.sigma
    if v >= TURN_MIN_SPEED:
      near_turns = index.turns.near(self.place, READ_SIGMA, route)
      for turn in near_turns:
        if turn.human > 0 and turn.start < 1.0 < turn.end:
          if self.place.turn(float(turn.curvature[0]), turn.heading_error):
            near_turns = index.turns.near(self.place, READ_SIGMA, route)
            res.place_sigma = self.place.sigma
            break
      if near_turns:
        # the path the car is nearest, one a person drove first: its curbs are the ones the camera has in view
        turn = min(near_turns, key=lambda u: (u.human == 0, abs(u.offset)))
        if self.place.curb(index.turns.paths[turn.path], X_IDXS, model.edges, model.edge_stds):
          near_turns = index.turns.near(self.place, READ_SIGMA, route)
          res.place_sigma = self.place.sigma
      near_turns = near_turns + index.turns.coming(self.place, near_turns, READ_SIGMA)
      res.turns = [u for u in near_turns if u.sigma <= SIGMA_MAX]
    return res

  def _shift_cost(self, moved: float):
    """Shift self.cost along self.B by -moved so GPS/corner trims keep cost aligned with self.bias."""
    if abs(moved) >= LAT_STEP * 0.5 and self.terms > 0.0:
      edge_val = float(np.max(self.cost))
      self.cost = np.interp(self.B + moved, self.B, self.cost, left=edge_val, right=edge_val)

  def _on_road(self, t: float, dt: float, v: float, psi: float, dp: np.ndarray, model: ModelLines, index: MapIndex) -> Result:
    p = self.pose.p
    matches = index.match(p, psi, MATCH_RADIUS + abs(self.bias or 0.0))
    if not matches:
      self.matched_distance = 0.0
      self.off_map_dist += v * dt
      if self.off_map_dist > 30.0:
        self._forget()
      return Result('offMap')
    self.off_map_dist = 0.0
    m = min(matches, key=lambda c: abs(c.d + (self.bias or 0.0)))
    if self.last_road is not None and m.road != self.last_road and self.across is not None and abs(wrap(m.heading - self.across)) > math.radians(15):
      self._forget()
    self.last_road = m.road
    if self.bias is not None and t - self.fine_t < LINES_HOLD:
      moved = float(np.dot(dp, [math.sin(m.heading), -math.cos(m.heading)]))
      self.bias -= moved
      if self.fine is not None:
        self.fine -= moved
      self._shift_cost(moved)
    road = index.roads[m.road]
    prior = self._turn(m.heading)

    # evidence across the road
    k = int(np.clip(np.searchsorted(road.s, m.s), 0, len(road.s) - 1))
    k = k - 1 if k > 0 and m.s - road.s[k - 1] < road.s[k] - m.s else k   # nearest point
    kb = max(int(np.searchsorted(road.s, m.s, side='right')) - 1, 0)       # the point at or behind the car
    decay = math.exp(-v * dt / LAT_WINDOW)
    frame_cost, frame_terms = None, 0
    if v >= MIN_SPEED:
      frame_cost, frame_terms = self._frame_cost(m.d, road.lines[k], road.edges[k], model)
      self.cost = drift(self.cost, DRIFT_STEPS, DRIFT_PENALTY) * decay + frame_cost
      self.terms = self.terms * decay + frame_terms

    status, confidence = self._decide(v * dt, prior)
    if status != 'matched':
      self.matched_distance = 0.0
      self.fine = None
      return Result(status, gps_bias=self.bias or 0.0, axis_offset=m.d + (self.bias or 0.0))
    self.matched_distance += v * dt
    self._place(t, dt, frame_cost, frame_terms)
    # the map's lines ahead in the car's frame
    offset = m.d + self.fine
    rel = wrap(psi - m.heading)
    p_car = p + self.fine * np.array([math.sin(m.heading), -math.cos(m.heading)])
    res = self._ahead(road, kb, p_car, psi, model)
    res.status, res.confidence = status, confidence
    res.gps_bias, res.axis_offset, res.heading_error = float(self.fine), float(offset), float(rel)
    res.matched_distance = float(self.matched_distance)
    res.lanes = int(road.lanes[k])
    res.curvature = float(road.curv[k])
    res.valid = bool(v >= MIN_SPEED and res.coverage >= MIN_COVERAGE and np.isfinite(res.lines[1:3, 0]).any() and
                     t - self.fine_t < REGISTER_MAX_AGE)

    self._refine(res, model, dt)
    if self.fine_t == t and confidence > HOLD_CONFIDENCE:
      def project(q, rid=m.road):
        near = np.flatnonzero(np.abs(road.s - m.s) < 60.0)
        at = index._project(rid, int(near[np.argmin(np.sum((road.xy[near] - q) ** 2, axis=1))]), q) if len(near) else None
        return None if at is None else (at.s, at.d, at.heading)
      rel_refined = wrap(self.pose.psi + self.heading_fix - m.heading)
      self.place.road(road, project, float(offset), float(rel_refined) if self.refined_t == t else None)
    if res.valid:
      for i in (1, 2):
        if np.isfinite(res.disagreement[i]):
          self.hist[min(int(abs(res.disagreement[i]) / HIST_STEP), len(self.hist) - 1)] += 1
    return res

  def _turn(self, heading: float) -> float | None:
    """Follow the road round to a new heading, and return the correction across it that Place expects, if it knows.

    The correction is of a position, two numbers, of which the lines of one road say one. Round a corner it is the other
    that counts: 3 m too far along the old road is 3 m to the side on the new one. Place holds both."""
    right = np.array([math.sin(heading), -math.cos(heading)])
    known = self.place.ready and self.place.ref == self.pose.ref and self.place.sigma_along(right) < PLACE_SIGMA
    c = self.place.p - self.pose.p if known else np.zeros(2)
    if self.across is not None and heading != self.across:
      keep = math.exp(-abs(wrap(heading - self.across)) / TURN_FORGET)
      self.cost *= keep
      self.terms *= keep
      if known and self.bias is not None:
        moved = float(c @ (right - np.array([math.sin(self.across), -math.cos(self.across)])))
        self.bias += moved
        if self.fine is not None:
          self.fine += moved
        self._shift_cost(-moved)
    self.across = heading
    return float(np.clip(c @ right, -LAT_SEARCH, LAT_SEARCH)) if known else None

  def _frame_cost(self, d_gps: float, map_lines: np.ndarray, map_edges: np.ndarray, model: ModelLines) -> tuple[np.ndarray, float]:
    """Each lateral correction's cost from this frame's lines and edges at the car (x = 0), and the number of terms."""
    P = d_gps + self.B                                   # the car's offset from the axis under each correction
    cost = np.zeros(len(self.B))
    terms = 0
    ml = map_lines[np.isfinite(map_lines)]
    if len(ml):
      for i in range(4):
        if model.line_probs[i] > MIN_LINE_PROB and model.line_stds[i] < MAX_LINE_STD and np.isfinite(model.lines[i, 0]):
          diff = np.min(np.abs(model.lines[i, 0] - (ml[None, :] - P[:, None])), axis=1)
          cost += np.minimum(diff, LINE_CAP) ** 2 / LINE_SIGMA ** 2
          terms += 1
    for i in range(2):
      if model.edge_stds[i] < MAX_EDGE_STD and np.isfinite(map_edges[i]) and np.isfinite(model.edges[i, 0]):
        diff = np.abs(model.edges[i, 0] - (map_edges[i] - P))
        cost += np.minimum(diff, EDGE_CAP) ** 2 / EDGE_SIGMA ** 2
        terms += 1
    return cost, terms

  def _place(self, t: float, dt: float, frame_cost: np.ndarray | None, frame_terms: int):
    """The correction this frame's own lines give, within FINE_RANGE of the decided one; held while they give none."""
    near = np.flatnonzero(np.abs(self.B - self.bias) <= FINE_RANGE)
    if frame_cost is None or frame_terms == 0 or not len(near):
      if self.fine is None or abs(self.fine - self.bias) > FINE_RANGE:
        self.fine = self.bias
      return
    b = refined_min(self.B, frame_cost, near)
    if self.fine is None or abs(self.fine - self.bias) > FINE_RANGE:
      self.fine = b
    else:
      self.fine += (b - self.fine) * min(1.0, dt / FINE_TAU)
    self.fine_t = t

  def _hold(self, status: str, cost: np.ndarray, step: float, prior: float | None) -> tuple[str, float]:
    """Undecided this frame: keep the last decision for a while, unless something else now fits clearly better."""
    self.undecided += step
    if self.bias is not None and prior is not None and abs(self.bias - prior) > LAT_EXCLUDE:
      self.bias = prior              # Place, which goes by more than the last decision, has the car in another lane
    if self.bias is not None and self.undecided < HOLD_DIST and self.terms > 0:
      near = np.flatnonzero(np.abs(self.B - self.bias) <= FINE_RANGE)
      floor = NOISE_FLOOR * self.terms
      if len(near) and cost.min() + floor > HOLD_SWITCH * (cost[near].min() + floor) and cost[near].min() < LAT_MAX_COST * self.terms:
        self.bias = refined_min(self.B, cost, near)
        return 'matched', min(self.held_confidence, HOLD_CONFIDENCE) * (1.0 - self.undecided / HOLD_DIST)
    self.bias = None
    return status, 0.0

  def _decide(self, step: float, prior: float | None) -> tuple[str, float]:
    if self.terms < MIN_TERMS:
      return self._hold('searching', self.cost, step, prior)
    total = self.cost + self.terms * PRIOR_WEIGHT * ((self.B - (prior or 0.0)) / LAT_PRIOR) ** 2
    i = int(np.argmin(total))
    # another minimum (not the best's own flank) more than LAT_EXCLUDE away competes. The prior picks among equals but
    # must not make a tie look decided, so the test is on the fit alone.
    minima = local_minima(self.cost, int(round(LAT_EXCLUDE / 2 / LAT_STEP)))
    far = minima[np.abs(self.B[minima] - self.B[i]) > LAT_EXCLUDE]
    floor = NOISE_FLOOR * self.terms
    rival = float(np.min(self.cost[far])) if len(far) else math.inf
    mean = self.cost[i] / self.terms
    if mean > LAT_MAX_COST:
      return self._hold('searching', self.cost, step, prior)
    ratio = (self.cost[i] + floor) / (rival + floor)
    if ratio > LAT_AMBIGUOUS:
      return self._hold('ambiguous', self.cost, step, prior)
    b = refined_min(self.B, total, np.arange(len(self.B)))
    if self.bias is not None and abs(b - self.bias) > LAT_EXCLUDE:
      self.matched_distance = 0.0
    self.bias = b
    self.undecided = 0.0
    confidence = math.sqrt(max(0.0, 1.0 - ratio / LAT_AMBIGUOUS)) * max(0.0, 1.0 - mean / LAT_MAX_COST)
    self.held_confidence = float(confidence * min(1.0, 0.25 + self.matched_distance / 100.0))
    return 'matched', self.held_confidence

  def _ahead(self, road: Road, k: int, p_car: np.ndarray, psi: float, model: ModelLines) -> Result:
    res = Result()
    s_end = road.s[k] + X_IDXS[-1] + 16.0
    k0 = k
    k1 = int(min(np.searchsorted(road.s, s_end) + 1, len(road.s)))
    sl = slice(k0, k1)
    axis, right = road.xy[sl], road.right[sl]
    ax_x, _ = _to_car(axis, p_car, psi)
    res.coverage = float(max(np.max(ax_x), 0.0))

    tracks = _tracks(road.lines[sl], k - k0)
    starts = []
    for tr in tracks:
      x, y = _to_car(axis + right * tr[:, None], p_car, psi)
      line = _at_x(x, y)
      if np.isfinite(line[0]):
        starts.append((line[0], line))
    y0 = np.array([s[0] for s in starts])
    for slot, outer, way, pick in zip((1, 2), (0, 3), (-1, 1), ego_lines(y0, model), strict=True):
      if pick is not None:
        res.lines[slot] = starts[pick][1]
        beyond = way * (y0 - y0[pick])
        if (beyond >= EGO_WIDTH[0]).any():       # the next lane's far line, past any false one between
          res.lines[outer] = starts[int(np.argmin(np.where(beyond >= EGO_WIDTH[0], beyond, np.inf)))][1]
    for i in range(2):
      x, y = _to_car(axis + right * road.edges[sl, i][:, None], p_car, psi)
      res.edges[i] = _at_x(x, y)

    win = (X_IDXS >= DISAGREE_X[0]) & (X_IDXS <= DISAGREE_X[1])
    for i in range(4):
      if model.line_probs[i] > MIN_LINE_PROB:
        d = res.lines[i, win] - model.lines[i, win]
        if np.isfinite(d).sum() >= 2:
          res.disagreement[i] = float(np.nanmean(d))
    return res

  def _refine(self, res: Result, model: ModelLines, dt: float):
    """Pull the heading so that the map's lines run parallel to the model's confident ones near the car."""
    win = (X_IDXS >= REFINE_X[0]) & (X_IDXS <= REFINE_X[1])
    xs, rs = [], []
    for i in range(4):
      if model.line_probs[i] < REFINE_PROB or model.line_stds[i] > MAX_LINE_STD:
        continue
      r = model.lines[i, win] - res.lines[i, win]
      ok = np.isfinite(r)
      near = r[ok & (X_IDXS[win] <= REFINE_NEAR)]
      if ok.sum() >= 3 and len(near) and abs(np.median(near)) < REFINE_TOL:
        # Center x and r per line to avoid Simpson's paradox across lines of different lengths/intercepts
        xi = X_IDXS[win][ok]
        ri = r[ok]
        xs.append(xi - xi.mean())
        rs.append(ri - ri.mean())
    if xs:
      xc, rc = np.concatenate(xs), np.concatenate(rs)
      denom = float(np.dot(xc, xc))
      if denom < 1e-6:
        return
      slope, tau = float(np.dot(xc, rc) / denom), REFINE_TAU
    else:
      edge = self._edge_slope(res, model)
      if edge is None:
        return
      slope, tau = edge, EDGE_REFINE_TAU
    self.heading_fix = float(np.clip(self.heading_fix + slope * min(1.0, dt / tau), -MAX_HEADING_FIX, MAX_HEADING_FIX))
    self.refined_t = self.t

  @staticmethod
  def _edge_slope(res: Result, model: ModelLines) -> float | None:
    """How the model's road edges turn off the map's (rad), for a street without paint. Without it only GPS's bearing holds
    the heading there, which lags in a bend: on a curved street it was 3-4 degrees off, a metre at 20 m."""
    win = (X_IDXS >= EDGE_REFINE_X[0]) & (X_IDXS <= EDGE_REFINE_X[1])
    x, slopes = X_IDXS[win], []
    for i in range(2):
      r = model.edges[i, win] - res.edges[i, win]
      if not model.edge_stds[i] < EDGE_REFINE_STD or not np.isfinite(r).all():
        continue
      slope, start = np.polyfit(x, r, 1)
      if abs(start) < EDGE_REFINE_NEAR and math.sqrt(np.mean((r - start - slope * x) ** 2)) < EDGE_REFINE_MISFIT:
        slopes.append(float(slope))
    if not slopes or max(slopes) - min(slopes) > EDGE_REFINE_AGREE:
      return None
    return sum(slopes) / len(slopes)
