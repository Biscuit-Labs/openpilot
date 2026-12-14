"""Insight brake request hysteresis (Zakaria 65bc23f57f): on below -0.12, off above -0.02, held between. Insight only."""
from types import SimpleNamespace

import pytest

from opendbc.car import gen_empty_fingerprint, structs
from opendbc.car.honda import bosch_gas_alpha
from opendbc.car.honda.bosch_longitudinal import BoschLongitudinal
from opendbc.car.honda.insight_long import INSIGHT_BRAKE_FORCE_ON, INSIGHT_BRAKE_FORCE_RELEASE, update_insight_braking
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, CarControllerParams

PID = structs.CarControl.Actuators.LongControlState.pid


@pytest.fixture(autouse=True)
def isolated_gas_alpha(tmp_path, monkeypatch):
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))


def owner(car):
  cp = CarInterface.get_params(car, gen_empty_fingerprint(), [], True, False, False)
  cp.fingerprintSource = structs.CarParams.FingerprintSource.can
  return BoschLongitudinal(cp, CarControllerParams(cp))


def test_enter_release_hold():
  b = False
  for force, want in [(0.3, False), (-0.05, False), (-0.12, False), (-0.121, True), (-0.05, True), (-0.021, True),
                      (-0.02, True), (-0.019, False), (-0.05, False), (0.1, False)]:
    b = update_insight_braking(b, force, True)
    assert b == want, force
  assert INSIGHT_BRAKE_FORCE_ON < INSIGHT_BRAKE_FORCE_RELEASE


def test_reset_when_not_active():
  assert not update_insight_braking(True, -1.0, False)
  assert not update_insight_braking(False, -1.0, False)


def test_insight_controller_latches_and_resets():
  ctrl = owner(CAR.HONDA_INSIGHT)
  assert ctrl.brake_edge is not None  # Bosch-A harness: this path used the -0.20 edge with a 1.5 s hold before
  seq = [(-0.05, False), (-0.15, True), (-0.05, True), (-0.03, True), (-0.01, False), (-0.05, False), (-0.13, True)]
  for force, want in seq:
    ctrl.bosch_braking = ctrl._update_braking(force, False, True, 20.0)
    assert ctrl.bosch_braking == want, force
    assert ctrl.gas >= 0.0
  ctrl.bosch_braking = ctrl._update_braking(-1.0, False, False, 20.0)  # long inactive resets the latch
  assert ctrl.bosch_braking is False
  assert ctrl._update_braking(-0.05, False, True, 20.0) is False


def test_insight_no_min_hold_and_stopping_still_brakes():
  ctrl = owner(CAR.HONDA_INSIGHT)
  ctrl.bosch_braking = ctrl._update_braking(-0.15, False, True, 20.0)
  assert ctrl.bosch_braking
  # Bosch-A edge would hold 1.5 s while force <= 0.2; the Insight latch releases the moment force > -0.02
  assert ctrl._update_braking(0.1, False, True, 20.0) is False
  assert ctrl._update_braking(0.0, True, True, 0.0) is True  # stopping forces the request, as for every Bosch car


def test_insight_update_uses_latch_end_to_end():
  ctrl = owner(CAR.HONDA_INSIGHT)
  cc = structs.CarControl(enabled=True, longActive=True)
  cc.actuators.longControlState = PID
  cc.orientationNED = [0.0, 0.0, 0.0]
  out = dict(vEgo=0.0, aEgo=0.0, gasPressed=False, brakePressed=False, canValid=True, standstill=False,
             stockAeb=False, brakeHoldActive=False, parkingBrake=False)
  cs = SimpleNamespace(out=SimpleNamespace(**out))
  _, _, force, braking = ctrl.update(cc, cs, -0.15)
  assert force < INSIGHT_BRAKE_FORCE_ON and braking


@pytest.mark.parametrize("car", [CAR.HONDA_CIVIC_BOSCH, CAR.HONDA_CRV_5G, CAR.HONDA_ACCORD])
def test_other_cars_keep_bosch_a_edge(car):
  ctrl = owner(car)
  # -0.15 is above the Bosch-A -0.20 on threshold: no brake request (Insight latch would request it)
  assert ctrl._update_braking(-0.15, False, True, 20.0) is False
  assert ctrl._update_braking(-0.25, False, True, 20.0) is True
