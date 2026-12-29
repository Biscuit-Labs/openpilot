#!/usr/bin/env python3
"""Align drives against the merged map (roadmap.py) instead of against the map's drives.

  mapmatch.py <drive dir> ... --map <roads.npz> [--holdout] [--dry-run]

Each dir needs lane_map_inputs.npz and trajectory.npz; the result is written to alignment.npz in each, in the same
form as align.py's (a correction field with knots every align.KNOT metres), so export.py and merge.py read it as they
read align.py's. roads_<epsg>.npz is written by export.py next to the tiles (cloud/build.py: <work>/map).

A drive costs one pass over the map rather than one over every drive behind it (align.py --onto), and it is matched
against lines that several drives agree on. Its correction is solved by align.solve, with the map as a fixed drive
whose correction is zero. Measurements, re-made with the current correction on every pass:

  lane   every SAMPLE metres, the drive's lane lines (x = 0) against the map's lines at the matched station. Lines
         repeat every lane, so shifts are decided per LAT_WINDOW of the drive: the shift that puts the window's lines
         and road edges on the map's must be clearly better than any other more than LAT_EXCLUDE away. On the first
         pass the search spans the GPS error (LAT_SEARCH); after it, only LAT_SEARCH_ALIGNED around the alignment.
         Each sample in a decided window then gives its own shift: its lines' median distance to the map's.
  edge   the drive's road edges against the map's, in decided windows.
  along  the drive's grade and curvature over ALONG_WINDOW against the map's road axis, shifted along the road,
         as align.py does between drives (the same sharpness and agreement tests).

From the second pass on, a measurement far from the current alignment (align.GATE_*) is dropped.
"""
import argparse
import os
import time

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree

from openpilot.starpilot.lane_map.geometry import project
from openpilot.tools.lane_map import align
from openpilot.tools.lane_map.align import (ALONG_AGREE, ALONG_INFORM, ALONG_MAX, ALONG_SHARP, ALONG_STEP, ALONG_WINDOW,
                                            EDGE_MAX_STD, GATE_ALONG, GATE_EDGE, GATE_LANE, HOLDOUT_BLOCK, ITERATIONS,
                                            MATCH_DIST, SAMPLE, SIG_ALONG, SIG_EDGE, SIG_LANE, Measurements, thin)
from openpilot.tools.lane_map.lanes import MIN_LINE_PROB, MIN_SPEED
from openpilot.tools.lane_map.merge import _near, make_heading_tree
from openpilot.tools.lane_map.odometry import Trajectory
from openpilot.tools.lane_map import roadmap

LAT_WINDOW = 200.0        # m of the drive deciding one lateral shift
LAT_SEARCH = 12.0         # m, first pass: GPS disagreement between days reaches ~8 m (align.py's corrections)
LAT_SEARCH_ALIGNED = 1.5  # m, later passes
LAT_STEP = 0.05           # m
LAT_EXCLUDE = 1.2         # m: another minimum further than this from the best competes with it
LAT_AMBIGUOUS = 0.5       # the best window cost must be below this fraction of the best competing one
LAT_MAX_COST = 2.0        # mean cost per term (in sigmas squared) above which a window matches nothing well
LINE_CAP = 0.9            # m, a line further than this from any of the map's counts as this far
EDGE_CAP = 3.0            # m
MIN_TERMS = 10            # lines and edges in a window for it to decide
NEAR_SIGMA = 1.5          # m, a drive's GPS error where no other window says what it is
NEAR_DRIFT = 5.0          # m/km, how that changes from a window that does say
NEAR_COST = 0.5           # on top of the best shift's cost: up to here another one, a lane over, may be it as well
TERM_LENGTH = 50.0        # m of road worth one reading of each line and edge
LINE_TOL = 0.5            # m: a line within this of a map line (at the window's shift) gives a sample's shift
FOLLOW = 25.0             # m: in an along-road window the drive must stay on one road, this close to its stations
CURV_SIGMA = 20.0         # m, the drive's curvature smoothed to the map's (roadmap: 5 bins of 4 m)
GRADE_SIGMA = 12.0        # m


class MapDrive:
  """The map as align.solve's fixed drive: its correction is zero everywhere."""
  fixed = True
  name = 'map'

  @staticmethod
  def offset(s):
    return np.zeros((np.size(s), 2))


class MapIndex:
  def __init__(self, roads: list[roadmap.Road]):
    self.roads = roads
    if not roads:
      self.rid = np.zeros(0, dtype=int)
      self.ns = np.zeros(0)
      self.psi = np.zeros(0)
      self.tree = None
      return
    self.rid = np.concatenate([np.full(len(r.ref.s), k) for k, r in enumerate(roads)])
    self.ns = np.concatenate([r.ref.s for r in roads])
    self.psi = np.concatenate([r.ref.psi for r in roads])
    self.tree = make_heading_tree(np.concatenate([np.c_[r.ref.x, r.ref.y] for r in roads]), self.psi)

  def locate(self, pts: np.ndarray, psi: np.ndarray, radius: float = MATCH_DIST):
    """(road, station, lateral) of points travelling psi, on the nearest road facing their way; road -1 for none."""
    road = np.full(len(pts), -1)
    st, lat = np.full(len(pts), np.nan), np.full(len(pts), np.nan)
    if len(pts) == 0 or self.tree is None:
      return road, st, lat
    node = _near(self.tree, self.psi, pts, psi, radius)
    has = np.flatnonzero(node >= 0)
    for k in np.unique(self.rid[node[has]]):
      sel = has[self.rid[node[has]] == k]
      ref = self.roads[k].ref
      s_, l_ = project(ref, pts[sel, 0], pts[sel, 1], self.ns[node[sel]])
      ok = (s_ >= ref.s[0]) & (s_ <= ref.s[-1]) & (np.abs(l_) < radius) & (ref.stretch(s_) == ref.stretch(self.ns[node[sel]]))
      road[sel[ok]], st[sel[ok]], lat[sel[ok]] = k, s_[ok], l_[ok]
    return road, st, lat


def speed(o) -> np.ndarray:
  return np.gradient(o.s) / np.maximum(np.gradient(o.t), 1e-3)


def window_cost(OL, ML, OE, ME, shifts):
  """Mean cost per term of each shift for a window: (cost, terms). OL (S, 4) the drive's lines, ML (S, L) the map's,
  OE / ME (S, 2) edges, all lateral from the reference, NaN unseen."""
  cost = np.zeros(len(shifts))
  terms = 0
  has_map = np.isfinite(ML).any(1)
  for i in np.flatnonzero(has_map):
    ol, ml = OL[i][np.isfinite(OL[i])], ML[i][np.isfinite(ML[i])]
    if len(ol):
      d = np.abs(ol[:, None, None] + shifts[None, None, :] - ml[None, :, None]).min(1)  # (lines, shifts)
      cost += (np.minimum(d, LINE_CAP) ** 2).sum(0) / SIG_LANE ** 2
      terms += len(ol)
  both = np.isfinite(OE) & np.isfinite(ME)
  for i, side in zip(*np.nonzero(both), strict=True):
    d = np.abs(OE[i, side] + shifts - ME[i, side])
    cost += np.minimum(d, EDGE_CAP) ** 2 / SIG_EDGE ** 2
    terms += 1
  return (cost / max(terms, 1)), terms


def decide(cost: np.ndarray, shifts: np.ndarray) -> float | None:
  """The window's shift, or None where it is ambiguous, poor or at the end of the search."""
  k = int(np.argmin(cost))
  if not 0 < k < len(cost) - 1 or cost[k] > LAT_MAX_COST:
    return None
  far = np.abs(shifts - shifts[k]) > LAT_EXCLUDE
  if far.any() and cost[k] > LAT_AMBIGUOUS * cost[far].min():
    return None
  e0, e1, e2 = cost[k - 1:k + 2]
  frac = 0.5 * (e0 - e2) / (e0 - 2 * e1 + e2) if e0 - 2 * e1 + e2 > 0 else 0.0
  return float(shifts[k] + frac * LAT_STEP)


def likeliest(cost: np.ndarray, shifts: np.ndarray, terms: int, prior: list[tuple[float, float]]) -> float | None:
  """The shift of a window whose lines fit in more than one lane: the likeliest by the GPS and by the windows near it that are sure.

  Without one the drive would stay up to half a lane beside the map's lines. prior: (shift, sigma) of each."""
  low = np.flatnonzero((cost[1:-1] <= cost[:-2]) & (cost[1:-1] <= cost[2:])) + 1
  low = low[cost[low] <= min(cost.min() + NEAR_COST, LAT_MAX_COST)]
  if not len(low):
    return None
  score = cost[low] * terms * SAMPLE / TERM_LENGTH + sum(((shifts[low] - at) / sig) ** 2 for at, sig in prior)
  return float(shifts[low[int(np.argmin(score))]])


def lateral(D: align.Drive, mi: MapIndex, m: Measurements, holdout, aligned: bool, gate: bool, stats: dict):
  o = D.obs
  seen_line = (o.line_probs > MIN_LINE_PROB) & np.isfinite(o.lines)
  seen_edge = (o.edge_stds < EDGE_MAX_STD) & np.isfinite(o.edges)
  idx = thin(o.s, np.flatnonzero((speed(o) > MIN_SPEED) & (seen_line.any(1) | seen_edge.any(1))), SAMPLE)
  cur_off = D.offset(o.s[idx])
  road, st, lat = mi.locate(o.car_xy[idx] + cur_off, o.psi[idx])
  keep = road >= 0
  idx, cur_off, road, st, lat = idx[keep], cur_off[keep], road[keep], st[keep], lat[keep]
  if len(idx) == 0:
    return
  n = len(idx)
  u = np.zeros((n, 2))
  ML = np.full((n, roadmap.MAX_LINES), np.nan)
  ME = np.full((n, 2), np.nan)
  cosa = np.ones(n)
  for k in np.unique(road):
    sel = road == k
    r = mi.roads[k]
    b = r.at(st[sel])
    _, _, qp = r.ref.at(st[sel])
    u[sel] = np.c_[np.sin(qp), -np.cos(qp)]
    cosa[sel] = np.cos(o.psi[idx[sel]] - qp)
    ML[sel] = r.line_y[b] + r.c[b][:, None]
    ME[sel] = r.edge_y[b] + r.c[b][:, None]
  OL = np.where(seen_line[idx], lat[:, None] + o.lines[idx] * cosa[:, None], np.nan)
  OE = np.where(seen_edge[idx], lat[:, None] + o.edges[idx] * cosa[:, None], np.nan)
  cur = (cur_off * u).sum(1)
  hold = np.zeros(n, dtype=bool) if holdout is None else holdout(o.s[idx])

  search = LAT_SEARCH_ALIGNED if aligned else LAT_SEARCH
  shifts = np.arange(-search, search + LAT_STEP / 2, LAT_STEP)
  # split windows by road ID, distance block, AND sharp heading changes (> 30 deg) so perpendicular roads never mix
  psi_w = np.unwrap(o.psi[idx])
  turn_break = np.zeros(n, dtype=int)
  if n > 1:
    turn_break[1:] = np.cumsum((np.diff(road) != 0) | (np.abs(np.arctan2(np.sin(np.diff(o.psi[idx])), np.cos(np.diff(o.psi[idx])))) > np.radians(30)))
  win = list(zip(road.tolist(), turn_break.tolist(), np.floor(o.s[idx] / LAT_WINDOW).astype(int).tolist(), strict=True))
  by_win: dict[tuple, list[int]] = {}
  for pos, wk in enumerate(win):
    if not hold[pos]:
      by_win.setdefault(wk, []).append(pos)
  lane_rows, edge_rows = [], []
  found = []                             # (samples, cost by shift, terms, shift or None)
  for positions in by_win.values():
    sw = np.array(positions, dtype=int)
    # further split if cumulative heading change inside the window exceeds 30 deg
    if len(sw) > 1 and np.ptp(psi_w[sw]) > np.radians(30):
      continue
    cost, terms = window_cost(OL[sw], ML[sw], OE[sw], ME[sw], shifts)
    if terms < MIN_TERMS:
      continue
    found.append((sw, cost, terms, decide(cost, shifts)))
    stats['windows'] = stats.get('windows', 0) + 1
  sure = np.array([(np.mean(o.s[idx[sw]]), delta) for sw, _, _, delta in found if delta is not None]).reshape(-1, 2)
  for sw, cost, terms, delta in found:
    if delta is None:
      stats['ambiguous'] = stats.get('ambiguous', 0) + 1
      if aligned:
        continue
      far = np.abs(sure[:, 0] - np.mean(o.s[idx[sw]])) / 1000
      near = np.argsort(far)[:2]
      delta = likeliest(cost, shifts, terms, [(sure[k, 1], 0.5 + NEAR_DRIFT * far[k]) for k in near if far[k] < 1.0] or [(0.0, NEAR_SIGMA)])
      if delta is None:
        continue
      stats['likeliest'] = stats.get('likeliest', 0) + 1
    # ramp rejection: drop windows where matched lateral offset drifts too fast relative to the road
    win_par = align.parallel_roads(o.s[idx[sw]], np.full(len(sw), delta))
    for i, is_par in zip(sw, win_par, strict=True):
      if not is_par:
        continue
      ol = OL[i][np.isfinite(OL[i])] + delta
      ml = ML[i][np.isfinite(ML[i])]
      if len(ol) and len(ml):
        r = ml[np.argmin(np.abs(ol[:, None] - ml[None, :]), 1)] - ol
        r = r[np.abs(r) < LINE_TOL]
        if len(r):
          lane_rows.append((i, delta + float(np.median(r))))
      for side in (0, 1):
        if np.isfinite(OE[i, side]) and np.isfinite(ME[i, side]):
          r = ME[i, side] - (OE[i, side] + delta)
          if abs(r) < EDGE_CAP:
            edge_rows.append((i, delta + r))
  for kind, rows, sig, gate_m in (('lane', lane_rows, SIG_LANE, GATE_LANE), ('edge', edge_rows, SIG_EDGE, GATE_EDGE)):
    if not rows:
      continue
    i, d = np.array([r[0] for r in rows]), np.array([r[1] for r in rows])
    ok = align.parallel_roads(o.s[idx[i]], d)
    if aligned and gate:
      ok &= np.abs(d) <= gate_m
    i, d = i[ok], d[ok]
    if len(i):
      m.add(kind, 0, st[i], 1, o.s[idx[i]], u[i], cur[i] + d, sig)


def _nan_gaussian(arr: np.ndarray, sigma: float) -> np.ndarray:
  """Normalized Gaussian smoothing that ignores NaNs instead of smearing them across +-4*sigma."""
  ok = np.isfinite(arr)
  if not ok.any():
    return np.full_like(arr, np.nan)
  num = gaussian_filter1d(np.where(ok, arr, 0.0), sigma, mode='nearest')
  den = gaussian_filter1d(ok.astype(float), sigma, mode='nearest')
  return np.where(ok & (den > 0.25), num / np.maximum(den, 1e-9), np.nan)


def along(D: align.Drive, mi: MapIndex, m: Measurements, holdout, aligned: bool, gate: bool, stats: dict):
  p = D.prof
  xy = p['xy'] + D.offset(p['s'])
  curv = _nan_gaussian(p['curv'], 8.0)   # avoid over-smoothing bends (align.road_profiles already smoothed 15 m)
  slope = _nan_gaussian(p['slope'], GRADE_SIGMA)
  half = ALONG_WINDOW // 2
  shifts = np.arange(-ALONG_MAX, ALONG_MAX + 1)
  probe = np.arange(0, ALONG_WINDOW, 10)
  for c in range(0, len(p['s']) - ALONG_WINDOW, ALONG_STEP):
    w = np.arange(c, c + ALONG_WINDOW)
    cb = c + half
    if holdout is not None and holdout(p['s'][cb:cb + 1])[0]:
      continue
    road, st, _ = mi.locate(xy[c + probe], p['psi'][c + probe])
    k = road[probe == half][0] if (probe == half).any() else road[len(probe) // 2]
    if k < 0 or (road != k).any():
      continue
    st0 = float(st[probe == half][0])
    if np.abs(st - (st0 + probe - half)).max() > FOLLOW:
      continue  # the drive leaves or joins the road within the window
    r = mi.roads[k]
    stations = st0 + (w - cb)[None, :] + shifts[:, None]   # (shift, window)
    inside = (stations.min(1) >= r.st[0]) & (stations.max(1) <= r.st[-1])
    if inside.sum() < ALONG_MAX:
      continue
    cost, weight, locks = np.zeros(len(shifts)), 0.0, {}
    for kind, bv, map_v in (('grade', slope[w], r.grade), ('curv', curv[w], r.curv)):
      if np.isnan(bv).any():
        continue
      av = np.interp(stations, r.st, map_v)
      if not np.isfinite(av).all():
        continue
      if kind == 'grade':  # the window's mean grade is GPS altitude; only its shape is matched
        bv, av = bv - bv.mean(), av - av.mean(1, keepdims=True)
      errs = np.where(inside, np.mean((bv[None, :] - av) ** 2, axis=1), np.inf)
      fin = np.isfinite(errs)
      med = float(np.median(errs[fin]))
      if not fin.any() or med <= 1e-12:
        continue  # flat: nothing to match
      norm = errs / med
      kk = int(np.argmin(norm))
      if norm[kk] <= ALONG_SHARP and 0 < kk < len(shifts) - 1:
        locks[kind] = shifts[kk]
      if norm[kk] > ALONG_INFORM:
        continue
      contrast = 1.0 - norm[kk]
      cost = cost + contrast * norm
      weight += contrast
    if weight == 0:
      continue
    if len(locks) == 2 and abs(locks['grade'] - locks['curv']) > ALONG_AGREE:
      stats['disagree'] = stats.get('disagree', 0) + 1
      continue
    cost = cost / weight
    fin = np.isfinite(cost)
    kk = int(np.argmin(cost))
    if not 0 < kk < len(cost) - 1 or cost[kk] / np.median(cost[fin]) > ALONG_SHARP:
      continue
    e0, e1, e2 = cost[kk - 1:kk + 2]
    frac = 0.5 * (e0 - e2) / (e0 - 2 * e1 + e2) if np.isfinite(e0 + e2) and e0 - 2 * e1 + e2 > 0 else 0.0
    sa = st0 + shifts[kk] + frac
    if not r.ref.s[0] <= sa <= r.ref.s[-1]:
      continue
    qx, qy, qp = r.ref.at(sa)
    t = np.array([np.cos(qp), np.sin(qp)])
    value = float(t @ (np.array([qx, qy]) - p['xy'][cb]))
    if aligned and gate and abs(t @ D.offset(p['s'][cb:cb + 1])[0] - value) > GATE_ALONG:
      stats['gated'] = stats.get('gated', 0) + 1
      continue
    m.add('along', 0, [sa], 1, [p['s'][cb]], [t], [value], SIG_ALONG)


def measure(D: align.Drive, mi: MapIndex, holdout=None, aligned: bool = False, gate: bool = True):
  m, stats = Measurements(), {}
  lateral(D, mi, m, holdout, aligned, gate, stats)
  along(D, mi, m, holdout, aligned, gate, stats)
  return m, stats


def match(D: align.Drive, roads: list[roadmap.Road], holdout=None, iters: int = ITERATIONS, mi: MapIndex | None = None):
  """Solves D's correction against the map in place. Returns the last pass's measurements and counts."""
  mi = MapIndex(roads) if mi is None else mi
  m, stats = Measurements(), {}
  for it in range(iters):
    m, stats = measure(D, mi, holdout, aligned=it > 0)
    if not m.value:
      break
    align.solve([MapDrive(), D], m)
  return m, stats


def residuals(D: align.Drive, m: Measurements):
  kind, _, _, _, sb, u, value, _, _ = m.arrays()
  return kind, (D.offset(sb) * u).sum(1) - value, sb


def summarize(title: str, D: align.Drive, m: Measurements):
  kind, res, _ = residuals(D, m)
  print(f'  {title}')
  for k in ('lane', 'edge', 'along'):
    r = np.abs(res[kind == k])
    if len(r):
      print(f'    {k:5s} {len(r):5d}  |res| median {np.median(r):5.2f} m, p90 {np.percentile(r, 90):5.2f} m')


def main():
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('drives', nargs='+')
  p.add_argument('--map', required=True, help='roads_<epsg>.npz, written by export.py next to the tiles')
  p.add_argument('--holdout', action='store_true',
                 help=f'solve without every other {HOLDOUT_BLOCK:.0f} m block of the drive, then score those blocks')
  p.add_argument('--dry-run', action='store_true', help='do not write alignment.npz')
  args = p.parse_args()
  roads, epsg = roadmap.load(args.map)
  mi = MapIndex(roads)
  hold = (lambda s: (np.floor(np.asarray(s) / HOLDOUT_BLOCK) % 2) == 1) if args.holdout else None
  for path in args.drives:
    t0 = time.monotonic()
    D = align.Drive.load(path)
    if Trajectory.load(os.path.join(path, 'trajectory.npz')).epsg != epsg:
      print(f'{D.name}: another UTM zone than the map; skipped')
      continue
    m0, _ = measure(D, mi)
    summarize('before (GPS only), first-pass measurements:', D, m0)
    m, stats = match(D, roads, hold, mi=mi)
    d = np.hypot(*D.dxy.T)
    print(f'{D.name}: {time.monotonic() - t0:.0f} s, lateral windows {stats.get("windows", 0)} ' +
          f'({stats.get("ambiguous", 0)} undecided), along-road windows dropped: {stats.get("disagree", 0)} disagreeing, ' +
          f'{stats.get("gated", 0)} gated; correction |d| median {np.median(d):.2f} m, max {d.max():.2f} m')
    summarize('after, first-pass measurements:', D, m0)
    summarize('after, last-pass measurements:', D, m)
    if hold is not None:
      mh, _ = measure(D, mi, None, aligned=False)  # wide search, ungated: held-out blocks are not steered
      kind, res, sb = residuals(D, mh)
      held = hold(sb)
      print('    held-out blocks:')
      for k in ('lane', 'edge', 'along'):
        r = np.abs(res[(kind == k) & held])
        false = r > GATE_ALONG if k == 'along' else np.zeros(len(r), dtype=bool)
        if (~false).any():
          print(f'    {k:5s} {(~false).sum():5d}  |res| median {np.median(r[~false]):5.2f} m, ' +
                f'p90 {np.percentile(r[~false], 90):5.2f} m' + (f', {false.sum()} false locks' if false.any() else ''))
    elif not args.dry_run:
      D.save()


if __name__ == '__main__':
  main()
