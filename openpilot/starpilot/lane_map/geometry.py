"""Lane lines and road edges as polylines in the world, from the model's lateral offsets and a pose per frame.

Shared by the device preview (GPS-anchored dead reckoning, preview.py) and the offline aligned export
(tools/lane_map/export.py), so both draw the same features the same way. Pure numpy.

Polylines are JSON-ready: {'k': kind, 'i': index, 'p': [[lat, lon], ...]} with kind
  'path'  the car's own path
  'line'  a lane line, i = 0..3 (left-left, left, right, right-right), the index the model gave it most
  'edge'  a road edge, i = 0..1 (left, right)
"""
import math

import numpy as np

EARTH_R = 6378137.0
WGS84_A = 6378137.0
WGS84_E2 = 0.0066943799901413165
MIN_LINE_PROB = 0.5
MAX_EDGE_STD = 1.0      # m
MIN_SPEED = 3.0         # m/s; lines are not plotted while creeping or stopped
SPACING = 4.0           # m of travel between plotted points
MAX_STEP = 15.0         # m between consecutive points of one polyline; more is a break
MAX_PSI_JUMP = math.pi / 4
MAX_PROJ_STEP = 12.0    # m a lookahead projection may move from its initial station guess
MAX_PROJ_HEADING = math.pi / 3
MIN_POINTS = 3
DECIMALS = 6            # ~0.1 m
# fusing lookahead samples (polylines)
FUSE_SPACING = 4.0      # m, station bin along the path; one output point per bin
LOOKAHEAD_STD = 0.01    # m per m ahead, added to the model's std: pose heading and the model's far-field error
FLOOR_STD = 0.05        # m, so a near-zero model std cannot outweigh everything else
CLUSTER_GAP = 1.0       # m, laterals further apart than this in one bin are different lines
CLUSTER_BIN = 0.1       # m, histogram bin width for density-based mode splitting
VALLEY_RATIO = 0.35     # valley density / lower adjacent peak density required to split two nearby peaks
LINK_STEP = 0.5         # m per bin, the most a line may move sideways from bin to bin (a lane change is ~0.15)
MAX_BIN_GAP = 1         # empty bins a track may skip
MIN_OBS = 3             # samples for a bin's cluster to count
MIN_TRACK_BINS = 4      # shorter tracks are dropped (16 m)
CONSENSUS_MIN = 3       # drives in a cluster for them to outvote one of their own
CONSENSUS_TOL = 0.25    # m from the drives' median past which a drive's weight falls off, as (tol / off)^2
SMOOTH_BINS = 1.5       # Gaussian sigma along the path, in bins (6 m)


# the device on the car
LEVER = 1.95            # m, the device ahead of the rear axle, which wheel speed and yaw rate describe
SLIP = 0.0025           # rad per m/s^2, how far the rear axle's own motion points out of the curve as the tires load up


WHEEL_SCALE, TIRE_GROWTH = -0.0031, 4.4e-6   # true over reported wheel speed, less 1: constant, and per (m/s)^2
GPS_POS_LAG = 0.62      # s, a GPS fix's position behind its logMonoTime; its bearing is preview.GPS_LAG behind. On straights
                        # only their sum with the LEVER shows; by the residual of 20 RDX drives 0.57-0.66, median 0.62


def ground_speed(v):
  """Speed over the ground from carState's wheel speed: tires grow as they spin. Measured against GPS over 40 s windows of
  15 RDX drives (-0.28 % at 12 m/s, +0.16 % at 32). One scale for both slid the car 1 m every 500 m on the highway."""
  return v * (1.0 + WHEEL_SCALE + TIRE_GROWTH * np.square(v))


def side_step(v, dpsi):
  """Metres the device moves to its left, besides forward, while the car at speed v turns left by dpsi.

  Measured with cameraOdometry on 80 RDX segments with turns (lateral over forward velocity against curvature and
  lateral acceleration). Without it a 90 degree turn puts the device LEVER off on both axes: the map's lines before and
  after the turn are then that far off each other, and so is a car carried through it."""
  return (LEVER - SLIP * np.square(v)) * dpsi


def _wgs84_radii(ref_lat: float) -> tuple[float, float]:
  """Meridional (M) and prime-vertical (N) radii of curvature on WGS84 at ref_lat (degrees)."""
  sin_lat = math.sin(math.radians(ref_lat))
  denom = 1.0 - WGS84_E2 * sin_lat * sin_lat
  sqrt_d = math.sqrt(denom)
  return WGS84_A * (1.0 - WGS84_E2) / (denom * sqrt_d), WGS84_A / sqrt_d


def enu_to_latlon(e, n, ref_lat: float, ref_lon: float):
  m_rad, n_rad = _wgs84_radii(ref_lat)
  lat = ref_lat + np.degrees(np.asarray(n) / m_rad)
  lon = ref_lon + np.degrees(np.asarray(e) / (n_rad * max(1e-6, math.cos(math.radians(ref_lat)))))
  return lat, lon


def latlon_to_enu(lat, lon, ref_lat: float, ref_lon: float):
  m_rad, n_rad = _wgs84_radii(ref_lat)
  n = np.radians(np.asarray(lat) - ref_lat) * m_rad
  e = np.radians(np.asarray(lon) - ref_lon) * n_rad * max(1e-6, math.cos(math.radians(ref_lat)))
  return e, n


def sample_frames(s: np.ndarray, ok: np.ndarray, spacing: float = SPACING) -> np.ndarray:
  """Indices of frames where the travelled distance crosses each multiple of spacing, among ok frames."""
  idx = np.flatnonzero(ok & np.isfinite(s))
  if len(idx) == 0:
    return idx
  bucket = np.floor(s[idx] / spacing)
  first = np.r_[True, np.diff(bucket) != 0]
  return idx[first]


def split_runs(xy: np.ndarray, max_step: float = MAX_STEP) -> list[np.ndarray]:
  """Pieces of a point sequence without NaNs or jumps longer than max_step."""
  good = np.all(np.isfinite(xy), axis=1)
  out = []
  start = None
  for i in range(len(xy) + 1):
    end_run = i == len(xy) or not good[i] or (start is not None and i > start and
                                               np.hypot(*(xy[i] - xy[i - 1])) > max_step)
    if end_run and start is not None:
      if i - start >= MIN_POINTS:
        out.append(xy[start:i])
      start = None
    if i < len(xy) and good[i] and start is None:
      start = i
  return out


class StationPath:
  """The car's own path as a function of travelled distance: position and (unwrapped) heading at any station."""
  def __init__(self, xy: np.ndarray, psi: np.ndarray, s: np.ndarray, ok: np.ndarray):
    idx = np.flatnonzero(ok)
    self.s, keep = np.unique(s[idx], return_index=True)
    self.x, self.y = xy[idx][keep].T
    raw_psi = psi[idx][keep]
    self.psi = np.unwrap(raw_psi)
    # stations where the path jumps (a data gap or slow U-turn): an observation must not be carried across one
    dpsi = np.abs(np.arctan2(np.sin(np.diff(raw_psi)), np.cos(np.diff(raw_psi))))
    jump = ((np.hypot(np.diff(self.x), np.diff(self.y)) > MAX_STEP) |
            (np.diff(self.s) > MAX_STEP) |
            (dpsi > MAX_PSI_JUMP))
    self.gaps = self.s[1:][jump]

  def at(self, st):
    return np.interp(st, self.s, self.x), np.interp(st, self.s, self.y), np.interp(st, self.s, self.psi)

  def stretch(self, st):
    """Index of the gap-free stretch each station is on."""
    return np.searchsorted(self.gaps, st, side='right')


def sample_weights(mv_x, off, std, valid) -> np.ndarray:
  """(n, m, nx) weight of each lookahead sample: 1 / (std^2 + (LOOKAHEAD_STD * x)^2 + FLOOR_STD^2), 0 where unusable."""
  std = np.nan_to_num(np.asarray(std, dtype=np.float64), nan=10.0)
  var = std[:, :, None] ** 2 + (LOOKAHEAD_STD * np.asarray(mv_x, dtype=np.float64)[None, None, :]) ** 2 + FLOOR_STD ** 2
  return np.where(np.asarray(valid)[:, :, None] & np.isfinite(off), 1.0 / var, 0.0)


def kinds(lines, line_probs, line_stds, edges, edge_stds):
  """(kind, offsets, stds, valid) for lane lines and road edges."""
  return (('line', np.asarray(lines, dtype=np.float64), line_stds, np.asarray(line_probs) > MIN_LINE_PROB),
          ('edge', np.asarray(edges, dtype=np.float64), edge_stds, np.asarray(edge_stds) < MAX_EDGE_STD))


def samples(xy, psi, s, frames, mv_x, offsets, weights) -> dict[str, np.ndarray]:
  """Every usable lookahead sample of the given frames as a world point: the frame's pose plus x forward and the
  offset to the right. offsets and weights are (n, m, nx): m lines or edges, sampled at mv_x metres ahead.
  Returns flat arrays px, py (world point), w, j (line index), s_from, psi_from (the frame's station, heading), x."""
  n_f = len(frames)
  m, nx = offsets.shape[1:]
  X = np.broadcast_to(np.asarray(mv_x, dtype=np.float64)[None, None, :], (n_f, m, nx))
  J = np.broadcast_to(np.arange(m)[None, :, None], (n_f, m, nx))
  Y, W = np.nan_to_num(offsets[frames]), weights[frames]
  c, sn = np.cos(psi[frames])[:, None, None], np.sin(psi[frames])[:, None, None]
  px = xy[frames, 0][:, None, None] + X * c + Y * sn
  py = xy[frames, 1][:, None, None] + X * sn - Y * c
  s_from = np.broadcast_to(s[frames][:, None, None], (n_f, m, nx))
  psi_from = np.broadcast_to(psi[frames][:, None, None], (n_f, m, nx))
  good = np.isfinite(px) & np.isfinite(py) & (W > 0)
  return {'px': px[good], 'py': py[good], 'w': W[good], 'j': J[good], 's_from': s_from[good],
          'psi_from': psi_from[good], 'x': X[good]}


def project(path: StationPath, px, py, st):
  """Station and lateral (right-positive) of world points on the path, from a first guess of the station
  (two Newton steps). Stations off either end of the path are returned as they are; check them."""
  for _ in range(2):
    qx, qy, qp = path.at(st)
    st = st + (px - qx) * np.cos(qp) + (py - qy) * np.sin(qp)
  qx, qy, qp = path.at(st)
  return st, (px - qx) * np.sin(qp) - (py - qy) * np.cos(qp)


def observe(path: StationPath, xy, psi, s, frames, mv_x, offsets, weights):
  """Every lookahead sample of every frame as (station, lateral, weight, source index) relative to the car's own
  path, so a line is described by its sideways distance from where the car actually drove, whichever frame saw it
  and from how far."""
  d = samples(xy, psi, s, frames, mv_x, offsets, weights)
  st0 = d['s_from'] + d['x']
  inside = (st0 >= path.s[0]) & (st0 <= path.s[-1])
  d = {k: v[inside] for k, v in d.items()}
  st0_in = st0[inside]
  st, lat = project(path, d['px'], d['py'], st0_in)
  _, _, qp = path.at(st)
  dpsi = np.abs(np.arctan2(np.sin(qp - d['psi_from']), np.cos(qp - d['psi_from'])))
  keep = ((st >= path.s[0]) & (st <= path.s[-1]) &
          (path.stretch(st) == path.stretch(d['s_from'])) &
          (np.abs(st - st0_in) <= MAX_PROJ_STEP) &
          (dpsi <= MAX_PROJ_HEADING))
  return st[keep], lat[keep], d['w'][keep], d['j'][keep]


def consensus(cid: np.ndarray, g: np.ndarray, lat: np.ndarray, w: np.ndarray) -> np.ndarray:
  """w with drives (g) that disagree with the median drive of their cluster (cid) turned down. A drive misaligned by half
  a metre used to pull the line by its share; three or more drives now outvote it. Each drive has one vote."""
  G = int(g.max()) + 1
  key, inv = np.unique(cid * G + g, return_inverse=True)
  kw = np.bincount(inv, w)
  mean = np.bincount(inv, w * lat) / np.maximum(kw, 1e-12)
  kc = key // G
  order = np.lexsort((mean, kc))
  first = np.flatnonzero(np.r_[True, np.diff(kc[order]) != 0])
  size = np.diff(np.r_[first, len(kc)])
  lo, hi = mean[order][first + (size - 1) // 2], mean[order][first + size // 2]
  row = np.repeat(np.arange(len(first)), size)
  off = np.empty(len(key))
  votes = np.empty(len(key))
  off[order] = np.abs(mean[order] - 0.5 * (lo + hi)[row])
  votes[order] = size[row]
  share = np.where((votes >= CONSENSUS_MIN) & (off > CONSENSUS_TOL), (CONSENSUS_TOL / np.maximum(off, 1e-9)) ** 2, 1.0)
  return w * share[inv]


def _cluster_bin_modes(lat: np.ndarray, w: np.ndarray) -> np.ndarray:
  """Return boolean mask marking the start of each cluster in a sorted 1D lateral slice using density modes.

  First splits on hard gaps > CLUSTER_GAP; within any wider span (e.g. sparse outliers bridging two lane lines
  across hundreds of drives), builds a smoothed weighted histogram and splits at significant valleys between peaks.
  """
  n = len(lat)
  first = np.zeros(n, dtype=bool)
  if n == 0:
    return first
  first[0] = True
  hard = np.flatnonzero(np.diff(lat) > CLUSTER_GAP) + 1
  first[hard] = True
  starts = np.flatnonzero(first)
  ends = np.r_[starts[1:], n]
  for a, e in zip(starts, ends, strict=True):
    span = lat[e - 1] - lat[a]
    if e - a < 2 * MIN_OBS or span <= 1.8 * CLUSTER_GAP:
      continue
    nb = int(math.ceil(span / CLUSTER_BIN)) + 1
    if nb < 7 or nb > 2000:
      continue
    idx = np.clip(np.round((lat[a:e] - lat[a]) / CLUSTER_BIN).astype(np.int64), 0, nb - 1)
    hist = np.bincount(idx, weights=w[a:e], minlength=nb)
    # smooth with a narrow Gaussian (~0.2 m sigma) so single-sample noise does not create false valleys
    k = np.exp(-0.5 * (np.arange(-6, 7) / 2.0) ** 2)
    dens = np.convolve(hist, k, mode='same')
    # find local peaks separated by at least CLUSTER_GAP
    peaks = [i for i in range(1, nb - 1) if dens[i] > 0 and dens[i] >= dens[i - 1] and dens[i] >= dens[i + 1]]
    if len(peaks) < 2:
      continue
    peaks.sort(key=lambda i: -dens[i])
    kept = []
    min_sep = max(1, int(round(CLUSTER_GAP / CLUSTER_BIN)))
    for p in peaks:
      if all(abs(p - q) >= min_sep for q in kept):
        kept.append(p)
    if len(kept) < 2:
      continue
    kept.sort()
    splits = []
    for p0, p1 in zip(kept[:-1], kept[1:], strict=True):
      v = p0 + int(np.argmin(dens[p0:p1 + 1]))
      if dens[v] <= VALLEY_RATIO * min(dens[p0], dens[p1]):
        splits.append(lat[a] + v * CLUSTER_BIN)
    for sv in splits:
      pos = a + int(np.searchsorted(lat[a:e], sv))
      if a < pos < e:
        first[pos] = True
  return first


def tracks(st, lat, w, j, m: int, groups=None, spacing: float = FUSE_SPACING) -> list[tuple]:
  """Group observations into continuous lines along the path: (bins, sum of weights, weighted lateral sum, index,
  support), support being the number of distinct groups (drives) seen in each bin (all 1 without groups).

  Per station bin the laterals are split into clusters using density modes (and hard CLUSTER_GAP breaks), so a line
  is identified by where it is on the road, not by the model's line index (which shifts by one at each lane change),
  and sparse outliers across many drives cannot bridge adjacent lines.
  Clusters are then linked bin to bin to the nearest open track within LINK_STEP per bin. A track's index is the
  model index that contributed most of its weight."""
  if len(st) == 0:
    return []
  g = np.zeros(len(st), dtype=np.int64) if groups is None else np.asarray(groups, dtype=np.int64)
  b = np.floor(st / spacing).astype(np.int64)
  order = np.lexsort((lat, b))
  b, lat, w, j, g = b[order], lat[order], w[order], j[order], g[order]
  first = np.zeros(len(b), dtype=bool)
  bin_starts = np.flatnonzero(np.r_[True, np.diff(b) != 0])
  for a, e in zip(bin_starts, np.r_[bin_starts[1:], len(b)], strict=True):
    first[a:e] = _cluster_bin_modes(lat[a:e], w[a:e])
  cid = np.cumsum(first) - 1
  nc = int(cid[-1]) + 1
  if groups is not None:
    w = consensus(cid, g, lat, w)
  W = np.bincount(cid, w, nc)
  WY = np.bincount(cid, w * lat, nc)
  count = np.bincount(cid, minlength=nc)
  JW = np.zeros((nc, m))
  np.add.at(JW, (cid, j), w)
  pairs_cg = np.unique(cid * (int(g.max()) + 1) + g)
  support = np.bincount(pairs_cg // (int(g.max()) + 1), minlength=nc)
  cb = b[first]
  mean = WY / np.maximum(W, 1e-12)

  open_, done = [], []    # [last bin, last lateral, member clusters]
  starts = np.flatnonzero(np.r_[True, np.diff(cb) != 0])
  for a, e in zip(starts, np.r_[starts[1:], nc], strict=True):
    here = cb[a]
    keep = []
    for t in open_:
      (done if here - t[0] > MAX_BIN_GAP + 1 else keep).append(t)
    open_ = keep
    cand = [c for c in range(a, e) if count[c] >= MIN_OBS and W[c] > 0]
    pairs = sorted((abs(mean[c] - t[1]), c, k) for c in cand for k, t in enumerate(open_))
    used_c, used_t = set(), set()
    for dist, c, k in pairs:
      if c in used_c or k in used_t or dist > LINK_STEP * (here - open_[k][0]):
        continue
      used_c.add(c)
      used_t.add(k)
      open_[k][0], open_[k][1] = here, mean[c]
      open_[k][2].append(c)
    open_ += [[here, mean[c], [c]] for c in cand if c not in used_c]
  out = []
  for _, _, members in done + open_:
    if len(members) >= MIN_TRACK_BINS:
      mem = np.asarray(members)
      out.append((cb[mem], W[mem], WY[mem], int(np.argmax(JW[mem].sum(0))), support[mem]))
  return out


def smooth(bins: np.ndarray, W: np.ndarray, WY: np.ndarray, sigma: float = SMOOTH_BINS) -> np.ndarray:
  """Weighted Gaussian smoothing of a track's lateral along the path, in bins (gaps stay gaps)."""
  if sigma <= 0:
    return WY / W
  r = int(math.ceil(3 * sigma))
  k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
  i = bins - bins[0]
  dw, dy = np.zeros(i[-1] + 1), np.zeros(i[-1] + 1)
  dw[i], dy[i] = W, WY
  # 'full' then cut, not 'same': 'same' returns max(len, len(k)) samples, misplacing tracks shorter than the kernel
  return np.convolve(dy, k, 'full')[i + r] / np.convolve(dw, k, 'full')[i + r]


def track_pieces(path: StationPath, bins, W, WY, ws: np.ndarray | None = None) -> list[tuple[np.ndarray, slice]]:
  """A track as world points (one per bin, smoothed), cut where it skips more than MAX_BIN_GAP bins or crosses a
  data gap of the path: [(points, slice of the track's bins)]."""
  y = smooth(bins, W, WY)
  if ws is not None:
    st = np.clip(ws / np.maximum(W, 1e-12), path.s[0], path.s[-1])
  else:
    st = np.clip((bins + 0.5) * FUSE_SPACING, path.s[0], path.s[-1])
  qx, qy, qp = path.at(st)
  pts = np.c_[qx + y * np.sin(qp), qy - y * np.cos(qp)]
  cut = np.r_[0, np.flatnonzero((np.diff(bins) > MAX_BIN_GAP + 1) | (np.diff(path.stretch(st)) != 0)) + 1, len(bins)]
  return [(pts[a:b], slice(a, b)) for a, b in zip(cut[:-1], cut[1:], strict=True)]


def polylines(xy: np.ndarray, psi: np.ndarray, s: np.ndarray, moving: np.ndarray, mv_x, lines: np.ndarray,
              line_probs: np.ndarray, line_stds: np.ndarray, edges: np.ndarray, edge_stds: np.ndarray,
              to_latlon) -> list[dict]:
  """Lane lines and road edges of one drive, fused from every frame's lookahead samples.

  xy (n, 2) metres east/north, psi (n,) ENU heading, s (n,) travelled metres, moving (n,), all per model frame;
  lines (n, 4, nx) and edges (n, 2, nx) model offsets (right-positive) at mv_x metres ahead, with line_probs (n, 4),
  line_stds (n, 4) and edge_stds (n, 2). to_latlon(e, n) -> (lat, lon).

  Each point of the road is seen by several frames from 0-40 m away, so a line is the weighted mean of all of them
  (sample_weights), smoothed along the road: against the raw x=0 offsets of the frame at each point, jitter is
  0.10 -> 0.04 m on lines and 0.43 -> 0.06 m on edges, lines cover 11 % more road in half as many pieces, and lines
  of different drives of the same road agree as well as before (eight aligned RDX drives; edges slightly better).
  Far samples mostly fill gaps: on curves they are biased by up to 0.25 m at 40 m."""
  out = []
  ok = moving & np.all(np.isfinite(xy), axis=1) & np.isfinite(s) & np.isfinite(psi)

  def emit(kind: str, index: int, pts: np.ndarray):
    for run in split_runs(pts):
      lat, lon = to_latlon(run[:, 0], run[:, 1])
      out.append({'k': kind, 'i': index, 'p': np.round(np.c_[lat, lon], DECIMALS).tolist()})

  emit('path', 0, xy[sample_frames(s, ok)])
  if ok.sum() < 2:
    return out
  path = StationPath(xy, psi, s, ok)
  frames = np.flatnonzero(ok)
  for kind, off, std, valid in kinds(lines, line_probs, line_stds, edges, edge_stds):
    obs = observe(path, xy, psi, s, frames, mv_x, off, sample_weights(mv_x, off, std, valid))
    for bins, W, WY, index, _ in tracks(*obs, m=off.shape[1]):
      for pts, _ in track_pieces(path, bins, W, WY):
        emit(kind, index, pts)
  return out


def bbox(features: list[dict]) -> list[float] | None:
  pts = [pt for f in features for pt in f['p']]
  if not pts:
    return None
  a = np.asarray(pts)
  return [float(a[:, 0].min()), float(a[:, 1].min()), float(a[:, 0].max()), float(a[:, 1].max())]


def coarse_path(features: list[dict], spacing_pts: int = 25) -> list[list[float]]:
  """The car path thinned to every spacing_pts-th point (~100 m), for drawing coverage when zoomed out."""
  out = []
  for f in features:
    if f['k'] == 'path':
      p = f['p']
      out.append(p[::spacing_pts] + ([p[-1]] if (len(p) - 1) % spacing_pts else []))
  return out
