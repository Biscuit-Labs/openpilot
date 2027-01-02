"""Angle mode: openpilot sends a steering-wheel angle target in 0xE4 to an angle-mode EPS build, protocol v3 only, builds
0x15 and 0x16 (meps/protocol.py, rwd-xray lab/PROTOCOL_V3_20261125.md). Every other build (v1 0x04-0x0A, v2 0x0B-0x0D, the prototypes
0x0E-0x14, a build this openpilot does not know yet) is unsupported: eps_cal_status faults it ("unsupported_build" /
"unknown_build") and nothing steers. The EPS owns the whole driver-override law, so openpilot never sends YIELD.

Chosen at startup by the setting ANGLE_MODE_PARAM (Night Star / Galaxy row "Angle Mode", default on): card's startup
hook (openpilot starpilot/car/honda/angle_mode_settings.py) calls apply_angle_mode, which on a car with an angle-mode EPS
image sets HondaFlags.MEPS_ANGLE_MODE and steerControlType = angle. Off: the angle image runs its stock torque mode
with the stock tune (torque frames; the v3 front end reads any non-angle frame as stock mode). On an EPS that is not a v3
build, the 0x6A4 interlock never reports ready and no 0x6A2 arrives, so nothing steers (panda: 0x6A2 is an RX check).

0xE4 in angle mode (every frame, 100 Hz; CarController, hondacan._create_steering_control_v3):
  steering: byte 2 = 0x4C DRIVE (bits 3:2 = 3 with the request bit 0 mark an angle frame; never the 0x0C YIELD frame),
           bytes 0-1 the target, byte 3 0. Only while the EPS reports in 0x6A4 that it runs MODE 1 (eps_cal_status.angle_ready) and
           lateral is active.
  otherwise: STANDBY, byte 2 = 0x0D with target 0, so the EPS selects its angle table set at LKAS idle.
Panda (safety bit HondaSafetyFlags.ANGLE, honda.h): the marker only as STANDBY while lateral is not allowed; the
  request bit never in angle mode. Steering: the standard angle rule of the other angle brands, |target| <= the
  3.6 m/s^2 angle of the car's row (std_angle_limit, angle_profiles.py) and per-frame step <= the 3.6 m/s^3 jerk step (std_angle_step), at speed - 1 m/s,
  with the last target reset to the measured angle after a blocked frame or while not steering. No exemptions: the
  sender applies the same limits to every frame.
Units: bytes 0-1 = the EPS's rack-linear angle (0x6A2), 0.1 deg/bit, raw = -10 * CS.steeringAngleDeg.

Limits (all inside the EPS's own, so its jump-reject fault and its clamps never act in normal driving):
  - per-frame step <= 0.6 x the EPS jump threshold (4 deg/10 ms below 5 m/s, 1 deg/10 ms from 15 m/s; the EPS
    allows 0.8 x at the worst frame spacing) and <= 0.9 x the EPS reference slew (5 m/s^3 lateral jerk, 170 deg/s cap)
  - the target moves as a rate- and acceleration-limited trajectory: rate <= TARGET_RATE(v), acceleration <=
    TARGET_ACCEL(v) (~1.5 x the wheel acceleration openpilot produced hands-off in torque mode, p99), braking ahead of
    the target so it never overshoots
  - the Steering Angle Rate Limit setting (HondaEpsAngleRateLimit, deg/s, 0 = off; CarController passes it) lowers the
    rate cap further
  - engage: the trajectory starts at the measured angle and wheel rate, its limits ramp
    from ENGAGE_FLOOR to full and the effort fade eases the loop in over ENGAGE_FADE_S (no override setting shapes it)
  - |desired| <= panda's 3.6 m/s^2 angle; the sent angle never moves more than panda's 3.6 m/s^3 jerk step per frame
  - override, setting "Follow Wheel During Override" on (OVERRIDE_FOLLOW_PARAM; openpilot reads it for the Accord only, default
    on there; every other car and a controller without settings run with it off): once the driver has
    pressed the wheel more than FOLLOW_GATE_DEG away from the trajectory below FOLLOW_MAX_SPEED, and the torque sensor has kept
    one direction for FOLLOW_HOLD_S in that press, the target follows the wheel until the release
    (frames stay DRIVE, so the EPS keeps damping the spring-back at the release); after the release the trajectory
    restarts at the wheel, at rest, with the engage fade (RELEASE_FADE_S) and closes on the plan no faster than
    HANDBACK_JERK / HANDBACK_RATE_DEG_S on top of the plan's own rate (a wheel rolling toward the plan faster than that
    takes the trajectory with it). Smaller overrides, highway speed, and the setting
    off: nothing changes during a press, the target stays the plan and the EPS lets go of the wheel by itself
  - Quicker Unwind (QUICK_UNWIND_PARAM, Accord only, default off): below FOLLOW_MAX_SPEED the hand-back toward centre closes
    at up to UNWIND_RATE_DEG_S from a large angle; small angles keep the gentle cap
  - Turn exit (Accord): hands off, the trajectory stays within TURN_EXIT_LEAD_DEG past a wheel that cannot follow, and comes back
    to it faster, so the wheel starts out of a tight turn when the plan does
  - Rack end (Accord): the target stays within RACK_TARGET_MAX_DEG; from there on the EPS does not push toward the lock any more
  - Release (Accord): with the plan further into the turn the follow goes on after the press until the EPS has ended its own override
    (EpsOverride) and the target has met the wheel, so the hand-back starts where the wheel is when the EPS pushes again
  - not active: the target is the measured angle (the Tesla pattern), so the first target the EPS sees equals its own
    angle.
"""
import numpy as np

from opendbc.car import DT_CTRL
from opendbc.car import structs
from opendbc.car.lateral import ISO_LATERAL_ACCEL
from opendbc.car.honda.meps.angle_profiles import MAX_LATERAL_ACCEL, AngleProfile, angle_profile, own_geometry, safety_param_bits, vm_angle_limit
from opendbc.car.honda.values import CAR, HondaFlags, HondaSafetyFlags, is_angle_image

ANGLE_MODE_PARAM = "HondaMepsAngleMode"   # BOOL, default "1" (params_keys.h); read once at startup
RAW_PER_DEG = -10.0           # 0x14A STEER_ANGLE factor is -0.1

# EPS limits (angle_ref.py v3: JUMP, SLEW, AMAX), speed m/s
_V = [0., 5., 8., 10., 12., 15., 20., 25., 30.]
EPS_JUMP_DEG = [4.0, 4.0, 3.1, 2.5, 1.9, 1.0, 1.0, 1.0, 1.0]                     # per 10 ms
EPS_SLEW_DEG_S = [170.0, 170.0, 170.0, 143.9, 103.1, 69.7, 43.8, 31.8, 25.3]
ANGLE_STEP_DEG = [min(0.6 * j, 0.9 * s * DT_CTRL) for j, s in zip(EPS_JUMP_DEG, EPS_SLEW_DEG_S, strict=True)]
# While the target follows the driver's wheel it asks for no motion, so the EPS reference slew does not bound it: only the
# jump threshold does (12-23 drives: hands unwinding at 230-550 deg/s left the target up to 81 deg behind at the release,
# and the EPS pulled the wheel back 6-13 deg toward it)
FOLLOW_STEP_DEG = [0.6 * j for j in EPS_JUMP_DEG]
# target trajectory (v2): rate and acceleration limits by speed, engage fade
_VT = [0., 5., 10., 15., 20., 30.]
TARGET_RATE_DEG_S = [150., 150., 100., 60., 40., 25.]
TARGET_ACCEL_DEG_S2 = [450., 600., 450., 300., 225., 180.]    # 1.5 x torque-mode hands-off p99 (11-15 route)
ENGAGE_S, ENGAGE_FLOOR = 1.5, 0.15    # limits ramp 15% -> 100% after the request rises; ENGAGE_S = default engage time
ENGAGE_FADE_S = 1.25                  # the engage fade CarController uses (the EPS owns the override law: no override setting shapes it)
# Follow Wheel During Override (2026-12-15, Accord jgw32 emulator runs with this sender in the loop, eps_fw_work NOTES (35)):
FOLLOW_GATE_DEG = 10.0                # the target follows the wheel once a press has moved it this far from the trajectory
# At the start of the unwind out of a tight turn the torque sensor swings by itself: 1-3 Nm, 40-60 ms per direction, enough to cross the
# press level. Taken for the driver, it put the target on the wheel and restarted the fade, and the wheel went back into the turn (12-24
# drive, three turns). A hand keeps one direction. 18 drives, open loop: 206 of 206 presses of 0.5 s or more still open the follow (median
# 0.02 s later, longest 0.45 s), none of 11 such pulses does.
FOLLOW_HOLD_TORQUE = 1000.0           # STEER_TORQUE_SENSOR counts (0.001 Nm)
FOLLOW_HOLD_S = 0.12
# Hands off, the sensor reads what it takes to swing the wheel itself: torque = -inertia x acceleration (20 drives, wheel swings below 12 m/s:
# 0.022-0.028 kg m^2 on the A160 and the A340). A swing after a push of the EPS reaches 3 Nm. The hand is what is left without it.
FOLLOW_HOLD_RAW_S = 0.3               # one direction this long in the sensor itself is a hand, whatever the wheel's acceleration says
WHEEL_INERTIA = 0.45                  # STEER_TORQUE_SENSOR counts per deg/s^2 (0.026 kg m^2)
WHEEL_ACCEL_FRAMES = 4                # wheel acceleration and torque over this many frames
FOLLOW_MAX_SPEED = 12.0               # m/s: and only below this speed (from there up overrides stay with the EPS, as without the setting)
RELEASE_FADE_S = 0.6                  # the same fade after a driver press, from the wheel where the driver let go
# (1.5 and 40 until 12-23; replayed releases with the plan further into the turn: the wheel is on the plan 1.05 s after the driver lets go, was 1.28)
HANDBACK_JERK = 3.0                   # m/s^3: lateral jerk of the trajectory closing on the plan after a press
HANDBACK_RATE_DEG_S = 80.0            # and never faster than this (parking speeds, where the jerk bound is loose)
PLAN_RATE_ALPHA, PLAN_RATE_MAX = 0.2, 200.0   # the plan's own rate (deg/s): first-order filter per frame, clamp
OVERRIDE_FOLLOW_PARAM = "HondaEpsOverrideFollow"   # BOOL, default "1" (params_keys.h)
# Quicker Unwind (2026-12-22, two drives: the plan was straight again, the command still 150-250 deg into the turn)
QUICK_UNWIND_PARAM = "HondaEpsQuickUnwind"   # BOOL, default "0" (params_keys.h)
UNWIND_RATE_DEG_S = 150.0             # hand-back toward centre below FOLLOW_MAX_SPEED: up to this closing rate instead of the cap above
UNWIND_ANGLE_BP = [30.0, 90.0]        # |trajectory| deg: the cap above up to 30, UNWIND_RATE_DEG_S from 90 (ordinary hand-backs stay gentle)
# Turn exit (2026-12-25, Accord emulator runs with this sender in the loop): near full lock at parking speed
# the motor cannot push the tires as far as the plan asks. The wheel stands, the trajectory runs on up to 80 deg past it, and all of
# that had to come back before the wheel could turn out of the corner (0.6 s late). The trajectory now waits for the wheel, and turns
# round faster while it is still past it. Never during a press or a hand-back: there the quick reversal kicked the wheel, the kick
# read as a hand, and the target followed the wheel back into the turn.
TURN_EXIT_LEAD_DEG = 35.0             # the trajectory is at most this far past the wheel (the EPS pushes with all it has from about here)
TURN_EXIT_LEAD_S = 0.2                # plus this long at the wheel's own speed: a wheel that turns is not held back
TURN_EXIT_ACCEL = 2.0                 # x the acceleration limit while the trajectory comes back to the wheel
TURN_EXIT_MARGIN_DEG = 5.0
# Rack end (2026-12-26, tester drive: the wheel stood at 371 deg while the target went on to 530, and the tracking monitor dropped steering
# for 1 s). The EPS clamps its own target at 370 deg (rack-linear, 328 at the wheel; the wheel turns to about 408) and eases its push off
# between 345 and 385, so a target further out moves nothing, it only has to come back.
RACK_TARGET_MAX_DEG = 420.0           # 50 deg past the EPS's clamp; the tracking monitor allows 3 + 0.15 x 420 = 66
# The EPS's own override (firmware, A160 / A150 / A340 alike): beyond EPS_YIELD_ON for EPS_YIELD_ON_S its push is off, and it returns only
# after EPS_YIELD_OFF_S below EPS_YIELD_OFF. A light hand can keep it off for seconds after steeringPressed has ended (same drive).
EPS_YIELD_ON, EPS_YIELD_OFF = 2550.0, 600.0     # STEER_TORQUE_SENSOR counts (0.001 Nm)
EPS_YIELD_ON_S, EPS_YIELD_OFF_S = 0.05, 0.2
# The wheel springs back at up to 550 deg/s, the target may follow at about 170 (panda), so it is up to 100 deg behind when the EPS pushes
# again. The hand-back waits until they have met: meanwhile the target still goes to the wheel, not away with the plan.
RELEASE_MEET_DEG = 15.0
RELEASE_MEET_S = 0.6                  # at most this long after the EPS is back
# The EPS's first push after a release can throw the wheel outward again while the plan already points back. The target does not
# follow it out: that would add to the push. Only a wheel further out than this pulls the target along (a hard shove by the driver).
RELEASE_HOLD_LAG_DEG = 20.0
RAW_MAX = 32767


def angle_build(CP) -> bool:
  """An EPS image that can run angle mode: a car with an angle profile (angle_profiles.py), only on an angle PTM image, which reports '+' in both separator slots (39990+TJB+A220,
  39990+TRW+A020); a torque PTM image (39990-TJB,A220) keeps torque mode whatever the setting says."""
  if not CP.flags & HondaFlags.EPS_MODIFIED:
    return False
  return angle_profile(CP) is not None and angle_image(CP)


def angle_image(CP) -> bool:
  return bool(CP.flags & HondaFlags.EPS_DECLARED) or any(fw.ecu == "eps" and is_angle_image(fw.fwVersion) for fw in CP.carFw)


# EPS that cannot be queried over CAN: the angle image is declared by the owner (DECLARED_EPS_PARAM, default off) instead of
# read from the firmware version. The 9th-gen Accord's T2F EPS talks to the car only through the LKAS serial line (rwd-xray
# lab/t2f-angle, image 39990+T2F+L310, build 0x15). Declaring it on a stock EPS steers nothing: the stock EPS never sends
# 0x6A4, so eps_cal_status never reports the angle build ready and openpilot sends no angle target (and, with angle mode
# chosen, no torque either; turning the declaration off restores the stock torque path).
DECLARED_EPS_PARAM = "HondaAccordT2FAngleEps"
DECLARED_EPS_CARS = frozenset((CAR.HONDA_ACCORD_9G,))


def declare_angle_eps(CP, declared: bool):
  """Startup, before apply_angle_mode: a declared angle EPS on a car whose EPS cannot be queried counts as an angle image."""
  if declared and CP.carFingerprint in DECLARED_EPS_CARS:
    CP.flags |= HondaFlags.EPS_MODIFIED.value | HondaFlags.EPS_DECLARED.value
  return CP


# Force angle-based steering mode (FORCE_ANGLE_TEST_PARAM, default off): a TEMPORARY test aid for 2018-22 Accords without
# comma power, whose EPS gives no firmware answer (interface.py sets EPS_FW_UNREAD, a permanent steer fault). Valid only with
# the ATM Apollo angle image (39990+TVA+A150 / +A160 / +A340), which it then assumes: the Accord's gateway hides 0x6A4, so
# nothing on this car can confirm the build. On any other EPS firmware the angle frames are inert (request bit 0,
# meps/protocol.py): nothing steers, 0x18F STEER_CONTROL_ACTIVE never rises and the stock-frame interlock
# (meps/stock_status.py) faults "loop_not_running" 2 s after each engage. It acts only on an unread EPS and only with angle
# mode on: a firmware that answered keeps its own path, and with angle mode off the unread fault stays (no torque frames to
# an EPS nobody identified). Remove it once the firmware can be read without comma power.
FORCE_ANGLE_TEST_PARAM = "HondaAccordForceAngleMode"   # BOOL, default "0" (params_keys.h); read once at car start
FORCE_ANGLE_TEST_CARS = frozenset((CAR.HONDA_ACCORD,))


def force_angle_test(CP, forced: bool, requested: bool):
  """Startup, before apply_angle_mode: an Accord whose EPS gave no firmware answer is taken as the ATM Apollo angle image."""
  if forced and requested and CP.carFingerprint in FORCE_ANGLE_TEST_CARS and CP.flags & HondaFlags.EPS_FW_UNREAD:
    CP.flags &= ~HondaFlags.EPS_FW_UNREAD.value
    CP.flags |= HondaFlags.EPS_MODIFIED.value | HondaFlags.EPS_DECLARED.value
  return CP


def apply_angle_mode(CP, requested: bool):
  """Startup choice. Only a car with an angle profile on its angle PTM image can run the angle build; every other car is
  untouched."""
  if angle_image(CP) and not (requested and angle_build(CP)):
    # an angle image with angle mode off runs its STOCK torque mode (v2 MODE 0): stock tune (interface.py), and no
    # modified-EPS behaviour anywhere (steer maps, PTM calibration, thresholds, controller)
    CP.flags &= ~(HondaFlags.EPS_MODIFIED.value | HondaFlags.EPS_DECLARED.value)
  if requested and angle_build(CP):
    CP.flags |= HondaFlags.MEPS_ANGLE_MODE.value
    CP.steerControlType = structs.CarParams.SteerControlType.angle
    # panda's angle rule (honda.h HONDA_PARAM_ANGLE), the standard angle rule: request/payload/target only while lateral
    # is allowed, |target| within the 3.6 m/s^2 angle, per-frame steps within the 3.6 m/s^3 jerk step, the first target
    # within one step of the wheel
    CP.safetyConfigs[-1].safetyParam |= HondaSafetyFlags.ANGLE.value
    # panda's vehicle-model row (0x6A2, or its gateway / carry stand-in, the RX check), in param bits 15:13 and 8. The EPS
    # publishes wheel degrees at the on-center ratio, so the vehicle model starts paramsd at that ratio (the CarSpecs
    # ratio of a VGR rack is not it: the RDX's 11.95 against 16.2 learned).
    CP.safetyConfigs[-1].safetyParam |= safety_param_bits(angle_profile(CP))
    CP.steerRatio = own_geometry(CP).steer_ratio  # the platform's own ratio (rows may be shared)
    # as the other angle cars (torque_data/override.toml): maxLateralAccel is the angle-mode limit the UI torque bar's
    # lateral-acceleration estimate is scaled to. The torque-mode value (0.32, the Accord's measured max via substitute.toml)
    # pegs the bar at a tenth of what openpilot can command; controls clip lateral accel at ISO_LATERAL_ACCEL (3.0, no roll).
    # Nothing else reads it in angle mode (the torque controller is not used, controls use their own limit).
    CP.maxLateralAccel = ISO_LATERAL_ACCEL
    # every angle build steers down to standstill (the proof gates' parking cases); an angle image keeps the stock tune
    # (interface.py), which may carry a stock minimum steer speed, so angle mode sets these itself
    CP.steerAtStandstill = True
    CP.minSteerSpeed = -1.0
  return CP


def angle_mode(CP) -> bool:
  return bool(CP.flags & HondaFlags.MEPS_ANGLE_MODE)


def std_angle_limit(v_ego: float, profile: AngleProfile) -> float:
  """The 3.6 m/s^2 steering-wheel angle (deg, rack-linear), panda's absolute limit at this speed: the car's vehicle-model
  row (angle_profiles.vm_angle_limit)."""
  return vm_angle_limit(max(float(v_ego), 1.0), profile)


def std_angle_step(v_ego: float, profile: AngleProfile) -> float:
  """Per-frame step (deg) from the 3.6 m/s^3 jerk limit: jerk = accel = 3.6, so the 3.6 m/s^2 angle per second."""
  return std_angle_limit(v_ego, profile) * DT_CTRL


def angle_limit(v_ego: float, profile: AngleProfile) -> float:
  """The sender's clamp: panda's row (each car's EPS clamp is never tighter where openpilot asks, angle_profiles.py)."""
  return std_angle_limit(v_ego, profile)


def angle_to_raw(angle_deg: float) -> int:
  return int(max(-RAW_MAX, min(RAW_MAX, round(angle_deg * RAW_PER_DEG))))


class OneWayPush:
  """A torque beyond FOLLOW_HOLD_TORQUE in one direction for `seconds`."""
  def __init__(self, seconds: float):
    self.seconds = seconds
    self.frames = 0
    self.sign = 0

  def update(self, torque: float) -> bool:
    sign = int(np.sign(torque)) if abs(torque) > FOLLOW_HOLD_TORQUE else 0
    self.frames = 0 if sign == 0 else self.frames + 1 if sign == self.sign else 1
    self.sign = sign
    return self.frames * DT_CTRL >= self.seconds - 1e-6


class EpsOverride:
  """The EPS's override latch, from the torque it publishes: True while it does not push."""
  def __init__(self):
    self.yielding = False
    self.frames = 0      # frames in a row toward the other state

  def update(self, torque: float) -> bool:
    toward = abs(torque) < EPS_YIELD_OFF if self.yielding else abs(torque) > EPS_YIELD_ON
    self.frames = self.frames + 1 if toward else 0
    if self.frames * DT_CTRL >= (EPS_YIELD_OFF_S if self.yielding else EPS_YIELD_ON_S) - 1e-6:
      self.yielding, self.frames = not self.yielding, 0
    return self.yielding


class AngleModeSender:
  """Turns actuators.steeringAngleDeg (rack-linear) into the 0xE4 angle target. update() returns (raw, steering).
  profile: the car's angle profile (angle_profiles.py): the limits come from panda's row for it."""
  def __init__(self, profile: AngleProfile):
    self.profile = profile
    self.apply_angle = 0.0
    self.apply_rate = 0.0
    self.active_frames = 0
    self.sent_active = False
    self.out_angle = 0.0      # the angle actually sent (= apply_angle once the effort fade is done)
    self.follow_open = False  # this press has moved the wheel more than FOLLOW_GATE_DEG from the trajectory
    self.hand_push, self.raw_push = OneWayPush(FOLLOW_HOLD_S), OneWayPush(FOLLOW_HOLD_RAW_S)
    self.meet_frames = 0      # frames of an open follow since the press and the EPS's override ended
    self.torque_log: list[float] = []
    self.rate_log: list[float] = []
    self.press_held = False   # this press has kept one direction for FOLLOW_HOLD_S: a hand, not a swing of the sensor
    self.eps_override = EpsOverride()
    self.from_press = False   # the fade running now restarted at a driver release (RELEASE_FADE_S), not at engage
    self.handback = False     # after a press, until the trajectory is back on the plan: the closing rate is capped
    self.last_target: float | None = None
    self.target_rate = 0.0    # the plan's own rate, deg/s (the hand-back cap is a closing rate on top of it)

  def _hand_torque(self, driver_torque: float, wheel_rate: float) -> float:
    """The sensor's torque without the share of the wheel's own inertia."""
    self.torque_log = [*self.torque_log[-(WHEEL_ACCEL_FRAMES - 1):], float(driver_torque)]
    self.rate_log = [*self.rate_log[-WHEEL_ACCEL_FRAMES:], float(wheel_rate)]
    if len(self.rate_log) <= WHEEL_ACCEL_FRAMES:
      return float(driver_torque)
    accel = (self.rate_log[-1] - self.rate_log[0]) / (WHEEL_ACCEL_FRAMES * DT_CTRL)
    return sum(self.torque_log) / len(self.torque_log) + WHEEL_INERTIA * accel

  def _driver_holds(self, driver_pressed: bool, hand_torque: float | None, driver_torque: float | None) -> bool:
    """The press is a hand on the wheel: one direction for long enough. Without a torque (None) every press counts."""
    if hand_torque is None or driver_torque is None:
      return driver_pressed
    held = [push.update(torque) for push, torque in ((self.hand_push, hand_torque), (self.raw_push, driver_torque))]
    self.press_held = driver_pressed and (self.press_held or any(held))
    return self.press_held

  def _plan_rate(self, target: float) -> None:
    if self.last_target is not None:
      rate = float(np.clip((target - self.last_target) / DT_CTRL, -PLAN_RATE_MAX, PLAN_RATE_MAX))
      self.target_rate += PLAN_RATE_ALPHA * (rate - self.target_rate)
    self.last_target = target

  def update(self, lat_active: bool, desired_deg: float, measured_deg: float, v_ego: float,
             angle_ready: bool, measured_rate_deg_s: float = 0.0, engage_s: float = ENGAGE_S,
             rate_limit_deg_s: float = 0.0, effort_fade: bool = True, driver_pressed: bool = False,
             override_follow: bool = False, quick_unwind: bool = False, driver_torque: float | None = None,
             eps_release: bool = False, rack_end: bool = False,
             turn_exit: bool = False) -> tuple[int, bool]:
    hand_torque = self._hand_torque(driver_torque, measured_rate_deg_s) if eps_release and driver_torque is not None else driver_torque
    driver_holds = self._driver_holds(bool(driver_pressed), hand_torque, driver_torque)
    eps_yields = self.eps_override.update(driver_torque) if driver_torque is not None else False
    if rack_end:
      desired_deg = float(np.clip(desired_deg, -RACK_TARGET_MAX_DEG, RACK_TARGET_MAX_DEG))
    active = bool(lat_active and angle_ready)
    if active and not self.sent_active and abs(float(measured_deg)) > std_angle_limit(v_ego, self.profile):
      # no engage while the wheel is beyond panda's 3.6 m/s^2 angle: the first target must be within one step of the
      # wheel and inside the limit, so panda would block every frame (the Hyundai EV9 path gates the request the same
      # way). CarController reports the dropped request to the loop-running interlock, so it does not count.
      active = False
    if not active:
      self.apply_angle, self.apply_rate = float(measured_deg), float(measured_rate_deg_s)
      self.out_angle = float(measured_deg)
      self.active_frames, self.sent_active = 0, False
      self.from_press, self.handback, self.last_target, self.target_rate = False, False, None, 0.0
      self.follow_open = False
      return 0, False
    # step: 0.6 x the EPS jump threshold and panda's jerk step (the 3.6 m/s^3 standard)
    step = min(float(np.interp(v_ego, _V, ANGLE_STEP_DEG)), std_angle_step(v_ego, self.profile))
    std_lim = std_angle_limit(v_ego, self.profile)
    # After the press the target stays on the wheel while the EPS gives no push, and until the two have met: only against a plan further
    # into the turn, which would throw the springing wheel back. Toward centre the hand-back starts at once, with the wheel.
    self.meet_frames = 0 if driver_pressed or eps_yields else self.meet_frames + 1
    apart = self.follow_open and abs(self.out_angle - float(measured_deg)) > RELEASE_MEET_DEG and self.meet_frames * DT_CTRL <= RELEASE_MEET_S
    against = (float(desired_deg) - float(measured_deg)) * float(measured_deg) > 0.0
    left = self.follow_open or self.handback or abs(self.apply_angle - float(measured_deg)) > FOLLOW_GATE_DEG
    releasing = eps_release and v_ego < FOLLOW_MAX_SPEED and against and ((eps_yields and left) or apart)
    if not override_follow:
      self.follow_open = False
    elif not driver_pressed:
      self.follow_open = releasing
    elif not self.follow_open:
      self.follow_open = driver_holds and v_ego < FOLLOW_MAX_SPEED and abs(self.apply_angle - float(measured_deg)) > FOLLOW_GATE_DEG
    follow_step = min(float(np.interp(v_ego, _V, FOLLOW_STEP_DEG)), std_angle_step(v_ego, self.profile))
    if self.follow_open:
      # Driver override. The EPS lets go by itself, but a plan target that keeps moving trails the driver's wheel by up
      # to ~300 deg in a tight turn, and the EPS pulls against the hand (or back onto the stale target at the release)
      # whenever its own override latch drops (12-15 drives: grinding at parking speed with a 220-300 deg gap). While
      # pressed the trajectory is the wheel and the sent angle follows it within FOLLOW_STEP_DEG per frame; the frames stay
      # DRIVE (STANDBY would lose the EPS's damping of the spring-back at the release: emulator, highway J5 6.7 -> 19.8).
      # The trajectory is at rest at the wheel: with the wheel's own rate it would leave the release at the spring-back
      # speed and run past the plan. Presses that stay within FOLLOW_GATE_DEG, and all presses from
      # FOLLOW_MAX_SPEED up, are left to the EPS exactly as with the setting off (emulator, 93 windows: the
      # pulling against the hand is all below ~10 m/s; above, the EPS's own pause before its return is the gentler hand-back).
      self._plan_rate(float(np.clip(float(desired_deg), -std_lim, std_lim)))
      self.apply_angle, self.apply_rate = float(measured_deg), 0.0
      self.active_frames, self.from_press, self.handback = 0, True, True
      if not self.sent_active:
        self.out_angle = float(measured_deg)   # panda: the first target within one step of the measured angle
      self.out_angle = float(np.clip(self.out_angle + np.clip(float(measured_deg) - self.out_angle, -follow_step, follow_step), -std_lim, std_lim))
      self.sent_active = True
      return angle_to_raw(self.out_angle), True
    if self.from_press and engage_s > 0.0:
      engage_s = min(engage_s, RELEASE_FADE_S)
    lim = angle_limit(v_ego, self.profile)
    # clamp the target, not the output, so the output still moves along the limited trajectory (from a measured angle
    # above the clamp it walks down to it instead of jumping, which the EPS would reject)
    target = float(np.clip(float(desired_deg), -lim, lim))
    self._plan_rate(target)
    fade = 1.0 if engage_s <= 0.0 else min(1.0, ENGAGE_FLOOR + (1.0 - ENGAGE_FLOOR) * self.active_frames * DT_CTRL / engage_s)
    rate_cap = min(float(np.interp(v_ego, _VT, TARGET_RATE_DEG_S)), step / DT_CTRL)
    if rate_limit_deg_s > 0.0:                # Steering Angle Rate Limit (Night Star / Galaxy), 0 = off
      rate_cap = min(rate_cap, rate_limit_deg_s)
    if self.handback:
      # hand-back after a press: the trajectory closes on the plan with lateral jerk <= HANDBACK_JERK (std_lim is the
      # 3.6 m/s^2 angle, so that share of it per second) and at most HANDBACK_RATE_DEG_S, on top of the plan's own rate
      # (a plan unwinding out of a turn is followed, not lagged)
      closing = min(HANDBACK_RATE_DEG_S, HANDBACK_JERK / MAX_LATERAL_ACCEL * std_lim)
      if quick_unwind and v_ego < FOLLOW_MAX_SPEED and (target - self.apply_angle) * self.apply_angle < 0.0:
        # toward centre only, eased back to the gentle cap on the way in: the release fade still starts it, the plan still ends it
        closing = float(np.interp(abs(self.apply_angle), UNWIND_ANGLE_BP, [closing, max(closing, UNWIND_RATE_DEG_S)]))
      rate_cap = min(rate_cap, closing + abs(self.target_rate))
    rate_max = fade * rate_cap
    accel_max = fade * float(np.interp(v_ego, _VT, TARGET_ACCEL_DEG_S2))
    turn_exit = turn_exit and not driver_pressed and not self.handback
    past_plan = abs(self.apply_angle) > abs(float(desired_deg)) + TURN_EXIT_MARGIN_DEG
    past_wheel = self.apply_angle * float(measured_deg) > 0.0 and abs(self.apply_angle) >= abs(float(measured_deg)) - TURN_EXIT_MARGIN_DEG
    if turn_exit and past_plan and past_wheel:
      accel_max *= TURN_EXIT_ACCEL
    err = target - self.apply_angle
    # exact discrete braking curve: the fastest rate from which the trajectory can still stop at the target with
    # accel_max per frame (the continuous sqrt(2*A*e) overshoots by a frame)
    ad = accel_max * DT_CTRL
    brake = ad * (((0.25 + 2.0 * abs(err) / (ad * DT_CTRL)) ** 0.5) - 0.5) if ad > 0 else 0.0
    rate_des = float(np.sign(err)) * min(rate_max, brake, abs(err) / DT_CTRL)
    self.apply_rate += float(np.clip(rate_des - self.apply_rate, -accel_max * DT_CTRL, accel_max * DT_CTRL))
    # rate_max shapes rate_des only, so a wheel already turning faster at engage eases down at accel_max instead of being
    # stopped in one frame; the EPS's own per-frame jump limit stays a hard bound
    step_rate = step / DT_CTRL
    self.apply_rate = float(np.clip(self.apply_rate, -step_rate, step_rate))
    self.apply_angle += self.apply_rate * DT_CTRL
    if self.handback:
      # hand-back: a wheel that rolls toward the plan by itself takes the trajectory with it (up to the plan), so the
      # command never holds the wheel back from the plan (emulator: the EPS checking such a wheel spiked the torque sensor
      # and read as a new press)
      wheel = float(measured_deg)
      if (target - self.apply_angle) * (wheel - self.apply_angle) > 0.0:
        self.apply_angle = wheel if abs(wheel - self.apply_angle) < abs(target - self.apply_angle) else target
    lead = self.apply_angle - float(measured_deg)
    if turn_exit and lead * float(measured_deg) > 0.0:
      side = float(np.sign(lead))
      wheel_rate = max(0.0, side * float(measured_rate_deg_s))   # deg/s toward the trajectory
      lead_max = TURN_EXIT_LEAD_DEG + TURN_EXIT_LEAD_S * wheel_rate
      if abs(lead) > lead_max:
        self.apply_angle = float(measured_deg) + side * lead_max
        self.apply_rate = side * min(abs(self.apply_rate), wheel_rate)   # it keeps no more speed than the wheel has
    # effort fade: the EPS loop pushes in proportion to (target - wheel), so sending wheel + w * (trajectory - wheel)
    # scales its effort by w. w eases 0 -> 1 (smoothstep) over engage_s after the request rises, so the loop takes the
    # wheel over gently instead of pulling it onto the trajectory at full stiffness. The sent angle still moves at most
    # the EPS's per-frame jump limit.
    out = self.apply_angle
    if effort_fade and engage_s > 0.0:
      x = min(1.0, (self.active_frames + 1) * DT_CTRL / engage_s)
      w = x * x * (3.0 - 2.0 * x)
      out = float(measured_deg) + w * (self.apply_angle - float(measured_deg))
      side = float(np.sign(self.out_angle))
      if eps_release and self.handback and self.sent_active and not eps_yields and side * (target - self.out_angle) < 0.0:
        out = side * min(side * out, max(side * self.out_angle, side * float(measured_deg) - RELEASE_HOLD_LAG_DEG))   # see RELEASE_HOLD_LAG_DEG
    if not self.sent_active:
      self.out_angle = float(measured_deg)   # panda: the first target within one step of the measured angle
    if eps_release and eps_yields and self.handback:
      step = max(step, follow_step)            # no push yet: the sent angle keeps up with the springing wheel, as while following
    self.out_angle = float(np.clip(self.out_angle + np.clip(out - self.out_angle, -step, step), -std_lim, std_lim))
    self.active_frames += 1
    self.sent_active = True
    if self.handback and abs(target - self.apply_angle) < 1.0 and self.active_frames * DT_CTRL >= engage_s:
      self.handback = False   # back on the plan: the normal limits from here
    return angle_to_raw(self.out_angle), True
