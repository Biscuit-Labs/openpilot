"""Insight low-speed response: ported from ZakariaSaad/ZakariaSaad PR 25, plus the wire command on this branch's controller."""
import math

import pytest

from opendbc.car import gen_empty_fingerprint, structs
from opendbc.car.honda import bosch_gas_alpha
from opendbc.car.honda.carcontroller import CarController
from opendbc.car.honda.carstate import CarState
from opendbc.car.honda.insight_long import insight_gas_word
from opendbc.car.honda.insight_response import InsightResponse
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, configure_insight_gas_offset


def test_response_taper_and_return_to_native():
  r = InsightResponse()
  assert r.update(-.30, -.32, .33, 0.) == pytest.approx(-.92)
  assert r.update(-.15, -.16, .33, 0.) == pytest.approx(-.46)
  assert r.update(-.50, -.52, 2.65, 0.) == pytest.approx(-.52)
  assert r.update(.10, .10, .10, 0.) == pytest.approx(.06)
  assert r.update(.50, .50, .65, 0.) == pytest.approx(.50)
  assert r.update(.50, -.10, .10, 0.) == pytest.approx(-.10)


@pytest.mark.parametrize("observed,limit", [(0., .30), (-1.5, -.25)])
def test_delayed_feedback_and_reset(observed, limit):
  r = InsightResponse()
  for _ in range(19):
    assert r.update(-.5, -.5, .60, observed) == pytest.approx(-.92)
  r.update(-.2, -.2, .60, observed)
  assert r.bias == pytest.approx(.02 * .7 * (observed + .5))
  for _ in range(200):
    r.update(-.5, -.5, .60, observed)
  assert r.bias == limit
  r.update(0., 0., .60, 0.)
  assert not r.history and r.bias == 0.


@pytest.fixture
def car(tmp_path, monkeypatch):
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))

  def build(speed, accel, mode="pid", offset=True):
    cp = CarInterface.get_params(CAR.HONDA_INSIGHT, gen_empty_fingerprint(), [], True, False, False)
    if offset:
      assert configure_insight_gas_offset(cp)
    ci = CarInterface(cp)
    ci.update([])
    assert isinstance(ci.CC, CarController) and isinstance(ci.CS, CarState) and ci.CC.bosch_longitudinal is not None
    ci.CC.insight_panda_ready = ci.CC.insight_panda_authority = True
    ci.CS.out = structs.CarState(canValid=True, vEgo=speed, vEgoRaw=speed)
    ci.CS.lowspeed_source = speed * 3.6
    cc = structs.CarControl(enabled=True, longActive=True, orientationNED=[0., 0., 0.])
    cc.actuators.longControlState = mode
    cc.actuators.accel = accel
    return ci, cc, ci.CC.bosch_longitudinal
  return build


def step(ci, cc):
  return ci.apply(cc.as_reader(), ci.CC.frame * 10_000_000)


@pytest.mark.parametrize("event", ["brakePressed", "gasPressed", "standstill", "regenBraking", "espActive", "espDisabled", "accFaulted",
                                   "canTimeout", "canValid", "authority", "speed", "source", "source_fast", "raw", "raw_fast", "filtered_fast",
                                   "pitch", "no_pose", "inactive", "long_off", "nan_speed_rate"])
def test_response_clears_between_acc_sends(car, event):
  ci, cc, bl = car(.60, -.5)
  applied, frames = step(ci, cc)
  assert applied.accel == pytest.approx(-.92) and insight_gas_word(frames) == -30000 and bl.bosch_braking
  for _ in range(40):
    step(ci, cc)
  assert bl.insight_response_active and bl.insight_response.bias > 0.
  state = ci.CS.out
  if event == "authority":
    ci.CC.insight_panda_authority = False
  elif event == "speed":
    state.vEgo = state.vEgoRaw = 2.7
    ci.CS.lowspeed_source = 2.7 * 3.6
  elif event == "source":
    ci.CS.lowspeed_source = 0.
  elif event == "raw":
    state.vEgoRaw = .60 + .30
  elif event == "source_fast":
    ci.CS.lowspeed_source = 2.7 * 3.6
  elif event == "raw_fast":
    state.vEgo, state.vEgoRaw = 2.6, 2.7
  elif event == "filtered_fast":
    state.vEgo, state.vEgoRaw = 2.7, 2.6
  elif event == "no_pose":
    cc.orientationNED = []
  elif event == "long_off":
    cc.actuators.longControlState = "off"
  elif event == "nan_speed_rate":
    state.aEgo = math.nan
  elif event == "pitch":
    cc.orientationNED = [0., .11, 0.]
  elif event == "inactive":
    cc.longActive = False
  else:
    setattr(state, event, event != "canValid")
  assert ci.CC.frame % 2  # the tick between two ACC sends
  step(ci, cc)
  assert not bl.insight_response_active and not bl.insight_response.history and bl.insight_response.bias == 0.


def test_launch_request_between_acc_sends_clears_history(car):
  ci, cc, bl = car(2., -.5)  # 7.2 km/h on the source: still inside the 2.65 m/s range
  step(ci, cc)
  assert bl.insight_response_active and bl.insight_response.history
  cc.actuators.accel = 0.
  step(ci, cc)
  assert bl.insight_response_active and not bl.insight_response.history


def test_plain_gas_path_is_untouched(car):
  ci, cc, bl = car(.60, -.5, offset=False)
  applied, _ = step(ci, cc)
  assert not bl.insight_response_active and applied.accel == pytest.approx(-.51)  # the native brake PID only


def test_launch_trim_reaches_the_command(car):
  ci, cc, _ = car(.10, .10)
  assert step(ci, cc)[0].accel == pytest.approx(.06)
  ci, cc, _ = car(.70, .10)
  assert step(ci, cc)[0].accel == pytest.approx(.10)


def test_stopping_still_uses_native_ramp(car):
  ci, cc, bl = car(.30, -.6, mode="stopping")
  bl.last_applied_brake = -.5
  applied, _ = step(ci, cc)
  assert bl.insight_response_active and applied.accel == pytest.approx(-.502)
