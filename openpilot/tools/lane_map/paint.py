#!/usr/bin/env python3
"""The road surface of a drive seen from above, from its low-resolution video: the turn arrows painted on it, and what its lane
lines look like.

  paint.py <route dir with rlog_<n>.zst and qcamera_<n>.ts (fetch.py --video)> [-o out.npz]

The driving model reports lines and edges, not what is painted between them, nor whether a line is dashed or yellow. Here every
video frame is laid on a flat road by the camera's calibration, tilted as the car pitches over bumps, and the frames are averaged
along the car's path (wheel speed and yaw rate): a strip in stations along the path and metres across it, so bends come out
straight. A turn arrow is then found by its shape. A lane line is where the model has it (lane_map_inputs.npz, extract.py): every
LOOK_STEP its paint is read from the strip, and what that makes the line is decided on the map, from every drive's readings
(linetypes.py).

Everything is across the car's own path, right-positive, and in the time base of the logs, so that it can be placed by the
drive's alignment as its lines are. Night video works; paint that is worn, wet or under a car ahead does not show.
"""
import argparse
import glob
import os
import re
import subprocess
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import gaussian_filter, maximum_filter, uniform_filter1d
from scipy.signal import fftconvolve

from openpilot.starpilot.lane_map.extract import read_events
from openpilot.tools.lane_map.lanes import MIN_LINE_PROB

FOCAL = 2648.0 / 1928.0        # of the image width, narrow road camera (3/3X, tools' camera.py)
RES = 0.08                     # m
HALF = 9.0                     # m across, each side
NEAR, FAR = 5.0, 28.0          # m ahead that a frame is used over; nearer counts more
MIN_STEP = 0.1                 # m between frames used: standing still adds nothing
HOOD = 0.97                    # of the image height
# the car's own pitch: what is quicker than the road's grade, which the calibration already looks along
PITCH_SPAN = 2.0               # s it is averaged over to leave the grade out
PITCH_MAX = 0.05               # rad: more is no bump
PITCH_AGE = 0.1                # s to the nearest reading; none that near, none is used
# arrows
# contrast of a left arrow, and of one for straight on and left together (longer, ahead), means of three each on route 89
ARROW_FILE = os.path.join(os.path.dirname(__file__), 'paint_arrow.npy')
THROUGH_FILE = os.path.join(os.path.dirname(__file__), 'paint_arrow_through.npy')
VERSION = 4                    # of what is read from a video: raised, the map server reads them all again
MIN_SCORE = 0.75               # of the correlation, -1..1
APART = (1.6, 0.8)             # m along and across: hits closer than this (each way) are one arrow
PAD = 120                      # rows seen beyond where arrows are looked for
# turn lanes
LANE_GAP = 70.0                # m between arrows of one lane
PAIR = 15.0                    # m between the two arrows, one for each way, of a center lane
LANE_SIDE = 1.2                # m sideways between them (the car moves in its lane)
# where a turn lane opens: the solid white line between it and the lane beside it begins where it is full width
OPEN_REACH = 120.0             # m before an arrow it is looked for
OPEN_STEP = 0.96               # m of line judged at a time
OPEN_SIDE = (0.9, 2.5)         # m from the arrow to that line
OPEN_MIN = 0.35                # brighter than the road, as a share of that: less is no line
OPEN_SOLID = 0.6               # of it painted for it to go on. A dashed line has a quarter, a worn one more than this
OPEN_LOST = 7.0                # steps of bare road, over painted ones, after which it has ended
OPEN_SHORT = 6.0               # m of line at least
OPEN_YELLOW = (1.25, 1.3)      # more red and green over blue than its white arrow, as seen and beyond the road's: a center lane's line
OPEN_POINTS = 6                # from there to the arrow
KINDS = ('left', 'right', 'oncoming left', 'oncoming right')
# lane lines
LOOK_STEP = 4.0                # m of road between readings of a line
LOOK_HALF = 18.0               # m of road before and after one that it is read from: three dashes in all
LOOK_SIDE = 0.64               # m read either side of where the model has the line, ...
PAINT_SIDE = 0.40              # ... its paint within this, ...
ROAD_SIDE = 0.32               # ... and road from here on, on the car's side: past the other there may be a curb
INNER = (1, 1, -1, -1)         # which side that is, for the model's four lines from the left
DASH = 12.2                    # m from one dash to the next (US, 10 ft and a gap of 30)
MAX_LINE_AGE = 0.3             # s from a frame of the model's
LOOK = ('contrast', 'share', 'rhythm', 'color')


@dataclass
class Inputs:
  t: np.ndarray                # s, carState
  s: np.ndarray                # m driven
  x: np.ndarray                # m, the path
  y: np.ndarray
  psi: np.ndarray              # rad, left-positive
  frames: dict[int, np.ndarray]                    # by segment: s, end of exposure of each video frame
  calib: dict[int, tuple[np.ndarray, float]]       # by segment: roll, pitch, yaw (rad); camera height (m)
  pitch: np.ndarray | None = None                  # (n, 2) s, rad nose up: deviceMotion's, 20 Hz. None: the camera is held level


@dataclass
class Lines:
  """The model's lane lines at the car."""
  t: np.ndarray                # s, camera frame
  y: np.ndarray                # (n, 4) m from the car's path, right-positive; nan: not seen


@dataclass
class Looks:
  """What those lines look like, every LOOK_STEP of road."""
  t: np.ndarray                # s, when the car was there
  look: np.ndarray             # (n, 4, 4) per line, LOOK: how much brighter than the road its paint is, as a share of that; the share of
                               # the way that is painted; how much more alike it is one DASH on than half of one, about 0 for a solid
                               # line and 1 or more for a dashed one; red and green over blue, against the road's. nan: not read
  road: np.ndarray             # (n,) brightness of the road, 0..255: by night under 40


def model_lines(d) -> Lines | None:
  """From lane_map_inputs.npz."""
  if 'mv_t' not in d or not len(d['mv_t']):
    return None
  y = np.asarray(d['mv_lanes'][:, :, 0], dtype=np.float64)
  return Lines(d['mv_t'], np.where(d['mv_lane_probs'] > MIN_LINE_PROB, y, np.nan))


def _read(path: str):
  n = int(re.search(r'[rq]log_(\d+)', path).group(1))
  cs, eof, dm, cal = [], [], [], None
  for m in read_events(path):
    w = m.which()
    if w == 'carState':
      cs.append((m.logMonoTime * 1e-9, m.carState.vEgoRaw, m.carState.yawRate))
    elif w == 'qNarrowRoadEncodeIdx':
      eof.append((m.qNarrowRoadEncodeIdx.segmentId, m.qNarrowRoadEncodeIdx.timestampEof * 1e-9))
    elif w == 'deviceMotion':
      dm.append((m.logMonoTime * 1e-9, m.deviceMotion.orientationNED.y))
    elif w == 'extrinsicsCalibration' and str(m.extrinsicsCalibration.calStatus) == 'calibrated' and len(m.extrinsicsCalibration.rpyCalib) == 3:
      c = m.extrinsicsCalibration
      cal = (np.array(c.rpyCalib), float(c.height[0]) if len(c.height) else 1.22)
  return n, np.array(cs).reshape(-1, 3), np.array([t for _, t in sorted(eof)]), cal, np.array(dm).reshape(-1, 2)


def inputs(logs: list[str], pool, motion: np.ndarray | None = None, pitch: np.ndarray | None = None) -> Inputs:
  """From a route's rlogs, or its qlogs with what those have less of: motion, (n, 3) carState time (s), speed and yaw rate, and
  pitch, as in Inputs."""
  parts = sorted(pool.map(_read, logs), key=lambda p: p[0])
  cs = np.concatenate([p[1] for p in parts]) if motion is None else motion
  cs = cs[np.argsort(cs[:, 0], kind='stable')]
  if pitch is None and motion is None:
    pitch = np.concatenate([p[4] for p in parts])
  dt = np.r_[0.0, np.clip(np.diff(cs[:, 0]), 0.0, 0.25)]
  psi = np.cumsum(cs[:, 2] * dt)
  step = cs[:, 1] * dt
  return Inputs(cs[:, 0], np.cumsum(step), np.cumsum(step * np.cos(psi)), np.cumsum(step * np.sin(psi)), psi,
                {p[0]: p[2] for p in parts}, {p[0]: p[3] for p in parts if p[3] is not None}, pitch)


def bump_pitch(pitch: np.ndarray | None, t: np.ndarray) -> np.ndarray:
  """rad nose up at times t, against the average around: how far bumps, brakes and gas tilt the car on its road. 0 where not known."""
  if pitch is None:
    return np.zeros(len(t))
  p = pitch[np.isfinite(pitch).all(axis=1)]
  p = p[np.argsort(p[:, 0], kind='stable')]
  if len(p) < 2:
    return np.zeros(len(t))
  at, total = p[:, 0], np.r_[0.0, np.cumsum(p[:, 1])]
  lo, hi = np.searchsorted(at, at - PITCH_SPAN / 2), np.searchsorted(at, at + PITCH_SPAN / 2, side='right')
  quick = p[:, 1] - (total[hi] - total[lo]) / (hi - lo)
  # one-sided at a gap, sparse in a qlog: the average is then not of the road around
  quick[(at - at[lo] < 0.4 * PITCH_SPAN) | (at[hi - 1] - at < 0.4 * PITCH_SPAN) | (hi - lo < PITCH_SPAN / PITCH_AGE)] = 0.0
  i = np.clip(np.searchsorted(at, t), 1, len(at) - 1)
  near = np.minimum(np.abs(at[i] - t), np.abs(at[i - 1] - t)) < PITCH_AGE
  return np.where(near, np.clip(np.interp(t, at, quick), -PITCH_MAX, PITCH_MAX), 0.0)


def rotation(rpy: np.ndarray) -> np.ndarray:
  """Device from calibrated axes (x forward, y right, z down)."""
  (cr, cp, cy), (sr, sp, sy) = np.cos(rpy), np.sin(rpy)
  return np.array([[cp * cy, sr * sp * cy - cr * sy, cr * sp * cy + sr * sy],
                   [cp * sy, sr * sp * sy + cr * cy, cr * sp * sy - sr * cy], [-sp, sr * cp, cr * cp]])


def _size(video: str) -> tuple[int, int]:
  out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', video],
                       capture_output=True, text=True, check=True).stdout.split()[0].strip(',').split(',')
  return int(out[0]), int(out[1])


def segment_strip(args) -> tuple[int, np.ndarray, np.ndarray] | None:
  """(first row, sums, weights) of one segment's frames on the route's grid of stations. Of either video: fcamera.hevc has the same
  frames, at the same times, as qcamera.ts."""
  video, inp, n = args
  eof, cal = inp.frames.get(n), inp.calib.get(n)
  if eof is None or not len(eof) or cal is None:
    return None
  w, h = _size(video)
  focal, rot, height = FOCAL * w, rotation(cal[0]), cal[1]
  s, x, y, psi = (np.interp(eof, inp.t, a) for a in (inp.s, inp.x, inp.y, inp.psi))
  tilt = bump_pitch(inp.pitch, eof)
  first = int((s[0] + NEAR) / RES)
  rows = int((s[-1] + FAR) / RES) + 1 - first
  across = (np.arange(int(2 * HALF / RES)) + 0.5) * RES - HALF
  st = (np.arange(rows) + first + 0.5) * RES
  px, py, pp = (np.interp(st, inp.s, a, right=np.nan) for a in (inp.x, inp.y, inp.psi))
  total, weight = np.zeros((rows, len(across), 3), np.float32), np.zeros((rows, len(across)), np.float32)
  proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', video, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
  last = -np.inf
  for i in range(len(eof)):
    buf = proc.stdout.read(w * h * 3)
    if len(buf) < w * h * 3:
      break
    if s[i] - last < MIN_STEP:
      continue
    last = s[i]
    a, b = max(int((s[i] + NEAR) / RES) - first, 0), min(int((s[i] + FAR) / RES) - first, rows)
    if b <= a:
      continue
    dx = px[a:b, None] + np.sin(pp[a:b, None]) * across - x[i]
    dy = py[a:b, None] - np.cos(pp[a:b, None]) * across - y[i]
    ahead = np.cos(psi[i]) * dx + np.sin(psi[i]) * dy
    right = np.sin(psi[i]) * dx - np.cos(psi[i]) * dy
    q = np.stack([ahead, right, np.full_like(ahead, height)], -1) @ (rot @ rotation(np.array([0.0, tilt[i], 0.0])).T).T
    with np.errstate(divide='ignore', invalid='ignore'):
      u, v = focal * q[..., 1] / q[..., 0] + w / 2, focal * q[..., 2] / q[..., 0] + h / 2
      ok = (ahead > NEAR) & (ahead < FAR) & (u >= 0) & (u < w - 1) & (v >= 0) & (v < h * HOOD)
    r, c = np.nonzero(ok)
    im = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    k = (1.0 / ahead[r, c] ** 3).astype(np.float32)
    total[a + r, c] += im[v[r, c].astype(int), u[r, c].astype(int)] * k[:, None]
    weight[a + r, c] += k
  proc.kill()
  return first, total, weight


def _mean(total: np.ndarray, weight: np.ndarray) -> np.ndarray:
  return np.where(weight[..., None] > 0, total / np.maximum(weight, 1e-12)[..., None], 0.0)


def strips(videos: list[str], inp: Inputs, pool):
  """(first row, first row of the next, color) of the road in turn, each with PAD rows of its neighbors either side."""
  jobs = sorted(((v, inp, int(re.search(r'[qf]camera_(\d+)', v).group(1))) for v in videos), key=lambda j: j[2])
  # one segment at a time: a long drive's road does not fit in memory at once
  tail: tuple[int, np.ndarray, np.ndarray] | None = None
  done = 0
  for part in pool.map(segment_strip, jobs):
    if part is None:
      continue
    a, t, w = part
    if tail is not None:
      b, tt, tw = tail
      n = max(b + len(tt), a + len(t)) - min(a, b)
      lo, total, weight = min(a, b), np.zeros((n, *t.shape[1:]), np.float32), np.zeros((n, t.shape[1]), np.float32)
      for at, x, y in ((a, t, w), (b, tt, tw)):
        total[at - lo:at - lo + len(x)] += x
        weight[at - lo:at - lo + len(x)] += y
      a, t, w = lo, total, weight
      start = done
    else:
      start = a
    done = max(a + len(t) - int(FAR / RES) - PAD, start)       # the next segment still adds to what is past this
    end = min(done + PAD, a + len(t))
    yield start, done, a, _mean(t[:end - a], w[:end - a])
    keep = max(done - PAD - a, 0)
    tail = a + keep, t[keep:], w[keep:]
  if tail is not None:
    yield done, tail[0] + len(tail[1]), tail[0], _mean(tail[1], tail[2])


def contrast(color: np.ndarray) -> np.ndarray:
  """How much brighter than the road around it, as a share of that; headlights and exposure cancel."""
  g = color.min(axis=-1)                      # white paint, not yellow
  seen = (g > 0).astype(np.float32)
  around = gaussian_filter(g, 1.2 / RES) / np.maximum(gaussian_filter(seen, 1.2 / RES), 0.05)
  return np.where(seen > 0, np.clip(g / np.maximum(around, 4.0) - 1.0, -0.5, 1.5), 0.0).astype(np.float32)


def match(img: np.ndarray, template: np.ndarray) -> np.ndarray:
  """Normalized cross-correlation, -1..1."""
  t = template - template.mean()
  t /= np.sqrt((t ** 2).sum())
  one = np.ones(t.shape, np.float32)
  mean = fftconvolve(img, one, mode='same') / t.size
  var = fftconvolve(img ** 2, one, mode='same') - t.size * mean ** 2
  return fftconvolve(img, t[::-1, ::-1], mode='same') / np.sqrt(np.maximum(var, 0.02 * t.size * 0.1))


@dataclass
class Arrow:
  s: float                     # m, station on the car's path
  y: float                     # m from it, right-positive
  kind: str                    # KINDS, as the driver sees it
  score: float
  through: bool = False        # it points straight on too
  opens: np.ndarray | None = None  # (OPEN_POINTS, 2) s, y: the lane's middle from where it opens to the arrow; None: not seen


@dataclass
class TurnLane:
  kind: str                    # left, right (this way), oncoming left, oncoming right, or center: left turns both ways
  s0: float                    # m, its first and last arrow; the lane itself reaches further
  s1: float
  y: float                     # m, right-positive, the lane's middle from the car's path
  arrows: int
  through: bool = False        # an arrow in it points straight on too: not a turn-only lane


def templates(left: np.ndarray) -> dict[str, np.ndarray]:
  return {'left': left, 'right': left[:, ::-1], 'oncoming left': left[::-1, ::-1], 'oncoming right': left[::-1]}


def through_score(img: np.ndarray, i: int, j: int, kind: str) -> float | None:
  """How well the arrow at (i, j) is one with a second head straight on, or None if it is more like one without."""
  if kind.startswith('oncoming'):
    img, i, j = img[::-1, ::-1], len(img) - 1 - i, img.shape[1] - 1 - j
  if kind.endswith('right'):
    img, j = img[:, ::-1], img.shape[1] - 1 - j
  both = np.load(THROUGH_FILE).astype(np.float32)
  turn = np.zeros_like(both)
  one = np.load(ARROW_FILE)
  turn[:len(one)] = one
  up, side = len(one) // 2, both.shape[1] // 2
  best = [-1.0, -1.0]
  for di in range(-4, 5, 2):
    for dj in (-2, 0, 2):
      a, b = i + di - up, j + dj - side
      if a < 0 or b < 0 or a + len(both) > len(img) or b + both.shape[1] > img.shape[1]:
        continue
      piece = img[a:a + len(both), b:b + both.shape[1]].ravel()
      best = [max(q, float(np.corrcoef(piece, t.ravel())[0, 1])) for q, t in zip(best, (both, turn), strict=True)]
  return best[0] if best[0] > best[1] else None


def find_arrows(color: np.ndarray, first: int = 0, span: tuple[int, int] | None = None, min_score: float = MIN_SCORE) -> list[Arrow]:
  """Arrows in a piece of road whose first row is `first`, from the rows in span only."""
  if len(color) < 10:
    return []
  shapes = templates(np.load(ARROW_FILE).astype(np.float32))
  img = contrast(color.astype(np.float32))
  plain = np.stack([match(img, shapes[k]) for k in KINDS])
  # one that points straight on too is looked for as itself: the plain shape finds few of them. Moved to where its turning part is
  long = templates(np.load(THROUGH_FILE).astype(np.float32))
  ahead = (len(long['left']) - len(shapes['left'])) // 2
  both = np.stack([np.roll(match(img, long[k]), ahead if k.startswith('oncoming') else -ahead, axis=0) for k in KINDS])
  scores = np.maximum(plain, both)
  best = scores.max(axis=0)
  size = tuple(2 * int(a / RES) + 1 for a in APART)
  out = []
  for i, j in zip(*np.nonzero((best > min_score) & (maximum_filter(best, size) == best)), strict=True):
    if span is None or span[0] <= i + first < span[1]:
      kind = KINDS[int(scores[:, i, j].argmax())]
      through = through_score(img, i, j, kind)
      out.append(Arrow((i + first + 0.5) * RES, (j + 0.5) * RES - HALF, kind, float(best[i, j]), through is not None))
  return sorted(out, key=lambda r: r.s)


def _warm(rgb: np.ndarray) -> float:
  return float((rgb[0] + rgb[1]) / 2 / max(rgb[2], 0.01))


def opening(color: np.ndarray, i: int, j: int, kind: str) -> np.ndarray | None:
  """(OPEN_POINTS, 2) rows and columns of the middle of an arrow's lane, from where it opens to the arrow at (i, j). color: the road
  at least OPEN_REACH before it, as far as there is any.

  The line on the other side from where the lane turns is followed back from the arrow. None if there is none, it is yellow, or
  its beginning is out of reach or was not seen."""
  rows, cols = color.shape[:2]
  behind, beside = kind.startswith('oncoming'), kind.endswith('right')
  if behind:                                       # as the driver in that lane sees it, and a right turn mirrored
    color, i, j = color[::-1, ::-1], rows - 1 - i, cols - 1 - j
  if beside:
    color, j = color[:, ::-1], cols - 1 - j
  step, lo = round(OPEN_STEP / RES), max(i - int(OPEN_REACH / RES), 0)
  hi = min(i + int(8.0 / RES), rows)
  a, b = j + int(OPEN_SIDE[0] / RES), min(j + int(OPEN_SIDE[1] / RES), cols)
  if b - a < 10 or i - lo < step:
    return None
  # the line drifts across the strip as the car does: a wider piece is cut out, and followed in it
  left, right = max(j - int(2.0 / RES), 6), min(b + int(2.0 / RES), cols - 6)
  part = color[lo:hi, left - 6:right + 6].astype(np.float32)
  unseen = (part.max(axis=-1) <= 0)[:, 6:-6]
  g = part[..., :2].mean(axis=-1)
  road = uniform_filter1d(np.median(g, axis=1), 2 * int(1.5 / RES) + 1, mode='nearest')[:, None]
  g = g / np.maximum(road, 4.0)
  thin = np.maximum(g[:, 6:-6] - np.maximum(g[:, :-12], g[:, 12:]), 0.0)          # brighter than half a metre to either side
  at = i - lo
  near = thin[max(at - 5 * step, 0):at + 3 * step, a - left:b - left]
  c0 = c = int(near.mean(axis=0).argmax()) + a - left
  top = float(np.percentile(near[:, max(c0 - a + left - 2, 0):c0 - a + left + 3].max(axis=1), 75))
  if top < OPEN_MIN:
    return None

  def painted(r: int) -> tuple[bool, int]:
    k = max(c - 3, 0)
    m = thin[r:r + step, k:c + 4]
    mean = m.mean(axis=0)
    return bool((m.max(axis=1) > 0.35 * top).mean() >= 0.6), k + int(mean.argmax())

  after = 0
  for r in range(at, hi - lo - step + 1, step):    # the line beside the arrow and on from it: an arrow may stand right where it begins
    if not painted(r)[0]:
      break
    after += 1
  score, best, end, line = 0.0, 0.0, at, [(at, c)]
  for r in range(at - step, -1, -step):
    on, k = painted(r)
    if unseen[r:r + step, max(c - 3, 0):c + 4].mean() > 0.5:
      if end - r < 5 * step:
        return None                                # it may well go on there
      break
    if on:
      c = k
    line.append((r, c))
    score += 1.0 - OPEN_SOLID if on else -OPEN_SOLID
    if score > best:
      best, end = score, r
    elif score < best - OPEN_LOST * OPEN_SOLID:
      break
  else:
    if end < 5 * step:
      return None                                  # out of reach
  if (at - end) * RES + after * OPEN_STEP < OPEN_SHORT:
    return None
  track = np.array([p for p in line if p[0] >= end][::-1])
  # its color against the arrow's, which is white and in the same light
  on_line = np.concatenate([part[r:r + step, 6 + q - 1:6 + q + 2].reshape(-1, 3) for r, q in track])
  wide = np.clip(track[:, 1:] + 6 + np.array([-9, -8, 8, 9]), 0, part.shape[1] - 1)
  arrow = part[max(at - 12, 0):at + 13, max(6 + j - left - 10, 0):6 + j - left + 11].reshape(-1, 3)
  line_rgb, arrow_rgb = (p[p.mean(axis=1) >= np.percentile(p.mean(axis=1), q)].mean(axis=0) for p, q in ((on_line, 50), (arrow, 88)))
  over = [line_rgb - np.median(part[track[:, :1], wide].reshape(-1, 3), axis=0), arrow_rgb - np.median(arrow, axis=0)]
  if _warm(line_rgb) > OPEN_YELLOW[0] * _warm(arrow_rgb) or _warm(over[0]) > OPEN_YELLOW[1] * _warm(over[1]):
    return None
  r = np.linspace(end, at, OPEN_POINTS)
  q = np.interp(r, track[:, 0], uniform_filter1d(track[:, 1].astype(float), 5, mode='nearest')) - (c0 + left - j) + left
  r += lo
  if beside:
    q = cols - 1 - q
  if behind:
    r, q = rows - 1 - r, cols - 1 - q
  return np.c_[r, q]


class Openings:
  """Sets each arrow's opens once the road before it, for the arrow's own lane, has gone by: more than one piece of strips() has."""

  def __init__(self):
    self.first, self.road = 0, np.zeros((0, 0, 3), np.uint8)
    self.waiting: list[Arrow] = []

  def add(self, first: int, color: np.ndarray, arrows: list[Arrow]):
    """The next piece of road, without its neighbors' rows, and the arrows in it."""
    color = np.clip(color + 0.5, 0, 255).astype(np.uint8)
    if len(self.road) and first == self.first + len(self.road):
      self.road = np.concatenate([self.road, color])
    else:
      self.finish()
      self.first, self.road = first, color
    self.waiting += arrows
    reach = int(OPEN_REACH / RES) + 200
    self._read(self.first + len(self.road) - reach)
    drop = min([len(self.road) - reach] + [int(a.s / RES) - reach - self.first for a in self.waiting])
    if drop > 0:
      self.first, self.road = self.first + drop, self.road[drop:].copy()

  def finish(self):
    self._read(None)

  def _read(self, before: int | None):
    for a in [a for a in self.waiting if before is None or a.s / RES < before]:
      self.waiting.remove(a)
      i = int(a.s / RES) - self.first
      lo = max(i - int(OPEN_REACH / RES) - 200, 0)
      got = opening(self.road[lo:i + int(OPEN_REACH / RES) + 200], i - lo, int((a.y + HALF) / RES), a.kind)
      if got is not None:
        a.opens = (got + [lo + self.first + 0.5, 0.5]) * RES - [0.0, HALF]


def _look(q: np.ndarray, bright: np.ndarray, across: np.ndarray) -> tuple[float, float, float, float]:
  """LOOK of a line along a stretch of road: (rows, across, rgb) and (rows, across), both against the road beside it."""
  # where its paint is: of a dashed line a quarter of the rows have any
  best = np.where(np.abs(across) <= PAINT_SIDE, np.percentile(bright, 80, axis=0), -np.inf)
  b = int(np.argmax(best))
  paint = slice(max(b - 1, 0), b + 2)
  v = bright[:, paint].max(axis=1)
  top = float(np.percentile(v, 92))
  on = v > max(0.5 * top, 0.05)
  z, lag = v - v.mean(), int(DASH / RES)

  def alike(k: int) -> float:
    return float((z[:-k] * z[k:]).mean() / max((z * z).mean(), 1e-9))
  color = np.nan
  if on.sum() > 8:
    c = q[:, paint][on].reshape(-1, 3)
    color = float(np.median((c[:, 0] + c[:, 1]) / 2 / np.maximum(c[:, 2], 0.05)))
  return top, float(on.mean()), alike(lag) - alike(lag // 2) if len(z) > lag + 100 else np.nan, color


def line_looks(color: np.ndarray, y: np.ndarray, at: np.ndarray) -> np.ndarray:
  """(n, 4, 4) LOOK of the lines at the rows `at` of a piece of road. y: (rows, 4) m, where they are, nan: not seen."""
  half, side = int(LOOK_HALF / RES), int(LOOK_SIDE / RES)
  k = np.arange(-side, side + 1)
  out = np.full((len(at), len(INNER), len(LOOK)), np.nan)
  for j, inner in enumerate(INNER):
    col = np.where(np.isfinite(y[:, j]), (y[:, j] + HALF) / RES, -1.0).astype(int)
    rows = np.flatnonzero((col >= side) & (col + side < color.shape[1]))
    if len(rows) < half // 2:
      continue
    # the line made straight, against the road beside it: that cancels exposure, headlights and the light's own color
    p = color[rows[:, None], col[rows, None] + k].astype(np.float32)
    road = np.median(p[:, k * inner * RES >= ROAD_SIDE - 1e-6], axis=1)
    q = p / np.maximum(uniform_filter1d(road, 2 * int(1.5 / RES) + 1, axis=0, mode='nearest'), 4.0)[:, None]
    bright, seen = (q[..., 0] + q[..., 1]) / 2 - 1, p.min(axis=-1) > 0
    for i in np.flatnonzero(np.isfinite(y[at, j])):
      lo, hi = max(at[i] - half, 0), min(at[i] + half, len(color))
      a, b = np.searchsorted(rows, (lo, hi))
      if hi - lo >= half and b - a >= 0.7 * (hi - lo) and seen[a:b].mean() >= 0.8:
        out[i, j] = _look(q[a:b], bright[a:b], k * RES)
  return out


def _lines_at(lines: Lines, t: np.ndarray) -> np.ndarray:
  """(n, 4) m, where the model has its lines at times t; nan where it has none."""
  i = np.clip(np.searchsorted(lines.t, t), 1, max(len(lines.t) - 1, 1))
  age = np.min([np.abs(lines.t[np.minimum(i - q, len(lines.t) - 1)] - t) for q in (0, 1)], axis=0)
  return np.where(age[:, None] < MAX_LINE_AGE, np.stack([np.interp(t, lines.t, y) for y in lines.y.T], axis=1), np.nan)


def read_drive(logs: list[str], videos: list[str], motion: np.ndarray | None = None, workers: int = 4,
               lines: Lines | None = None, pitch: np.ndarray | None = None) -> tuple[list[Arrow], Inputs, Looks | None]:
  """The arrows and, given the model's lines, what those look like."""
  arrows: list[Arrow] = []
  looks: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
  step = round(LOOK_STEP / RES)
  openings = Openings()
  with ProcessPoolExecutor(workers) as pool:
    inp = inputs(logs, pool, motion, pitch)
    for start, end, first, color in strips(videos, inp, pool):
      found = find_arrows(color, first, (start, end))
      openings.add(start, color[start - first:end - first], found)
      arrows += found
      at = np.arange(-(-start // step) * step, min(end, first + len(color), int(inp.s[-1] / RES)), step)      # as far as the car went
      if lines is not None and len(at):
        t = np.interp((np.arange(len(color)) + first + 0.5) * RES, inp.s, inp.t)
        some = color[::5, 60:-60]
        some = some[some.min(axis=-1) > 0]
        looks.append((t[at - first], line_looks(color, _lines_at(lines, t), at - first), np.full(len(at), np.median(some) if len(some) else 0.0)))
  openings.finish()
  return arrows, inp, Looks(*(np.concatenate(a) for a in zip(*looks, strict=True))) if looks else None


def save(path: str, arrows: list[Arrow], inp: Inputs, segments: int, looks: Looks | None = None):
  """By log time, which the drive's trajectory and alignment are in."""
  at = [a.s for a in arrows]
  tmp = path + '.tmp.npz'
  opens = np.array([np.full((OPEN_POINTS, 2), np.nan) if a.opens is None else np.c_[np.interp(a.opens[:, 0], inp.s, inp.t), a.opens[:, 1]]
                    for a in arrows]).reshape(-1, OPEN_POINTS, 2)
  looks = looks or Looks(np.zeros(0), np.zeros((0, len(INNER), len(LOOK))), np.zeros(0))
  np.savez_compressed(tmp, version=VERSION, segments=segments, t=np.interp(at, inp.s, inp.t) if at else np.zeros(0), y=np.array([a.y for a in arrows]),
                      kind=np.array([a.kind for a in arrows], dtype='U16'), score=np.array([a.score for a in arrows]),
                      through=np.array([a.through for a in arrows], dtype=bool), opens=opens,
                      line_t=looks.t, line_look=looks.look.astype(np.float16), line_road=looks.road.astype(np.float16))
  os.replace(tmp, path)


def turn_lanes(arrows: list[Arrow]) -> list[TurnLane]:
  """Arrows one behind the other are one lane. Left arrows both ways in it make it a center lane, but a pocket for this way and
  one for the other way, back to back between the same lines, have an island or a junction between them: those are two."""
  groups: list[list[Arrow]] = []
  for a in sorted(arrows, key=lambda r: r.s):
    near = [g for g in groups if a.s - g[-1].s < LANE_GAP and abs(a.y - g[-1].y) < LANE_SIDE and
            (a.kind.endswith('left') == g[-1].kind.endswith('left'))]
    if near:
      min(near, key=lambda g: abs(a.y - g[-1].y)).append(a)
    else:
      groups.append([a])
  out = []
  for g in groups:
    parts = [[g[0]]]
    for a in g[1:]:
      if a.kind != parts[-1][-1].kind and a.s - parts[-1][-1].s > PAIR:
        parts.append([])
      parts[-1].append(a)
    merged: list[tuple[str, list[Arrow]]] = []
    for q in parts:
      kind = 'center' if len({a.kind for a in q}) > 1 else q[0].kind
      if merged and merged[-1][0] == kind == 'center':
        merged[-1][1].extend(q)
      else:
        merged.append((kind, q))
    out += [TurnLane(kind, q[0].s, q[-1].s, float(np.median([a.y for a in q])), len(q), any(a.through for a in q)) for kind, q in merged]
  return sorted(out, key=lambda r: r.s0)


def main():
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('route_dir')
  p.add_argument('-o', '--out')
  args = p.parse_args()
  def files(pattern):
    return glob.glob(os.path.join(args.route_dir, pattern))
  videos = files('qcamera_*.ts')
  lines = None
  try:
    with np.load(os.path.join(args.route_dir, 'lane_map_inputs.npz')) as z:
      lines = model_lines(z)
  except OSError:
    print('no lane_map_inputs.npz (extract.py): what the lane lines look like is not read')
  arrows, inp, looks = read_drive(files('rlog_*.zst'), videos, workers=6, lines=lines)
  lanes = turn_lanes(arrows)
  out = args.out or os.path.join(args.route_dir, 'paint.npz')
  save(out, arrows, inp, len(videos), looks)
  read = 0 if looks is None else int(np.isfinite(looks.look[:, 1:3, 0]).any(axis=1).sum())
  print(f'{out}: {inp.s[-1] / 1000:.1f} km, {len(arrows)} arrows, {len(lanes)} turn lanes, lane lines on {read * LOOK_STEP / 1000:.1f} km')
  for v in lanes:
    also = ' and straight on' if v.through else ''
    print(f'  {np.interp(v.s0, inp.s, inp.t) - inp.t[0]:7.1f} s  {v.kind:14} {v.y:+5.1f} m  {v.s1 - v.s0:4.0f} m  {v.arrows} arrows{also}')


if __name__ == '__main__':
  main()
