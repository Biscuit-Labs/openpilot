"""Timing the Honda angle mode keeps from the Clarity work: vfn's 0.1 s model-curvature smoothing, and a measured lateral
delay by speed for the cars that have one.

modeld low-passes the model's curvature over LAT_SMOOTH_SECONDS and adds the same time to the delay it tells the model and
controlsd (every runner's action reads modeld's LAT_SMOOTH_SECONDS). StarPilot runs upstream's 0.0 (for action-head models that
smooth internally); the angle-mode EPS was tuned with vfn's 0.1 s, so an angle-mode Honda takes it.

The lateral delay (desired curvature to yaw, the quantity lagd learns) of an angle-loop EPS depends on speed, and lagd can
not see it: it learns one number, only above 50 mph, where the model's request follows the car closely enough that its
correlation is nearly flat. A car with a schedule below uses it in place of lagd's delay in modeld and controlsd.

Two fixed offsets are measured on the RDX in angle mode (routes 4a, 4d, 4e, 53, 2026-12-18):
- smooth_value is a discrete first-order filter (alpha = 1 - exp(-dt/tau)), so its lag is (1 - alpha) / alpha * dt: 0.077 s
  at tau 0.1 and 20 Hz, not tau. The filter keeps tau 0.1; the delay adds smoothing_delay(tau).
- frame end to modelV2 publish is 37-40 ms (the default frame_delay assumes DT_MDL = 50 ms): angle mode takes
  FRAME_DELAY_SECONDS for the lateral horizon. controlsd's mean read age of the model (24.8 ms) matches DT_MDL / 2.
"""
import numpy as np

from openpilot.common.realtime import DT_MDL

from opendbc.car.honda.values import HondaFlags

LAT_SMOOTH_SECONDS = 0.1
FRAME_DELAY_SECONDS = 0.04

# (speed m/s, delay s) at the centres of the measured speed bands; np.interp holds the end values outside them.
# - ACURA_RDX_3G: route 412ed2539bfc2c42/00000012--1a2873c9df (chronos, 2026-12-10), desired curvature to VSA yaw by
#   cross-correlation, engaged and unpressed: 0.39 s at 5-15 m/s, 0.38 s at 15-25 m/s, 0.21-0.22 s at 25-40 m/s. The
#   commanded angle to EPS angle alone is 0.34 / 0.28 / 0.19 s; the highway band agrees with that, the phone gyro and lagd.
#   Re-measured on routes 4a, 4d, 4e, 53 (2026-12-18, running this schedule): 0.38 / 0.35 direct (0.27-0.41 by route at
#   15-25 m/s) and 0.37 / 0.28 / 0.20 summed open loop (cmd curvature -> cmd angle -> EPS angle -> yaw); the middle band
#   drops to 0.33, the others hold. (The direct highway value, 0.11 at r 0.5, is closed-loop and not used.)
ANGLE_DELAY_SCHEDULES: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
  "ACURA_RDX_3G": ((10.0, 20.0, 30.0), (0.39, 0.33, 0.22)),
}


def _angle_mode(CP) -> bool:
  return CP.brand == "honda" and bool(CP.flags & HondaFlags.MEPS_ANGLE_MODE)


def lateral_smooth_seconds(CP, default: float) -> float:
  """controlsd, modeld: the model-curvature smoothing (and the matching delay) for this car."""
  return LAT_SMOOTH_SECONDS if _angle_mode(CP) else default


def smoothing_delay(tau: float, dt: float = DT_MDL) -> float:
  """The lag smooth_value(tau) adds at low frequency: (1 - alpha) / alpha * dt, 0 with no smoothing."""
  if tau <= 0:
    return 0.0
  alpha = 1 - np.exp(-dt / tau)
  return float((1 - alpha) / alpha * dt)


def lateral_frame_delay(CP, default: float) -> float:
  """modeld: frame end to model publish for the lateral action horizon (measured in angle mode)."""
  return FRAME_DELAY_SECONDS if _angle_mode(CP) else default


def lateral_delay_schedule(CP) -> tuple[tuple[float, ...], tuple[float, ...]] | None:
  """controlsd, modeld: the measured delay by speed for this car in angle mode, or None to use lagd's."""
  return ANGLE_DELAY_SCHEDULES.get(CP.carFingerprint) if _angle_mode(CP) else None


def scheduled_lateral_delay(schedule, v_ego: float, live_delay: float) -> float:
  """The lateral delay (before smoothing): the schedule's at this speed, else lagd's live delay."""
  return float(np.interp(v_ego, *schedule)) if schedule is not None else float(live_delay)
