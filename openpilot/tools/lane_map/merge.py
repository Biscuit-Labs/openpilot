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

from openpilot.starpilot.lane_map.geometry import (DECIMALS, FUSE_SPACING, MAX_STEP, MIN_POINTS, StationPath, kinds, project, sample_frames,
                                                   sample_weights, samples, split_runs, track_pieces, tracks)
from openpilot.tools.lane_map import parallel

REF_COVER_M = 12.0
HEADING_TOL = math.radians(30)
HEADING_R = 50.0        # m per unit heading vector in the 4D matching tree
LOOP_M = 200.0
MIN_REF_M = 40.0
ASSIGN_M = 20.0
NEIGHBOURS = 8
TWICE_M = {'line': 1.2, 'edge': 2.0}   # a line or edge this near one of the other direction is the same one, drawn twice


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
    knots = a['knots']
    if len(knots) > 0 and abs(float(knots[-1]) - float(tr.s[-1])) <= 100.0:
      xy += np.c_[np.interp(o.s, knots, a['dxy'][:, 0]), np.interp(o.s, knots, a['dxy'][:, 1])]
  in_bounds = (o.t >= tr.t[0]) & (o.t <= tr.t[-1])
  in_gap = np.interp(o.t, tr.t, tr.gap.astype(float)) > 0.0
  xy[~in_bounds | in_gap] = np.nan
  ok = (np.interp(o.t, tr.t, tr.v) > 3.0) & in_bounds & ~in_gap & np.all(np.isfinite(xy), axis=1) & np.isfinite(o.s) & np.isfinite(o.psi)
  prof = road_profiles(d, tr)
  slope = np.interp(o.s, prof['s'], prof['slope'])
  return Drive(os.path.basename(os.path.normpath(path)), int(tr.epsg), xy, o.psi, o.s, ok, d, slope)


def wrap(a):
  return (a + np.pi) % (2 * np.pi) - np.pi


def make_heading_tree(pts: np.ndarray, psi: np.ndarray) -> cKDTree:
  """4D heading-aware tree (x, y, HEADING_R*cos(psi), HEADING_R*sin(psi)) so opposite carriageways and cross-streets
  cannot fill all nearest-neighbour slots."""
  return cKDTree(np.c_[pts, HEADING_R * np.cos(psi), HEADING_R * np.sin(psi)])


def _near(tree: cKDTree, node_psi, pts, psi, radius, extra=None):
  """For each point, the nearest node within radius whose heading is within HEADING_TOL (and passes extra(node)),
  or -1. Supports both 4D heading trees (from make_heading_tree) and plain 2D trees."""
  is_4d = tree.m == 4
  if is_4d:
    q = np.c_[pts, HEADING_R * np.cos(psi), HEADING_R * np.sin(psi)]
    reach = 1.0 + math.hypot(radius, HEADING_R * math.sqrt(2.0 * (1.0 - math.cos(HEADING_TOL))))
  else:
    q = pts
    reach = radius
  k = min(NEIGHBOURS, tree.n)
  dist, idx = tree.query(q, k=k, distance_upper_bound=reach)
  dist, idx = dist.reshape(len(pts), k), idx.reshape(len(pts), k)
  found = np.isfinite(dist)
  safe = np.where(found, idx, 0)
  if is_4d:
    d_xy = np.hypot(tree.data[safe, 0] - pts[:, None, 0], tree.data[safe, 1] - pts[:, None, 1])
    found &= d_xy <= radius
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
      covered = _near(make_heading_tree(nodes, node_psi), node_psi, P, H, REF_COVER_M) >= 0
    # the same drive over the same road again (a loop): mark stations covered only if an earlier *uncovered* point
    # that will actually be kept (in a run >= MIN_REF_M) is within REF_COVER_M
    own = make_heading_tree(P, H)
    later = np.arange(len(fr))
    jump = np.r_[False, np.hypot(*np.diff(P, axis=0).T) > MAX_STEP]
    loop_hit = _near(own, H, P, H, REF_COVER_M, extra=lambda j: (S[j] < S[later, None] - LOOP_M) & ~covered[j])
    # first pass: only accept loop hits whose anchor point sits in a kept run
    keep_mask = np.zeros(len(fr), bool)
    tentative = covered | (loop_hit >= 0)
    start = None
    for i in range(len(fr) + 1):
      end = i == len(fr) or tentative[i] or (start is not None and jump[i])
      if end and start is not None:
        if S[i - 1] - S[start] >= MIN_REF_M:
          keep_mask[start:i] = True
        start = None
      if i < len(fr) and not tentative[i] and start is None:
        start = i
    # recompute covered so short (< MIN_REF_M) discarded lap-1 stubs don't suppress lap-2
    covered |= (loop_hit >= 0) & keep_mask[np.maximum(loop_hit, 0)]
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
  tree = make_heading_tree(node_xy, node_psi)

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

    def seen(g, kind=kind):
      """What drive g saw, and its grades, by reference."""
      drv, found, slopes = drives[g], [], []
      frames = np.flatnonzero(drv.ok)
      if len(frames) < 2:
        return found, slopes
      d = drv.d
      kind_arrays = {k: (off, std, valid) for k, off, std, valid in
                     kinds(d['mv_lanes'], d['mv_lane_probs'], d['mv_lane_stds'], d['mv_edges'], d['mv_edge_stds'])}
      off, std, valid = kind_arrays[kind]
      w = sample_weights(d['mv_x'], off, std, valid)
      # metres each frame covers, so every drive counts per metre of road rather than per frame
      ds = np.clip(np.gradient(drv.s), 0.0, 2.0)
      w = w * ds[:, None, None]
      smp = samples(drv.xy, drv.psi, drv.s, frames, d['mv_x'], off, w)
      # Adjust heading for lookahead points on curves using local line tangent dy/dx
      psi_smp = smp['psi_from']
      mv_x_arr = np.asarray(d['mv_x'], dtype=np.float64)
      if len(smp['x']) and len(mv_x_arr) > 1:
        y_off = np.asarray(off[frames], dtype=np.float64)
        dy_dx = np.gradient(y_off, mv_x_arr, axis=2)  # (n_f, m, nx)
        good_s = np.isfinite(y_off) & np.isfinite(dy_dx) & (w[frames] > 0)
        # samples() iterates in (frame, line, x) order masked by finiteness & W > 0
        # match safely via per-sample tangent angle only when array sizes align
        fi = np.searchsorted(drv.s[frames], smp['s_from'])
        fi = np.clip(fi, 0, len(frames) - 1)
        xi = np.clip(np.searchsorted(mv_x_arr, smp['x']), 0, len(mv_x_arr) - 1)
        slope = dy_dx[fi, smp['j'], xi]
        ok_sl = np.isfinite(slope)
        if ok_sl.any():
          psi_smp = psi_smp.copy()
          psi_smp[ok_sl] -= np.arctan(np.clip(slope[ok_sl], -1.0, 1.0))
      for k, st, lat, sel in assign(smp['px'], smp['py'], psi_smp):
        found.append((k, (st, lat, smp['w'][sel], smp['j'][sel], np.full(len(sel), g))))
      if kind == 'line' and drv.slope is not None:
        f = frames[np.isfinite(drv.slope[frames])]
        for k, st, _, sel in assign(drv.xy[f, 0], drv.xy[f, 1], drv.psi[f]):
          slopes.append((k, (st, drv.slope[f][sel], ds[f][sel])))
      return found, slopes

    for found, slopes in parallel.run(seen, range(len(drives))):
      for k, part in found:
        per_ref.setdefault(k, []).append(part)
      for k, part in slopes:
        for acc, v in zip(fused[k].slope, part, strict=True):
          acc.append(v)

    def track(k, per_ref=per_ref, m=m):
      st, lat, w, j, grp = (np.concatenate(a) for a in zip(*per_ref[k], strict=True))
      return tracks(st, lat, w, j, m=m, groups=grp)

    for k, t in zip(per_ref, parallel.run(track, per_ref), strict=True):
      fused[k].tracks[kind] = t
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


def drawn_once(merged: list[tuple[str, int, int, np.ndarray]]) -> list[tuple[str, int, int, np.ndarray]]:
  """merge() without what the other direction of the same road draws better.

  On a two-way road each direction sees the other's lines too, from further off and over the road's crown, which makes them look
  up to 0.6 m nearer. The line of the lane driven in (index 1 or 2) or the right edge goes before a neighbor lane's or the left
  edge, then the one with more drives behind it. For the drawn map only: the car matches what is seen from its side (roadmap.py)."""
  out = [m for m in merged if m[0] == 'path']
  for kind in ('line', 'edge'):
    items = [m for m in merged if m[0] == kind and len(m[3]) >= 2]
    if not items:
      continue
    P = np.concatenate([m[3] for m in items])
    T = np.concatenate([np.gradient(m[3], axis=0) for m in items])
    T /= np.maximum(np.hypot(*T.T), 1e-9)[:, None]
    own = np.concatenate([np.full(len(m[3]), (m[1] in (1, 2)) if kind == 'line' else m[1] == 1, dtype=float) for m in items])
    num = np.concatenate([np.full(len(m[3]), m[2], dtype=float) for m in items])
    rank = own * 1e6 + num * 1e3 - np.concatenate([np.full(len(m[3]), k) for k, m in enumerate(items)]) * 1e-3
    d, j = cKDTree(P).query(P, k=12, distance_upper_bound=math.hypot(TWICE_M[kind], FUSE_SPACING))
    ok = np.isfinite(d)
    j = np.where(ok, j, 0)
    dq = P[j] - P[:, None]
    ok &= np.einsum('ikj,ij->ik', T[j], T) < -0.94
    ok &= np.abs(np.einsum('ikj,ij->ik', dq, T)) <= 0.6 * FUSE_SPACING
    ok &= np.abs(dq[:, :, 0] * T[:, None, 1] - dq[:, :, 1] * T[:, None, 0]) < TWICE_M[kind]
    worse = (ok & (rank[j] > rank[:, None])).any(1)
    at = 0
    for m in items:
      keep = ~worse[at:at + len(m[3])]
      at += len(m[3])
      cut = np.flatnonzero(np.diff(np.r_[0, keep.astype(int), 0]))
      out += [(m[0], m[1], m[2], m[3][a:b]) for a, b in zip(cut[::2], cut[1::2], strict=True) if b - a >= MIN_POINTS]
  return out


def features(merged: list[tuple[str, int, int, np.ndarray]], to_latlon, looks: list[dict] | None = None) -> list[dict]:
  """merge() as JSON-ready features ({'k', 'i', 'n', 'p'}), split where a piece jumps (split_runs). looks: more for each (linetypes.py)."""
  out = []
  for (kind, index, n, pts), look in zip(merged, looks or [{}] * len(merged), strict=True):
    for run in split_runs(pts):
      lat, lon = to_latlon(run[:, 0], run[:, 1])
      f = {'k': kind, 'i': index, 'p': np.round(np.c_[lat, lon], DECIMALS).tolist()}
      if kind != 'path':
        f['n'] = n
      out.append(f | look)
  return out
