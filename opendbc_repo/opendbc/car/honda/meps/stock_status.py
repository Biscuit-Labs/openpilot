"""Angle-mode EPS status from stock frames only, for a car whose CAN gateway drops the EPS's 0x6A2-0x6A4 (the 2018-22
Accord: its gateway forwards only the EPS's 0x14A, 0x18F and 0x1AB). Stands in for the 0x6A4 interlock
(eps_cal_status.py) there. Only stock signals with their stock meaning are read; nothing is carried in spare bits.

  - build: the EPS firmware query at startup (the angle image's '+' ident, values.is_angle_image); angle mode needs it
  - loop running: 0x18F STEER_CONTROL_ACTIVE. On build 0x15 it is the stock LKAS lane at full authority, which the angle
    loop needs: never set while the loop is off (emulator, 0 of 5792 frames), equal to the loop's own STEERING bit on
    41,728 of 41,913 frames. It rises with the first engage, but after a disengage the stock lane re-ramps and it comes
    back up to 1.59 s after the request (emulator, measured over 15 windows), so LOOP_START_FRAMES allows 2.0 s. A driver press can drop
    it for 10-18 frames (STEER_STATUS 4, no_torque_alert_2), inside the allowance.
  - 0x1AB OUTPUT_DISABLED: the EPS has cut motor output.
  - the EPS's own angle-loop faults (jump, stale, invalid angle) zero its output but leave every stock signal as it was
    (CONTROL_ACTIVE 1, STEER_STATUS 0, OUTPUT_DISABLED 0; emulator fault injection), so openpilot watches the wheel itself:
    the tracking monitor (Tracking) faults when the wheel stops following the target while nobody holds it. The fault
    drops the request, and dropping the request is what clears the EPS's fault latch.
A fault is temporary (carState.steerFaultTemporary); the request is retried at the next engage.
"""
from opendbc.car.honda.values import CAR

STOCK_FRAME_CARS = frozenset({CAR.HONDA_ACCORD})
STOCK_BUILD = 0x15   # the only TVA angle build; the '+' ident carries no build number

# carState updates (100 Hz) an angle request may go without 0x18F STEER_CONTROL_ACTIVE: 2.0 s. Measured (emulator, 15 replay
# windows): first engage 1-2 frames, a press 10-18, the longest a re-engage after a disengage, 159 (the stock lane re-ramps)
LOOP_START_FRAMES = 200

# Tracking monitor. A faulted angle loop drives no motor current, but neither does the EPS's own override law right after a
# driver lets go (it holds authority at 0, then ramps it back), and the stock frames cannot tell the two apart. Only the
# duration does: the override hold ends, a fault stays until the request drops. Per frame while requesting with the loop
# running and not pressed: |target - wheel| > TRACK_DEG + TRACK_REL * |target| with 0x1AB MOTOR_TORQUE <= MOTOR_IDLE counts
# up, any other frame counts down by one; TRACK_FRAMES trips. Emulator, 0x15 image closed loop on 15 replay windows of real
# drives (417 s steering, rwd-xray lab/tva_0x15_whitelist/inverse_14a/RESULT_20261205.md "tracking monitor"): no trip, the
# count peaks at 70 (an override release in a turn); the EPS's fault latch forced mid-drive in 5 windows: tripped 1.7-5.0 s
# later in all 5. A driver holding the wheel below the press threshold while the EPS has let go counts as not following.
TRACK_DEG = 3.0
TRACK_REL = 0.15
MOTOR_IDLE = 10           # 0x1AB MOTOR_TORQUE raw
TRACK_FRAMES = 150        # 1.5 s: about 2x the normal peak
TRACK_HOLD_FRAMES = 100   # a trip stays a fault for 1 s (request off long enough to clear the EPS latch), then re-arms


def stock_frames(CP) -> bool:
  return CP.carFingerprint in STOCK_FRAME_CARS


class Tracking:
  def __init__(self):
    self.count = 0
    self.hold = 0

  def update(self, armed: bool, target_deg: float, wheel_deg: float, motor_torque: float) -> bool:
    """armed: angle request sent, loop running, angle valid, not pressed. Returns True while tripped (and TRACK_HOLD_FRAMES
    after)."""
    if self.hold > 0:
      self.hold -= 1
      self.count = 0
      return True
    if not armed:
      self.count = 0
      return False
    off = abs(target_deg - wheel_deg) > TRACK_DEG + TRACK_REL * abs(target_deg)
    self.count = self.count + 1 if (off and motor_torque <= MOTOR_IDLE) else max(self.count - 1, 0)
    if self.count >= TRACK_FRAMES:
      self.count, self.hold = 0, TRACK_HOLD_FRAMES
      return True
    return False
