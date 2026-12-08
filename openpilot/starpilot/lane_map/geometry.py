"""Lane lines and road edges as polylines in the world, from the model's lateral offsets and a pose per frame.

Shared by the device preview (GPS-anchored dead reckoning, preview.py) and the offline aligned export
(tools/lane_map/export.py), so both draw the same features the same way. Pure numpy.

Polylines are JSON-ready: {'k': kind, 'i': index, 'p': [[lat, lon], ...]} with kind
  'path'  the car's own path
  'line'  a lane line, i = 0..3 (left-left, left, right, right-right)
  'edge'  a road edge, i = 0..1 (left, right)
"""
import math

import numpy as np

EARTH_R = 6378137.0
MIN_LINE_PROB = 0.5
MAX_EDGE_STD = 1.0      # m
MIN_SPEED = 3.0         # m/s; lines are not plotted while creeping or stopped
SPACING = 4.0           # m of travel between plotted points
MAX_STEP = 15.0         # m between consecutive points of one polyline; more is a break
MIN_POINTS = 3
DECIMALS = 6            # ~0.1 m


def enu_to_latlon(e, n, ref_lat: float, ref_lon: float):
  lat = ref_lat + np.degrees(np.asarray(n) / EARTH_R)
  lon = ref_lon + np.degrees(np.asarray(e) / (EARTH_R * math.cos(math.radians(ref_lat))))
  return lat, lon


def latlon_to_enu(lat, lon, ref_lat: float, ref_lon: float):
  n = np.radians(np.asarray(lat) - ref_lat) * EARTH_R
  e = np.radians(np.asarray(lon) - ref_lon) * EARTH_R * math.cos(math.radians(ref_lat))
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


def polylines(xy: np.ndarray, psi: np.ndarray, s: np.ndarray, moving: np.ndarray, lines: np.ndarray,
              line_probs: np.ndarray, edges: np.ndarray, edge_stds: np.ndarray, to_latlon) -> list[dict]:
  """xy (n, 2) metres east/north, psi (n,) ENU heading, s (n,) travelled metres, all per model frame;
  lines (n, 4) and edges (n, 2) model offsets at x=0, right-positive. to_latlon(e, n) -> (lat, lon)."""
  out = []
  rvec = np.c_[np.sin(psi), -np.cos(psi)]
  frames = sample_frames(s, moving)

  def emit(kind: str, index: int, pts: np.ndarray):
    for run in split_runs(pts):
      lat, lon = to_latlon(run[:, 0], run[:, 1])
      p = np.round(np.c_[lat, lon], DECIMALS).tolist()
      out.append({'k': kind, 'i': index, 'p': p})

  emit('path', 0, xy[frames])
  for j in range(lines.shape[1]):
    off = np.where(line_probs[frames, j] > MIN_LINE_PROB, lines[frames, j], np.nan)
    emit('line', j, xy[frames] + off[:, None] * rvec[frames])
  for j in range(edges.shape[1]):
    off = np.where(edge_stds[frames, j] < MAX_EDGE_STD, edges[frames, j], np.nan)
    emit('edge', j, xy[frames] + off[:, None] * rvec[frames])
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
