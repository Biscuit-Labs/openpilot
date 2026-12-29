#!/usr/bin/env python3
"""One drive's trajectory from wheel speed and yaw rate, held to GPS only on the long scale.

The 1 Hz GPS is good for where the drive is to a few metres but jumps and lags; wheel speed and the calibrated VSA
yaw are smooth and locally accurate but drift. Two sparse least-squares solves on a 10 Hz node grid combine them:

  heading   psi[k+1] - psi[k] = (1 + yaw_scale) * dpsi_yaw[k] + yaw_bias * dt     (tight: process noise Q_PSI)
            psi(t_gps - lag)  = GPS bearing, when moving                         (loose, robust)
  position  p[k+1] - p[k]     = (1 + speed_scale) * v dt [cos psi, sin psi]      (tight: Q_POS)
            p(t_gps - GPS_POS_LAG) = GPS position                                (loose, robust)
            with a correction to psi solved alongside (same process noise and bearings), so that GPS positions
            also steer the heading

p is the device: its camera sees the lane lines and its antenna takes the fixes. Wheel speed and yaw describe the rear
axle, which the device is LEVER ahead of, so while the car turns the device also moves sideways (geometry.side_step).

Headings are ENU (radians counter-clockwise from east); positions are metres in the UTM zone of the drive's first
fix, so drives in the same area share a frame without the distortion of a flat-earth projection.
"""
import argparse
import math
from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
from scipy.linalg import solveh_banded
from scipy.sparse.linalg import spsolve
from pyproj import Proj, Transformer

from openpilot.starpilot.lane_map.geometry import GPS_POS_LAG, ground_speed, side_step

DT = 0.1                 # s, node spacing
MIN_GPS_SPEED = 4.0      # m/s, below which GPS bearing is ignored
Q_PSI = 0.0015           # rad / sqrt(s), heading random walk not explained by yaw rate
Q_POS = 0.05             # m / sqrt(s), position random walk not explained by wheel speed and heading
GPS_POS_SIGMA = 3.0      # m
GPS_BEARING_SIGMA = math.radians(2.0)
MAX_CS_GAP = 0.25        # s, a longer hole in carState is a data gap (truncated rlog segments lose up to ~20 s)
GAP_PSI_SIGMA = 0.5      # rad per step across a gap: effectively unconstrained
GAP_POS_SIGMA = 10.0     # m per step across a gap
HUBER_K = 2.0            # residuals beyond this many sigmas are down-weighted
LAG_SEARCH = np.arange(-1.0, 1.51, 0.1)  # s, GPS bearing time behind logMonoTime


def utm_transformer(lat: float, lon: float) -> tuple[Transformer, int]:
  zone = min(60, max(1, int((lon + 180.0) // 6) + 1))
  epsg = (32600 if lat >= 0 else 32700) + zone
  return Transformer.from_crs('EPSG:4326', f'EPSG:{epsg}', always_xy=True), epsg


def utm_convergence(lat, lon, epsg: int) -> np.ndarray | float:
  """UTM meridian convergence gamma (radians): angle of UTM grid north east of true north.

  A true-north azimuth az_true corresponds to grid azimuth az_grid = az_true - gamma, so ENU math heading
  (counter-clockwise from east) is h_grid = (90 - az_true) + gamma.
  """
  proj = Proj(f'EPSG:{epsg}')
  factors = proj.get_factors(lon, lat)
  return np.radians(factors.meridian_convergence)


MODEL = 4   # of the car's motion, kept with every trajectory: 2 has the device LEVER ahead of the rear axle and tires that grow,
            # 3 GPS 0.62 s late and not 0.65, 4 UTM meridian convergence + true Huber IRLS + gap-safe yaw integration + hacc weighting.
            # Trajectories of different models do not line up in turns; cloud/build.py rebuilds the older ones


@dataclass
class Trajectory:
  t: np.ndarray        # s, node times
  x: np.ndarray        # m, UTM easting
  y: np.ndarray        # m, UTM northing
  psi: np.ndarray      # rad, ENU heading
  v: np.ndarray        # m/s, scaled wheel speed
  s: np.ndarray        # m, distance travelled
  yaw_rate: np.ndarray  # rad/s, corrected
  epsg: int
  gps_lag: float
  yaw_bias: float
  yaw_scale: float
  speed_scale: float
  gps_pos_rms: float
  gps_bearing_rms_deg: float
  gap: np.ndarray      # bool per node: no carState between this node and the next

  def save(self, path: str):
    np.savez_compressed(path, model=MODEL, **{k: getattr(self, k) for k in self.__dataclass_fields__})

  @classmethod
  def load(cls, path: str) -> 'Trajectory':
    d = np.load(path)
    return cls(**{k: (d[k].item() if d[k].ndim == 0 else d[k]) for k in cls.__dataclass_fields__})


def interp_weights(t_nodes: np.ndarray, t: np.ndarray):
  """Rows, columns and weights expressing values at times t as linear interpolations between nodes."""
  i = np.clip(np.searchsorted(t_nodes, t) - 1, 0, len(t_nodes) - 2)
  f = np.clip((t - t_nodes[i]) / (t_nodes[i + 1] - t_nodes[i]), 0.0, 1.0)
  return i, f


def huber_weights(r: np.ndarray, sigma: float | np.ndarray) -> np.ndarray:
  """Linear IRLS row weights (sqrt of quadratic Huber weight) so weighted least squares minimizes the true Huber loss."""
  a = np.abs(r) / sigma
  return np.where(a <= HUBER_K, 1.0, np.sqrt(HUBER_K / np.maximum(a, 1e-9)))


def solve_weighted(rows: list, border: int) -> np.ndarray:
  """rows: list of (A block (sparse, m x n), b (m,), w (m,) = 1/sigma). The unknowns are ordered along the drive, so the
  normal matrix is banded but for the last `border` of them, which touch every row (scales and biases)."""
  A = sp.vstack([sp.diags(w) @ a for a, _, w in rows]).tocsr()
  b = np.concatenate([w * bb for _, bb, w in rows])
  return solve_bordered_banded((A.T @ A).tocsc(), A.T @ b, border)


def solve_bordered_banded(N, rhs: np.ndarray, border: int) -> np.ndarray:
  """Solve the symmetric positive definite N x = rhs where N is banded except its last `border` rows and columns.

  Banded Cholesky on the band and a Schur complement for the border. SuperLU did this before: in its natural order it
  segfaulted on a 43-minute drive (77k unknowns), and COLAMD ran for minutes without finishing on some drives."""
  n = N.shape[0] - border
  N = N.tocsr()
  B = N[:n, :n].tocoo()
  C = N[:n, n:].toarray()
  D = N[n:, n:].toarray()
  upper = B.row <= B.col
  u = int((B.col - B.row)[upper].max(initial=0))
  ab = np.zeros((u + 1, n))
  ab[u + B.row[upper] - B.col[upper], B.col[upper]] = B.data[upper]
  try:
    Z = solveh_banded(ab, np.c_[rhs[:n], C], check_finite=False)
    z1, Z2 = Z[:, 0], Z[:, 1:]
    xb = np.linalg.solve(D - C.T @ Z2, rhs[n:] - C.T @ z1)
    return np.r_[z1 - Z2 @ xb, xb]
  except np.linalg.LinAlgError:  # not positive definite (e.g. an unconstrained stretch): plain LU
    return spsolve(N.tocsc(), rhs)


def wrap(a):
  return (a + np.pi) % (2 * np.pi) - np.pi


def solve_heading(t, dpsi, gap, gt, gb, moving, lag, iters=4):
  n = len(t)
  m = n - 1
  # unknowns: psi[0..n-1], yaw_scale, yaw_bias
  nv = n + 2
  dt = np.diff(t)
  ar = np.arange(m)
  D = sp.csr_matrix((np.r_[-np.ones(m), np.ones(m), -dpsi, -dt],
                     (np.r_[ar, ar, ar, ar], np.r_[ar, ar + 1, np.full(m, n), np.full(m, n + 1)])), shape=(m, nv))
  w_proc = np.where(gap[:m], 1.0 / GAP_PSI_SIGMA, 1.0 / (Q_PSI * np.sqrt(dt)))
  prior = sp.csr_matrix(([1.0, 1.0], ([0, 1], [n, n + 1])), shape=(2, nv))  # weak priors on scale and bias

  tg = gt[moving] - lag
  keep = (tg > t[0]) & (tg < t[-1])
  tg, bear = tg[keep], gb[moving][keep]
  if len(tg) == 0:
    raise ValueError('no moving GPS bearings within trajectory time range')
  i, f = interp_weights(t, tg)
  k = len(tg)
  G = sp.csr_matrix((np.r_[1 - f, f], (np.r_[np.arange(k), np.arange(k)], np.r_[i, i + 1])), shape=(k, nv))

  # integrated heading, to unwrap the GPS bearing onto the same branch
  psi_int = np.r_[0, np.cumsum(dpsi)]
  psi0 = np.angle(np.mean(np.exp(1j * (bear - np.interp(tg, t, psi_int)))))
  target = np.interp(tg, t, psi_int) + psi0
  bear_u = target + wrap(bear - target)

  wg = np.full(k, 1.0 / GPS_BEARING_SIGMA)
  for _ in range(iters):
    sol = solve_weighted([(D, dpsi, w_proc), (G, bear_u, wg), (prior, np.zeros(2), np.array([1 / 0.05, 1 / 0.01]))], border=2)
    # re-unwrap against the current solution before computing residual and Huber weights
    pred = G @ sol
    bear_u = pred + wrap(bear_u - pred)
    r = pred - bear_u
    wg = huber_weights(r, GPS_BEARING_SIGMA) / GPS_BEARING_SIGMA
  r = wrap(G @ sol - bear_u)
  return sol[:n], sol[n], sol[n + 1], float(np.sqrt(np.median(r ** 2)))


def solve_position(t, v, psi, gap, gt, gx, gy, gb, moving, lag, dpsi_odo=None, pos_sigma=None, iters=4, passes=2):
  """Position, and a correction to the heading from solve_heading.

  The heading solve sees only GPS bearings. Right after a data gap a few of them fix the heading, and an error of 1 deg
  there, held by the tight position process, put a drive 20 m off its GPS for over a kilometre. So positions get a
  say in the heading too: a heading correction d with the heading's own process noise and bearing constraints is
  solved together with the positions, linearised around the current heading, and the solve is repeated around the
  corrected one."""
  n = len(t)
  m = n - 1
  dt = np.diff(t)
  ds = 0.5 * (v[1:] + v[:-1]) * dt
  ar = np.arange(m)
  # unknowns per node k: x at 3k, y at 3k + 1, d at 3k + 2; speed_scale last. Interleaved, the system is banded.
  nv = 3 * n + 1
  sc = 3 * n
  X, Y, Dk = 3 * np.arange(n), 3 * np.arange(n) + 1, 3 * np.arange(n) + 2
  w_proc = np.where(gap[:m], 1.0 / GAP_POS_SIGMA, 1.0 / (Q_POS * np.sqrt(dt)))
  w_dpsi = np.where(gap[:m], 1.0 / GAP_PSI_SIGMA, 1.0 / (Q_PSI * np.sqrt(dt)))
  Dd = sp.csr_matrix((np.r_[-np.ones(m), np.ones(m)], (np.r_[ar, ar], np.r_[Dk[ar], Dk[ar + 1]])), shape=(m, nv))

  tp = gt - GPS_POS_LAG
  keep = (tp > t[0]) & (tp < t[-1])
  px, py = gx[keep], gy[keep]
  if pos_sigma is None:
    sig_pos = np.full(len(px), GPS_POS_SIGMA)
  else:
    sig_pos = np.asarray(pos_sigma, dtype=np.float64)[keep]
  i, f = interp_weights(t, tp[keep])
  k = len(px)
  kr = np.r_[np.arange(k), np.arange(k)]
  Gx = sp.csr_matrix((np.r_[1 - f, f], (kr, np.r_[X[i], X[i + 1]])), shape=(k, nv))
  Gy = sp.csr_matrix((np.r_[1 - f, f], (kr, np.r_[Y[i], Y[i + 1]])), shape=(k, nv))
  tb = gt - lag
  mv = moving & (tb > t[0]) & (tb < t[-1])
  tb, bear = tb[mv], gb[mv]
  i, f = interp_weights(t, tb)
  kb = len(tb)
  kbr = np.r_[np.arange(kb), np.arange(kb)]
  Gb = sp.csr_matrix((np.r_[1 - f, f], (kbr, np.r_[Dk[i], Dk[i + 1]])), shape=(kb, nv))
  prior = sp.csr_matrix(([1.0], ([0], [sc])), shape=(1, nv))

  wx = 1.0 / sig_pos
  wb = np.full(kb, 1.0 / GPS_BEARING_SIGMA)
  cur_scale = 0.0
  for _ in range(passes):
    pm = 0.5 * (psi[1:] + psi[:-1])
    c, s = np.cos(pm), np.sin(pm)
    vs_mid = 0.5 * (v[1:] + v[:-1]) * (1.0 + cur_scale)
    side = np.where(gap[:m], 0.0, side_step(vs_mid, np.diff(psi)))  # m, the device's own step to the left
    # p[k+1] - p[k] = (1 + scale) ds [cos, sin](psi_mid + d_mid), to first order in scale and d
    rows6 = np.r_[ar, ar, ar, ar, ar]
    Dx = sp.csr_matrix((np.r_[-np.ones(m), np.ones(m), -ds * c, 0.5 * ds * s, 0.5 * ds * s],
                        (rows6, np.r_[X[ar], X[ar + 1], np.full(m, sc), Dk[ar], Dk[ar + 1]])), shape=(m, nv))
    Dy = sp.csr_matrix((np.r_[-np.ones(m), np.ones(m), -ds * s, -0.5 * ds * c, -0.5 * ds * c],
                        (rows6, np.r_[Y[ar], Y[ar + 1], np.full(m, sc), Dk[ar], Dk[ar + 1]])), shape=(m, nv))
    dpsi_rhs = np.zeros(m) if dpsi_odo is None else (dpsi_odo - np.diff(psi))
    bres = wrap(bear - np.interp(tb, t, psi))  # bearing minus the current heading
    for _ in range(iters):
      rows = [(Dx, ds * c - side * s, w_proc), (Dy, ds * s + side * c, w_proc), (Dd, dpsi_rhs, w_dpsi), (Gx, px, wx), (Gy, py, wx),
              (Gb, bres, wb), (prior, np.zeros(1), np.array([1 / 0.05]))]
      sol = solve_weighted(rows, border=1)
      wx = huber_weights(np.hypot(Gx @ sol - px, Gy @ sol - py), sig_pos) / sig_pos
      wb = huber_weights(Gb @ sol - bres, GPS_BEARING_SIGMA) / GPS_BEARING_SIGMA
    psi = psi + sol[Dk]
    cur_scale = float(sol[sc])
  rx, ry = Gx @ sol - px, Gy @ sol - py
  return sol[X], sol[Y], sol[sc], psi, float(np.sqrt(np.median(rx ** 2 + ry ** 2)))


def build_trajectory(d) -> Trajectory:
  cs_t = d['cs_t']
  t = np.arange(cs_t[0], cs_t[-1], DT)
  cs_yaw = np.asarray(d['cs_yaw_rate'], dtype=np.float64)
  if np.all(np.abs(np.nan_to_num(cs_yaw)) < 1e-6) and 'dm_t' in d and 'dm_yaw_rate' in d and len(d['dm_t']) > 10:
    cs_yaw = -np.interp(cs_t, d['dm_t'], d['dm_yaw_rate'])
  cs_yaw = np.nan_to_num(cs_yaw, nan=0.0)
  dt_cs = np.diff(cs_t)
  inc_yaw = np.where(dt_cs > MAX_CS_GAP, 0.0, 0.5 * (cs_yaw[1:] + cs_yaw[:-1]) * dt_cs)
  yaw_cum = np.r_[0.0, np.cumsum(inc_yaw)]
  dpsi = np.diff(np.interp(t, cs_t, yaw_cum))
  v = ground_speed(np.nan_to_num(np.interp(t, cs_t, d['cs_v']), nan=0.0))
  # node intervals that a hole in carState overlaps
  holes = np.flatnonzero(dt_cs > MAX_CS_GAP)
  gap = np.zeros(len(t), dtype=bool)
  for h in holes:
    gap[max(np.searchsorted(t, cs_t[h]) - 1, 0):np.searchsorted(t, cs_t[h + 1])] = True

  gps_lat = np.asarray(d['gps_lat'], dtype=np.float64)
  gps_lon = np.asarray(d['gps_lon'], dtype=np.float64)
  gt = np.asarray(d['gps_t'], dtype=np.float64)
  gps_bearing = np.asarray(d['gps_bearing'], dtype=np.float64)
  gps_speed = np.asarray(d['gps_speed'], dtype=np.float64)
  gps_hacc = np.asarray(d['gps_hacc'], dtype=np.float64) if 'gps_hacc' in d else None
  good_gps = np.isfinite(gt) & np.isfinite(gps_lat) & np.isfinite(gps_lon) & np.isfinite(gps_bearing) & np.isfinite(gps_speed)
  if 'gps_external' in d:
    ext = good_gps & (np.asarray(d['gps_external']) > 0)
    if ext.sum() >= 30:
      good_gps = ext
  gps_lat, gps_lon, gt, gps_bearing, gps_speed = gps_lat[good_gps], gps_lon[good_gps], gt[good_gps], gps_bearing[good_gps], gps_speed[good_gps]
  if gps_hacc is not None:
    gps_hacc = gps_hacc[good_gps]
    pos_sigma = np.where(np.isfinite(gps_hacc) & (gps_hacc > 0), np.clip(gps_hacc, 2.0, 30.0), GPS_POS_SIGMA)
  else:
    pos_sigma = None
  order_g = np.argsort(gt, kind='stable')
  gps_lat, gps_lon, gt, gps_bearing, gps_speed = gps_lat[order_g], gps_lon[order_g], gt[order_g], gps_bearing[order_g], gps_speed[order_g]
  if pos_sigma is not None:
    pos_sigma = pos_sigma[order_g]

  tf, epsg = utm_transformer(float(gps_lat[0]), float(gps_lon[0]))
  gx, gy = tf.transform(gps_lon, gps_lat)
  conv = utm_convergence(gps_lat, gps_lon, epsg)
  gb = np.radians(90.0 - gps_bearing) + conv  # true-north compass bearing -> UTM grid ENU heading
  moving = gps_speed > MIN_GPS_SPEED

  # GPS lag: the one that best fits the heading
  best = None
  for lag in LAG_SEARCH:
    psi, ys, yb, rms = solve_heading(t, dpsi, gap, gt, gb, moving, lag, iters=2)
    if best is None or rms < best[0]:
      best = (rms, lag)
  lag = best[1]
  psi, yaw_scale, yaw_bias, bear_rms = solve_heading(t, dpsi, gap, gt, gb, moving, lag)
  dpsi_odo = (1.0 + yaw_scale) * dpsi + yaw_bias * np.diff(t)
  x, y, speed_scale, psi, pos_rms = solve_position(t, v, psi, gap, gt, gx, gy, gb, moving, lag, dpsi_odo=dpsi_odo, pos_sigma=pos_sigma)
  tb_rms = gt[moving] - lag
  in_rms = (tb_rms > t[0]) & (tb_rms < t[-1])
  if in_rms.any():
    bear_rms = float(np.sqrt(np.median(wrap(np.interp(tb_rms[in_rms], t, psi) - gb[moving][in_rms]) ** 2)))
  vs = v * (1 + speed_scale)
  s = np.r_[0.0, np.cumsum(0.5 * (np.abs(vs[1:]) + np.abs(vs[:-1])) * np.diff(t))]
  yaw_rate = np.gradient(psi, t)
  return Trajectory(t, x, y, psi, vs, s, yaw_rate, epsg, float(lag), float(yaw_bias), float(yaw_scale), float(speed_scale),
                    pos_rms, math.degrees(bear_rms), gap)


def main():
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('inputs', help='lane_map_inputs.npz from extract.py')
  p.add_argument('-o', '--out')
  args = p.parse_args()
  traj = build_trajectory(np.load(args.inputs))
  out = args.out or args.inputs.replace('lane_map_inputs.npz', 'trajectory.npz')
  traj.save(out)
  print(f'{out}: {traj.s[-1] / 1000:.2f} km, GPS lag {traj.gps_lag:+.1f} s, yaw scale {traj.yaw_scale * 100:+.2f}%, ' +
        f'yaw bias {math.degrees(traj.yaw_bias):+.3f} deg/s, speed scale {traj.speed_scale * 100:+.2f}%, ' +
        f'GPS residual median {traj.gps_pos_rms:.2f} m, bearing {traj.gps_bearing_rms_deg:.2f} deg, ' +
        f'data gaps {traj.gap.sum() * DT:.0f} s')


if __name__ == '__main__':
  main()
