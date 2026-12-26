"""A C3XL clone (tici with the UNO-strapped panda board, no cabin camera): wheel-touch monitoring and road-camera checks
only. A real comma 3 (TRES, or an early DOS) is never camera-less."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from opendbc.car.structs import car
from openpilot.cereal import log
from openpilot.common.realtime import DT_DMON
from openpilot.common.hardware.comma.clone import is_c3xl_clone
from openpilot.selfdrive.monitoring.cabin_camera import CabinCameraTracker
from openpilot.selfdrive.monitoring.policy import DRIVER_MONITOR_SETTINGS, AlertLevel, DriverMonitoring

MonitoringPolicy = log.DriverMonitoringState.MonitoringPolicy
ROOT = Path(__file__).resolve().parents[2]


class _SM(dict):
  def __init__(self, cabin=0, driver_state=0):
    super().__init__()
    self.recv_frame = {'cabinCameraState': cabin, 'driverStateV2': driver_state}


def _sm(cabin=0, driver_state=0):
  return _SM(cabin, driver_state)


def _usb(tmp_path, *bcds):
  for i, bcd in enumerate(bcds):
    d = tmp_path / f"1-{i}"
    d.mkdir()
    (d / "idVendor").write_text("3801\n")  # panda/board/config.h
    (d / "idProduct").write_text("ddcc\n")
    (d / "bcdDevice").write_text(bcd + "\n")
  return str(tmp_path)


def _tracker(tmp_path, device="tici", *bcds):
  usb_root = _usb(tmp_path, *bcds)
  return CabinCameraTracker(device, clone_check=lambda: is_c3xl_clone(device, usb_root))


@pytest.mark.parametrize("device", ["tizi", "mici", "pc"])
def test_other_devices_always_have_a_cabin_camera(tmp_path, device):
  assert not _tracker(tmp_path, device, "0601").update(_sm())


@pytest.mark.parametrize("bcds", [(), ("0600",), ("0600", "0700"), ("0900",)])
def test_a_real_comma_3_always_needs_its_cabin_camera(tmp_path, bcds):
  # TRES on SPI (nothing on USB), or an early comma 3 DOS (0600): with no cabin frame (a dead driver camera) it stays
  # camera-required -> cameraMalfunction
  tracker = _tracker(tmp_path, "tici", *bcds)
  for _ in range(5):
    assert not tracker.update(_sm())


def test_a_c3xl_clone_runs_camera_less_until_its_first_cabin_frame(tmp_path):
  tracker = _tracker(tmp_path, "tici", "0601")
  assert tracker.update(_sm()) and tracker.update(_sm())
  assert not tracker.update(_sm(cabin=12))
  assert not tracker.update(_sm())  # a camera seen once stays required


def test_a_clone_on_its_old_firmware_is_not_yet_camera_less():
  # until pandad flashes our F4 firmware the marker is missing: the camera stays required (fails safe)
  answers = [False]
  tracker = CabinCameraTracker("tici", clone_check=lambda: answers[0])
  assert not tracker.update(_sm())
  answers[0] = True
  assert tracker.update(_sm())


def test_a_driver_state_also_counts_as_a_cabin_camera(tmp_path):
  assert not _tracker(tmp_path, "tici", "0601").update(_sm(driver_state=3))


def _dm_sm(v_ego, steering_pressed=False, enabled=True):
  return {
    'carState': car.CarState(vEgo=v_ego, gearShifter=car.CarState.GearShifter.drive, steeringPressed=steering_pressed),
    'selfdriveState': SimpleNamespace(enabled=enabled),
  }


def test_camera_less_monitoring_is_wheel_touch_with_its_alerts():
  settings = DRIVER_MONITOR_SETTINGS(night_star_timing=False)
  DM = DriverMonitoring(settings=settings, always_on=False)
  # a touch of the wheel before the red alert resets awareness
  for _ in range(int((settings._WHEELTOUCH_POLICY_ALERT_1_TIMEOUT + 1) / DT_DMON)):
    DM.run_step_without_camera(_dm_sm(20.0))
  assert DM.active_policy == MonitoringPolicy.wheeltouch and not DM.face_detected
  assert DM.alert_level == AlertLevel.one
  DM.run_step_without_camera(_dm_sm(20.0, steering_pressed=True))
  assert DM.awareness == 1.
  # no touch: green to red on the wheel-touch timeouts
  levels = []
  for _ in range(int((settings._WHEELTOUCH_POLICY_ALERT_3_TIMEOUT + 2) / DT_DMON)):
    DM.run_step_without_camera(_dm_sm(20.0))
    levels.append(DM.alert_level)
  assert levels[0] == AlertLevel.none and levels[-1] == AlertLevel.three
  # disengaging clears it
  DM.run_step_without_camera(_dm_sm(20.0, enabled=False))
  assert DM.alert_level == AlertLevel.none and DM.awareness == 1.


def test_dmonitoringd_and_selfdrived_use_the_tracker():
  dmon = (ROOT / "selfdrive/monitoring/dmonitoringd.py").read_text()
  assert "if cabin_camera.update(sm):" in dmon and "DM.run_step_without_camera(" in dmon
  selfdrived = (ROOT / "selfdrive/selfdrived/selfdrived.py").read_text()
  assert "camera_packets = self.required_camera_packets()" in selfdrived
  assert "if not self.sm.all_alive(camera_packets):" in selfdrived
