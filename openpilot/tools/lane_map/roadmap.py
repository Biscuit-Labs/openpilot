"""The merged map as roads: per reference (one road and direction, merge.references) a road axis every
FUSE_SPACING metres with its heading, curvature, grade, lane lines, lane count and lane widths. mapmatch.py aligns new
drives against it, and export.py writes it into the tiles as 'road' features for the device and the planner.

Axis. A reference is one drive's own path, so it carries that drive's lane changes and its wander within the lane.
Per bin, the median sideways step of the lines and edges seen in both that bin and the next is the reference's own
movement relative to the road. Integrated, that gives the axis's shape; on scales over CENTER_SIGMA it is pulled to
the middle of the road (between the edges, else the outermost lines), since the sum drifts. c is the axis's offset
from the reference (right-positive). Heading and curvature are the axis's, so a lane change of the drive
behind the reference does not show up as a curve.

Grade. Every drive's absolute grade (align.road_profiles 'slope': device pitch on short scales, GPS altitude on long
ones, so each drive's mount offset cancels) at its frames on the reference, averaged per bin and smoothed.

Lanes. Per bin, the lines between the road edges, left to right; a lane is two neighbouring lines LANE_WIDTH_RANGE
apart. The count is median-filtered along the road. It counts the lanes whose both lines were seen: a lane no drive
saw both lines of is not counted.
"""
import math
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, median_filter

from openpilot.starpilot.lane_map.geometry import DECIMALS, FUSE_SPACING, LEVER, StationPath, smooth
from openpilot.tools.lane_map.lanes import LANE_WIDTH_RANGE

MAX_LINES = 8
EDGE_MARGIN = 0.5      # m: a line more than this outside a road edge is not part of the road
CENTER_SIGMA = 50.0    # bins (200 m), the scale on which the axis is pulled to the middle of the road
CURV_SIGMA = 5.0       # bins (20 m), Gaussian smoothing of heading before curvature is taken, on straights
BEND_SIGMA = 1.0       # bins (4 m), the same in a bend: 20 m flattened bends of 20-80 m radius to 56-76 % of their curvature
BEND = (1 / 400, 1 / 150)  # 1/m, curvature over which the one gives way to the other
GRADE_SIGMA = 3.0      # bins (12 m)
LANES_FILTER = 9       # bins (36 m), median filter on the lane count
EDGE_SHARE = 0.34      # of the drives behind the best-seen edge there: one that fewer saw is not the road's edge
LINE_SHARE = 0.25      # of the drives behind the best-seen line there (when >= 3 drives saw the bin)
ROAD_STEP = 2          # bins between points of a 'road' feature (8 m); every bin (4 m) in a bend
# per-point keys of a 'road' feature (export.split_by_tile cuts them with the points)
PER_POINT = ('h', 'c', 'g', 'nl', 'w', 'y', 'e')


@dataclass
class Road:
  ref: StationPath
  st: np.ndarray        # (nb,) m, station of each bin's center on the reference
  c: np.ndarray         # (nb,) m, the axis's offset from the reference, right-positive
  xy: np.ndarray        # (nb, 2) m, the axis
  heading: np.ndarray   # (nb,) rad, ENU (counterclockwise from east), unwrapped
  curv: np.ndarray      # (nb,) 1/m, left-positive
  grade: np.ndarray     # (nb,) rise over run, uphill positive; NaN where no drive measured it
  lanes: np.ndarray     # (nb,) int, lanes between seen lines; 0 unknown
  line_y: np.ndarray    # (nb, MAX_LINES) m, lane lines from the axis, right-positive, left to right; NaN padded
  edge_y: np.ndarray    # (nb, 2) m, left and right road edges from the axis; NaN unknown
  n: np.ndarray         # (nb,) int, most drives behind any line or edge in the bin

  def widths(self) -> np.ndarray:
    """(nb, MAX_LINES - 1) m, lane widths left to right where the neighbouring lines make a lane, else NaN."""
    w = np.diff(self.line_y, axis=1)
    return np.where((w >= LANE_WIDTH_RANGE[0]) & (w <= LANE_WIDTH_RANGE[1]), w, np.nan)

  def at(self, st):
    """Bin index of stations on the reference (clipped)."""
    return np.clip(np.floor(np.asarray(st) / FUSE_SPACING).astype(int), 0, len(self.st) - 1)


def track_values(tr):
  """A geometry.tracks track as (bin indices, smoothed lateral from the reference, support, model index)."""
  bins, W, WY, index, support = tr
  return bins, smooth(bins, W, WY), support, index


def axis_offset(nb: int, tracks: list) -> np.ndarray:
  """c per bin: the integrated median sideways step of every track present in a bin and the next one."""
  steps = [[] for _ in range(nb)]
  for bins, y, _, _ in tracks:
    one = np.flatnonzero(np.diff(bins) == 1)
    for i in one:
      if 0 <= bins[i] < nb - 1:
        steps[bins[i]].append(y[i + 1] - y[i])
  dy = np.array([np.median(s) if s else 0.0 for s in steps])
  return np.r_[0.0, np.cumsum(dy[:-1])]


def road_center(nb: int, lines: list, edges: list, edge_y: np.ndarray | None = None) -> np.ndarray:
  """Per bin, the middle of the road from the reference: between the edges, else between the outermost lines."""
  lo, hi = np.full(nb, np.inf), np.full(nb, -np.inf)
  elo, ehi = np.full(nb, np.nan), np.full(nb, np.nan)
  for bins, y, _, _ in lines + edges:
    sel = (bins >= 0) & (bins < nb)
    b, yy = bins[sel], y[sel]
    np.minimum.at(lo, b, yy)
    np.maximum.at(hi, b, yy)
  if edge_y is not None:
    elo, ehi = edge_y[:, 0], edge_y[:, 1]
  else:
    for bins, y, _, index in edges:
      sel = (bins >= 0) & (bins < nb)
      tgt = elo if index == 0 else ehi
      tgt[bins[sel]] = y[sel]
  out = np.full(nb, np.nan)
  seen = hi > lo
  out[seen] = 0.5 * (lo[seen] + hi[seen])
  both = np.isfinite(elo) & np.isfinite(ehi) & (ehi > elo)
  out[both] = 0.5 * (elo + ehi)[both]
  return out


def centered(shape: np.ndarray, center: np.ndarray, sigma: float = CENTER_SIGMA) -> np.ndarray:
  """The axis shape moved onto the road's middle over long scales: the summed steps drift (gores, a line
  appearing), and the middle of the road jumps where it widens; the shape keeps the curves, the middle the level."""
  ok = np.isfinite(center)
  if not ok.any():
    return shape
  w = gaussian_filter1d(ok.astype(float), sigma, mode='nearest')
  d = gaussian_filter1d(np.where(ok, center - shape, 0.0), sigma, mode='nearest')
  # where no middle was seen for a long way, hold the nearest correction
  corr = np.where(w > 1e-3, d / np.maximum(w, 1e-9), np.nan)
  good = np.flatnonzero(np.isfinite(corr))
  corr = np.interp(np.arange(len(shape)), good, corr[good])
  return shape + corr


def bend_smooth(psi: np.ndarray, slope: np.ndarray) -> np.ndarray:
  """The axis's heading from the reference's (psi) and the axis's slope against it, smoothed by CURV_SIGMA on straights and
  by BEND_SIGMA in bends. The slope, a difference of line positions, is noisy: in a bend it keeps some smoothing."""
  coarse = gaussian_filter1d(psi + slope, CURV_SIGMA, mode='nearest')
  fine = gaussian_filter1d(psi, BEND_SIGMA, mode='nearest') + gaussian_filter1d(slope, 0.5 * CURV_SIGMA, mode='nearest')
  k = np.abs(np.gradient(gaussian_filter1d(psi + slope, 0.5 * CURV_SIGMA, mode='nearest'), FUSE_SPACING))
  near = maximum_filter1d(k, int(4 * CURV_SIGMA) + 1, mode='nearest')     # and on the way in and out of it
  w = gaussian_filter1d(np.clip((near - BEND[0]) / (BEND[1] - BEND[0]), 0.0, 1.0), 0.5 * CURV_SIGMA, mode='nearest')
  return (1.0 - w) * coarse + w * fine


def build(fused) -> Road:
  """A Road from one merge.Fused reference."""
  ref = fused.ref
  nb = max(1, int(math.ceil(ref.s[-1] / FUSE_SPACING)))
  st = (np.arange(nb) + 0.5) * FUSE_SPACING
  lines = [track_values(t) for t in fused.tracks['line']]
  edges = [track_values(t) for t in fused.tracks['edge']]
  # Filter edges by EDGE_SHARE first so single-drive stray edges cannot pull road_center off the road
  raw_edge_y = np.full((nb, 2), np.nan)
  n = np.zeros(nb, dtype=int)
  seen_by = np.zeros((nb, 2))
  for bins, _, support, index in edges:
    sel = (bins >= 0) & (bins < nb)
    np.maximum.at(seen_by[:, 0 if index == 0 else 1], bins[sel], support[sel])
  for bins, y, support, index in edges:
    sel = (bins >= 0) & (bins < nb)
    side = 0 if index == 0 else 1
    sel[sel] = support[sel] >= EDGE_SHARE * seen_by[bins[sel], side]
    b, yy = bins[sel], y[sel]
    cur = raw_edge_y[b, side]
    # the outermost edge where several overlap (a gore), of those enough drives saw
    better = np.isnan(cur) | ((yy < cur) if side == 0 else (yy > cur))
    raw_edge_y[b[better], side] = yy[better]
    n[b] = np.maximum(n[b], support[sel])

  c = centered(axis_offset(nb, lines + edges), road_center(nb, lines, edges, edge_y=raw_edge_y))

  qx, qy, qp = ref.at(st)
  xy = np.c_[qx + c * np.sin(qp), qy - c * np.cos(qp)]
  # moving right (c growing) turns the axis clockwise, against ENU heading. From the reference's (odometry) heading
  # rather than the axis's points: aligned positions carry the alignment's 50 m kinks (opposite directions' curvature
  # correlates 0.86 this way, 0.77 from the points)
  # the road's heading at the device is the car's once the rear axle gets there
  if nb > 1:
    ref_psi = ref.at(st + LEVER)[2]
    kappa_ref = np.gradient(ref_psi, FUSE_SPACING)
    scale = np.maximum(1.0 + c * kappa_ref, 0.2)
    heading = bend_smooth(ref_psi, -np.arctan2(np.gradient(c, FUSE_SPACING), scale))
    curv = np.gradient(heading, FUSE_SPACING) / scale
  else:
    heading = ref.at(st + LEVER)[2]
    curv = np.zeros(nb)

  grade = np.full(nb, np.nan)
  gs, gv, gw = fused.slope
  if len(gs):
    b = np.clip(np.floor(gs / FUSE_SPACING).astype(int), 0, nb - 1)
    # robust bin-wise weighted median (falls back to weighted mean) before smoothing so one bad altitude spike can't pull grade
    bin_g = np.full(nb, np.nan)
    bin_w = np.zeros(nb)
    for bi in np.unique(b):
      m = b == bi
      vals, wts = gv[m], gw[m]
      ok = np.isfinite(vals) & (wts > 0)
      if ok.any():
        o = np.argsort(vals[ok])
        x, ww = vals[ok][o], wts[ok][o]
        bin_g[bi] = float(np.interp(0.5, (np.cumsum(ww) - 0.5 * ww) / ww.sum(), x))
        bin_w[bi] = float(ww.sum())
    W = np.where(np.isfinite(bin_g), bin_w, 0.0)
    WY = np.where(np.isfinite(bin_g), bin_w * np.nan_to_num(bin_g), 0.0)
    sw, swy = gaussian_filter1d(W, GRADE_SIGMA), gaussian_filter1d(WY, GRADE_SIGMA)
    grade = np.where(sw > 1e-3, np.tan(swy / np.maximum(sw, 1e-9)), np.nan)

  edge_y = raw_edge_y - c[:, None]
  per_bin = [[] for _ in range(nb)]
  for bins, y, support, _ in lines:
    for b, yy, sp in zip(bins, y, support, strict=True):
      if 0 <= b < nb:
        per_bin[b].append((yy - c[b], int(sp)))
        n[b] = max(n[b], sp)
  line_y = np.full((nb, MAX_LINES), np.nan)
  raw_lanes = np.zeros(nb)
  for b, items in enumerate(per_bin):
    if not items:
      continue
    max_sp = max(sp for _, sp in items)
    if max_sp >= 3:
      items = [(yy, sp) for yy, sp in items if sp >= LINE_SHARE * max_sp]
    lo, hi = edge_y[b]
    items = [(yy, sp) for yy, sp in items if not ((np.isfinite(lo) and yy < lo - EDGE_MARGIN) or (np.isfinite(hi) and yy > hi + EDGE_MARGIN))]
    if len(items) > MAX_LINES:
      items.sort(key=lambda it: -it[1])
      items = items[:MAX_LINES]
    ys = np.sort([yy for yy, _ in items])
    line_y[b, :len(ys)] = ys
    w = np.diff(ys)
    raw_lanes[b] = np.count_nonzero((w >= LANE_WIDTH_RANGE[0]) & (w <= LANE_WIDTH_RANGE[1]))
  lanes = median_filter(raw_lanes, LANES_FILTER, mode='nearest').astype(int)
  return Road(ref, st, c, xy, heading, curv, grade, lanes, line_y, edge_y, n)


def roads(drives) -> list[Road]:
  """Roads of aligned merge.Drives (one UTM zone)."""
  from openpilot.tools.lane_map.merge import fuse
  return [build(f) for f in fuse(drives)]


def _r(a, nd):
  return [None if not np.isfinite(v) else round(float(v), nd) for v in a]


def features(rs: list[Road], to_latlon, epsg: int | None = None) -> list[dict]:
  """'road' features: the axis every ROAD_STEP bins (every bin in a bend), with per point
    h  heading, degrees clockwise from north      c  curvature, 1/m, left-positive
    g  grade, rise over run (null unknown)        nl lanes (0 unknown)
    w  lane widths left to right, m               y  lane lines from the axis, right-positive, m
    e  [left, right] road edges from the axis, m (null unknown)
  and n, the median drives behind it."""
  out = []
  for r in rs:
    every = np.arange(len(r.st))
    idx = np.flatnonzero((every % ROAD_STEP == 0) | (np.abs(r.curv) > BEND[1]))
    if len(idx) < 2:
      continue
    lat, lon = to_latlon(r.xy[idx, 0], r.xy[idx, 1])
    h_enu = r.heading[idx]
    if epsg is not None:
      from openpilot.tools.lane_map.odometry import utm_convergence
      h_enu = h_enu - utm_convergence(lat, lon, epsg)
    widths = r.widths()
    out.append({
      'k': 'road', 'i': 0, 'n': int(np.median(r.n[idx])),
      'p': np.round(np.c_[lat, lon], DECIMALS).tolist(),
      'h': _r((90.0 - np.degrees(h_enu)) % 360.0, 1),
      'c': _r(r.curv[idx], 5),
      'g': _r(r.grade[idx], 4),
      'nl': [int(v) for v in r.lanes[idx]],
      'w': [_r(w[np.isfinite(w)], 2) for w in widths[idx]],
      'y': [_r(y[np.isfinite(y)], 2) for y in r.line_y[idx]],
      'e': [_r(e, 2) for e in r.edge_y[idx]],
    })
  return out


def save(path: str, rs: list[Road], epsg: int):
  """Roads in metres, for mapmatch.py."""
  arrays = {'epsg': np.array(epsg), 'count': np.array(len(rs))}
  for k, r in enumerate(rs):
    arrays.update({f'{k}_ref': np.c_[r.ref.x, r.ref.y, r.ref.psi, r.ref.s], f'{k}_st': r.st, f'{k}_c': r.c,
                   f'{k}_xy': r.xy, f'{k}_heading': r.heading, f'{k}_curv': r.curv, f'{k}_grade': r.grade,
                   f'{k}_lanes': r.lanes, f'{k}_line_y': r.line_y, f'{k}_edge_y': r.edge_y, f'{k}_n': r.n})
  np.savez_compressed(path, **arrays)


def load(path: str) -> tuple[list[Road], int]:
  z = np.load(path)
  out = []
  for k in range(int(z['count'])):
    x, y, psi, s = z[f'{k}_ref'].T
    ref = StationPath(np.c_[x, y], psi, s, np.ones(len(s), bool))
    out.append(Road(ref, *(z[f'{k}_{name}'] for name in ('st', 'c', 'xy', 'heading', 'curv', 'grade', 'lanes',
                                                           'line_y', 'edge_y', 'n'))))
  return out, int(z['epsg'])
