"""A comma 3 clone with no cabin camera monitors the driver by wheel touch.

MR.ONE's C3XL clones report "comma tici" and have no driver camera: camerad disables the sensor that fails to probe and
never publishes cabinCameraState, so dmonitoringmodeld never publishes driverStateV2. Only a device that clone.py
recognises as the clone (its UNO-strapped panda board), and which has published no cabin frame, runs on the wheel-touch
policy with the camera check on the road cameras only; its first cabin frame (or driver state) makes the cabin camera
required for the rest of the drive. A real comma 3, with a TRES or an early DOS panda, always needs its cabin camera,
and a dead one still raises cameraMalfunction. No other device type changes.
"""
from openpilot.common.hardware import HARDWARE
from openpilot.common.hardware.comma.clone import CloneCheck, is_c3xl_clone


class CabinCameraTracker:
  def __init__(self, device_type: str | None = None, clone_check=None):
    device_type = HARDWARE.get_device_type() if device_type is None else device_type
    self.is_tici = device_type == "tici"
    self.clone_check = clone_check if clone_check is not None else CloneCheck(check=lambda: is_c3xl_clone(device_type))
    self.seen = False

  def update(self, sm) -> bool:
    """True while this device is a C3XL clone that has published no cabin camera frame."""
    if not self.is_tici or self.seen:
      return False
    if sm.recv_frame.get('cabinCameraState', 0) > 0 or sm.recv_frame.get('driverStateV2', 0) > 0:
      self.seen = True
      return False
    return self.clone_check()
