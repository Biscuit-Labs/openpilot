#!/usr/bin/env python3
"""The road surface of a drive seen from above, from its low-resolution video, and the turn arrows painted on it.

  paint.py <route dir with rlog_<n>.zst and qcamera_<n>.ts (fetch.py --video)> [-o out.npz]

The driving model reports lines and edges, not what is painted between them. Here every video frame is laid on a flat road by
the camera's calibration and the frames are averaged along the car's path (wheel speed and yaw rate): a strip in stations
along the path and metres across it, so bends come out straight. A turn arrow is then found by its shape.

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
from scipy.ndimage import gaussian_filter, maximum_filter
from scipy.signal import fftconvolve

from openpilot.starpilot.lane_map.extract import read_events

FOCAL = 2648.0 / 1928.0        # of the image width, narrow road camera (3/3X, tools' camera.py)
RES = 0.08                     # m
HALF = 9.0                     # m across, each side
NEAR, FAR = 5.0, 28.0          # m ahead that a frame is used over; nearer counts more
MIN_STEP = 0.1                 # m between frames used: standing still adds nothing
HOOD = 0.97                    # of the image height
# arrows
ARROW_FILE = os.path.join(os.path.dirname(__file__), 'paint_arrow.npy')    # contrast of a left arrow, mean of three on route 89
MIN_SCORE = 0.75               # of the correlation, -1..1
APART = (1.6, 0.8)             # m along and across: hits closer than this (each way) are one arrow
CHUNK = 20000                  # rows looked at at once
# turn lanes
LANE_GAP = 70.0                # m between arrows of one lane
PAIR = 15.0                    # m between the two arrows, one for each way, of a center lane
LANE_SIDE = 1.2                # m sideways between them (the car moves in its lane)
KINDS = ('left', 'right', 'oncoming left', 'oncoming right')


@dataclass
class Inputs:
  t: np.ndarray                # s, carState
  s: np.ndarray                # m driven
  x: np.ndarray                # m, the path
  y: np.ndarray
  psi: np.ndarray              # rad, left-positive
  frames: dict[int, np.ndarray]                    # by segment: s, end of exposure of each video frame
  calib: dict[int, tuple[np.ndarray, float]]       # by segment: roll, pitch, yaw (rad); camera height (m)


def _read(path: str):
  n = int(re.search(r'rlog_(\d+)', path).group(1))
  cs, eof, cal = [], [], None
  for m in read_events(path):
    w = m.which()
    if w == 'carState':
      cs.append((m.logMonoTime * 1e-9, m.carState.vEgoRaw, m.carState.yawRate))
    elif w == 'qNarrowRoadEncodeIdx':
      eof.append((m.qNarrowRoadEncodeIdx.segmentId, m.qNarrowRoadEncodeIdx.timestampEof * 1e-9))
    elif w == 'extrinsicsCalibration' and str(m.extrinsicsCalibration.calStatus) == 'calibrated' and len(m.extrinsicsCalibration.rpyCalib) == 3:
      c = m.extrinsicsCalibration
      cal = (np.array(c.rpyCalib), float(c.height[0]) if len(c.height) else 1.22)
  return n, np.array(cs).reshape(-1, 3), np.array([t for _, t in sorted(eof)]), cal


def inputs(route_dir: str, pool) -> Inputs:
  parts = sorted(pool.map(_read, glob.glob(os.path.join(route_dir, 'rlog_*.zst'))), key=lambda p: p[0])
  cs = np.concatenate([p[1] for p in parts])
  cs = cs[np.argsort(cs[:, 0], kind='stable')]
  dt = np.r_[0.0, np.clip(np.diff(cs[:, 0]), 0.0, 0.1)]
  psi = np.cumsum(cs[:, 2] * dt)
  step = cs[:, 1] * dt
  return Inputs(cs[:, 0], np.cumsum(step), np.cumsum(step * np.cos(psi)), np.cumsum(step * np.sin(psi)), psi,
                {p[0]: p[2] for p in parts}, {p[0]: p[3] for p in parts if p[3] is not None})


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
  """(first row, sums, weights) of one segment's frames on the route's grid of stations."""
  video, inp, n = args
  eof, cal = inp.frames.get(n), inp.calib.get(n)
  if eof is None or not len(eof) or cal is None:
    return None
  w, h = _size(video)
  focal, rot, height = FOCAL * w, rotation(cal[0]), cal[1]
  s, x, y, psi = (np.interp(eof, inp.t, a) for a in (inp.s, inp.x, inp.y, inp.psi))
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
    q = np.stack([ahead, right, np.full_like(ahead, height)], -1) @ rot.T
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


def strip(route_dir: str, workers: int = 6) -> tuple[np.ndarray, Inputs]:
  """((stations, across, 3) mean color, 0 where never seen; the inputs)"""
  with ProcessPoolExecutor(workers) as pool:
    inp = inputs(route_dir, pool)
    jobs = [(v, inp, int(re.search(r'qcamera_(\d+)', v).group(1))) for v in glob.glob(os.path.join(route_dir, 'qcamera_*.ts'))]
    shape = (int((inp.s[-1] + FAR) / RES) + 2, int(2 * HALF / RES))
    total, weight = np.zeros((*shape, 3), np.float32), np.zeros(shape, np.float32)
    for part in pool.map(segment_strip, jobs):
      if part is not None:
        a, t, k = part
        n = min(len(t), shape[0] - a)
        total[a:a + n] += t[:n]
        weight[a:a + n] += k[:n]
  return np.where(weight[..., None] > 0, total / np.maximum(weight, 1e-12)[..., None], 0.0), inp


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


@dataclass
class TurnLane:
  kind: str                    # left, right (this way), oncoming left, oncoming right, or center: left turns both ways
  s0: float                    # m, its first and last arrow; the lane itself reaches further
  s1: float
  y: float                     # m, right-positive, the lane's middle from the car's path
  arrows: int


def templates(left: np.ndarray) -> dict[str, np.ndarray]:
  return {'left': left, 'right': left[:, ::-1], 'oncoming left': left[::-1, ::-1], 'oncoming right': left[::-1]}


def find_arrows(color: np.ndarray, min_score: float = MIN_SCORE) -> list[Arrow]:
  shapes = templates(np.load(ARROW_FILE).astype(np.float32))
  pad = 100
  size = tuple(2 * int(a / RES) + 1 for a in APART)
  out = []
  for a in range(0, len(color), CHUNK):
    lo = max(a - pad, 0)
    img = contrast(color[lo:a + CHUNK + pad].astype(np.float32))
    scores = np.stack([match(img, shapes[k]) for k in KINDS])
    best = scores.max(axis=0)
    for i, j in zip(*np.nonzero((best > min_score) & (maximum_filter(best, size) == best)), strict=True):
      if a <= i + lo < a + CHUNK:
        out.append(Arrow((i + lo + 0.5) * RES, (j + 0.5) * RES - HALF, KINDS[int(scores[:, i, j].argmax())], float(best[i, j])))
  return sorted(out, key=lambda r: r.s)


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
    out += [TurnLane(kind, q[0].s, q[-1].s, float(np.median([a.y for a in q])), len(q)) for kind, q in merged]
  return sorted(out, key=lambda r: r.s0)


def main():
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('route_dir')
  p.add_argument('-o', '--out')
  args = p.parse_args()
  color, inp = strip(args.route_dir)
  arrows = find_arrows(color)
  lanes = turn_lanes(arrows)
  out = args.out or os.path.join(args.route_dir, 'paint.npz')
  np.savez_compressed(out, arrow_s=[a.s for a in arrows], arrow_t=np.interp([a.s for a in arrows], inp.s, inp.t), arrow_y=[a.y for a in arrows],
                      arrow_kind=[a.kind for a in arrows], arrow_score=[a.score for a in arrows], lane_kind=[v.kind for v in lanes],
                      lane_s=np.array([(v.s0, v.s1) for v in lanes]).reshape(-1, 2), lane_y=[v.y for v in lanes], lane_arrows=[v.arrows for v in lanes])
  print(f'{out}: {inp.s[-1] / 1000:.1f} km, {len(arrows)} arrows, {len(lanes)} turn lanes')
  for v in lanes:
    print(f'  {np.interp(v.s0, inp.s, inp.t) - inp.t[0]:7.1f} s  {v.kind:14} {v.y:+5.1f} m  {v.s1 - v.s0:4.0f} m  {v.arrows} arrows')


if __name__ == '__main__':
  main()
