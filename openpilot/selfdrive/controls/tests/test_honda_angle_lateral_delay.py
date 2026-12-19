"""Honda angle mode keeps vfn's 0.1 s model-curvature smoothing (honda_angle_timing); torque mode (stock EPS) takes the default."""
from opendbc.car.honda.meps.angle_mode import apply_angle_mode
from opendbc.car.honda.tests.test_modified_eps import eps, params
from opendbc.car.honda.values import CAR
from openpilot.selfdrive.controls.lib.honda_angle_timing import LAT_SMOOTH_SECONDS, lateral_smooth_seconds

PTM = b'39990+TRW+A020\x00\x00'  # the Clarity's angle PTM image: only an angle image runs angle mode


def clarity(angle):
  cp = params(CAR.HONDA_CLARITY, [eps(PTM)])
  cp.carFw = [eps(PTM)]   # car_helpers sets it before the startup hook, which reads the image from it
  return apply_angle_mode(cp, angle)


def test_torque_mode_takes_the_default_smoothing():
  assert lateral_smooth_seconds(clarity(False), 0.0) == 0.0


def test_angle_mode_keeps_the_vfn_smoothing():
  assert lateral_smooth_seconds(clarity(True), 0.0) == LAT_SMOOTH_SECONDS == 0.1


# --- the measured delay by speed (honda_angle_timing.ANGLE_DELAY_SCHEDULES) ---
from types import SimpleNamespace  # noqa: E402

from opendbc.car.honda.values import HondaFlags  # noqa: E402
from openpilot.selfdrive.controls.lib.honda_angle_timing import lateral_delay_schedule, scheduled_lateral_delay  # noqa: E402


def car(fingerprint, angle, brand="honda"):
  return SimpleNamespace(brand=brand, carFingerprint=fingerprint, flags=int(HondaFlags.MEPS_ANGLE_MODE) if angle else 0)


def test_rdx_angle_mode_uses_the_measured_schedule():
  schedule = lateral_delay_schedule(car("ACURA_RDX_3G", True))
  assert schedule is not None
  assert scheduled_lateral_delay(schedule, 5.0, 0.2) == 0.39   # town: held below the first band
  assert scheduled_lateral_delay(schedule, 20.0, 0.2) == 0.33
  assert scheduled_lateral_delay(schedule, 35.0, 0.3) == 0.22  # highway: held above the last band
  assert 0.22 < scheduled_lateral_delay(schedule, 25.0, 0.2) < 0.33


def test_lagd_is_kept_without_a_schedule():
  for cp in (car("ACURA_RDX_3G", False), car("HONDA_CLARITY", True), car("ACURA_RDX_3G", True, brand="toyota")):
    schedule = lateral_delay_schedule(cp)
    assert schedule is None
    assert scheduled_lateral_delay(schedule, 20.0, 0.31) == 0.31


# --- the fixed offsets: the filter's real lag and the measured frame delay ---
import math  # noqa: E402

import numpy as np  # noqa: E402

from openpilot.common.realtime import DT_MDL  # noqa: E402
from openpilot.selfdrive.controls.lib.drive_helpers import smooth_value  # noqa: E402
from openpilot.selfdrive.controls.lib.honda_angle_timing import FRAME_DELAY_SECONDS, lateral_frame_delay, smoothing_delay  # noqa: E402


def test_smoothing_delay_is_the_filters_lag():
  assert smoothing_delay(0.0) == 0.0
  assert math.isclose(smoothing_delay(LAT_SMOOTH_SECONDS), 0.0771, abs_tol=5e-4)
  # a ramp through smooth_value settles that far behind the input
  y, rate = 0.0, 1.0
  for k in range(200):
    y = smooth_value(rate * k * DT_MDL, y, LAT_SMOOTH_SECONDS)
  assert math.isclose((rate * 199 * DT_MDL - y) / rate, smoothing_delay(LAT_SMOOTH_SECONDS), rel_tol=1e-6)
  assert np.isfinite(smoothing_delay(1e-3))


def test_angle_mode_takes_the_measured_frame_delay():
  assert lateral_frame_delay(car("ACURA_RDX_3G", True), DT_MDL) == FRAME_DELAY_SECONDS == 0.04
  assert lateral_frame_delay(car("HONDA_CLARITY", True), DT_MDL) == 0.04
  assert lateral_frame_delay(car("ACURA_RDX_3G", False), DT_MDL) == DT_MDL
  assert lateral_frame_delay(car("ACURA_RDX_3G", True, brand="toyota"), DT_MDL) == DT_MDL
