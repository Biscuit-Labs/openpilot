"""Exercise the startup flag, active Panda readback, wire commands and isolated learned state together."""
from types import SimpleNamespace

import pytest

from opendbc.can import CANPacker, CANParser
from opendbc.car import Bus, gen_empty_fingerprint, structs
from opendbc.car.honda import hondacan
from opendbc.car.honda.carcontroller import CarController
from opendbc.car.honda.carstate import CarState
from opendbc.car.honda.insight_long import insight_gas_word
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.meps.angle_mode import apply_angle_mode
from opendbc.car.honda.parameter_profiles import stopping_decel_rate
from opendbc.car.honda.stock_aol import qualified
from opendbc.car.honda.values import CAR, DBC, HondaFlags, insight_gas_offset_enabled
from openpilot.starpilot.car.honda import aol, insight
from openpilot.starpilot.car.honda.longitudinal import InsightLearningParams

INSIGHT = CAR.HONDA_INSIGHT
DBC_NAME = DBC[INSIGHT][Bus.pt]


def params(car=INSIGHT, alpha=True, angle=False):
  fp = gen_empty_fingerprint()
  fp[1][0x1A3] = 8
  fw = [structs.CarParams.CarFw(ecu="eps", address=0x18DA30F1, fwVersion=b"39990+TXM+A040\x00\x00", brand="honda")] if angle else []
  cp = CarInterface.get_params(car, fp, fw, alpha, False, False)
  cp.carFw = fw
  return apply_angle_mode(cp, angle)


@pytest.mark.parametrize("angle", [False, True])
@pytest.mark.parametrize("marked", [False, True])
def test_startup_retains_angle_and_aol(angle, marked):
  cp = params(angle=angle)
  steering = cp.steerControlType
  assert insight.prepare(cp, {}, lambda: True)
  assert qualified(cp)
  if marked:
    policy = aol.policy_for(cp)
    cp.safetyConfigs[0].safetyParam |= policy.safety_param_addition
    cp.alternativeExperience |= policy.alternative_experience_addition
  word = (2594 if marked else 514) | (0x3000 if angle else 0)
  assert cp.safetyConfigs[0].safetyParam == word
  assert bool(cp.flags & HondaFlags.INSIGHT_GAS_OFFSET) and insight_gas_offset_enabled(cp)
  assert cp.steerControlType == steering and qualified(cp, marked_only=marked)
  assert aol.native_accepts_cp(cp, 20, word) == marked
  assert not aol.native_profile_supported(20, 2594 | 0x5000)
  assert not aol.native_profile_supported(20, 2594 | 0x3100)
  assert stopping_decel_rate(cp) == 1. and cp.longitudinalActuatorDelay == .25
  ci = CarInterface(cp)
  assert isinstance(ci.CC, CarController)
  assert ci.CC.insight_gas_offset and ci.CC.params.BOSCH_GAS_LOOKUP_BP == [0., 2.]


@pytest.mark.parametrize("case", ["stock", "other", "missing", "fixed", "fuzzy", "alt", "passive", "dashcam", "wrong_word", "canfd"])
def test_unsupported_keeps_existing_profile(case):
  cp = params(CAR.HONDA_CIVIC_BOSCH if case == "other" else INSIGHT, alpha=case != "stock")
  if case == "fixed":
    cp.fingerprintSource = "fixed"
  if case == "fuzzy":
    cp.fuzzyFingerprint = True
  if case == "passive":
    cp.passive = True
  if case == "dashcam":
    cp.dashcamOnly = True
  if case == "canfd":
    cp.flags |= int(HondaFlags.BOSCH_CANFD)
  if case == "wrong_word":
    cp.safetyConfigs[0].safetyParam |= 1
  original = cp.to_dict()
  assert not insight.prepare(cp, {1: {0x1BE: 3}} if case == "alt" else {}, lambda: case != "missing")
  assert cp.to_dict() == original and not insight_gas_offset_enabled(cp)


@pytest.mark.parametrize("exact,discovered,selected", [(True, INSIGHT, True), (False, INSIGHT, False), (True, CAR.HONDA_ACCORD, False)])
def test_selection_needs_independent_identification(monkeypatch, exact, discovered, selected, tmp_path):
  from opendbc.car import car_helpers
  from opendbc.car.honda import bosch_gas_alpha
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))
  def discover(*args, **kwargs):
    return discovered, gen_empty_fingerprint(), "", [], structs.CarParams.FingerprintSource.fw, exact

  def prepare(cp, candidate, fp, fw):
    insight.prepare(cp, fp, lambda: True)
    return cp

  monkeypatch.setattr(car_helpers, "fingerprint", discover)
  ci = car_helpers.get_car(lambda wait_for_one=False: [], lambda msgs: None, lambda enabled: None, True, False,
                           forced_candidate=INSIGHT, pre_create_hook=prepare)
  assert ci.CP.carFingerprint == INSIGHT
  assert isinstance(ci.CC, CarController)
  assert ci.CC.insight_gas_offset == selected


def test_signed_packing_limits_and_checksum():
  cp = params()
  assert insight.prepare(cp, {}, lambda: True)
  packer = CANPacker(DBC_NAME)
  parser = CANParser(DBC_NAME, [("ACC_CONTROL", 0)], 1)
  for i, (gas, force, brake, expected) in enumerate([
    (0, .1, False, -128), (1, .1, False, -127), (127, .1, False, -1), (128, .1, False, 0),
    (128.5, .1, False, 1), (1600, 2., False, 1472), (30, 0., False, -30000), (30, .1, True, -30000),
  ]):
    messages = hondacan.create_acc_commands(packer, hondacan.CanBus(cp), True, True, .1, gas, 0, cp,
                                             gas_force=force, braking=brake, insight_gas_offset=True)
    assert insight_gas_word(messages) == expected
    addr, data, bus = messages[-1]
    assert (addr, bus) == (0x1DF, 1)
    assert (data[-1] >> 4) & 3 == i % 4
    assert (sum((b >> 4) + (b & 15) for b in data) + 1 + 13 + 15) % 16 == 8
    parser.update([((i + 1) * 20_000_000, messages)])
    assert parser.vl["ACC_CONTROL"]["GAS_COMMAND"] == expected


class Telemetry(dict):
  def __init__(self, ps):
    super().__init__(pandaStates=[ps])
    self.valid = self.freq_ok = {"pandaStates": True}
    self.logMonoTime = {"pandaStates": 1_000_000_000}


def motion_source(ci):
  # Register the signals read by the real CarState, then feed its parsers
  # complete frames. Wheel motion can remain nonzero at transmission zero.
  ci.update([])
  packer = CANPacker(DBC_NAME)
  tick = 0

  def measure(speed):
    nonlocal tick
    tick += 1
    signals: dict[str, dict[str, float]] = {
      "ENGINE_DATA": {"XMISSION_SPEED": speed},
      "WHEEL_SPEEDS": {f"WHEEL_SPEED_{w}": 18 for w in ("FL", "FR", "RL", "RR")},
    }
    frames = [packer.make_can_msg(msg.name, parser.bus, signals.get(msg.name, {}))
              for parser in ci.can_parsers.values() for msg in parser.message_states.values()]
    state = ci.update([(tick * 10_000_000, frames)])
    assert state.canValid and ci.CS.lowspeed_source == speed
    return state

  return measure


def test_before_match_motion_override_and_replacement():
  cp = params()
  assert insight.prepare(cp, {}, lambda: True)
  ci = CarInterface(cp)
  assert isinstance(ci.CS, CarState) and isinstance(ci.CC, CarController)
  assert ci.CC.bosch_longitudinal is not None
  measure = motion_source(ci)
  assert not measure(18.).standstill
  cc = structs.CarControl(enabled=True, longActive=True, orientationNED=[0., 0., 0.])
  cc.actuators.longControlState = "pid"
  cc.actuators.accel = .01
  ps = SimpleNamespace(pandaType="cuatro", hondaInsightGasOffsetSupported=True, safetyModel="hondaBosch",
                       safetyParam=514, alternativeExperience=0, controlsAllowed=True, safetyRxChecksInvalid=False, heartbeatLost=False)
  sm = Telemetry(ps)

  def send(age=0):
    insight.update_authority(ci.CC, cp, sm, 1_000_000_000 + age)
    _, commands = ci.apply(cc.as_reader(), ci.CC.frame * 10_000_000)
    ci.apply(cc.as_reader(), ci.CC.frame * 10_000_000)
    return insight_gas_word(commands)

  assert send(insight.MAX_AGE_NS + 1) is None
  assert -128 <= send() < 0
  measure(0.)
  assert send() == 0
  del ci.CS.lowspeed_source
  assert send() is None
  measure(18.)
  assert send() < 0
  ci.CS.out.standstill = True
  assert send() == 0
  ci.CS.out.standstill = False
  for field in ("gasPressed", "brakePressed", "parkingBrake", "stockAeb", "brakeHoldActive"):
    setattr(ci.CS.out, field, True)
    assert send() == -30000
    setattr(ci.CS.out, field, False)
  for field in ("safetyRxChecksInvalid", "heartbeatLost"):
    setattr(ps, field, True)
    assert send() == -30000
    setattr(ps, field, False)
  ps.controlsAllowed = False
  assert send() == -30000
  ps.controlsAllowed = True
  assert send() < 0
  assert send(insight.MAX_AGE_NS + 1) is None
  cc.actuators.accel = -1.
  assert send(insight.MAX_AGE_NS + 1) is None
  assert send() == -30000 and ci.CC.bosch_longitudinal.bosch_braking
  ps.safetyParam = 2
  assert send() is None
  ps.safetyParam = 514
  ps.hondaInsightGasOffsetSupported = False
  assert send() is None
  ps.hondaInsightGasOffsetSupported = True
  sm["pandaStates"].append(ps)
  assert send() is None


def test_signed_profile_isolated_and_restored():
  from openpilot.common.params import Params
  from openpilot.common.prefix import OpenpilotPrefix
  from openpilot.starpilot.controller_extensions import configure_controller
  with OpenpilotPrefix():
    saved = Params()
    saved.put("HondaGasFactorParams", 1.25, block=True)
    saved.put("HondaWindFactorParams", .85, block=True)
    cp = params()
    assert insight.prepare(cp, {}, lambda: True)

    def start():
      ci = CarInterface(cp)
      configure_controller(ci, saved)
      assert isinstance(ci.CC, CarController)
      assert isinstance(ci.CC.bosch_learning_params, InsightLearningParams)
      return ci.CC.bosch_learning_params

    learning = start()
    assert learning.saved == {"HondaGasFactorParams": 1., "HondaWindFactorParams": 1., "HondaGasAlphaParams": 0.}
    learning.owner.set_factors(1.3, .7)
    learning.owner.gas_alpha = .2
    learning.persist(5999)
    assert saved.get(learning.KEY)["HondaGasAlphaParams"] == 0.
    learning.flush()
    new = start().owner
    assert (new.bosch_gas_factor, new.bosch_wind_factor, new.gas_alpha) == (1.3, .7, .2)
    assert saved.get("HondaGasFactorParams") == 1.25 and saved.get("HondaWindFactorParams") == .85
    saved.put(learning.KEY, {"HondaGasFactorParams": .01}, block=True)
    assert start().owner.bosch_gas_factor == .1
    saved.put(learning.KEY, {"HondaGasFactorParams": "bad", "HondaWindFactorParams": 2.36, "HondaGasAlphaParams": False}, block=True)
    fresh = start().owner
    assert (fresh.bosch_gas_factor, fresh.bosch_wind_factor, fresh.gas_alpha) == (1., 1.5, 0.)


def test_periodic_write_cannot_overwrite_shutdown():
  import threading
  from concurrent.futures import ThreadPoolExecutor
  started, release = threading.Event(), threading.Event()
  writes = []

  def put(key, value, block):
    assert block and key == InsightLearningParams.KEY
    if value["HondaGasAlphaParams"] == .1:
      started.set()
      assert release.wait(5)
    writes.append(value["HondaGasAlphaParams"])

  cp = params()
  assert insight.prepare(cp, {}, lambda: True)
  controller = CarInterface(cp).CC
  assert isinstance(controller, CarController)
  owner = controller.bosch_longitudinal
  assert owner is not None
  learning = InsightLearningParams(SimpleNamespace(get=lambda key: None, put=put), owner)
  owner.gas_alpha = .1
  learning.persist(6000)
  assert started.wait(5)
  owner.gas_alpha = .2
  with ThreadPoolExecutor(max_workers=1) as pool:
    final = pool.submit(learning.flush)
    release.set()
    final.result(timeout=5)
  assert writes == [0., .1, .2]


@pytest.mark.parametrize("supported,alpha,selected", [(True, True, True), (False, True, False), (True, False, False)])
def test_card_selects_before_controller_construction(monkeypatch, tmp_path, supported, alpha, selected):
  import time
  from opendbc.car import car_helpers
  from opendbc.car.honda import bosch_gas_alpha
  from openpilot.cereal import messaging
  from openpilot.common.params import Params
  from openpilot.common.prefix import OpenpilotPrefix
  from openpilot.selfdrive.car import card

  monkeypatch.setenv("SIMULATION", "1")
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))
  monkeypatch.setattr(card, "REPLAY", False)
  fp = gen_empty_fingerprint()
  fp[1][0x1A3] = 8
  observed = (INSIGHT, fp, "0" * 17, [], structs.CarParams.FingerprintSource.fw, True)
  monkeypatch.setattr(car_helpers, "fingerprint", lambda *args: observed)
  monkeypatch.setattr(card, "can_comm_callbacks", lambda *args: (lambda *args: [], lambda frames: None))
  monkeypatch.setattr(messaging, "recv_one_retry", lambda socket: messaging.new_message("can", 1))

  def receive(sock):
    event = messaging.new_message("pandaStates", 1, valid=True)
    event.logMonoTime = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    event.pandaStates[0].pandaType = "cuatro"
    # Allow testing the startup decision in isolation before the companion
    # Panda schema lands. A real older board must never qualify.
    if not hasattr(event.pandaStates[0], "hondaInsightGasOffsetSupported"):
      assert not insight.supported(event.pandaStates)
      state = SimpleNamespace(pandaType="cuatro", hondaInsightGasOffsetSupported=supported)
      return SimpleNamespace(logMonoTime=event.logMonoTime, valid=True, pandaStates=[state])
    event.pandaStates[0].hondaInsightGasOffsetSupported = supported
    return event

  monkeypatch.setattr(messaging, "recv_one", receive)
  with OpenpilotPrefix():
    saved = Params()
    for key, value in (("OpenpilotEnabledToggle", True), ("AlwaysOnLateral", True), ("AlphaLongitudinalEnabled", alpha),
                       ("IsReleaseBranch", False)):
      saved.put_bool(key, value, block=True)
    car = card.Car()
    assert isinstance(car.CI.CC, CarController)
    assert car.CI.CC.insight_gas_offset == selected
    assert car.CP.openpilotLongitudinalControl == alpha
    assert car.aol_qualified
    with structs.CarParams.from_bytes(saved.get("CarParams")) as published:
      assert insight_gas_offset_enabled(published) == selected
      assert published.safetyConfigs[0].safetyParam == (2594 if selected else 2082 if alpha else 0)
      assert qualified(published, marked_only=True)


def test_positive_bias_cannot_command_gas_on_a_stop():
  cp = params()
  assert insight.prepare(cp, {}, lambda: True)
  ci = CarInterface(cp)
  ci.update([])
  assert isinstance(ci.CC, CarController) and ci.CC.bosch_longitudinal is not None
  ci.CC.insight_panda_ready = ci.CC.insight_panda_authority = True
  ci.CC.bosch_longitudinal.gas_alpha = .2
  ci.CS.out = structs.CarState(canValid=True, standstill=True)
  cc = structs.CarControl(enabled=True, longActive=True, orientationNED=[0., 0., 0.])
  cc.actuators.accel = -.3
  cc.actuators.longControlState = "stopping"
  output, commands = ci.apply(cc.as_reader(), 1_000_000_000)
  assert output.accel < 0. and ci.CC.bosch_longitudinal.insight_force > 0.
  assert insight_gas_word(commands) == -30000
  assert next(data[4] for addr, data, _ in commands if addr == 0x1DF) & 8

@pytest.mark.parametrize("override", ["gas", "brake", "inactive", "authority", "odd_tick"])
def test_reengagement_starts_with_fresh_ramp_and_learning_window(override):
  cp = params()
  assert insight.prepare(cp, {}, lambda: True)
  ci = CarInterface(cp)
  motion_source(ci)(18.)
  assert isinstance(ci.CC, CarController)
  ci.CC.insight_panda_ready = ci.CC.insight_panda_authority = True
  owner = ci.CC.bosch_longitudinal
  assert owner is not None
  cc = structs.CarControl(enabled=True, longActive=True, orientationNED=[0., 0., 0.])
  cc.actuators.longControlState = "pid"
  cc.actuators.accel = .8
  cc.hudControl.setSpeed = 25.
  ci.CS.out.aEgo = .8
  owner.gas_alpha = .2

  def step():
    _, commands = ci.apply(cc.as_reader(), ci.CC.frame * 10_000_000)
    return insight_gas_word(commands)

  for _ in range(60):
    step()
  assert owner.bosch_last_gas > 600
  if override == "odd_tick":
    assert step() > 0
  cc.longActive = override != "inactive"
  ci.CC.insight_panda_authority = override != "authority"
  ci.CS.out.gasPressed = override in ("gas", "odd_tick")
  ci.CS.out.brakePressed = override == "brake"
  ci.CS.out.aEgo = 2.1
  if override == "odd_tick":
    assert step() is None
  else:
    for _ in range(20):
      assert step() == -30000
      assert step() is None
  assert owner.bosch_last_gas == 0.
  factor = owner.bosch_gas_factor
  cc.longActive = ci.CC.insight_panda_authority = True
  ci.CS.out.gasPressed = ci.CS.out.brakePressed = False
  for i in range(14):
    word = step()
    if i < 3:
      assert word == [-68, -8, 52][i]
    assert step() is None
    assert owner.bosch_gas_factor == factor
  ci.CS.out.aEgo = .5
  for _ in range(30):
    step()
  assert owner.bosch_gas_factor > factor


def test_controller_coast_survives_last_moment_panda_rx():
  # Also run this PR independently, before the companion safety tests land.
  native = pytest.importorskip("opendbc.safety.tests.test_honda_insight_gas_offset", reason="requires companion Panda PR")
  cp = params()
  assert insight.prepare(cp, {}, lambda: True)
  ci = CarInterface(cp)
  motion_source(ci)(18.)
  assert isinstance(ci.CC, CarController)
  ci.CC.insight_panda_ready = ci.CC.insight_panda_authority = True
  cc = structs.CarControl(enabled=True, longActive=True, orientationNED=[0., 0., 0.])
  cc.actuators.longControlState = "pid"
  cc.actuators.accel = .01
  _, commands = ci.apply(cc.as_reader(), 0)
  assert -128 <= insight_gas_word(commands) < 0
  panda = native.TestHondaInsightGasOffset()
  panda.setUp()
  try:
    panda.configure(cp.safetyConfigs[0].safetyParam, cp.alternativeExperience)
    panda.engage()
    addr, raw, bus = next(packet for packet in commands if packet[0] == 0x1DF)
    assert panda.check_packet(addr, bus, raw) and panda.sent == raw
    panda.rx("ENGINE_DATA", XMISSION_SPEED=0)
    assert panda.check_packet(addr, bus, raw) and panda.sent[:7] == bytes(2) + raw[2:7]
    panda.rx("ENGINE_DATA", XMISSION_SPEED=18)
    panda.safety.set_timer(1_100_001)
    assert panda.check_packet(addr, bus, raw) and panda.sent[:7] == bytes(2) + raw[2:7]
    panda.engage()
    assert panda.check_packet(addr, bus, raw) and panda.sent == raw
  finally:
    panda.tearDown()
