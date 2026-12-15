"""Insight-only overshoot guard (insight_long.InsightLongGuard): withhold gas over set speed + 0.3 m/s. Other cars unchanged."""
from types import SimpleNamespace

import pytest

from opendbc.car import gen_empty_fingerprint, structs
from opendbc.car.honda import bosch_gas_alpha
from opendbc.car.honda.bosch_longitudinal import BoschLongitudinal
from opendbc.car.honda.insight_long import InsightLongGuard
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, CarControllerParams


@pytest.fixture(autouse=True)
def isolated_gas_alpha(tmp_path, monkeypatch):
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))


def g(guard, v=20.0, set_speed=20.0, accel=0.0, active=True):
  return guard.update(active, v, set_speed, accel)


def test_overshoot_withholds_gas_with_hysteresis():
  guard = InsightLongGuard()
  assert g(guard, v=20.2, accel=-0.2) == (-0.2, False)      # inside the 0.3 m/s dead band: not armed
  assert g(guard, v=20.5, accel=-0.02)[1] is False          # armed needs accel < -0.05
  assert g(guard, v=20.5, accel=-0.2) == (-0.2, True)       # over set + 0.3 and decelerating: coast
  assert g(guard, v=20.5, accel=-0.02) == (-0.02, True)     # accel between -0.05 and 0 stays latched (no chatter)
  assert g(guard, v=20.2, accel=-0.1) == (-0.1, True)       # v back under set + 0.3 but over set + 0.1: still latched
  assert g(guard, v=20.05, accel=-0.1) == (-0.1, False)     # under set + 0.1: released
  assert g(guard, v=20.5, accel=-0.2)[1] is True
  assert g(guard, v=20.5, accel=0.05)[1] is False           # accel > 0 releases


def test_overshoot_off_without_valid_set_speed_or_long():
  guard = InsightLongGuard()
  assert g(guard, v=20.5, set_speed=0.0, accel=-0.3)[1] is False
  assert g(guard, v=20.5, accel=-0.3)[1] is True
  assert g(guard, v=20.5, accel=-0.3, active=False)[1] is False
  assert g(guard, v=20.5, accel=-0.3)[1] is True


def test_no_stop_hold_or_accel_clip_below_1_mps():
  guard = InsightLongGuard()
  assert g(guard, v=0.8, set_speed=20.0, accel=-0.8) == (-0.8, False)
  assert g(guard, v=0.8, set_speed=20.0, accel=0.4) == (0.4, False)
  assert g(guard, v=0.5, set_speed=20.0, accel=-3.4) == (-3.4, False)


def owner(identity):
  cp = CarInterface.get_params(identity, gen_empty_fingerprint(), [], True, False, False)
  return BoschLongitudinal(cp, CarControllerParams(cp))


def tick(c, accel, v, set_speed, lcs="pid", pitch=0.0):
  c.pitch = pitch
  cc = structs.CarControl(longActive=True)
  cc.actuators.longControlState = lcs
  cc.hudControl.setSpeed = set_speed
  cs = SimpleNamespace(out=SimpleNamespace(vEgo=v, aEgo=0.0, gasPressed=False, brakePressed=False))
  return c.update(cc, cs, accel)


def test_insight_controller_withholds_gas_when_over_set_speed():
  c = owner(CAR.HONDA_INSIGHT)
  assert c.insight_guard is not None
  for _ in range(5):
    tick(c, -0.2, 25.0, 25.0)  # not over: lookup unchanged (high wind force keeps the gas positive)
  tick(c, -0.2, 25.0, 25.0)
  assert c.guard_withhold is False and c.gas > 0.0
  tick(c, -0.2, 25.2, 25.0)
  assert c.guard_withhold is False and c.gas > 0.0  # inside the 0.3 m/s band
  tick(c, -0.2, 25.6, 25.0)
  assert c.guard_withhold is True and c.gas == 0.0


@pytest.mark.parametrize("identity", (CAR.HONDA_CIVIC_BOSCH, CAR.HONDA_CRV_5G, CAR.HONDA_ACCORD, CAR.HONDA_ODYSSEY_5G_MMR))
def test_other_cars_have_no_guard(identity):
  c = owner(identity)
  assert c.insight_guard is None
  tick(c, -0.2, 25.6, 25.0)
  assert c.guard_withhold is False
  tick(c, 0.4, 0.7, 0.0, lcs="stopping")
  assert c.guard_withhold is False
