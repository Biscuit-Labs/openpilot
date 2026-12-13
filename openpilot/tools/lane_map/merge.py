"""Merge aligned drives into one line per lane line and road edge.

Each drive alone is drawn by geometry.polylines: its lookahead samples projected onto its own path and fused there.
Merging does the same with every drive's samples at once, projected onto one reference path per road and direction:

  1. References. Drives are taken longest first, each sampled every FUSE_SPACING metres of its aligned path. A
     station is covered when an existing reference passes within REF_COVER_M in the same direction (HEADING_TOL), or
     when the same drive passed there over LOOP_M earlier. Uncovered runs of at least MIN_REF_M become new references.
     12 m covers a drive three lanes over, so one reference serves the whole carriageway, and opposite directions get
     their own.
  2. Assignment. Every sample (a world point, from the frame that saw it) goes to the nearest reference node within
     ASSIGN_M that faces the frame's way, and is projected onto that reference as (station, lateral).
  3. Fusion. Per reference, the samples of all drives go through geometry.tracks and track_pieces. A sample is
     weighted as in one drive and also by the metres its frame covers, so a drive that crawled through does not
     outweigh one that drove through at speed. Each line carries 'n', the median number of drives behind its points.

Drives must already be aligned (align.py). Misalignment shows up as lines that are wider clusters, not as copies: one
drive more than CLUSTER_GAP (1 m) off would split off as a line of its own.
"""
import math
import os
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from openpilot.starpilot.lane_map.geometry import (DECIMALS, FUSE_SPACING, MAX_STEP, StationPath, kinds, project, sample_frames,
                                                   sample_weights, samples, split_runs, track_pieces, tracks)

REF_COVER_M = 12.0
HEADING_TOL = math.radians(30)
LOOP_M = 200.0
MIN_REF_M = 40.0
ASSIGN_M = 20.0
NEIGHBOURS = 8


@dataclass
class Drive:
  name: str
  epsg: int
  xy: np.ndarray        # (n, 2) aligned UTM metres, per model frame
  psi: np.ndarray
  s: np.ndarray
  ok: np.ndarray        # moving with a pose
  d: dict               # lane_map_inputs
  slope: np.ndarray | None = None  # absolute road grade per frame (rad, uphill positive), align.road_profiles


def load(path: str) -> Drive:
  from openpilot.tools.lane_map.align import road_profiles
  from openpilot.tools.lane_map.lanes import observe
  from openpilot.tools.lane_map.odometry import Trajectory
  d = dict(np.load(os.path.join(path, 'lane_map_inputs.npz')))
  tr = Trajectory.load(os.path.join(path, 'trajectory.npz'))
  o = observe(d, tr)
  xy = o.car_xy.copy()
  apath = os.path.join(path, 'alignment.npz')
  if os.path.exists(apath):
    a = np.load(apath)
    xy += np.c_[np.interp(o.s, a['knots'], a['dxy'][:, 0]), np.interp(o.s, a['knots'], a['dxy'][:, 1])]
  ok = (np.interp(o.t, tr.t, tr.v) > 3.0) & np.all(np.isfinite(xy), axis=1) & np.isfinite(o.s) & np.isfinite(o.psi)
  prof = road_profiles(d, tr)
  slope = np.interp(o.s, prof['s'], prof['slope'])
  return Drive(os.path.basename(os.path.normpath(path)), int(tr.epsg), xy, o.psi, o.s, ok, d, slope)


def wrap(a):
  return (a + np.pi) % (2 * np.pi) - np.pi


def _near(tree: cKDTree, node_psi, pts, psi, radius, extra=None):
  """For each point, the nearest node within radius whose heading is within HEADING_TOL (and passes extra(i, node)),
  or -1."""
  k = min(NEIGHBOURS, tree.n)
  dist, idx = tree.query(pts, k=k, distance_upper_bound=radius)
  dist, idx = dist.reshape(len(pts), k), idx.reshape(len(pts), k)
  found = np.isfinite(dist)
  safe = np.where(found, idx, 0)
  found &= np.abs(wrap(node_psi[safe] - psi[:, None])) < HEADING_TOL
  if extra is not None:
    found &= extra(safe)
  first = np.argmax(found, axis=1)
  return np.where(found.any(axis=1), safe[np.arange(len(pts)), first], -1)


def references(drives: list[Drive]) -> list[StationPath]:
  refs: list[StationPath] = []
  nodes = np.zeros((0, 2))
  node_psi = np.zeros(0)
  for drv in sorted(drives, key=lambda d: -np.ptp(d.s[d.ok]) if d.ok.any() else 0):
    fr = sample_frames(drv.s, drv.ok, FUSE_SPACING)
    if len(fr) < 2:
      continue
    P, H, S = drv.xy[fr], drv.psi[fr], drv.s[fr]
    covered = np.zeros(len(fr), bool)
    if len(nodes):
      covered = _near(cKDTree(nodes), node_psi, P, H, REF_COVER_M) >= 0
    # the same drive over the same road again (a loop): only its own stations at least LOOP_M behind count
    own = cKDTree(P)
    later = np.arange(len(fr))
    covered |= _near(own, H, P, H, REF_COVER_M, extra=lambda j: (S[j] < S[later, None] - LOOP_M) & ~covered[j]) >= 0
    # runs of uncovered stations, broken at data gaps
    jump = np.r_[False, np.hypot(*np.diff(P, axis=0).T) > MAX_STEP]
    start = None
    for i in range(len(fr) + 1):
      end = i == len(fr) or covered[i] or (start is not None and jump[i])
      if end and start is not None:
        if S[i - 1] - S[start] >= MIN_REF_M:
          sl = slice(start, i)
          ref = StationPath(P[sl], H[sl], S[sl] - S[start], np.ones(i - start, bool))
          refs.append(ref)
          nodes = np.r_[nodes, P[sl]]
          node_psi = np.r_[node_psi, H[sl]]
        start = None
      if i < len(fr) and not covered[i] and start is None:
        start = i
  return refs


@dataclass
class Fused:
  """One reference (a road and direction) with what every drive saw along it."""
  ref: StationPath
  tracks: dict          # 'line' / 'edge' -> [(bins, W, WY, index, support)], geometry.tracks
  slope: tuple          # (station, grade, weight) of every drive's frames on this reference


def fuse(drives: list[Drive]) -> list[Fused]:
  """Per reference, the lines and edges of all drives fused into tracks, and the drives' road grade along it."""
  refs = references(drives)
  if not refs:
    return []
  ref_id = np.concatenate([np.full(len(r.s), k) for k, r in enumerate(refs)])
  node_s = np.concatenate([r.s for r in refs])
  node_xy = np.concatenate([np.c_[r.x, r.y] for r in refs])
  node_psi = np.concatenate([r.psi for r in refs])
  tree = cKDTree(node_xy)

  def assign(px, py, psi):
    """(reference, station, lateral, index into the points) of points facing psi near a reference."""
    node = _near(tree, node_psi, np.c_[px, py], psi, ASSIGN_M)
    has = node >= 0
    for k in np.unique(ref_id[node[has]]):
      sel = np.flatnonzero(has)[ref_id[node[has]] == k]
      ref = refs[k]
      st, lat = project(ref, px[sel], py[sel], node_s[node[sel]])
      keep = (st >= ref.s[0]) & (st <= ref.s[-1]) & (np.abs(lat) < ASSIGN_M) & \
             (ref.stretch(st) == ref.stretch(node_s[node[sel]]))
      yield int(k), st[keep], lat[keep], sel[keep]

  fused = [Fused(r, {'line': [], 'edge': []}, ([], [], [])) for r in refs]
  for kind, m in (('line', 4), ('edge', 2)):
    per_ref: dict[int, list] = {}
    for g, drv in enumerate(drives):
      frames = np.flatnonzero(drv.ok)
      if len(frames) < 2:
        continue
      d = drv.d
      kind_arrays = {k: (off, std, valid) for k, off, std, valid in
                     kinds(d['mv_lanes'], d['mv_lane_probs'], d['mv_lane_stds'], d['mv_edges'], d['mv_edge_stds'])}
      off, std, valid = kind_arrays[kind]
      w = sample_weights(d['mv_x'], off, std, valid)
      # metres each frame covers, so every drive counts per metre of road rather than per frame
      ds = np.clip(np.gradient(drv.s), 0.0, 2.0)
      w = w * ds[:, None, None]
      smp = samples(drv.xy, drv.psi, drv.s, frames, d['mv_x'], off, w)
      for k, st, lat, sel in assign(smp['px'], smp['py'], smp['psi_from']):
        per_ref.setdefault(k, []).append((st, lat, smp['w'][sel], smp['j'][sel], np.full(len(sel), g)))
      if kind == 'line' and drv.slope is not None:
        f = frames[np.isfinite(drv.slope[frames])]
        for k, st, _, sel in assign(drv.xy[f, 0], drv.xy[f, 1], drv.psi[f]):
          for acc, v in zip(fused[k].slope, (st, drv.slope[f][sel], ds[f][sel]), strict=True):
            acc.append(v)
    for k, parts in per_ref.items():
      st, lat, w, j, grp = (np.concatenate(a) for a in zip(*parts, strict=True))
      fused[k].tracks[kind] = tracks(st, lat, w, j, m=m, groups=grp)
  for f in fused:
    f.slope = tuple(np.concatenate(a) if a else np.zeros(0) for a in f.slope)
  return fused


def merge(drives: list[Drive], fused: list[Fused] | None = None) -> list[tuple[str, int, int, np.ndarray]]:
  """(kind, index, drives behind it, points in the drives' metres) per merged line, edge and reference path."""
  fused = fuse(drives) if fused is None else fused
  out = [('path', 0, 0, np.c_[f.ref.x, f.ref.y]) for f in fused]
  for kind in ('line', 'edge'):
    for f in fused:
      for bins, W, WY, index, support in f.tracks[kind]:
        for pts, sl in track_pieces(f.ref, bins, W, WY):
          out.append((kind, index, int(np.median(support[sl])), pts))
  return out


def merged_features(drives: list[Drive], to_latlon, fused: list[Fused] | None = None) -> list[dict]:
  """merge() as JSON-ready features ({'k', 'i', 'n', 'p'}), split where a piece jumps (split_runs)."""
  out = []
  for kind, index, n, pts in merge(drives, fused):
    for run in split_runs(pts):
      lat, lon = to_latlon(run[:, 0], run[:, 1])
      f = {'k': kind, 'i': index, 'p': np.round(np.c_[lat, lon], DECIMALS).tolist()}
      if kind != 'path':
        f['n'] = n
      out.append(f)
  return out
