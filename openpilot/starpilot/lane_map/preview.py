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

from openpilot.starpilot.lane_map.geometry import enu_to_latlon, latlon_to_enu, polylines, bbox, MIN_SPEED

VERSION = 3                                  # previews older than this are redrawn from their extract (lane_mapd)
MIN_GPS_SPEED = 4.0                          # m/s, below which GPS bearing is ignored
MIN_FIXES = 10                               # moving fixes needed to place a segment
GPS_LAG = 0.5                                # s, GPS fix time behind logMonoTime (see above)
YAW_BIAS_SEARCH = np.radians(np.arange(-0.15, 0.151, 0.01))  # rad/s, subtracted from the yaw rate


class NotPlaceable(ValueError):
  pass


def wrap(a):
  return (a + np.pi) % (2 * np.pi) - np.pi


def dead_reckon(cs_t, v, yaw_rate):
  """Heading (rad, from 0) and position (m, from 0) at cs_t by trapezoidal integration."""
  dt = np.diff(cs_t)
  psi = np.r_[0, np.cumsum(0.5 * (yaw_rate[1:] + yaw_rate[:-1]) * dt)]
  vx, vy = v * np.cos(psi), v * np.sin(psi)
  x = np.r_[0, np.cumsum(0.5 * (vx[1:] + vx[:-1]) * dt)]
  y = np.r_[0, np.cumsum(0.5 * (vy[1:] + vy[:-1]) * dt)]
  s = np.r_[0, np.cumsum(0.5 * (v[1:] + v[:-1]) * dt)]
  return psi, x, y, s


def place(d: dict) -> dict:
  """Pose per model frame in a local east/north frame around the segment's first fix."""
  cs_t, v, yaw = (np.asarray(d[k], dtype=np.float64) for k in ('cs_t', 'cs_v', 'cs_yaw_rate'))
  gt = np.asarray(d['gps_t'], dtype=np.float64)
  if len(cs_t) < 100 or len(gt) == 0:
    raise NotPlaceable('no carState or no GPS')
  moving = (np.asarray(d['gps_speed']) > MIN_GPS_SPEED) & (gt > cs_t[0]) & (gt < cs_t[-1])
  if moving.sum() < MIN_FIXES:
    raise NotPlaceable('not enough moving GPS fixes')
  ref_lat, ref_lon = float(d['gps_lat'][moving][0]), float(d['gps_lon'][moving][0])
  ge, gn = latlon_to_enu(d['gps_lat'][moving], d['gps_lon'][moving], ref_lat, ref_lon)
  gb = np.radians(90.0 - np.asarray(d['gps_bearing'][moving], dtype=np.float64))  # compass -> ENU
  tg = gt[moving]

  tl = tg - GPS_LAG
  A = np.c_[np.ones_like(tl), tl - tl.mean()]
  best = None
  for bias in YAW_BIAS_SEARCH:
    psi0, x0, y0, s0 = dead_reckon(cs_t, v, yaw - bias)
    # heading offset: circular mean of bearing minus integrated heading
    dpsi = float(np.angle(np.mean(np.exp(1j * (gb - np.interp(tl, cs_t, psi0))))))
    c, s_ = math.cos(dpsi), math.sin(dpsi)
    x, y = c * x0 - s_ * y0, s_ * x0 + c * y0
    px, py = np.interp(tl, cs_t, x), np.interp(tl, cs_t, y)
    # position offset, linear in time: [1, t] least squares per axis
    cx, *_ = np.linalg.lstsq(A, ge - px, rcond=None)
    cy, *_ = np.linalg.lstsq(A, gn - py, rcond=None)
    res = np.hypot(ge - px - A @ cx, gn - py - A @ cy)
    rms = float(np.sqrt(np.median(res ** 2)))
    if best is None or rms < best[0]:
      best = (rms, bias, dpsi, cx, cy, (psi0, x0, y0, s0))
  rms, bias, dpsi, cx, cy, (psi0, x0, y0, s0) = best
  tmean = tl.mean()

  t = np.asarray(d['mv_t'], dtype=np.float64)
  c, s_ = math.cos(dpsi), math.sin(dpsi)
  xr, yr = c * x0 - s_ * y0, s_ * x0 + c * y0
  A = np.c_[np.ones_like(t), t - tmean]
  e = np.interp(t, cs_t, xr) + A @ cx
  n = np.interp(t, cs_t, yr) + A @ cy
  inside = (t >= cs_t[0]) & (t <= cs_t[-1])
  return {
    'ref': (ref_lat, ref_lon),
    'xy': np.where(inside[:, None], np.c_[e, n], np.nan),
    'psi': np.interp(t, cs_t, psi0) + dpsi,
    's': np.interp(t, cs_t, s0),
    'moving': inside & (np.interp(t, cs_t, v) > MIN_SPEED),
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
