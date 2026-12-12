"""A comma 3 clone with no cabin camera monitors the driver by wheel touch.

MR.ONE's C3XL clones report "comma tici" and have no driver camera: camerad disables the sensor that fails to probe and
never publishes cabinCameraState, so dmonitoringmodeld never publishes driverStateV2. What sets the clone apart from a
real comma 3 is its internal panda: an F4 DOS over USB, where every real comma 3 has an H7 TRES. So only a tici whose
pandaStates report a DOS, and which has published no cabin frame, runs on the wheel-touch policy with the camera check
on the road cameras only; its first cabin frame (or driver state) makes the cabin camera required for the rest of the
drive. A real comma 3 always needs its cabin camera, and a dead one still raises cameraMalfunction. No other device
type changes.
"""
from openpilot.cereal import log
from openpilot.common.hardware import HARDWARE

DOS = log.PandaState.PandaType.dos


def clone_panda(sm) -> bool:
  """True when the pandaStates already received include a DOS (an F4 internal panda)."""
  if sm.recv_frame.get('pandaStates', 0) <= 0:
    return False
  return any(ps.pandaType == DOS for ps in sm['pandaStates'])


class CabinCameraTracker:
  def __init__(self, device_type: str | None = None):
    self.is_tici = (HARDWARE.get_device_type() if device_type is None else device_type) == "tici"
    self.clone = False
    self.seen = False

  def update(self, sm) -> bool:
    """True while this device is a C3XL clone that has published no cabin camera frame."""
    if not self.is_tici or self.seen:
      return False
    if sm.recv_frame.get('cabinCameraState', 0) > 0 or sm.recv_frame.get('driverStateV2', 0) > 0:
      self.seen = True
      return False
    if not self.clone:
      self.clone = clone_panda(sm)
    return self.clone
