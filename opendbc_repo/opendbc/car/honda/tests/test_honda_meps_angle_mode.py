"""Clarity angle mode (meps/angle_mode.py, meps/cal_status.py angle checks), protocol v3 only, with 0x6A4 layout-4 frames
an emulated EPS transmitted (honda_meps_v3_status_frames.json: the 0x0B emulator's frames from rwd-xray
CLARITY_ANGLE_MODE_0x0B_20261121/proof0B, relabelled build 0x15 (byte 1 + checksum) on 2026-11-28; the layout-4 format is
unchanged in v3). The v3 wire format itself is in test_honda_meps_v3.py."""
import json
import os
import struct

import numpy as np
import pytest

from opendbc.can import CANParser
from opendbc.car import structs
from opendbc.car.honda.meps import angle_mode as cam
from opendbc.car.honda.meps import protocol as meps_protocol
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.tests.test_clarity_mode_switch import honda_checksum_ok
from opendbc.car.honda.tests.test_eps_cal_status import Feed, v1, v4
from opendbc.car.honda.tests.test_modified_eps import eps, params
from opendbc.car.honda.meps.angle_profiles import ANGLE_PROFILES, angle_param_mask, safety_param_bits
from opendbc.car.honda.values import CAR, HondaFlags

ADDR = 0x6A4
with open(os.path.join(os.path.dirname(__file__), "honda_meps_v3_status_frames.json")) as _f:
  FRAMES = json.load(_f)
MODIFIED = b'39990-TRW,A020\x00\x00'          # the Clarity's torque PTM image
ANGLE_IMAGE = b'39990+TRW+A020\x00\x00'       # its angle image: the only one that runs angle mode, as on the rest of the fleet
PROFILE = ANGLE_PROFILES[CAR.HONDA_CLARITY]    # panda's row 11


def datas(name):
  return [bytes.fromhex(h) for _, h in FRAMES[name]["frames"]]


def run_status(ci, f, d, k):
  """One 0x6A4 status frame plus the two 0x6A2 linear-angle frames the EPS sends meanwhile (0x15 is a linear-angle build)."""
  from opendbc.car.honda.tests.test_linear_angle import lin_frame
  f.t += 10_000_000
  s = ci.update([(f.t, [(ADDR, d, 0), (0x6A2, lin_frame(0.0, 0.0, 2 * k), 0)])])
  f.t += 10_000_000
  ci.update([(f.t, [(0x6A2, lin_frame(0.0, 0.0, 2 * k + 1), 0)])])
  return s


ANGLE = [False]   # the HondaMepsAngleMode setting as card's startup hook would read it


@pytest.fixture
def angle_file():
  """Angle Mode setting on (name kept from the file era)."""
  ANGLE[0] = True
  yield
  ANGLE[0] = False


def clarity(fw=None, candidate=CAR.HONDA_CLARITY):
  # card: CarParams from the interface, then the pre-create hook applies the setting, then the interface is built. With
  # angle mode on the Clarity runs its '+' angle image, with it off its ',' torque PTM image (the interlock car)
  fw = fw or (ANGLE_IMAGE if ANGLE[0] else MODIFIED)
  cp = params(candidate, [eps(fw)])
  cp.carFw = [eps(fw)]   # car_helpers sets it before the startup hook
  return CarInterface(cam.apply_angle_mode(cp, ANGLE[0]))


def apply(fw, requested):
  """card's pre-create hook on a Clarity with this EPS image (car_helpers has set carFw by then)."""
  cp = params(CAR.HONDA_CLARITY, [eps(fw)])
  cp.carFw = [eps(fw)]
  return cam.apply_angle_mode(cp, requested)


def ready(ci, n=8):
  """Feed 0x15 MODE 1 status frames and 0x6A2 linear-angle frames until the interlock reports angle_ready and the linear
  angle is fresh (CarController sends targets only then)."""
  from opendbc.car.honda.tests.test_linear_angle import lin_frame
  f = Feed(ci)
  f.run([v4(counter=k % 4) for k in range(n)])
  for k in range(4):
    f.t += 10_000_000
    ci.update([(f.t, [(0x6A2, lin_frame(0.0, 0.0, k), 0)])])
  assert ci.CS.eps_cal_status.angle_ready, ci.CS.eps_cal_status.fault
  assert ci.CS.linear_angle.steer_ok
  return f


def standby(f):
  """STANDBY (meps/protocol.py): angle marker with bits 1:0 = 01, no request, target 0, byte 3 0."""
  return f[0:2] == bytes(2) and f[2] == meps_protocol.V3_STANDBY and f[3] == 0


DRIVE, YIELD = meps_protocol.V3_DRIVE, 0x0C   # YIELD (the prototype builds' frame) is never sent


def e4(ci, lat, angle_des, measured, v=10.0, pressed=False, t=[2_000_000_000]):
  ci.CS.out = structs.CarState(vEgo=float(v), steeringAngleDeg=float(measured), steeringPressed=bool(pressed),
                            steeringTorque=2500.0 if pressed else 0.0).as_reader()
  cc = structs.CarControl(latActive=lat)
  cc.actuators.steeringAngleDeg = float(angle_des)
  t[0] += 10_000_000
  act, frames = ci.apply(cc.as_reader(), t[0])
  f = [bytes(x[1]) for x in frames if x[0] == 0xE4]
  assert len(f) == 1 and honda_checksum_ok(f[0])
  return act, f[0]


# --- 0x6A4 layout 4, on the emulator's frames ---

def test_dbc_and_protocol_decode_every_emulator_frame():
  for name in FRAMES:
    cp = CANParser("honda_clarity_hybrid_2018_can_generated", [("EPS_CAL_STATUS", float("nan"))], 0)
    t = 1_000_000_000
    for d in datas(name):
      t += 20_000_000
      assert ADDR in cp.update([(t, [(ADDR, d, 0)])]), (name, d.hex())   # checksum and counter valid
      vl = cp.vl["EPS_CAL_STATUS"]
      got = meps_protocol.decode_layout4(vl)
      assert meps_protocol.is_layout4(vl) and got["build"] == 0x15
      assert (got["fault"], got["steering"], got["clamp"], got["lkas"], got["mode"], got["reason"]) == \
             (bool(d[0] & 0x40), bool(d[0] & 0x20), bool(d[0] & 0x10), (d[0] >> 2) & 3, d[0] & 3, d[2] & 0xF), (name, d.hex())
      assert vl["ANGLE_REF"] == pytest.approx(-0.1 * struct.unpack(">h", d[3:5])[0])
      assert vl["ANGLE_OUT"] == struct.unpack(">h", d[5:7])[0]


def test_emulator_runs_show_the_expected_reasons():
  R = meps_protocol.Reason
  reasons = lambda n: {d[2] & 0xF for d in datas(n)}
  assert {R.STEERING, R.NO_REQUEST, R.MODE_SWITCH_PENDING, R.PROTOCOL, R.AUTHORITY_ZERO} <= reasons("step")
  assert R.STALE in reasons("stale200") and R.ANGLE_INVALID in reasons("invalid") and R.JUMP in reasons("step40_jump")
  assert R.STOCK_LKAS_NOT_ENGAGED in reasons("inhibit") and R.PROTOCOL in reasons("protocol")
  assert not any(d[0] & 0x20 for d in datas("bit5off"))                # a frame the loop does not take: never steers
  assert any(d[0] & 0x10 for d in datas("clamp"))                       # the EPS clamp acted
  assert {d[0] & 3 for d in datas("step")} == {0, 1}                    # boots in stock, switches to MODE 1 at idle


# --- startup selection ---

def test_angle_setting_selects_angle_mode_on_modified_clarity_only(angle_file):
  ci = clarity()
  assert ci.CP.flags & HondaFlags.MEPS_ANGLE_MODE and ci.CP.steerControlType == structs.CarParams.SteerControlType.angle
  assert ci.CC.angle_sender is not None and ci.CS.eps_cal_status.angle
  stock = clarity(b'39990-TRW-A020\x00\x00')
  assert not stock.CP.flags & HondaFlags.MEPS_ANGLE_MODE and stock.CP.steerControlType == structs.CarParams.SteerControlType.torque
  assert stock.CC.angle_sender is None


def test_clarity_torque_ptm_image_never_runs_angle_mode(angle_file):
  # the Clarity is like the rest of the fleet: only the '+' angle image can run angle mode, whatever the setting says
  ci = clarity(MODIFIED)
  assert not ci.CP.flags & HondaFlags.MEPS_ANGLE_MODE and ci.CP.steerControlType == structs.CarParams.SteerControlType.torque
  assert ci.CC.angle_sender is None and not ci.CS.eps_cal_status.angle
  assert ci.CP.flags & HondaFlags.EPS_MODIFIED   # still the torque PTM interlock car


def test_angle_setting_off_keeps_torque_mode():
  ci = clarity()
  assert not ci.CP.flags & HondaFlags.MEPS_ANGLE_MODE and ci.CP.steerControlType == structs.CarParams.SteerControlType.torque
  assert ci.CC.angle_sender is None and not ci.CS.eps_cal_status.angle


# --- interlock in angle mode ---

def test_no_status_frame_faults_in_angle_mode(angle_file):
  ci = clarity(); f = Feed(ci)
  assert all(s.steerFaultTemporary for s in f.run([None] * 20))
  assert ci.CS.eps_cal_status.fault == "no_status" and not ci.CS.eps_cal_status.angle_ready


def test_emulator_run_ready_only_once_the_eps_runs_mode_1(angle_file):
  ci = clarity(); f = Feed(ci)
  ds = datas("step")
  running = []
  for i, d in enumerate(ds):
    s = run_status(ci, f, d, i)
    assert s.steerFaultTemporary == ((d[0] & 3) != 1 or bool(d[0] & 0x40)), (i, d.hex())
    running.append(ci.CS.eps_cal_status.loop_running)
  assert ci.CS.eps_cal_status.angle_ready
  assert running[-1] == bool(ds[-1][0] & 0x20)


@pytest.mark.parametrize("name,reason", [("step40_jump", "JUMP"), ("stale200", "STALE"), ("invalid", "ANGLE_INVALID")])
def test_eps_angle_fault_faults_openpilot(angle_file, name, reason):
  ci = clarity(); f = Feed(ci)
  ds = datas(name)
  seen = set()
  for i, d in enumerate(ds):
    s = run_status(ci, f, d, i)
    assert s.steerFaultTemporary == ((d[0] & 3) != 1 or bool(d[0] & 0x40)), (i, d.hex())
    seen.add(ci.CS.eps_cal_status.fault)
  assert f"angle_fault ({reason})" in seen


@pytest.mark.parametrize("build,mode", [(0x04, 3), (0x05, 4), (0x06, 3), (0x08, 3), (0x09, 3), (0x0A, 3)])
def test_v1_angle_builds_never_steer(angle_file, build, mode):
  ci = clarity(); f = Feed(ci)
  f.run([v1(mode, mode, build, counter=k % 4, b0_extra=8) for k in range(10)])     # layout 3, loop running
  assert ci.CS.eps_cal_status.fault == "unsupported_build" and not ci.CS.eps_cal_status.angle_ready
  for _ in range(10):
    _, d = e4(ci, True, 10.0, 0.0)
    assert standby(d)


# --- 0xE4 angle target ---

def test_no_payload_until_the_eps_is_ready(angle_file):
  ci = clarity()
  Feed(ci).run([v4(mode=0, steering=False, reason=2, counter=k % 4) for k in range(6)])   # EPS still in stock mode
  for _ in range(20):
    _, f = e4(ci, True, 30.0, 5.0)
    assert standby(f)                                                    # nothing an EPS could read as torque or a target


def test_idle_frames_are_standby(angle_file):
  ci = clarity(); ready(ci)
  for _ in range(10):
    _, f = e4(ci, False, 30.0, 5.0)
    assert standby(f)


def test_engage_starts_at_the_measured_angle_and_fades_in(angle_file):
  ci = clarity(); ready(ci)
  e4(ci, False, 0.0, 12.3)
  raws = []
  for _ in range(300):
    _, f = e4(ci, True, 20.0, 12.3, v=10.0)
    assert f[2] == DRIVE and f[3] == 0                                    # angle marker + DRIVE, no request, byte 3 0
    raws.append(struct.unpack(">h", f[0:2])[0])
  ang = [r / cam.RAW_PER_DEG for r in raws]
  assert ang[0] == pytest.approx(12.3, abs=0.051)                        # first target = the measured angle
  assert max(np.diff(ang[:10])) <= 0.11                                  # no jump: starts at rest, accelerates (0.1 deg raw)
  assert ang[-1] == pytest.approx(20.0, abs=0.051)


def trajectory(v, des, n, meas=0.0, rate0=0.0):
  s = cam.AngleModeSender(PROFILE); s.update(False, 0.0, meas, v, True, rate0)
  return np.array([s.update(True, des(k), meas, v, True)[0] / cam.RAW_PER_DEG for k in range(n)]), s


@pytest.mark.parametrize("v", [2.0, 8.0, 15.0, 30.0])
def test_target_rate_and_acceleration_limits(v):
  a, s = trajectory(v, lambda k: 60.0 * np.sign(np.sin(k / 40.0)), 600)   # repeated big reversals (a twitchy model)
  w = []; acc = []
  ex = cam.AngleModeSender(PROFILE); ex.update(False, 0.0, 0.0, v, True)
  prev_a = prev_w = 0.0
  for k in range(600):                                                   # exact (unrounded) trajectory
    ex.update(True, 60.0 * np.sign(np.sin(k / 40.0)), 0.0, v, True)
    w.append((ex.apply_angle - prev_a) / 0.01); acc.append((w[-1] - prev_w) / 0.01); prev_a, prev_w = ex.apply_angle, w[-1]
  assert max(map(abs, w)) <= float(np.interp(v, cam._VT, cam.TARGET_RATE_DEG_S)) + 1e-6
  assert max(map(abs, acc)) <= float(np.interp(v, cam._VT, cam.TARGET_ACCEL_DEG_S2)) + 1e-6


def test_engage_fade_limits_rate_and_acceleration_at_first():
  ex = cam.AngleModeSender(PROFILE); ex.update(False, 0.0, 0.0, 5.0, True)
  w = []; prev = 0.0
  for k in range(int(cam.ENGAGE_S / 0.01)):
    ex.update(True, 100.0, 0.0, 5.0, True); w.append((ex.apply_angle - prev) / 0.01); prev = ex.apply_angle
  fade = lambda k: cam.ENGAGE_FLOOR + (1 - cam.ENGAGE_FLOOR) * k * 0.01 / cam.ENGAGE_S
  for k, x in enumerate(w):
    assert abs(x) <= fade(k) * float(np.interp(5.0, cam._VT, cam.TARGET_RATE_DEG_S)) + 1e-6
  assert w[0] <= cam.ENGAGE_FLOOR * float(np.interp(5.0, cam._VT, cam.TARGET_ACCEL_DEG_S2)) * 0.01 + 1e-6


def test_engage_carries_the_wheel_rate():
  for w0 in (15.0, 80.0):                                                # driver lets go with the wheel moving
    ex = cam.AngleModeSender(PROFILE); ex.update(False, 0.0, 10.0, 8.0, True, w0)
    ex.update(True, 100.0, 10.0, 8.0, True)
    a_floor = cam.ENGAGE_FLOOR * float(np.interp(8.0, cam._VT, cam.TARGET_ACCEL_DEG_S2))
    assert abs(ex.apply_rate - w0) <= a_floor * 0.01 + 1e-6               # continues from the wheel's rate, no jolt


def test_no_overshoot_on_a_step():
  a, _ = trajectory(10.0, lambda k: 30.0, 600)
  assert a.max() <= 30.0 + 0.051 and a[-1] == pytest.approx(30.0, abs=0.051)


@pytest.mark.parametrize("v", [2.0, 5.0, 10.0, 15.0, 25.0, 35.0])
def test_steps_stay_inside_the_eps_jump_threshold(angle_file, v):
  ci = clarity(); ready(ci)
  e4(ci, False, 0.0, 0.0, v=v)
  prev = 0.0; worst = 0.0
  for k in range(300):
    des = 15.0 * np.sign(np.sin(k / 25.0))                               # repeated large steps
    act, f = e4(ci, True, des, 0.0, v=v)
    a = struct.unpack(">h", f[0:2])[0] / cam.RAW_PER_DEG
    worst = max(worst, abs(a - prev)); prev = a
    assert act.steeringAngleDeg == pytest.approx(a, abs=0.051)
  jt = float(np.interp(v, cam._V, cam.EPS_JUMP_DEG))
  assert worst <= 0.6 * jt + 0.1                                         # the EPS allows >= 0.8 x JT per frame


@pytest.mark.parametrize("v", [5.0, 12.0, 20.0, 30.0])
def test_target_is_clamped_inside_the_eps_lateral_accel_clamp(angle_file, v):
  ci = clarity(); ready(ci)
  e4(ci, False, 0.0, 0.0, v=v)
  for _ in range(3000):
    _, f = e4(ci, True, 600.0, 0.0, v=v)
  a = struct.unpack(">h", f[0:2])[0] / cam.RAW_PER_DEG
  assert a == pytest.approx(cam.angle_limit(v, PROFILE), abs=0.06)


def test_no_engage_while_the_wheel_is_beyond_the_limit(angle_file):
  # parity rule: panda's 3.6 m/s^2 limit is absolute and the first target must be within one step of the wheel, so with
  # the wheel beyond the limit no frame could pass: the request stays down (all-zero frame) until the wheel is inside,
  # then the engage starts at the wheel (review Q-2; the Hyundai EV9 path gates its request the same way)
  ci = clarity(); ready(ci)
  e4(ci, False, 0.0, 40.0, v=30.0)
  for _ in range(50):
    _, f = e4(ci, True, 40.0, 40.0, v=30.0)                             # 30 m/s, wheel at 40 deg (linear limit 18.2)
    assert standby(f)
  _, f = e4(ci, True, 40.0, 10.0, v=30.0)                               # wheel back inside: engage at the wheel
  assert f[2] == DRIVE
  assert struct.unpack(">h", f[0:2])[0] / cam.RAW_PER_DEG == pytest.approx(10.0, abs=cam.std_angle_step(30.0, PROFILE) + 0.06)
  for _ in range(400):
    _, f = e4(ci, True, 40.0, 10.0, v=30.0)
    assert abs(struct.unpack(">h", f[0:2])[0] / cam.RAW_PER_DEG) <= cam.std_angle_limit(30.0, PROFILE) + 0.06
  assert struct.unpack(">h", f[0:2])[0] / cam.RAW_PER_DEG == pytest.approx(cam.angle_limit(30.0, PROFILE), abs=0.06)


def test_driver_press_changes_nothing_in_the_frames_with_follow_off(angle_file):
  # build 0x15 owns the override law: with Follow Wheel During Override off a press keeps the frames DRIVE with the plan as
  # the target (never YIELD, no follow of the wheel); the EPS lets go of the wheel by itself
  import dataclasses
  from opendbc.car.honda.meps.modified_eps import DEFAULT_SETTINGS
  ci = clarity(); ready(ci)
  ci.CC.modified_eps_settings = type("S", (), {"current": lambda self: dataclasses.replace(DEFAULT_SETTINGS, override_follow=False)})()
  e4(ci, False, 0.0, 0.0)
  for _ in range(100):
    _, f = e4(ci, True, 10.0, 0.0)
  assert f[2] == DRIVE
  for _ in range(50):
    _, f = e4(ci, True, 10.0, -5.0, pressed=True)
    assert f[2] == DRIVE and f[3] == 0
  assert struct.unpack(">h", f[0:2])[0] / cam.RAW_PER_DEG == pytest.approx(10.0, abs=0.5)
  for _ in range(300):
    _, f = e4(ci, True, 10.0, -5.0)
    assert f[2] == DRIVE


def test_follow_is_off_without_settings_and_by_default(angle_file):
  # openpilot switches Follow Wheel During Override on through the attached settings (for the Accord only); a controller
  # without settings, or with the default settings, never follows the wheel
  from opendbc.car.honda.meps.modified_eps import DEFAULT_SETTINGS
  assert DEFAULT_SETTINGS.override_follow is False
  ci = clarity(); ready(ci)
  assert ci.CC.modified_eps_settings is None
  e4(ci, False, 0.0, 0.0)
  for _ in range(100):
    e4(ci, True, 10.0, 0.0)
  for _ in range(50):
    _, f = e4(ci, True, 10.0, -20.0, pressed=True)
  assert struct.unpack(">h", f[0:2])[0] / cam.RAW_PER_DEG == pytest.approx(10.0, abs=0.5)   # the plan, not the wheel


def test_driver_press_keeps_drive_and_the_target_follows_the_wheel(angle_file):
  # Follow Wheel During Override on: a press keeps the frames DRIVE (never YIELD; STANDBY would lose the EPS's
  # damping of the spring-back) and the target follows the wheel, so the EPS has nothing to pull against while the driver
  # steers; after the release the loop takes the wheel back from where the driver left it.
  import dataclasses
  from opendbc.car.honda.meps.modified_eps import DEFAULT_SETTINGS
  ci = clarity(); ready(ci)
  ci.CC.modified_eps_settings = type("S", (), {"current": lambda self: dataclasses.replace(DEFAULT_SETTINGS, override_follow=True)})()
  e4(ci, False, 0.0, 0.0)
  for _ in range(100):
    _, f = e4(ci, True, 10.0, 0.0)
  assert f[2] == DRIVE
  for _ in range(50):
    _, f = e4(ci, True, 10.0, -5.0, pressed=True)
    assert f[2] == DRIVE and f[3] == 0
  assert struct.unpack(">h", f[0:2])[0] / cam.RAW_PER_DEG == pytest.approx(-5.0, abs=0.15)
  sent = []
  for _ in range(300):
    _, f = e4(ci, True, 10.0, -5.0)
    assert f[2] == DRIVE
    sent.append(struct.unpack(">h", f[0:2])[0] / cam.RAW_PER_DEG)
  assert abs(sent[0] - (-5.0)) < 0.5                # the release starts at the wheel, not at the plan
  assert sent[-1] == pytest.approx(10.0, abs=0.15)  # and the loop is back on the plan after the hand-back


def test_follow_off_is_the_sender_without_the_press_argument():
  # override_follow False (the default of update()): driver_pressed changes nothing, frame for frame
  a, b = cam.AngleModeSender(PROFILE), cam.AngleModeSender(PROFILE)
  for k in range(600):
    lat = k > 5; des = 20.0 * np.sin(k / 60.0); meas = des - 3.0 if 200 < k < 320 else des
    assert a.update(lat, des, meas, 6.0, True, 0.0, cam.ENGAGE_FADE_S) == \
      b.update(lat, des, meas, 6.0, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=200 < k < 320, override_follow=False)


def test_a_press_within_the_gate_is_the_sender_with_follow_off():
  # a press that keeps the wheel within FOLLOW_GATE_DEG of the trajectory: nothing changes
  a, b = cam.AngleModeSender(PROFILE), cam.AngleModeSender(PROFILE)
  for k in range(600):
    lat = k > 5; des = 8.0 * np.sin(k / 60.0); meas = des - 6.0 if 200 < k < 320 else des
    assert a.update(lat, des, meas, 9.0, True, 0.0, cam.ENGAGE_FADE_S) ==       b.update(lat, des, meas, 9.0, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=200 < k < 320, override_follow=True)
    assert not b.follow_open and not b.handback


@pytest.mark.parametrize("v", [cam.FOLLOW_MAX_SPEED, 15.0, 25.0, 33.0])
def test_a_press_at_highway_speed_is_the_sender_with_follow_off(v):
  # from FOLLOW_MAX_SPEED up a press of any size changes nothing
  a, b = cam.AngleModeSender(PROFILE), cam.AngleModeSender(PROFILE)
  for k in range(600):
    lat = k > 5; des = 3.0 * np.sin(k / 60.0); meas = des - 14.0 if 200 < k < 320 else des
    assert a.update(lat, des, meas, v, True, 0.0, cam.ENGAGE_FADE_S) ==       b.update(lat, des, meas, v, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=200 < k < 320, override_follow=True)
    assert not b.follow_open and not b.handback


def test_follow_opens_beyond_the_gate_and_holds_until_the_release():
  s = cam.AngleModeSender(PROFILE)
  s.update(False, 0.0, 0.0, 5.0, True)
  for _ in range(200):
    s.update(True, 0.0, 0.0, 5.0, True, override_follow=True)
  for k in range(1, 100):       # the driver turns the wheel away at 50 deg/s
    w = 0.5 * k
    s.update(True, 0.0, w, 5.0, True, 50.0, driver_pressed=True, override_follow=True)
    assert s.follow_open == (w > cam.FOLLOW_GATE_DEG)
    if not s.follow_open:
      assert s.apply_angle == pytest.approx(0.0, abs=1e-6)        # the trajectory is still the plan
  assert s.out_angle == pytest.approx(49.5, abs=1.0)
  for k in range(100):          # and back to within the gate, still pressing: the target keeps following
    w = 49.5 - 0.45 * k
    s.update(True, 0.0, w, 5.0, True, -45.0, driver_pressed=True, override_follow=True)
    assert s.follow_open and s.apply_angle == w
    assert s.apply_rate == 0.0  # at rest at the wheel: the release does not inherit the wheel's speed
  s.update(True, 0.0, w, 5.0, True, -45.0, override_follow=True)
  assert not s.follow_open and s.handback


def _press(torques, wheel=lambda k: 300.0):
  """A press in a tight turn, plan 30 deg away from the wheel; returns the sender and the frames in which it followed."""
  s = cam.AngleModeSender(PROFILE)
  s.update(False, 270.0, 270.0, 3.0, True)
  for _ in range(300):
    s.update(True, 270.0, 270.0, 3.0, True, override_follow=True, driver_torque=0.0)
  opened = []
  for k, tq in enumerate(torques):
    s.update(True, 270.0, wheel(k), 3.0, True, driver_pressed=True, override_follow=True, driver_torque=tq)
    if s.follow_open:
      opened.append(k)
  return s, opened


def test_a_swinging_torque_sensor_does_not_open_the_follow():
  # 12-24 drive, start of the unwind: 1-3 Nm, 40-60 ms per direction, over the press level. Not a hand: the target stays on the plan
  s, opened = _press([2500.0 if (k // 6) % 2 else -2500.0 for k in range(60)])
  assert not opened and not s.handback
  assert s.apply_angle == pytest.approx(270.0, abs=0.1)
  # one direction with gaps below the level is not a hand either
  assert not _press([2500.0 if k % 10 < 8 else 300.0 for k in range(60)])[1]


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_a_hand_opens_the_follow_after_the_hold_time(sign):
  hold = round(cam.FOLLOW_HOLD_S / cam.DT_CTRL)
  _, opened = _press([sign * 2500.0] * 40)
  assert opened == list(range(hold - 1, 40))
  # a hand after a swing opens it the hold time after the last change of direction
  _, opened = _press([-sign * 2500.0] * 5 + [sign * 2500.0] * 40)
  assert opened[0] == 5 + hold - 1
  # once open it stays open until the release, also when the hand lets the torque drop or reverses it
  _, opened = _press([sign * 2500.0] * 20 + [0.0] * 5 + [-sign * 2500.0] * 10)
  assert opened == list(range(hold - 1, 35))


def test_torque_before_the_press_level_counts_for_the_hold():
  # a hand that builds up its torque has kept its direction before the press is detected: no delay at all
  s = cam.AngleModeSender(PROFILE)
  s.update(False, 270.0, 270.0, 3.0, True)
  for k in range(300):
    s.update(True, 270.0, 270.0, 3.0, True, override_follow=True, driver_torque=1200.0 if k >= 280 else 0.0)
  s.update(True, 270.0, 300.0, 3.0, True, driver_pressed=True, override_follow=True, driver_torque=2100.0)
  assert s.follow_open


def test_each_press_needs_its_own_hold():
  s, opened = _press([2500.0] * 30)
  assert opened
  s.update(True, 270.0, 300.0, 3.0, True, override_follow=True, driver_torque=0.0)
  assert not s.follow_open and not s.press_held
  s.update(True, 270.0, 300.0, 3.0, True, driver_pressed=True, override_follow=True, driver_torque=-2500.0)
  assert not s.follow_open


def test_release_fade_is_shorter_than_the_engage_fade():
  # after a press the effort fade restarts with RELEASE_FADE_S; at engage it runs ENGAGE_FADE_S
  def run(press):
    s = cam.AngleModeSender(PROFILE)
    s.update(False, 0.0, 0.0 if press else 15.0, 3.0, True)
    if press:
      for _ in range(300):
        s.update(True, 0.0, 0.0, 3.0, True, 0.0, cam.ENGAGE_FADE_S, override_follow=True)
      for _ in range(40):   # the driver holds the wheel 15 deg off the plan (beyond FOLLOW_GATE_DEG)
        s.update(True, 0.0, 15.0, 3.0, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=True, override_follow=True)
      assert s.out_angle == pytest.approx(15.0, abs=1e-6)
    out = []
    for _ in range(int(0.3 / cam.DT_CTRL)):
      s.update(True, 45.0, 15.0, 3.0, True, 0.0, cam.ENGAGE_FADE_S, override_follow=True)
      out.append(s.out_angle)
    return out
  rel, eng = run(True), run(False)
  assert rel[0] == pytest.approx(eng[0], abs=0.05)    # both start at the wheel
  assert rel[-1] > eng[-1] + 0.2                     # the release fade hands the wheel back sooner


@pytest.mark.parametrize("v", [1.0, 2.0, 4.9, 5.5, 6.5, 8.0, 10.0, 11.5])
def test_press_follow_respects_the_per_frame_step(v):
  # a wheel moving faster than the follow step: the sent angle follows at most one follow step per frame, which is
  # 0.6 x the EPS jump threshold and never more than the jerk step panda allows
  s = cam.AngleModeSender(PROFILE)
  s.update(False, 0.0, 0.0, v, True)
  s.update(True, 0.0, 0.0, v, True, override_follow=True)
  step = min(0.6 * float(np.interp(v, cam._V, cam.EPS_JUMP_DEG)), cam.std_angle_step(v, PROFILE))
  prev, moved = s.out_angle, 0.0
  for k in range(1, 30):
    s.update(True, 0.0, -8.0 * k, v, True, -800.0, driver_pressed=True, override_follow=True)
    assert abs(s.out_angle - prev) <= step + 1e-9
    moved = max(moved, abs(s.out_angle - prev))
    prev = s.out_angle
  assert moved == pytest.approx(step, abs=1e-6)   # and it does use the whole step


def test_press_follow_keeps_up_with_a_fast_hand():
  # 12-23 drives: hands unwinding at 230-550 deg/s. At 240 deg/s the target is on the wheel again within 0.2 s of the
  # hand slowing down, where the reference-slew step (1.53 deg/frame) was still 60 deg behind
  assert cam.FOLLOW_STEP_DEG[0] == pytest.approx(2.4) and max(cam.ANGLE_STEP_DEG) == pytest.approx(1.53)
  s = cam.AngleModeSender(PROFILE)
  s.update(False, 0.0, 300.0, 3.0, True)
  wheel = 300.0
  for k in range(150):   # 0.3 s settling on the plan, then the hand: 0.5 s at 350 deg/s, 0.4 s at 100 deg/s
    rate = 0.0 if k < 30 else (-350.0 if k < 80 else -100.0)
    wheel += rate * cam.DT_CTRL
    s.update(True, 300.0, wheel, 3.0, True, rate, cam.ENGAGE_FADE_S, driver_pressed=k >= 30, override_follow=True)
    if k == 79:
      assert 50.0 < s.out_angle - wheel < 60.0     # behind while the hand is faster than the step
  assert abs(s.out_angle - wheel) < 2.5            # caught up before the release


@pytest.mark.parametrize("v", [3.0, 6.0, 9.0, 11.5])
def test_handback_closes_on_the_plan_within_the_jerk_and_rate_cap(v):
  # after a press the trajectory closes on a steady plan no faster than HANDBACK_JERK (as a share of the 3.6 m/s^2 angle
  # per second) and HANDBACK_RATE_DEG_S, and the normal limits return once it is back on the plan
  s = cam.AngleModeSender(PROFILE); gap = min(20.0, 0.8 * cam.std_angle_limit(v, PROFILE))
  s.update(False, 0.0, 0.0, v, True)
  for _ in range(30):
    s.update(True, 0.0, gap, v, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=True, override_follow=True)
  assert s.out_angle == pytest.approx(gap, abs=1e-6) and s.handback
  cap = min(cam.HANDBACK_RATE_DEG_S, cam.HANDBACK_JERK / cam.MAX_LATERAL_ACCEL * cam.std_angle_limit(v, PROFILE))
  prev, n = s.apply_angle, 0
  while s.handback and n < 3000:
    s.update(True, 0.0, s.out_angle, v, True, 0.0, cam.ENGAGE_FADE_S, override_follow=True)   # the wheel follows the target
    assert abs(s.apply_angle - prev) <= cap * cam.DT_CTRL + 1e-6
    prev = s.apply_angle; n += 1
  assert not s.handback and abs(s.apply_angle) < 1.0 and n * cam.DT_CTRL < gap / cap + 2.0


def test_handback_never_holds_back_a_wheel_rolling_toward_the_plan():
  # after the release the wheel unwinds toward the plan at 120 deg/s, faster than the hand-back cap: the trajectory goes
  # with it (and stops at the plan), instead of the command pulling the wheel back
  v = 5.0; s = cam.AngleModeSender(PROFILE)
  s.update(False, 0.0, 0.0, v, True)
  for _ in range(30):
    s.update(True, 0.0, 100.0, v, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=True, override_follow=True)
  wheel = 100.0
  for _ in range(60):
    wheel -= 1.2
    s.update(True, 0.0, wheel, v, True, -120.0, cam.ENGAGE_FADE_S, override_follow=True)
    assert s.apply_angle <= wheel + 1e-9 and s.out_angle <= wheel + 1.5 + 1e-9   # never behind the wheel (one frame of step at most)
  past = 0.0
  for _ in range(60):           # the wheel overshoots the plan: the trajectory brakes from the closing rate and settles on the plan
    wheel -= 1.2
    s.update(True, 0.0, wheel, v, True, -120.0, cam.ENGAGE_FADE_S, override_follow=True)
    past = max(past, -s.apply_angle)
  assert past < 2.5             # it does not go along with the wheel (0.7 deg at 40 deg/s, 2.1 deg at 80)
  assert wheel < -35.0 and s.apply_angle == pytest.approx(0.0, abs=1e-6)


def test_handback_follows_a_plan_that_is_itself_moving():
  # the cap is a CLOSING rate: a plan unwinding at 100 deg/s out of a turn is followed at its own rate plus the cap
  v = 5.0; s = cam.AngleModeSender(PROFILE)
  s.update(False, 0.0, 0.0, v, True)
  for _ in range(30):
    s.update(True, -150.0, -100.0, v, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=True, override_follow=True)
  ref = cam.AngleModeSender(PROFILE)                   # the same plan with no press: the trajectory's normal lag behind a ramp
  ref.update(False, 0.0, -150.0, v, True)
  plan, rates = -150.0, []
  for _ in range(220):
    plan += 100.0 * cam.DT_CTRL; prev = s.apply_angle
    s.update(True, plan, s.out_angle, v, True, 0.0, cam.ENGAGE_FADE_S, override_follow=True)
    ref.update(True, plan, ref.out_angle, v, True, 0.0, cam.ENGAGE_FADE_S)
    rates.append((s.apply_angle - prev) / cam.DT_CTRL)
  assert max(rates) > cam.HANDBACK_RATE_DEG_S + 30.0 and max(rates) <= cam.HANDBACK_RATE_DEG_S + 100.0 + 1e-6
  assert s.apply_angle == pytest.approx(ref.apply_angle, abs=1.0)   # it caught the moving plan instead of trailing it at the capped rate


def test_fault_mid_drive_stops_the_target_at_once(angle_file):
  ci = clarity(); f6 = ready(ci)
  e4(ci, False, 0.0, 0.0)
  for _ in range(60):
    _, f = e4(ci, True, 5.0, 0.0)
  assert f[2] == DRIVE
  f6.run([v4(fault=True, steering=False, reason=4, counter=k % 4) for k in range(8, 10)])   # EPS reports FAULT (JUMP)
  assert ci.CS.eps_cal_status.fault == "angle_fault (JUMP)"
  _, f = e4(ci, True, 5.0, 0.0)
  assert standby(f)


def test_loop_not_running_faults_after_100ms(angle_file):
  # a request the loop never takes up (bit lost, mode not reached) would otherwise be a silent no-steer (audit S-4)
  ci = clarity()
  f6 = ready(ci)
  e4(ci, False, 0.0, 0.0)
  _, f = e4(ci, True, 0.0, 0.0)
  assert f[2] == DRIVE and ci.CS.eps_cal_status.request_sent
  f6.run([v4(steering=False, reason=1, counter=k % 4) for k in range(8, 13)])   # 5 status frames = 10 carState updates
  assert ci.CS.eps_cal_status.fault == ""
  f6.run([v4(steering=False, reason=1, counter=1)])
  assert ci.CS.eps_cal_status.fault == "loop_not_running (NO_REQUEST)" and not ci.CS.eps_cal_status.angle_ready
  _, f = e4(ci, True, 0.0, 0.0)
  assert standby(f)                                                      # the target stops, which clears the fault
  f6.run([v4(steering=False, reason=1, counter=k % 4) for k in range(2, 4)])
  assert ci.CS.eps_cal_status.fault == "" and ci.CS.eps_cal_status.angle_ready


def test_loop_not_running_without_a_request_is_not_a_fault(angle_file):
  ci = clarity()
  f6 = ready(ci)
  for k in range(20):
    e4(ci, False, 0.0, 0.0)
    f6.run([v4(steering=False, reason=1, counter=k % 4)])
  assert ci.CS.eps_cal_status.fault == ""


def test_angle_mode_sets_the_panda_angle_bit():
  from opendbc.car.honda.stock_aol import qualified
  from opendbc.car.honda.values import HondaSafetyFlags
  bit = int(HondaSafetyFlags.ANGLE)
  off = cam.apply_angle_mode(params(CAR.HONDA_CLARITY, [eps(MODIFIED)]), False)
  on = apply(ANGLE_IMAGE, True)
  stock = cam.apply_angle_mode(params(CAR.HONDA_CLARITY, [eps(b'39990-TRW-A020\x00\x00')]), True)
  assert on.safetyConfigs[-1].safetyParam & bit and not off.safetyConfigs[-1].safetyParam & bit
  assert not stock.safetyConfigs[-1].safetyParam & bit                   # stock EPS firmware: no angle mode, no bit
  assert on.safetyConfigs[-1].safetyParam & angle_param_mask(on.safetyConfigs[-1].safetyParam) == bit | safety_param_bits(PROFILE)
  assert on.safetyConfigs[-1].safetyParam & ~angle_param_mask(on.safetyConfigs[-1].safetyParam) == off.safetyConfigs[-1].safetyParam
  # AOL qualification sees the Nidec word without the angle bits, and the bits must match the flag
  for cp in (on, off):
    cp.alternativeExperience = 32
  assert qualified(on) == qualified(off)
  off.safetyConfigs[-1].safetyParam |= bit
  assert not qualified(off)


def test_angle_mode_reports_the_angle_lateral_limit():
  # the UI torque bar scales its angle-mode estimate by CP.maxLateralAccel, as on the other angle cars
  from opendbc.car.lateral import ISO_LATERAL_ACCEL
  off = cam.apply_angle_mode(params(CAR.HONDA_CLARITY, [eps(MODIFIED)]), False)
  on = apply(ANGLE_IMAGE, True)
  stock = cam.apply_angle_mode(params(CAR.HONDA_CLARITY, [eps(b'39990-TRW-A020\x00\x00')]), True)
  assert on.maxLateralAccel == ISO_LATERAL_ACCEL == 3.0
  assert off.maxLateralAccel == stock.maxLateralAccel != on.maxLateralAccel   # torque mode / stock EPS: unchanged
  assert abs(off.maxLateralAccel - 0.325) < 0.01                               # the Accord's measured max (substitute.toml)


def test_angle_mode_with_a_pedal_qualifies_like_the_pedal_alone():
  # the owner's Clarity (11-21 parity drive: no lateral): panda now installs 7 RX checks + the AOL pair, so angle mode +
  # pedal must qualify exactly as the pedal alone did (544 -> 544 | the angle bits, alternativeExperience 32)
  from opendbc.car.honda.stock_aol import qualified
  from opendbc.car.honda.nidec_interceptor import qualified as interceptor_qualified
  from opendbc.car.honda.values import HondaFlags, HondaSafetyFlags
  cps = [apply(ANGLE_IMAGE if angle else MODIFIED, angle) for angle in (False, True)]
  for cp in cps:
    cp.alternativeExperience = 32
    cp.flags |= HondaFlags.GAS_INTERCEPTOR.value
    cp.safetyConfigs[-1].safetyParam |= int(HondaSafetyFlags.GAS_INTERCEPTOR | HondaSafetyFlags.NIDEC_PEDAL_AOL)
    cp.pcmCruise = False
  assert [cp.safetyConfigs[-1].safetyParam for cp in cps] == [544, 544 | int(HondaSafetyFlags.ANGLE) | safety_param_bits(PROFILE)]
  assert qualified(cps[0]) and qualified(cps[1])
  assert interceptor_qualified(cps[0]) and interceptor_qualified(cps[1])
  # the angle bit must match the flag, on both checks
  cps[1].safetyConfigs[-1].safetyParam &= ~int(HondaSafetyFlags.ANGLE)
  assert not qualified(cps[1]) and not interceptor_qualified(cps[1])


def test_torque_mode_frames_unchanged():
  ci = clarity()
  ci.update([])
  ci.CS.out = structs.CarState(vEgo=15.0).as_reader()
  cc = structs.CarControl(latActive=True)
  cc.actuators.torque = 0.3
  _, frames = ci.apply(cc.as_reader(), 1_000_000_000)
  f = next(bytes(x[1]) for x in frames if x[0] == 0xE4)
  assert f[3] == 0x00 and f[2] & 0x0C != 0x0C                            # no angle marker in torque mode


def test_angle_setting_leaves_other_hondas_alone():
  cp = params(CAR.HONDA_CIVIC_BOSCH, [])
  flags, sct = cp.flags, cp.steerControlType
  cam.apply_angle_mode(cp, True)
  assert cp.flags == flags and cp.steerControlType == sct


# Owner rule 11-18: no angle request ever leaves openpilot unless the EPS build itself reports angle support and runs it.
NOT_ANGLE_CAPABLE = {
  "no 0x6A4 (stock, CleanPTM, P1)": [None] * 20,
  "MM 0x02 in torque mode (v1)": [v1(1, 1, 0x02, counter=k % 4) for k in range(10)],
  "MM 0x02 stock mode (v1)": [v1(0, 0, 0x02, counter=k % 4) for k in range(10)],
  "0x0A in mode 3 (v1)": [v1(3, 3, 0x0A, counter=k % 4, b0_extra=8) for k in range(10)],
  "unknown layout-4 build claiming MODE 1": [v4(build=0x0F, counter=k % 4) for k in range(10)],
  "v2 build 0x0B in MODE 1": [v4(build=0x0B, counter=k % 4) for k in range(10)],
  "v2 build 0x0D in MODE 1": [v4(build=0x0D, counter=k % 4) for k in range(10)],
  "prototype build 0x0E in MODE 1": [v4(build=0x0E, counter=k % 4) for k in range(10)],
  "0x15 still in stock mode (switch pending)": [v4(mode=0, steering=False, reason=2, counter=k % 4) for k in range(10)],
  "0x15 in MODE 1 with the FAULT bit": [v4(fault=True, steering=False, reason=5, counter=k % 4) for k in range(10)],
}


@pytest.mark.parametrize("state", NOT_ANGLE_CAPABLE)
def test_no_angle_request_unless_the_build_reports_angle_support(angle_file, state):
  ci = clarity(); f = Feed(ci)
  f.run(NOT_ANGLE_CAPABLE[state])
  assert not ci.CS.eps_cal_status.angle_ready and ci.CS.eps_cal_status.fault, state
  for k in range(30):                                  # lateral active, a real target, the wheel elsewhere
    _, d = e4(ci, True, 20.0 + k, 0.0)
    assert standby(d), (state, d.hex())                # no target, no request: STANDBY, which any other build ignores


@pytest.mark.parametrize("setting", [dict(), dict(min_steer_speed_mph=0), dict(angle_rate_limit_deg_s=0.0)])
def test_press_never_yields_whatever_the_angle_settings(angle_file, setting):
  # the EPS owns the override law: the frames stay DRIVE whatever the angle-mode settings say (there are no override settings)
  import dataclasses
  from opendbc.car.honda.meps.modified_eps import DEFAULT_SETTINGS
  ci = clarity(); ready(ci)
  ci.CC.modified_eps_settings = type("S", (), {"current": lambda self: dataclasses.replace(DEFAULT_SETTINGS, **setting)})()
  e4(ci, False, 0.0, 0.0)
  for _ in range(100):
    _, f = e4(ci, True, 10.0, 0.0)
  assert f[2] == DRIVE
  for _ in range(50):
    _, f = e4(ci, True, 10.0, -5.0, pressed=True)
    assert f[2] == DRIVE and f[3] == 0 and f[2] != YIELD


def test_engage_fade_is_the_fixed_engage_time(angle_file):
  # the angle engage fade is cam.ENGAGE_FADE_S (there is no Override Fade Up setting any more)
  fade_up = cam.ENGAGE_FADE_S
  ci = clarity(); ready(ci)
  e4(ci, False, 0.0, 0.0, v=5.0)
  ex = ci.CC.angle_sender; w = []; prev = 0.0
  for _ in range(600):
    e4(ci, True, 350.0, 0.0, v=5.0); w.append(abs(ex.apply_angle - prev) / 0.01); prev = ex.apply_angle
  full = min(float(np.interp(5.0, cam._VT, cam.TARGET_RATE_DEG_S)), float(np.interp(5.0, cam._V, cam.ANGLE_STEP_DEG)) / 0.01)
  t_full = next(k for k, x in enumerate(w) if x >= 0.99 * full) * 0.01      # first time the full rate is reached
  assert t_full >= 0.6 * fade_up                                         # the limits fade over ENGAGE_FADE_S


@pytest.mark.parametrize("limit", [0.0, 40.0])
def test_steering_angle_rate_limit_caps_the_target_in_carcontroller(angle_file, limit):
  # Night Star "Steering Angle Rate Limit" (HondaEpsAngleRateLimit): applied to the angle target in CarController
  import dataclasses
  from opendbc.car.honda.meps.modified_eps import DEFAULT_SETTINGS
  ci = clarity(); ready(ci)
  ci.CC.modified_eps_settings = type("S", (), {"current": lambda self: dataclasses.replace(DEFAULT_SETTINGS, angle_rate_limit_deg_s=limit)})()
  e4(ci, False, 0.0, 0.0, v=5.0)
  ex = ci.CC.angle_sender; w = []; prev = 0.0
  for _ in range(400):
    e4(ci, True, 300.0, 0.0, v=5.0); w.append(abs(ex.apply_angle - prev) / 0.01); prev = ex.apply_angle
  cap = min(float(np.interp(5.0, cam._VT, cam.TARGET_RATE_DEG_S)), float(np.interp(5.0, cam._V, cam.ANGLE_STEP_DEG)) / 0.01)
  if limit:
    assert max(w) <= limit + 1e-6 and max(w) > 0.99 * limit
  else:
    assert max(w) > 0.99 * cap                                           # 0 = off: only the sender's own cap


# --- '+' software ID (39990+TRW+A020, PTM 2.0 / angle PTM marker): same application as ',' ---
PTM2 = b'39990+TRW+A020\x00\x00'


def test_ptm2_id_is_the_same_modified_clarity():
  from opendbc.car.honda.fingerprints import FW_VERSIONS
  from opendbc.car.structs import CarParams
  assert PTM2 in FW_VERSIONS[CAR.HONDA_CLARITY][(CarParams.Ecu.eps, 0x18da30f1, None)]
  a, b = params(CAR.HONDA_CLARITY, [eps(PTM2)]), params(CAR.HONDA_CLARITY, [eps(MODIFIED)])
  assert a.flags & HondaFlags.EPS_MODIFIED and a.flags == b.flags                       # modified, same flags


def test_ptm2_id_gets_angle_mode(angle_file):
  ci = clarity(PTM2)
  assert ci.CP.flags & HondaFlags.MEPS_ANGLE_MODE and ci.CC.angle_sender is not None


# --- effort fade: sent = wheel + w * (trajectory - wheel), w smoothstep 0 -> 1 over engage_s ---

def _release(engage_s, effort_fade=True, frames=120, v=8.0):
  s = cam.AngleModeSender(PROFILE)
  wheel, rate = -37.0, 100.0                       # car e8/e9: released 35-60 deg from the target, wheel still moving
  s.update(False, 2.0, wheel, v, True, measured_rate_deg_s=rate)
  log = []
  for _ in range(frames):
    wheel += rate * cam.DT_CTRL
    rate *= 0.97
    _, req = s.update(True, 2.0, wheel, v, True, measured_rate_deg_s=rate, engage_s=engage_s, effort_fade=effort_fade)
    log.append((wheel, s.apply_angle, s.out_angle, float(req)))
  return np.array(log)


def test_effort_fade_starts_at_the_wheel_and_hands_over_to_the_trajectory():
  L = _release(0.5)
  gap = np.abs(L[:, 2] - L[:, 0])                  # what the EPS loop sees as its error
  traj_gap = np.abs(L[:, 1] - L[:, 0])
  assert gap[0] < 0.05 * max(traj_gap[0], 0.1) + 0.01
  assert np.all(gap[:49] <= traj_gap[:49] + 1e-9)
  assert L[49, 2] == pytest.approx(L[49, 1], abs=1e-9)        # w = 1 at engage_s (50 frames)
  assert np.allclose(L[50:, 2], L[50:, 1], atol=1e-9)


def test_effort_fade_off_or_zero_time_sends_the_trajectory():
  for L in (_release(0.5, effort_fade=False), _release(0.0)):
    assert np.allclose(L[:, 2], L[:, 1], atol=1e-9)


@pytest.mark.parametrize("v", [2.0, 10.0, 20.0])
def test_effort_fade_respects_the_eps_step_limit(v):
  L = _release(1.0, v=v, frames=200)
  step = min(float(np.interp(v, cam._V, cam.ANGLE_STEP_DEG)), cam.std_angle_step(v, PROFILE))
  sent = (L[1:, 3] > 0) & (L[:-1, 3] > 0)          # steps between frames that both carry the request
  assert sent.sum() > 150                            # at 20 m/s the wheel starts beyond the limit: a few frames wait
  assert np.abs(np.diff(L[:, 2]))[sent].max() <= step + 1e-9


def test_below_min_steer_speed_is_standby(angle_file):
  import dataclasses
  from opendbc.car.honda.meps.modified_eps import DEFAULT_SETTINGS
  ci = clarity()
  ci.CC.modified_eps_settings = type("S", (), {"current": lambda self: dataclasses.replace(DEFAULT_SETTINGS, min_steer_speed_mph=10.0)})()
  ready(ci)
  _, d = e4(ci, True, 10.0, 0.0, v=2.0)
  assert standby(d)


def test_min_steer_speed_zero_keeps_steering_at_standstill(angle_file):
  # 0 = no speed gate. At a stop vEgo dithers between 0 and about -1e-5; `v >= 0` dropped the request on every negative
  # sample (Clarity joystick 11-24: request on 0.3 s, off 0.3 s)
  import dataclasses
  from opendbc.car.honda.meps.modified_eps import DEFAULT_SETTINGS
  ci = clarity()
  ci.CC.modified_eps_settings = type("S", (), {"current": lambda self: dataclasses.replace(DEFAULT_SETTINGS, min_steer_speed_mph=0)})()
  ready(ci)
  frames = [e4(ci, True, 10.0, 0.0, v=v)[1] for v in [0.0, -1e-5, 0.0, -3e-6] * 10]
  assert all(d[2] == DRIVE for d in frames)                                           # steering held through the dither


# --- angle mode: the override levels are the settings up to 5 deg and rise to 1.28 x in sharp turns (from 45 deg) ---

def test_angle_mode_threshold_curve():
  from opendbc.car.honda.meps.modified_eps import angle_mode_threshold
  assert [round(angle_mode_threshold(1300, a)) for a in (0, 5, -15, 30, 45, 200)] == [1300, 1300, 1404, 1534, 1664, 1664]


def test_default_levels_match_the_old_single_setting():
  # the old 2000 setting scaled 0.78 / 0.84 / 1.0 at 5 / 15 / 45 deg, and a press ended under 0.4 of that
  from opendbc.car.honda.meps.modified_eps import ANGLE_OVERRIDE_END_TORQUE, ANGLE_OVERRIDE_START_TORQUE, angle_mode_threshold
  for a, old in ((0, 0.78), (15, 0.84), (45, 1.0)):
    assert angle_mode_threshold(ANGLE_OVERRIDE_START_TORQUE, a) == pytest.approx(2000 * old, rel=0.005)
    assert angle_mode_threshold(ANGLE_OVERRIDE_END_TORQUE, a) == pytest.approx(0.4 * 2000 * old, rel=0.005)


def _press_at(ci, angle, torque, n=6):
  from opendbc.can import CANPacker
  pk = CANPacker("honda_clarity_hybrid_2018_can_generated")
  cs = None
  for _ in range(n):
    _press_at.t += 10_000_000
    msgs = [pk.make_can_msg("STEERING_SENSORS", 0, {"STEER_ANGLE": angle, "COUNTER": _press_at.c}),
            pk.make_can_msg("STEER_STATUS", 0, {"STEER_TORQUE_SENSOR": torque, "COUNTER": _press_at.c})]
    _press_at.c = (_press_at.c + 1) % 4
    cs = ci.update([(_press_at.t, [(a, d, b) for a, d, b in msgs])])
  return cs.steeringPressed
_press_at.t, _press_at.c = 3_000_000_000, 0


def test_angle_mode_press_threshold_follows_the_angle_on_the_fixed_defaults(angle_file):
  # the EPS owns the override law: the press detector (it only reports) runs on the fixed levels 1560 / 624, 1.28 x from 45 deg
  ci = clarity()
  assert not hasattr(ci.CS, "modified_eps_settings")
  assert not _press_at(ci, 2.0, 1400)          # 1400 < 1560
  assert _press_at(ci, 2.0, 1700)              # near center 1700 > 1560: a press
  assert _press_at(ci, 2.0, 700, n=50)         # still above the end level 624: still pressed
  assert not _press_at(ci, 2.0, 500, n=12)     # under the end level for 0.1 s: released
  assert not _press_at(ci, 60.0, 1900)         # 60 deg: 1560 x 1.28 = 1997, 1900 is not a press
  assert _press_at(ci, 60.0, 2100)
  assert _press_at(ci, 60.0, 850, n=50)        # 60 deg: the end level rises too (624 -> 799): still above at 850
  assert not _press_at(ci, 60.0, 750, n=12)


def test_torque_mode_press_threshold_is_the_stock_threshold_at_every_angle():
  ci = clarity()                                # Angle Mode off: stock torque mode, the stock threshold (1200)
  assert not _press_at(ci, 2.0, 1100)
  assert _press_at(ci, 2.0, 1300)
  assert not _press_at(ci, 60.0, 0, n=150)
  assert _press_at(ci, 60.0, 1300)             # no angle scaling
  assert not _press_at(ci, 60.0, 1100)


def test_only_v3_and_torque_frames_are_packed():
  # the v2 byte-3 mode / authority, payload bit and stock arm bits are gone from the packer
  import inspect
  from opendbc.car.honda import hondacan
  args = inspect.signature(hondacan.create_steering_control).parameters
  assert not {"eps_mode", "angle_payload", "arm_bits"} & set(args)
  for name in ("AuthorityRamp", "stock_arm_bits", "STOCK_ARM_IMAGES", "ANGLE_PAYLOAD", "HOLD_LIMITS_FADE_S"):
    assert not hasattr(cam, name), name


def _after_override(v, wheel, plan, quick, seconds, follow=True):
  """The driver held the wheel at `wheel` and lets go; the plan is `plan`; the wheel follows the command. Returns the sender and commands."""
  s = cam.AngleModeSender(PROFILE)
  s.update(True, plan, plan, v, True, override_follow=follow, quick_unwind=quick)
  for k in range(300):
    s.update(True, plan, plan + (wheel - plan) * min(1.0, k / 200), v, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=True,
             override_follow=follow, quick_unwind=quick)
  out = []
  for _ in range(round(seconds / cam.DT_CTRL)):
    s.update(True, plan, s.out_angle, v, True, 0.0, cam.ENGAGE_FADE_S, override_follow=follow, quick_unwind=quick)
    out.append(s.out_angle)
  return s, out


@pytest.mark.parametrize("sign", [1, -1])
def test_quicker_unwind_returns_faster_from_a_sharp_turn_and_stops_at_the_plan(sign):
  _, slow = _after_override(2.0, sign * 290.0, 0.0, False, 4.0)
  _, fast = _after_override(2.0, sign * 290.0, 0.0, True, 6.0)
  assert abs(fast[150]) < abs(slow[150]) - 60.0
  assert min(sign * a for a in fast) > -1.0                                       # never past the plan
  steps = [abs(b - a) for a, b in zip(fast, fast[1:], strict=False)]
  assert max(steps) <= cam.UNWIND_RATE_DEG_S * cam.DT_CTRL + 0.05                      # never above the sender's own rate limit
  assert abs(fast[20] - fast[0]) < 6.0                                            # and still starts gently after the release


@pytest.mark.parametrize("v,wheel,plan", [(5.0, 30.0, 0.0), (3.0, 40.0, 120.0), (3.0, -60.0, -200.0), (cam.FOLLOW_MAX_SPEED, 80.0, 0.0), (20.0, 20.0, 0.0)])
def test_quicker_unwind_leaves_other_hand_backs_alone(v, wheel, plan):
  # small angles, a plan further into the turn, and FOLLOW_MAX_SPEED up: the same frames as with the setting off
  assert _after_override(v, wheel, plan, True, 3.0)[1] == _after_override(v, wheel, plan, False, 3.0)[1]


def test_release_and_rack_end_are_for_the_accord_only(angle_file, monkeypatch):
  seen = []
  update = cam.AngleModeSender.update
  monkeypatch.setattr(cam.AngleModeSender, "update", lambda self, *a, **k: (seen.extend((k["eps_release"], k["rack_end"])), update(self, *a, **k))[1])
  ci = clarity()
  ready(ci)
  e4(ci, True, 5.0, 0.0)
  assert seen and not any(seen)


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_rack_end_bounds_the_target(sign):
  # 12-26 drive: the wheel stood at 371 deg, the target went on to 530, and the tracking monitor dropped steering
  from opendbc.car.honda.meps.stock_status import TRACK_DEG, TRACK_REL
  for rack_end, most in ((False, 530.0), (True, cam.RACK_TARGET_MAX_DEG)):
    s = cam.AngleModeSender(PROFILE)
    s.update(False, 0.0, sign * 371.0, 2.0, True)
    for _ in range(600):
      s.update(True, sign * 530.0, sign * 371.0, 2.0, True, 0.0, cam.ENGAGE_FADE_S, rack_end=rack_end)
    assert s.out_angle == pytest.approx(sign * most, abs=0.1)
    assert (abs(s.out_angle) - 371.0 > TRACK_DEG + TRACK_REL * abs(s.out_angle)) != rack_end   # the monitor's bound
  a, b = cam.AngleModeSender(PROFILE), cam.AngleModeSender(PROFILE)
  for k in range(600):                                                          # inside it nothing changes
    want = sign * 400.0 * np.sin(k / 150.0)
    assert a.update(True, want, 0.95 * want, 2.0, True) == b.update(True, want, 0.95 * want, 2.0, True, rack_end=True)


def test_eps_override_follows_the_firmware_rule():
  e = cam.EpsOverride()
  assert not any(e.update(2600.0) for _ in range(4)) and e.update(-2600.0)      # 50 ms beyond 2.55 Nm, either direction
  assert all(e.update(700.0) for _ in range(300))                               # a light hand keeps it
  assert all(e.update(500.0) for _ in range(19)) and not e.update(500.0)        # 0.2 s below 0.6 Nm
  e = cam.EpsOverride()
  assert not any(e.update(t) for t in [2600.0] * 4 + [2500.0] + [2600.0] * 4)   # not in a row


def _light_release(light_s, plan, **kw):
  """A hand holds the wheel at 200 deg, away from the plan, then rests on it with 0.7 Nm for light_s. Returns the sender and the sent angles."""
  s, out = cam.AngleModeSender(PROFILE), []
  s.update(False, 0.0, plan, 3.0, True)
  step = 2.0 * np.sign(200.0 - plan)
  for k in range(150 + round(light_s * 100) + 100):
    wheel = plan + step * min(k, abs(200.0 - plan) / 2.0)
    torque = 3000.0 if k < 120 else 700.0 if k < 150 + light_s * 100 else 0.0
    s.update(True, plan, wheel, 3.0, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=k < 150, override_follow=True, driver_torque=torque, **kw)
    out.append(s.out_angle)
  return s, out


def test_release_waits_for_the_eps():
  _, off = _light_release(1.0, 320.0)
  s, on = _light_release(1.0, 320.0, eps_release=True)
  assert abs(off[245] - 200.0) > 30.0                       # the target left while the EPS was still off
  assert max(abs(a - 200.0) for a in on[150:268]) < 1.0     # it waits at the wheel, until 0.2 s after the hand is off
  assert on[-1] > 210.0 and not s.follow_open               # and then goes to the plan


def test_release_toward_centre_does_not_wait():
  # the wheel springs that way itself: a target that waits is a bump back into the turn (emulator, ux6030g: 21 deg instead of 9)
  assert _light_release(1.0, 0.0, eps_release=True)[1] == _light_release(1.0, 0.0)[1]


def test_release_waits_until_the_target_has_met_the_wheel_but_not_forever(monkeypatch):
  def go(wheel_after, hand=3000.0):
    s = cam.AngleModeSender(PROFILE)
    s.update(False, 0.0, 0.0, 3.0, True)
    for k in range(150):
      s.update(True, 0.0, min(200.0, 2.0 * k), 3.0, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=True, override_follow=True,
               driver_torque=hand, eps_release=True)
    n = 0
    for k in range(200):
      s.update(True, 300.0, wheel_after(k), 3.0, True, 0.0, cam.ENGAGE_FADE_S, override_follow=True, driver_torque=0.0, eps_release=True)
      n += s.follow_open
    return n
  off, most = round(cam.EPS_YIELD_OFF_S / cam.DT_CTRL), round(cam.RELEASE_MEET_S / cam.DT_CTRL)
  assert go(lambda k: 200.0, hand=2000.0) == 0                                   # the EPS never let go: nothing to wait for
  assert go(lambda k: 200.0) == off - 1                                          # at the wheel already
  assert off + 5 < go(lambda k: max(100.0, 200.0 - 5.0 * k)) < off + most
  monkeypatch.setattr(cam, "RELEASE_MEET_S", 0.2)
  assert go(lambda k: 200.0 - 4.5 * k) == pytest.approx(off + 20, abs=1)


def _thrown_back(sign, plan, thrown):
  """A hand holds 300 deg and lets go; the wheel springs to 280 while the plan is still further out, then the plan comes back to plan
  and the EPS's first push throws the wheel outward again by thrown deg in 0.15 s.
  Returns the sent angles and the wheel angles from the moment the EPS pushes again."""
  s = cam.AngleModeSender(PROFILE)
  s.update(False, 0.0, 0.0, 3.0, True)
  off, out, wheels = round(cam.EPS_YIELD_OFF_S / cam.DT_CTRL), [], []
  for k in range(150 + off + 60):
    n = k - 150 - off
    wheel = min(300.0, 2.0 * k) if k < 150 else 300.0 - 20.0 * min(1.0, (k - 150) / off) + thrown * float(np.clip(n / 15.0, 0.0, 1.0))
    s.update(True, sign * (320.0 if n < 0 else plan), sign * wheel, 3.0, True, 0.0, cam.ENGAGE_FADE_S, driver_pressed=k < 150,
             override_follow=True, driver_torque=3000.0 if k < 150 else 0.0, eps_release=True)
    if n >= 0:
      out.append(sign * s.out_angle)
      wheels.append(wheel)
  return np.array(out), np.array(wheels)


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_target_does_not_follow_a_wheel_thrown_outward(sign, monkeypatch):
  # 12-27 drive: the EPS's first push threw the wheel outward by 20 deg, and the target went out with it
  after, wheel = _thrown_back(sign, 100.0, 15.0)
  monkeypatch.setattr(cam, "RELEASE_HOLD_LAG_DEG", 0.0)
  before, _ = _thrown_back(sign, 100.0, 15.0)
  assert wheel.max() == 295.0 and np.diff(before).max() > 0.2 and before.max() > before[0] + 3.0
  assert np.diff(after).max() < 1e-6 and after[-1] < after[0] - 20.0   # never outward, and it goes on to the plan


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_a_wheel_far_out_takes_the_target_along(sign):
  # a hard shove: a target that stays far behind the wheel makes the EPS push hard, and that reads as a hand
  s = cam.AngleModeSender(PROFILE)
  s.update(False, 0.0, 0.0, 3.0, True)
  s.update(True, 0.0, 0.0, 3.0, True, override_follow=True, driver_torque=0.0, eps_release=True)
  s.handback, s.active_frames, s.out_angle, s.apply_angle = True, 0, sign * 100.0, sign * 200.0
  sent = []
  for _ in range(60):
    s.active_frames = 0                                    # the fade has only begun: the target belongs at the wheel
    s.update(True, 0.0, sign * 200.0, 3.0, True, 0.0, cam.ENGAGE_FADE_S, override_follow=True, driver_torque=0.0, eps_release=True)
    sent.append(sign * s.out_angle)
  assert max(sent) == pytest.approx(200.0 - cam.RELEASE_HOLD_LAG_DEG, abs=1.0)


@pytest.mark.parametrize("hand", [0.0, 1500.0])
def test_a_swing_of_the_wheel_is_not_a_hand(hand):
  # 2 Hz, 200 deg/s: the sensor reads +-1.1 Nm from the wheel's inertia alone, one direction for up to 0.25 s
  s, held = cam.AngleModeSender(PROFILE), []
  for k in range(200):
    phase = 4.0 * np.pi * k * cam.DT_CTRL
    torque = hand - cam.WHEEL_INERTIA * 200.0 * 4.0 * np.pi * np.cos(phase)
    held.append((s._driver_holds(True, s._hand_torque(torque, 200.0 * np.sin(phase)), torque), abs(torque)))
  assert any(h for h, _ in held) == bool(hand) and max(t for _, t in held) > 1100.0


def test_a_steady_push_is_a_hand_whatever_the_wheel_speed_says():
  s = cam.AngleModeSender(PROFILE)
  held = [s._driver_holds(True, s._hand_torque(3000.0, 800.0 * (k % 3)), 3000.0) for k in range(40)]   # a wheel speed that jumps about
  assert any(held) and held.index(True) <= round(cam.FOLLOW_HOLD_RAW_S / cam.DT_CTRL)


def turn(v=2.0, stall=300.0, **kw):
  """A plan to 440 deg and back at 300 deg/s with a wheel that stalls at `stall`. Returns sent angles, wheel, plan, sender per frame."""
  s = cam.AngleModeSender(PROFILE); wheel, out = 250.0, []
  s.update(False, 0.0, wheel, v, True)
  plan = [440.0] * 350 + [max(0.0, 440.0 - 3.0 * k) for k in range(300)]
  for p in plan:
    new = float(np.clip(s.out_angle, wheel - 2.5, min(wheel + 2.5, stall))); rate = (new - wheel) / cam.DT_CTRL; wheel = new
    s.update(True, p, wheel, v, True, rate, cam.ENGAGE_FADE_S, override_follow=True, **kw)
    out.append((s.out_angle, wheel, p, s.apply_angle))
  return np.array(out)


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_turn_exit_waits_for_a_stalled_wheel(sign):
  off, on = turn(), turn(turn_exit=True)
  assert off[:350, 3].max() - 300.0 > 100.0                                   # the trajectory runs away from a wheel that cannot follow
  assert on[:350, 3].max() - 300.0 <= cam.TURN_EXIT_LEAD_DEG + 5.0
  leaves = lambda r: int(np.argmax(r[350:, 1] < 295.0))                       # noqa: E731
  assert leaves(on) * cam.DT_CTRL < leaves(off) * cam.DT_CTRL - 0.2           # and the wheel starts out of the turn sooner
  assert np.abs(np.diff(on[:, 0])).max() <= max(cam.ANGLE_STEP_DEG) + 1e-9    # the step panda and the EPS allow still holds
  a, b = cam.AngleModeSender(PROFILE), cam.AngleModeSender(PROFILE)           # left and right are the same
  for s, g in ((a, 1.0), (b, sign)):
    s.update(False, 0.0, 250.0 * g, 2.0, True)
    for p in [440.0] * 200 + [200.0] * 100:
      s.update(True, p * g, 250.0 * g, 2.0, True, 0.0, cam.ENGAGE_FADE_S, turn_exit=True)
  assert a.out_angle == pytest.approx(b.out_angle * sign, abs=1e-9)


def test_turn_exit_leaves_a_wheel_that_follows_alone():
  # the wheel keeps up, winding into the turn and holding: no difference to the setting off
  off, on = turn(stall=500.0), turn(stall=500.0, turn_exit=True)
  assert np.abs(off[:350] - on[:350]).max() < 1e-9


def test_turn_exit_is_off_during_a_press_and_the_hand_back():
  # 12-25 emulator (jar1971): the quick reversal right after a release kicked the wheel, and the kick read as a hand
  def go(**kw):
    s = cam.AngleModeSender(PROFILE); s.update(False, 0.0, 230.0, 4.0, True); out = []
    for k in range(260):
      pressed = k < 120
      s.update(True, 235.0 - (0.0 if k < 90 else 1.5 * (k - 90)), 230.0, 4.0, True, 0.0, cam.ENGAGE_FADE_S,
               driver_pressed=pressed, override_follow=True, driver_torque=2000.0 if pressed else 0.0, **kw)
      out.append((s.out_angle, s.handback))
    return out
  off, on = go(), go(turn_exit=True)
  n = next((k for k in range(120, 260) if not off[k][1]), 260)
  assert n > 130 and off[:n] == on[:n]


def test_turn_exit_is_for_the_accord_only(angle_file, monkeypatch):
  seen = []
  update = cam.AngleModeSender.update
  monkeypatch.setattr(cam.AngleModeSender, "update", lambda self, *a, **k: (seen.append(k["turn_exit"]), update(self, *a, **k))[1])
  ci = clarity(); ready(ci); e4(ci, True, 5.0, 0.0)
  assert seen and not any(seen)
