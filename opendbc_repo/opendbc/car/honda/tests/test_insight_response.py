"""Insight low-speed response: ported from ZakariaSaad/ZakariaSaad PRs 25, 26 and 27, plus the wire command on this branch's controller."""
import math

import pytest

from opendbc.can import CANParser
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
  assert r.update(-.15, -.16, .33, 0.) == pytest.approx(-.57625)
  assert r.update(-.50, -.52, 2.65, 0.) == pytest.approx(-.52)
  assert r.update(.10, .10, .10, 0.) == pytest.approx(.06)
  assert r.update(.50, .50, .65, 0.) == pytest.approx(.50)
  assert r.update(.50, -.10, .10, 0.) == pytest.approx(-.10)


@pytest.mark.parametrize("speed,scale", [(.33, .95), (.45, .95), (.64, .875), (.83, .80), (1., .80)])
def test_gentle_braking_speed_fade(speed, scale):
  r = InsightResponse()
  # Compare the compensation with the full correction at the same speed.
  loss = -.30 - r.update(-.30, -.30, speed, 0.)
  assert r.update(-.24, -.24, speed, 0.) == pytest.approx(-.24 - scale * loss)


@pytest.mark.parametrize("demand", [-.01, -.06, -.30, -.50])
def test_near_coast_and_stronger_demand_unchanged(demand):
  r = InsightResponse()
  assert r.update(demand, demand, .33, 0.) == pytest.approx(demand - min(1., -demand / .30) * .62)


@pytest.mark.parametrize("bias", [-.25, 0., .30])
def test_gentle_braking_is_bounded_and_monotone(bias):
  for speed in (.1, .33, .45, .64, .83):
    r = InsightResponse()
    r.bias = bias
    full = -.30 - r.update(-.30, -.30, speed, 0.)
    last = 0.
    for i in range(1, 301):
      request = -i / 1000
      r = InsightResponse()
      r.bias = bias
      correction = request - r.update(request, request, speed, 0.)
      assert last - 1e-9 <= correction <= full + 1e-9
      assert correction - last < .01
      last = correction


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


def test_creep_command_and_cap(car):
  ci, cc, bl = car(.40, -.25)
  ci.CS.out.aEgo = -.25
  parser = CANParser(ci.CC.packer.dbc.name, [("ACC_CONTROL", 0)], ci.CC.CAN.pt)
  for i in range(151):
    now = (1 + i) * 10_000_000
    bl.set_insight_decel(-.20, now)
    applied, frames = ci.apply(cc.as_reader(), now)
    if i % 2 == 0:
      target = min(-.25, -.20 - min(.30, .05 * (i // 20)))
      expected = InsightResponse().update(target, -.25, .40, -.25)
      assert applied.accel == pytest.approx(expected)
      parser.update([(now, frames)])
      msg = parser.vl["ACC_CONTROL"]
      assert msg["ACCEL_COMMAND"] == pytest.approx(expected, abs=.0051)
      assert msg["GAS_COMMAND"] == -30000 and msg["BRAKE_REQUEST"]
  # The normal stopping rate limit still applies after the ramp reaches its cap.
  cc.actuators.longControlState = "stopping"
  bl.last_applied_brake = -.5
  for i in (152, 153):
    applied, _ = ci.apply(cc.as_reader(), i * 10_000_000)
  assert applied.accel == pytest.approx(-.502)


@pytest.mark.parametrize("event", ["lost_request", "speed", "standstill", "gasPressed", "brakePressed", "authority", "launch"])
def test_creep_clears_between_acc_sends(car, event):
  ci, cc, bl = car(.40, -.24)
  bl.set_insight_decel(-.24, 10_000_000)
  for i in range(1, 22):
    ci.apply(cc.as_reader(), i * 10_000_000)
  assert ci.CC.frame % 2 and bl.insight_response.creep_extra == .05
  if event == "lost_request":
    bl.set_insight_decel(0., 220_000_000)
    assert bl.insight_response.creep_extra == 0.  # even if apply is skipped
  elif event == "speed":
    ci.CS.out.vEgo = .448
  elif event == "authority":
    ci.CC.insight_panda_authority = False
  elif event == "launch":
    cc.actuators.accel = 0.
  else:
    setattr(ci.CS.out, event, True)
  ci.apply(cc.as_reader(), 220_000_000)
  assert bl.insight_response.creep_extra == 0.
