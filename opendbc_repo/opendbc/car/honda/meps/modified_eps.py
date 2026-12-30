"""Angle-capable (modified) EPS Honda helpers: the 0x6A4 interlock cars (HondaFlags.EPS_MODIFIED) and angle mode.

This branch steers an angle-capable EPS in angle mode only (EPS build 0x15, meps/angle_mode.py). The torque-mode modified-EPS
steering stage (ModifiedEpsSteering), its override / fade / torque-scale / assist settings and the torque PTM tunes are gone:
Angle Mode off, or no angle build announced, steers as a stock EPS (stock tune, stock maps, stock threshold). The EPS owns the
driver-override law in angle mode, so the press detector below only reports.

Kept free of openpilot settings: openpilot attaches a source of ModifiedEpsSettings (starpilot/car/honda/modified_eps_settings.py)
to the car controller; without one the defaults below apply.
"""
from dataclasses import dataclass

from opendbc.car import DT_CTRL
from opendbc.car.common.conversions import Conversions as CV
from opendbc.car.honda.values import HondaFlags, STEER_THRESHOLD

STOCK_STEER_THRESHOLD = 1200
# angle mode's press (carState.steeringPressed), stock-1200 units: it starts at the car's stock threshold and ends just above the
# level where the EPS takes back over after a hard press (586), so a hand the EPS is still giving way to stays a press
PRESS_START_TORQUE = 1200
PRESS_END_TORQUE = 624   # torque under this for RELEASE_HOLD_S
# Steering Angle Rate Limit ceiling (HondaEpsAngleRateLimit, deg/s): the Clarity EPS's own reference slew limit is about 170
# deg/s, so a higher cap changes nothing; a saved value above it is clamped when read (starpilot/car/honda/modified_eps_settings.py)
ANGLE_RATE_LIMIT_MAX_DEG_S = 170.0


@dataclass(frozen=True)
class ModifiedEpsSettings:
  min_steer_speed_mph: int = 1           # HondaMinSteerSpeed, no steering below this (0 = no speed gate)
  angle_rate_limit_deg_s: float = 170.0  # HondaEpsAngleRateLimit, angle mode: cap on the target's rate in CarController (0 = off)
  override_follow: bool = False          # angle mode: the target follows the wheel while the driver presses. Off unless openpilot's
                                         # settings switch it on (Accord: HondaEpsOverrideFollow, default on; other cars: HondaEpsOverrideFollowOtherCars, default off)
  quick_unwind: bool = False             # angle mode: quicker hand-back toward centre from a large angle
                                         # (HondaEpsQuickUnwind, default off, read for the Accord only)


DEFAULT_SETTINGS = ModifiedEpsSettings()


def modified_eps(CP) -> bool:
  return (CP.brand == "honda" and bool(CP.flags & HondaFlags.EPS_MODIFIED) and
          not CP.passive and not CP.dashcamOnly and not CP.notCar)


def current_settings(source) -> ModifiedEpsSettings:
  return source.current() if source is not None else DEFAULT_SETTINGS


def steering_pressed_threshold(CP, torque: int) -> float:
  # The levels are in stock-1200 units; a car whose stock threshold differs scales them (0 = the car's stock threshold).
  stock = STEER_THRESHOLD.get(CP.carFingerprint, STOCK_STEER_THRESHOLD)
  if torque <= 0:
    return stock
  return torque if stock == STOCK_STEER_THRESHOLD else stock * torque / STOCK_STEER_THRESHOLD


def lane_change_nudge_torque(CP) -> float | None:
  # On a modified EPS a lane-change nudge always counts at the car's stock threshold.
  return STEER_THRESHOLD.get(CP.carFingerprint, STOCK_STEER_THRESHOLD) if modified_eps(CP) else None


# A press starts once |torque| exceeds the start level and ends once it has stayed under the end level for RELEASE_HOLD_S. With
# one level it flickers: Clarity 0x15 drive 12-04 (6.8 min lateral), presses / under 0.15 s / again within 0.3 s: 1200 alone
# 185 / 53 / 85, 1200 with the release 114 / 7 / 21. An end level at or above the start is taken as the start.
RELEASE_HOLD_S = 0.1


class SteeringPressedHysteresis:
  def __init__(self):
    self.pressed = False
    self.below_s = 0.0

  def update(self, steering_torque: float, start: float, end: float) -> bool:
    if not self.pressed:
      self.pressed = abs(steering_torque) > start
      self.below_s = 0.0
    else:
      self.below_s = self.below_s + DT_CTRL if abs(steering_torque) < min(end, start) else 0.0
      self.pressed = self.below_s < RELEASE_HOLD_S - 1e-6
    return self.pressed


# No override lockout hold on any angle car. STEER_STATUS 4 (NO_TORQUE_ALERT_2, the EPS hard-press latch) is a temporary fault
# only while the EPS reports it, the frames panda refuses anyway. Holding it 0.3 s past the release turned the 10-60 ms blip at
# the end of a long press into a "Steering Assist Temporarily Unavailable" alert with the driver's hands on the wheel (Civic
# 12-11; Pilot A070 12-13: one 60 ms blip held the fault 13.3 s). The RDX had the hold last, for its 12-07 power-stage
# shutdown after a hard press; the hold did not prevent that shutdown, and it has no fix yet.


def below_min_steer_speed(v_ego: float, min_steer_speed_mph: float) -> bool:
  """The Min Steer Speed gate. 0 turns it off: at standstill vEgo dithers around zero (-1e-5 .. 0), so `v < 0` would
  drop the request on every negative sample (Clarity joystick 11-24: request on/off every 0.3 s at a stop)."""
  return min_steer_speed_mph > 0 and v_ego < min_steer_speed_mph * CV.MPH_TO_MS
