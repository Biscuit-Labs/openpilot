#!/usr/bin/env python3
"""How two drives of the same road disagree, once each is reduced to odometry and lanes.

  compare.py <drive A dir> <drive B dir> [-o compare.png]

Each dir needs lane_map_inputs.npz (extract.py) and trajectory.npz (odometry.py). Over stretches both drove in the
same direction it reports and plots, against A's distance:
  lateral       B's ego lane center to the right of A's, raw and with each drive's own lane changes removed, and the
                same for the road edges (no lane ambiguity there). Edges tracking the lane-center curve means the
                residual is position error between the drives, not road; the gap between them is whole lanes.
  longitudinal  the along-road shift that best matches B's road grade (pitch less acceleration squat) and curvature
                to A's in 500 m windows, against where GPS put B.
"""
import argparse

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.ndimage import median_filter
from scipy.spatial import cKDTree

from openpilot.tools.lane_map.align import road_profiles
from openpilot.tools.lane_map.lanes import observe, LaneObservations
from openpilot.tools.lane_map.odometry import Trajectory

WINDOW = 500   # m
STEP = 250     # m
MAX_SHIFT = 60  # m


def load(path):
  d = np.load(f'{path}/lane_map_inputs.npz')
  tr = Trajectory.load(f'{path}/trajectory.npz')
  return d, tr, observe(d, tr)


def edge_xy(o: LaneObservations, i, k):
  rv = np.c_[np.sin(o.psi[i]), -np.cos(o.psi[i])]
  return o.car_xy[i] + o.edges[i, k][:, None] * rv


def profiles(d, tr: Trajectory):
  """Grade and curvature at 1 m spacing along the drive (NaN across data gaps)."""
  p = road_profiles(d, tr)
  return p['s'], p['xy'][:, 0], p['xy'][:, 1], p['psi'], p['grade'], p['curv']


def best_shift(a, b, w, base):
  errs = np.full(2 * MAX_SHIFT + 1, np.inf)
  for k, sh in enumerate(range(-MAX_SHIFT, MAX_SHIFT + 1)):
    ia = w + base + sh
    if ia.min() >= 0 and ia.max() < len(a):
      e = np.mean((b[w] - a[ia]) ** 2)
      errs[k] = e if np.isfinite(e) else np.inf
  finite = errs[np.isfinite(errs)]
  if len(finite) == 0:
    return 0, np.inf
  k = int(np.argmin(errs))
  return k - MAX_SHIFT, errs[k] / np.median(finite)


def main():
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('a')
  p.add_argument('b')
  p.add_argument('-o', '--out', default='compare.png')
  args = p.parse_args()
  dA, tA, A = load(args.a)
  dB, tB, B = load(args.b)

  # lateral
  ia, ib = np.flatnonzero(A.group >= 0), np.flatnonzero(B.group >= 0)
  dist, j = cKDTree(A.center_xy[ia]).query(B.center_xy[ib])
  ja = ia[j]
  same = (dist < 15) & (np.cos(B.lane_psi[ib] - A.lane_psi[ja]) > 0.95)
  ja, jb = ja[same], ib[same]
  fig, ax = plt.subplots(3, 1, figsize=(16, 13))
  if len(ja):
    lat = ((B.center_xy[jb] - A.center_xy[ja]) * A.rvec[ja]).sum(1)
    w = 0.5 * (A.width[ja] + B.width[jb])
    corr = lat - w * (B.lane_rel[jb] - A.lane_rel[ja])
    ax[0].plot(A.s[ja] / 1000, lat, '.', c='0.7', ms=1, label='raw')
    print('lateral, per pair of lane groups (A group, B group):')
    for ga, gb in sorted(set(zip(A.group[ja], B.group[jb], strict=True))):
      m = (A.group[ja] == ga) & (B.group[jb] == gb)
      if m.sum() < 100:
        continue
      order = np.argsort(A.s[ja][m])
      sA = A.s[ja][m][order]
      line, = ax[0].plot(sA / 1000, corr[m][order], '.', ms=1.5, label=f'A{ga}/B{gb} lane changes removed')
      lanes = []
      for k, mk in ((0, 'x'), (1, '+')):
        e = ((edge_xy(B, jb, k) - edge_xy(A, ja, k)) * A.rvec[ja]).sum(1)[m][order]
        ok = (A.edge_stds[ja, k][m][order] < 1.0) & (B.edge_stds[jb, k][m][order] < 1.0)
        if ok.sum() < 300:
          continue
        ef = median_filter(e[ok], 301)
        ax[0].plot(sA[ok][::20] / 1000, ef[::20], mk, ms=3, c=line.get_color())
        lanes.append(np.median((corr[m][order][ok] - ef) / np.median(w[m])))
      print(f'  A{ga}/B{gb}: {m.sum()} frames over {(sA[-1] - sA[0]) / 1000:.1f} km, offset median {np.median(corr[m]):+.2f} m ' +
            f'(p10..p90 {np.percentile(corr[m], 10):+.2f}..{np.percentile(corr[m], 90):+.2f}); ' +
            f'lane-center minus edges, lanes: {", ".join(f"{x:+.2f}" for x in lanes) or "no edges"}')
  ax[0].set_ylabel('B right of A (m)')
  ax[0].set_xlabel("A distance (km); dots lane centers, x/+ left/right road edges")
  ax[0].legend(markerscale=6, fontsize=8)
  ax[0].grid()

  # longitudinal
  sA_, xA, yA, pA, gA, kA = profiles(dA, tA)
  sB_, xB, yB, pB, gB, kB = profiles(dB, tB)
  d1, j1 = cKDTree(np.c_[xA, yA]).query(np.c_[xB, yB])
  same1 = (d1 < 20) & (np.cos(pB - pA[j1]) > 0.9)
  rows = []
  for c in range(0, len(sB_) - WINDOW, STEP):
    w = np.arange(c, c + WINDOW)
    if same1[w].mean() < 0.95:
      continue
    base = j1[w[0]] - w[0]
    gs, gq = best_shift(gA, gB, w, base)
    cs, cq = best_shift(kA, kB, w, base)
    rows.append((sA_[j1[w[0]]] / 1000, gs, gq, cs, cq))
  if rows:
    r = np.array(rows)
    sharp_g, sharp_c = r[:, 2] < 0.3, r[:, 4] < 0.3
    ax[1].plot(r[sharp_g, 0], r[sharp_g, 1], 'o', label='grade (sharp)')
    ax[1].plot(r[~sharp_g, 0], r[~sharp_g, 1], 'o', mfc='none', c='C0', label='grade (weak)')
    ax[1].plot(r[sharp_c, 0], r[sharp_c, 3], 's', c='C1', label='curvature (sharp)')
    ax[1].plot(r[~sharp_c, 0], r[~sharp_c, 3], 's', mfc='none', c='C1', label='curvature (weak)')
    print(f'longitudinal: {len(r)} windows; sharp grade {sharp_g.sum()}, median shift {np.median(r[sharp_g, 1]):+.0f} m, ' +
          f'p10..p90 {np.percentile(r[sharp_g, 1], 10):+.0f}..{np.percentile(r[sharp_g, 1], 90):+.0f}; ' +
          f'sharp curvature {sharp_c.sum()}')
  ax[1].set_ylabel('B ahead of where GPS put it (m)')
  ax[1].set_xlabel('A distance (km)')
  ax[1].legend()
  ax[1].grid()

  for o, n in ((A, 'A'), (B, 'B')):
    ax[2].plot(o.center_xy[o.valid, 0], o.center_xy[o.valid, 1], '.', ms=0.5, label=n)
  ax[2].set_aspect('equal')
  ax[2].legend(markerscale=10)
  plt.tight_layout()
  plt.savefig(args.out, dpi=70)
  print(args.out)


if __name__ == '__main__':
  main()
