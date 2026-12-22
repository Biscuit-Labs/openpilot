"""Insight signed gas with the overshoot guard and the filtered brake latch (synthetic motion, packed ACC_CONTROL frames)."""
from types import SimpleNamespace

import pytest

from opendbc.can import CANPacker
from opendbc.car import Bus, gen_empty_fingerprint, structs
from opendbc.car.honda import bosch_gas_alpha, hondacan
from opendbc.car.honda.bosch_longitudinal import BoschLongitudinal
from opendbc.car.honda.insight_long import insight_gas_word
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, DBC, CarControllerParams, configure_insight_gas_offset

SET_SPEED = 25.


@pytest.fixture
def drive(tmp_path, monkeypatch):
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))
  cp = CarInterface.get_params(CAR.HONDA_INSIGHT, gen_empty_fingerprint(), [], True, False, False)
  assert configure_insight_gas_offset(cp)
  owner = BoschLongitudinal(cp, CarControllerParams(cp))
  packer, bus, frame = CANPacker(DBC[CAR.HONDA_INSIGHT][Bus.pt]), hondacan.CanBus(cp), 0

  def tick(accel, speed, measured=0., pitch=0., standstill=False):
    nonlocal frame
    cc = structs.CarControl(enabled=True, longActive=True, orientationNED=[0., pitch, 0.])
    cc.actuators.longControlState = "pid"
    cc.hudControl.setSpeed = SET_SPEED
    state = structs.CarState(vEgo=speed, aEgo=measured, canValid=True, standstill=standstill)
    owner.observe_orientation(cc.orientationNED)
    accel, gas, force, braking = owner.update(cc, SimpleNamespace(out=state), accel)
    commands = hondacan.create_acc_commands(packer, bus, True, True, accel, gas, 0, cp, gas_force=force, braking=braking,
                                            coast_hold=owner.guard_withhold, insight_gas_offset=not standstill)
    owner.observe_insight_commands(frame, cc, state, commands, not standstill)
    frame += 2
    return insight_gas_word(commands)

  return owner, tick


def test_overshoot_guard_withholds_signed_gas_and_freezes_the_learners(drive):
  c, tick = drive
  c.gas_alpha = .2
  for _ in range(20):
    assert tick(-.2, 25.2) > -128  # inside the 0.3 m/s band: gas stays active
  tick(-.2, 25.6)
  learned = (c.gas_alpha, c.bosch_wind_factor, c.bosch_gas_factor)
  for _ in range(40):
    assert tick(-.2, 25.6, measured=-.9) == -30000 and c.guard_withhold and not c.bosch_braking
  assert (c.gas_alpha, c.bosch_wind_factor, c.bosch_gas_factor) == learned
  assert -128 <= tick(.1, 25.6) <= -68 and not c.guard_withhold  # gas ramps back from zero


def test_pitch_bump_does_not_flicker_the_signed_brake_latch(drive):
  c, tick = drive
  for _ in range(50):
    tick(0., 2.)
  c.hill_pitch = -.05  # about -0.5 m/s^2 of grade, far below the -0.12 threshold if unfiltered
  c._step_hill_pitch = lambda: None
  tick(0., 2.)
  assert c.insight_force < -.12 and not c.bosch_braking
  for _ in range(100):
    tick(0., 2.)
  assert c.bosch_braking  # a sustained grade still brakes


def test_gas_word_has_no_step_when_the_car_starts_rolling(drive):
  # Road evidence: 0x1DF fell from 244 to 116, exactly 128, on the frame standstill cleared.
  _, tick = drive
  words = [tick(1.2, 0., standstill=True) for _ in range(5)] + [tick(1.2, .1) for _ in range(5)]
  assert words[4] > 0 and all(0 <= b - a <= 60 for a, b in zip(words, words[1:], strict=False))


def test_high_gas_bias_does_not_delay_the_brakes(drive):
  c, tick = drive
  for bias in (0., .2, .4):
    c.gas_alpha, c.bosch_braking = bias, False
    assert tick(-.4, 8.) == -30000 and c.bosch_braking, bias
  c.bosch_braking = False
  assert tick(-.1, 8.) > -30000 and not c.bosch_braking
  assert c.insight_force == pytest.approx(-.1 + c.insight_drag * c.bosch_wind_factor + .4, abs=1e-3)  # gas keeps the full bias


@pytest.mark.parametrize("start, measured, limit", [(1.499, 0., 1.5), (.501, 1., .5)])
def test_signed_wind_factor_stays_in_bounds(drive, start, measured, limit):
  c, tick = drive
  c.bosch_wind_factor = start
  for _ in range(150):
    tick(.5, 22., measured)
  assert c.bosch_wind_factor == limit
