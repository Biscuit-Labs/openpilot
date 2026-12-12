"""A comma 3 (tici) that has published no cabin camera frame runs without a driver camera.

MR.ONE's comma 3 clones report "comma tici" and have no driver camera: camerad disables the sensor that fails to probe
and never publishes cabinCameraState, so dmonitoringmodeld never publishes driverStateV2. Until a tici has published a
cabin frame, driver monitoring runs on the wheel-touch policy and the camera check needs only the road cameras; the
first cabin frame (or driver state) makes the cabin camera required for the rest of the drive, as on every other
device. No other device type changes.
"""
from openpilot.common.hardware import HARDWARE


class CabinCameraTracker:
  def __init__(self, device_type: str | None = None):
    self.seen = (HARDWARE.get_device_type() if device_type is None else device_type) != "tici"

  def update(self, sm) -> bool:
    """True while this device runs without a cabin camera."""
    if not self.seen and (sm.recv_frame.get('cabinCameraState', 0) > 0 or sm.recv_frame.get('driverStateV2', 0) > 0):
      self.seen = True
    return not self.seen
