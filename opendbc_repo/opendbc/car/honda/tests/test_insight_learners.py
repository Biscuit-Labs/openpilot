"""Signed Insight controller and learner checks using synthetic motion and packed ACC_CONTROL frames."""
from types import SimpleNamespace

import pytest

from opendbc.can import CANPacker
from opendbc.car import Bus, gen_empty_fingerprint, structs
from opendbc.car.honda import bosch_gas_alpha, hondacan
from opendbc.car.honda.bosch_longitudinal import BoschLongitudinal, get_honda_bosch_wind_brake_mps2
from opendbc.car.honda.insight_long import InsightGasAlphaLearner, InsightGasFactorLearner, insight_gas_word
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, DBC, CarControllerParams, configure_insight_gas_offset


def feed(learner, requests, *, start=0, alpha=.2, measured=-.1, word=10, at_set_speed=False, force=.2, limited=False):
  for frame, request in enumerate(requests, start):
    alpha = learner.update(2 * frame, alpha, request, measured, force, True, limited, word, at_set_speed)
  return alpha


def test_fractional_delay_direction():
  # At send 13, the 250 ms request is half way between sends 0 and 1.
  for first, second in [(-.4, 0.), (0., -.4)]:
    assert feed(InsightGasAlphaLearner(.25), [first, second] + [0.] * 12) == .2
  assert feed(InsightGasAlphaLearner(.25), [0.] * 13) == .2
  assert feed(InsightGasAlphaLearner(.25), [0.] * 14) > .2
  assert feed(InsightGasAlphaLearner(.2), [0.] * 11) > .2


@pytest.mark.parametrize('gap', ['missing', 'skip', 'invalid'])
def test_clean_history_required_after_gap(gap):
  learner = InsightGasAlphaLearner(.25)
  feed(learner, [0.] * 13)
  if gap != 'skip':
    assert learner.update(26, .2, 0., -.1, .2, gap != 'invalid', False, None if gap == 'missing' else 10, False) == .2
  assert feed(learner, [0.] * 13, start=14) == .2
  assert feed(learner, [0.], start=27) > .2


@pytest.mark.parametrize('recent', [[-.3] + [0.] * 5, [-.05, .01] * 3])
def test_unstable_or_ambiguous_requests(recent):
  assert feed(InsightGasAlphaLearner(.25), [0.] * 8 + recent, measured=-.02) == .2


def test_limits_and_governor():
  def bias(**kw):
    return feed(InsightGasAlphaLearner(.25), [0.] * 14, **kw)
  assert bias(limited=True) == .2
  assert bias(at_set_speed=True) == .2
  assert bias(at_set_speed=True, measured=.1) < .2
  assert bias(at_set_speed=True, word=-50) > .2
  assert bias(word=-30000, force=-.05) > .2
  assert bias(force=.05) > bias(force=.25) > .2
  assert bias(alpha=.39999, measured=-3., force=.4) == .4
  assert bias(alpha=.00001, measured=3., force=0.) == 0.
  assert bias(measured=-5., force=0.) == pytest.approx(.2 + 1 / 1500)


@pytest.fixture
def drive(tmp_path, monkeypatch):
  shared = tmp_path / "shared-alpha.json"
  shared.write_text('{"gas_alpha": -0.17}')
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(shared))
  cp = CarInterface.get_params(CAR.HONDA_INSIGHT, gen_empty_fingerprint(), [], True, False, False)
  configure_insight_gas_offset(cp)
  owner = BoschLongitudinal(cp, CarControllerParams(cp))
  assert owner.insight_learners is not None and cp.longitudinalActuatorDelay == pytest.approx(.25)
  assert owner.gas_alpha == 0. and owner.gas_alpha_store is None
  packer = CANPacker(DBC[CAR.HONDA_INSIGHT][Bus.pt])
  bus = hondacan.CanBus(cp)
  frame = 0

  def tick(accel=.5, measured=0., *, enabled=True, active=True, mode="pid", profile=True, skip=False,
           pitch=0., speed=15., cruise=0., hud=30., **changes):
    nonlocal frame
    cc = structs.CarControl(enabled=enabled, longActive=active, orientationNED=[] if pitch is None else [0., pitch, 0.])
    cc.actuators.longControlState = mode
    cc.actuators.accel = accel
    cc.hudControl.setSpeed = hud
    state = structs.CarState(vEgo=speed, aEgo=measured, canValid=True)
    state.cruiseState.speed = cruise
    for k, value in changes.items():
      setattr(state, k, value)
    owner.observe_orientation(cc.orientationNED)
    cmd, gas, force, braking = owner.update(cc, SimpleNamespace(out=state), accel)
    commands = [] if skip else hondacan.create_acc_commands(
      packer, bus, enabled, active, cmd, gas, int(owner.stopping_flag(cc.actuators.longControlState)), cp,
      gas_force=force, braking=braking, insight_gas_offset=profile)
    owner.observe_insight_commands(frame, cc, state, commands, profile)
    frame += 2
    return insight_gas_word(commands)

  yield owner, tick
  assert shared.read_text() == '{"gas_alpha": -0.17}'


def test_force_and_ramp(drive):
  c, tick = drive
  c.gas_alpha = .1
  assert tick() == -68
  force = .5 + get_honda_bosch_wind_brake_mps2(15.) + .1
  assert c.bosch_gas_factor == 1.
  assert tick() == -8
  assert tick() == 52
  for _ in range(12):
    assert tick() > 0
  assert c.bosch_wind_factor == 1.
  assert tick() > 0
  assert c.bosch_wind_factor == pytest.approx(1. + get_honda_bosch_wind_brake_mps2(15.) / 3000, abs=1e-12)
  assert c.bosch_gas_factor == 1.  # Wind counts ramp frames. Gas factor does not.
  for _ in range(6):
    tick()
  assert c.bosch_gas_factor == pytest.approx(1. + .5 / 150 * force)
  tick(3.5)
  assert c.accel == 2.


@pytest.mark.parametrize("invalid", [
  dict(canValid=False), dict(standstill=True), dict(gasPressed=True), dict(brakePressed=True),
  dict(brakeHoldActive=True), dict(parkingBrake=True), dict(stockAeb=True), dict(active=False),
  dict(enabled=False), dict(pitch=None), dict(pitch=float("nan")), dict(measured=float("nan")),
  dict(skip=True), dict(profile=False), dict(mode="off"),
])
def test_interruption_requires_fresh_history(drive, invalid):
  c, tick = drive
  c.bosch_last_gas = 500.
  c.gas_alpha = .2
  for _ in range(13):
    assert tick(0., -.1) > 0
  tick(0., **invalid)
  # Isolate history from the separate re-engagement ramp test.
  c.bosch_last_gas = 500.
  for _ in range(13):
    assert tick(0., -.1) > 0
  assert (c.gas_alpha, c.bosch_wind_factor) == (.2, 1.)
  assert tick(0., -.1) > 0
  assert c.gas_alpha > .2 and c.bosch_wind_factor > 1.


def test_coast_and_brake_observations(drive):
  c, tick = drive
  c.gas_alpha = .2
  for _ in range(20):
    assert tick(-.43, -.8) == -30000 and c.bosch_braking
  assert c.gas_alpha == .2
  tick(0., -.1)
  for _ in range(20):
    assert tick(-.32, -.4) == -30000 and not c.bosch_braking
  assert c.gas_alpha > .2 and c.bosch_wind_factor == 1.
  before = c.gas_alpha
  for _ in range(20):
    assert -128 <= tick(-.15, -.3) < 0
  assert c.gas_alpha > before and c.bosch_wind_factor == 1.


def test_speed_and_gas_limits(drive):
  c, tick = drive
  for _ in range(20):
    tick(0., -.2, speed=2.99)
  assert c.gas_alpha == 0.
  c.bosch_last_gas = 1600.
  c.set_factors(2.5, 1.)
  for _ in range(20):
    assert tick(1.) == 1472
  assert c.bosch_wind_factor == 1.
  assert tick(1., 1.5) == 1472
  assert c.bosch_wind_factor < 1.
  c.set_factors(1., 1.)
  for _ in range(20):
    tick(cruise=17., hud=30.)
  assert c.bosch_wind_factor == 1.
  tick(cruise=0., hud=30.)
  assert c.bosch_wind_factor > 1.


def test_renewed_stop_pid_and_hysteresis(drive):
  c, tick = drive
  tick(.3, speed=0.)
  for i in range(1, 70):
    assert tick(-.5, speed=0., mode="stopping") == -30000
    assert c.accel == pytest.approx(-.002 * i)
    assert c.bosch_braking == (c.accel < -.12)
  for force, braking in [(-.05, True), (-.02, True), (-.019, False), (-.12, False), (-.121, True)]:
    tick(force, speed=0.)
    assert c.bosch_braking == braking
  for _ in range(3):
    tick(-1., speed=2.)
  assert c.accel == pytest.approx(-1.06)
  tick(-1., speed=3.)
  assert c.accel == pytest.approx(-1.04)
  tick(0., speed=0., active=False, mode="off")
  assert not c.bosch_braking


def test_driver_launch_does_not_accumulate_brake_assist(drive):
  c, tick = drive
  for _ in range(50):
    tick(0., 1.5, speed=2., active=False, mode="off", gasPressed=True, profile=False)
  assert c.brake_pid.i == 0.
  tick(2., 1.5, speed=2.)
  assert c.accel == 2.

@pytest.mark.parametrize("invalid", [
  dict(canValid=False), dict(standstill=True), dict(gasPressed=True), dict(brakePressed=True),
  dict(brakeHoldActive=True), dict(parkingBrake=True), dict(stockAeb=True), dict(active=False),
  dict(enabled=False), dict(pitch=None), dict(pitch=float("nan")), dict(measured=float("nan")),
  dict(skip=True), dict(profile=False), dict(mode="off"), dict(accel=3.5),
  dict(accel=-.04), dict(accel=-1.), dict(accel=1.8),
])
def test_factor_needs_continuous_unlimited_propulsion(drive, invalid):
  c, tick = drive
  c.bosch_last_gas = 600.
  for _ in range(13):
    tick(.5, .9)
  tick(**invalid)
  assert c.bosch_gas_factor == 1.
  for _ in range(13):
    tick(.5, .9)
    assert c.bosch_gas_factor == 1.
  for _ in range(15):
    tick(.5, .9)
  assert c.bosch_gas_factor < 1.


def test_signed_factor_floor_and_ceiling(drive):
  c, tick = drive
  c.set_factors(.01, 1.)
  assert c.bosch_gas_factor == .1
  c.bosch_last_gas = 600.
  for _ in range(20):
    tick(1.8, 2.)
  assert c.bosch_gas_factor == .1
  c.set_factors(3., 1.)
  for _ in range(30):
    tick(.3, 0.)
  assert c.bosch_gas_factor == 3.


@pytest.mark.parametrize("requests, measured", [
  ([.35] * 2 + [.5] * 12, .425),  # Different error directions at command and response.
  ([.5] * 13 + [.35], .1),        # Demand stepped down in the last 100 ms.
  ([.5] * 12 + [.46, .5], .48),   # Measured acceleration sits within the recent range.
])
def test_factor_rejects_ambiguous_response(drive, requests, measured):
  c, tick = drive
  c.bosch_last_gas = 600.
  for request in requests:
    assert tick(request, measured) > 0
  assert c.bosch_gas_factor == 1.
  # Allow the 60-count ramp to settle after the step, then a full response window.
  for _ in range(18):
    tick(.5, measured)
  assert c.bosch_gas_factor > 1.


def test_factor_learns_at_the_set_speed(drive):
  c, tick = drive
  c.bosch_last_gas = 600.
  for _ in range(14):
    tick(.5, .3, speed=15., cruise=15.)
  assert c.bosch_gas_factor > 1.


def test_factor_does_not_grow_at_high_demand():
  def learn(measured):
    learner, factor = InsightGasFactorLearner(.25), 1.
    for frame in range(0, 60, 2):
      factor = learner.update(frame, factor, 1.9, measured, CarControllerParams.BOSCH_ACCEL_MAX, True, False, 1000)
    return factor
  assert learn(1.) == 1.
  assert learn(2.5) < 1.


@pytest.mark.parametrize("interrupt", [dict(accel=-.8), dict(accel=-.5, mode="stopping")])
def test_gas_ramps_from_zero_after_a_brake_or_stop(drive, interrupt):
  c, tick = drive
  for _ in range(10):
    word = tick(1.)
  assert word > 300
  assert tick(**interrupt) == -30000
  c.bosch_braking = False
  assert tick(1.) == -68


def test_driver_launch_handoff_only_lowers_propulsion(drive):
  c, tick = drive
  cc = structs.CarControl(enabled=True)

  def press(frames=40, panda_ok=True, **changes):
    state = structs.CarState(vEgo=2., aEgo=1., canValid=True, gasPressed=True)
    for k, value in changes.items():
      setattr(state, k, value)
    for frame in range(frames):
      c.observe_insight_override(frame, cc, state, panda_ok)
    return c.insight_override_reduction

  for blocked in (dict(brakePressed=True), dict(vEgo=3.), dict(standstill=True), dict(canValid=False), dict(panda_ok=False)):
    press()
    assert press(1, **blocked) == 0.
  assert press(aEgo=-1.) == 0.
  assert press() == pytest.approx(.4)
  # The pedal clears on the odd tick before the next ACC send: carried. A second even tick without it: dropped.
  released = structs.CarState(vEgo=2., aEgo=1., canValid=True)
  c.observe_insight_override(41, cc, released, True)
  c.insight_active = True
  tick(1., 1., speed=2.)
  assert c.accel == pytest.approx(.62)
  tick(1., 1., speed=2.)
  assert c.accel == pytest.approx(.64)
  c.insight_override_reduction = 2.
  tick(.5, 1., speed=2.)
  assert c.accel == 0.
  tick(-.2, 1., speed=2.)
  assert c.accel < 0. and c.insight_override_reduction == 0.
  c.insight_override_reduction = .4
  c.observe_insight_override(42, cc, released, True)
  assert c.insight_override_reduction == 0.


@pytest.mark.parametrize("cause, kept", [(dict(), True), (dict(gasPressed=True), False), (dict(brakePressed=True), False)])
def test_panda_report_gap_does_not_restart_the_stopping_brake(drive, cause, kept):
  c, tick = drive
  c.last_applied_brake = -.8
  tick(-.8, -.8, mode="stopping", speed=2.)
  before = c.accel
  cc = structs.CarControl(enabled=True, longActive=True)
  state = structs.CarState(vEgo=2., aEgo=-.8, canValid=True)
  for k, value in cause.items():
    setattr(state, k, value)
  for frame in range(10):
    c.observe_insight_override(frame, cc, state, False)
  tick(-.8, -.8, mode="stopping", speed=2.)
  assert before < -.75 and (c.accel < -.75) == kept
