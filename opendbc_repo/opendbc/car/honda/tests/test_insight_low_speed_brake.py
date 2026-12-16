import math
from types import SimpleNamespace

import pytest

from opendbc.car import ACCELERATION_DUE_TO_GRAVITY, gen_empty_fingerprint, structs
from opendbc.car.honda import bosch_gas_alpha
from opendbc.car.honda.bosch_longitudinal import BoschLongitudinal, get_honda_bosch_wind_brake_mps2
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, CarControllerParams

PID = structs.CarControl.Actuators.LongControlState.pid


@pytest.fixture(autouse=True)
def isolated_gas_alpha(tmp_path, monkeypatch):
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))


def owner(car):
  cp = CarInterface.get_params(car, gen_empty_fingerprint(), [], True, False, False)
  return BoschLongitudinal(cp, CarControllerParams(cp))


def tick(ctrl, accel, v_ego, a_ego, pitch=0.0, state=PID, long_active=True):
  ctrl.observe_orientation((0.0, pitch, 0.0))
  cc = structs.CarControl(enabled=True, longActive=long_active)
  cc.actuators.longControlState = state
  cs = SimpleNamespace(out=SimpleNamespace(vEgo=v_ego, aEgo=a_ego, gasPressed=False, brakePressed=False))
  return ctrl.update(cc, cs, accel)


def test_insight_uses_mvl_brake_pid_not_civic_helpers():
  insight = owner(CAR.HONDA_INSIGHT)
  assert insight.brake_onset is None
  assert insight.low_speed_brake is None
  assert insight.brake_pid is not None

  for car in (CAR.HONDA_CIVIC_BOSCH, CAR.HONDA_CRV_5G, CAR.HONDA_ACCORD):
    other = owner(car)
    assert other.brake_onset is not None
    assert other.low_speed_brake is not None
    assert other.brake_pid is None


def test_insight_low_speed_no_dump_at_0p3_and_deepens_past_0p5():
  ctrl = owner(CAR.HONDA_INSIGHT)
  out_accel = 0.0
  for _ in range(100):  # 2 s at 50 Hz
    out_accel = tick(ctrl, accel=-0.35, v_ego=0.35, a_ego=0.0)[0]
  assert out_accel < -0.85
  assert ctrl.brake_pid.i < -0.5

  # Dropping below Civic's V_RESET (0.3 m/s) must not dump the integral or rebound the command.
  prev_i = ctrl.brake_pid.i
  prev_out = out_accel
  out_below = tick(ctrl, accel=-0.35, v_ego=0.28, a_ego=0.0)[0]
  assert ctrl.brake_pid.i <= prev_i < -0.5
  assert out_below <= prev_out + 1e-9

  # At standstill (vEgo == 0.0), brake_pid releases smoothly at 0.02 per tick instead of dumping to 0.
  prev_i = ctrl.brake_pid.i
  tick(ctrl, accel=-0.35, v_ego=0.0, a_ego=0.0)
  assert ctrl.brake_pid.i == pytest.approx(prev_i + 0.02)
  assert ctrl.brake_pid.i < 0.0


def test_insight_no_brake_onset_relief_on_deepening_approach():
  insight = owner(CAR.HONDA_INSIGHT)
  civic = owner(CAR.HONDA_CIVIC_BOSCH)

  tick(insight, accel=-0.98, v_ego=7.0, a_ego=-0.5)
  tick(civic, accel=-0.98, v_ego=7.0, a_ego=-0.5)

  insight_out = tick(insight, accel=-2.0, v_ego=7.0, a_ego=-0.5)[0]
  civic_out = tick(civic, accel=-2.0, v_ego=7.0, a_ego=-0.5)[0]

  assert insight_out == pytest.approx(-2.0)
  assert civic_out > -2.0


def test_insight_brake_latch_filters_pitch_bumps_without_delaying_accel():
  ctrl = owner(CAR.HONDA_INSIGHT)
  tick(ctrl, accel=-0.09, v_ego=13.5, a_ego=-0.09, pitch=0.0)

  # Short 1-2 tick negative pitch spikes (-0.02 rad -> -0.196 m/s^2 hill) must not flicker BRAKE_REQUEST.
  braking_trace = []
  for i in range(40):
    pitch = -0.02 if (i % 10 in (0, 1)) else 0.0
    out_accel, _, force, braking = tick(ctrl, accel=-0.09, v_ego=13.5, a_ego=-0.09, pitch=pitch)
    # atmv3 feeds the hill term from the clipped, slew limited hill_pitch (issue #305), not the raw observed pitch
    raw_hill = math.sin(ctrl.hill_pitch) * ACCELERATION_DUE_TO_GRAVITY
    wind = get_honda_bosch_wind_brake_mps2(13.5) * ctrl.bosch_wind_factor
    assert force == pytest.approx(out_accel + raw_hill + wind, abs=1e-12)
    braking_trace.append(braking)
  assert not any(braking_trace)

  # A sustained negative pitch (-0.02 rad for 3 s) does engage BRAKE_REQUEST.
  for _ in range(150):
    braking = tick(ctrl, accel=-0.09, v_ego=13.5, a_ego=-0.09, pitch=-0.02)[3]
  assert braking is True

  # A sudden hard planner decel engages BRAKE_REQUEST on the very first tick (zero lag).
  fresh = owner(CAR.HONDA_INSIGHT)
  tick(fresh, accel=0.0, v_ego=13.5, a_ego=0.0, pitch=0.0)
  assert tick(fresh, accel=-0.6, v_ego=13.5, a_ego=0.0, pitch=0.0)[3] is True
