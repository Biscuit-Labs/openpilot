"""A drive segment's lane lines placed by GPS-anchored dead reckoning: the device's own, unaligned preview.

Within one segment (about a minute) the calibrated yaw rate and wheel speed are locally accurate to decimetres, while
GPS wanders by metres from one fix to the next. So the shape comes from dead reckoning, and GPS only decides where the
whole segment sits: one heading offset, a yaw-rate bias, and a position offset that may drift linearly over the
segment. What is left is the GPS error common to the segment (a few metres), which is what aligning drives later
removes.

The GPS lag is fixed, not fitted. On a steady stretch a lag only slides the fixes along the road, which the position
offset absorbs equally well, so a per-segment fit picked lags anywhere in its range and moved whole segments 10-20 m
along the road. Measured on eight RDX drives (tools/lane_map/odometry.py), the lag is 0.4-0.5 s on every one.
The yaw rate reads 0.01-0.06 deg/s low on those drives, enough to bend a minute of dead reckoning by metres. Fitted
per segment it scatters by about +-0.08 deg/s around the drive's value (it also takes up some GPS wander), but it
still cut the lateral shape error within a segment from 1.2 m (no bias) and 0.8 m (one constant bias for the car)
to 0.4 m, scored against the drives' aligned odometry. Boundary steps between consecutive segments went from 7.5 m
(p90 36 m) to 1.9 m (p90 5.4 m); what remains is GPS's own minute-to-minute error.
"""
import math

import numpy as np

from openpilot.starpilot.lane_map.geometry import (GPS_POS_LAG, MIN_SPEED, bbox, enu_to_latlon, ground_speed,
                                                   latlon_to_enu, polylines, side_step)

VERSION = 3                                  # previews older than this are redrawn from their extract (lane_mapd)
MIN_GPS_SPEED = 4.0                          # m/s, below which GPS bearing is ignored
MIN_FIXES = 10                               # moving fixes needed to place a segment
MIN_SPAN_S = 10.0                            # s between first and last moving GPS fix
MAX_DRIFT_MPS = 0.3                          # m/s clamp on fitted linear GPS drift slope
MAX_HACC_M = 25.0                            # m, discard wild multipath fixes
MAX_CS_GAP_S = 0.25                          # s, do not integrate across logging holes
GPS_LAG = 0.5                                # s, GPS fix time behind logMonoTime (see above)
YAW_BIAS_SEARCH = np.radians(np.arange(-0.15, 0.151, 0.01))  # rad/s, subtracted from the yaw rate


class NotPlaceable(ValueError):
  pass


def wrap(a):
  return (a + np.pi) % (2 * np.pi) - np.pi


def _fit_drift_huber(A: np.ndarray, y: np.ndarray, iters: int = 4) -> np.ndarray:
  """Robust regularized linear fit [offset, slope] with mild ridge on slope to prevent blowup on short/noisy segments."""
  w = np.ones(len(y))
  reg = np.diag([0.0, 1.0 / (0.15 ** 2)])  # mild prior keeping slope near 0
  c = np.zeros(2)
  for _ in range(iters):
    Aw = A * w[:, None]
    try:
      c = np.linalg.solve(Aw.T @ A + reg, Aw.T @ y)
    except np.linalg.LinAlgError:
      break
    r = np.abs(y - A @ c)
    mad = max(1.4826 * float(np.median(r)), 1.0)
    k = 1.5 * mad
    w = np.where(r <= k, 1.0, k / np.maximum(r, 1e-6))
  c[1] = float(np.clip(c[1], -MAX_DRIFT_MPS, MAX_DRIFT_MPS))
  return c


def dead_reckon(cs_t, v, yaw_rate):
  """Heading (rad, from 0) and position (m, from 0) at cs_t by trapezoidal integration with lever arm and gap guards."""
  v_clean = ground_speed(np.nan_to_num(v, nan=0.0))
  yr_clean = np.nan_to_num(yaw_rate, nan=0.0)
  dt_raw = np.diff(cs_t)
  valid_dt = (dt_raw > 0.0) & (dt_raw <= MAX_CS_GAP_S)
  dt = np.where(valid_dt, dt_raw, 0.0)
  dpsi = 0.5 * (yr_clean[1:] + yr_clean[:-1]) * dt
  psi = np.r_[0.0, np.cumsum(dpsi)]
  mid = psi[:-1] + 0.5 * dpsi
  vs = 0.5 * (v_clean[1:] + v_clean[:-1])
  step = vs * dt
  side = np.where(valid_dt, side_step(vs, dpsi), 0.0)
  dx = step * np.cos(mid) - side * np.sin(mid)
  dy = step * np.sin(mid) + side * np.cos(mid)
  x = np.r_[0.0, np.cumsum(dx)]
  y = np.r_[0.0, np.cumsum(dy)]
  s = np.r_[0.0, np.cumsum(np.abs(step))]
  return psi, x, y, s


def place(d: dict) -> dict:
  """Pose per model frame in a local east/north frame around the segment's first fix."""
  cs_t, v, yaw = (np.asarray(d[k], dtype=np.float64) for k in ('cs_t', 'cs_v', 'cs_yaw_rate'))
  if np.all(np.abs(np.nan_to_num(yaw)) < 1e-6) and 'dm_t' in d and 'dm_yaw_rate' in d and len(d['dm_t']) > 10:
    yaw = -np.interp(cs_t, np.asarray(d['dm_t'], dtype=np.float64), np.asarray(d['dm_yaw_rate'], dtype=np.float64))
  gt = np.asarray(d['gps_t'], dtype=np.float64)
  if len(cs_t) < 100 or len(gt) == 0:
    raise NotPlaceable('no carState or no GPS')
  gps_spd = np.asarray(d['gps_speed'], dtype=np.float64)
  gps_lat = np.asarray(d['gps_lat'], dtype=np.float64)
  gps_lon = np.asarray(d['gps_lon'], dtype=np.float64)
  gps_brg = np.asarray(d['gps_bearing'], dtype=np.float64)
  moving = (np.isfinite(gt) & np.isfinite(gps_spd) & np.isfinite(gps_lat) & np.isfinite(gps_lon) & np.isfinite(gps_brg) &
            (gps_spd > MIN_GPS_SPEED) & (gt > cs_t[0] + GPS_POS_LAG) & (gt < cs_t[-1]))
  if 'gps_hacc' in d:
    hacc = np.asarray(d['gps_hacc'], dtype=np.float64)
    moving &= ~np.isfinite(hacc) | ((hacc > 0.0) & (hacc <= MAX_HACC_M))
  if 'gps_external' in d:
    ext = moving & (np.asarray(d['gps_external']) > 0)
    if ext.sum() >= MIN_FIXES:
      moving = ext
  if moving.sum() < MIN_FIXES:
    raise NotPlaceable('not enough moving GPS fixes')
  tg = gt[moving]
  if float(tg[-1] - tg[0]) < MIN_SPAN_S:
    raise NotPlaceable('moving GPS span too short')
  ref_lat, ref_lon = float(gps_lat[moving][0]), float(gps_lon[moving][0])
  ge, gn = latlon_to_enu(gps_lat[moving], gps_lon[moving], ref_lat, ref_lon)
  gb = np.radians(90.0 - gps_brg[moving])  # compass -> ENU

  tl_pos = tg - GPS_POS_LAG
  tl_brg = tg - GPS_LAG
  tmean = float(tl_pos.mean())
  A = np.c_[np.ones_like(tl_pos), tl_pos - tmean]
  best = None
  for bias in YAW_BIAS_SEARCH:
    psi0, x0, y0, s0 = dead_reckon(cs_t, v, yaw - bias)
    # heading offset: circular mean of bearing minus integrated heading
    dpsi = float(np.angle(np.mean(np.exp(1j * (gb - np.interp(tl_brg, cs_t, psi0))))))
    c, s_ = math.cos(dpsi), math.sin(dpsi)
    x, y = c * x0 - s_ * y0, s_ * x0 + c * y0
    px, py = np.interp(tl_pos, cs_t, x), np.interp(tl_pos, cs_t, y)
    # position offset, regularized robust linear drift in time
    cx = _fit_drift_huber(A, ge - px)
    cy = _fit_drift_huber(A, gn - py)
    res = np.hypot(ge - px - A @ cx, gn - py - A @ cy)
    rms = float(np.sqrt(np.median(res ** 2)))
    if best is None or rms < best[0]:
      best = (rms, bias, dpsi, cx, cy, (psi0, x0, y0, s0))
  rms, bias, dpsi, cx, cy, (psi0, x0, y0, s0) = best

  t = np.asarray(d['mv_t'], dtype=np.float64)
  c, s_ = math.cos(dpsi), math.sin(dpsi)
  xr, yr = c * x0 - s_ * y0, s_ * x0 + c * y0
  # Clamp extrapolation outside the fitted GPS window to prevent runaway linear drift
  dt_fit = np.clip(t, float(tl_pos.min()), float(tl_pos.max())) - tmean
  A_mv = np.c_[np.ones_like(t), dt_fit]
  e = np.interp(t, cs_t, xr) + A_mv @ cx
  n = np.interp(t, cs_t, yr) + A_mv @ cy
  inside = (t >= cs_t[0]) & (t <= cs_t[-1])
  return {
    'ref': (ref_lat, ref_lon),
    'xy': np.where(inside[:, None], np.c_[e, n], np.nan),
    'psi': np.interp(t, cs_t, psi0) + dpsi,
    's': np.interp(t, cs_t, s0),
    'moving': inside & (np.interp(t, cs_t, np.nan_to_num(v, nan=0.0)) > MIN_SPEED),
    'gps_rms': rms, 'yaw_bias': float(bias),
  }


def preview(d: dict, name: str = '') -> dict:
  """JSON-ready preview of one segment."""
  pose = place(d)
  ref_lat, ref_lon = pose['ref']
  feats = polylines(pose['xy'], pose['psi'], pose['s'], pose['moving'], d['mv_x'],
                    np.asarray(d['mv_lanes']), np.asarray(d['mv_lane_probs']), np.asarray(d['mv_lane_stds']),
                    np.asarray(d['mv_edges']), np.asarray(d['mv_edge_stds']),
                    lambda e, n: enu_to_latlon(e, n, ref_lat, ref_lon))
  if not feats:
    raise NotPlaceable('nothing to plot')
  unix = np.asarray(d['gps_unix'])
  return {
    'v': VERSION, 'segment': name, 'bbox': bbox(feats), 'features': feats,
    'km': round(float(np.ptp(pose['s'][pose['moving']])) / 1000.0, 3) if pose['moving'].any() else 0.0,
    'time': int(unix[unix > 0].min()) if (unix > 0).any() else None,
    'gps_rms_m': round(pose['gps_rms'], 2), 'yaw_bias_dps': round(math.degrees(pose['yaw_bias']), 2),
  }
