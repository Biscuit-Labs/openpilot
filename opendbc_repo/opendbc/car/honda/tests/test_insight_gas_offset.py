"""Insight gas offset (ported from 43100fb): opt-in via the hondaInsightGasOffset safety model, Insight only."""
from types import SimpleNamespace

import pytest

from opendbc.can import CANPacker
from opendbc.car import structs
from opendbc.car.honda import bosch_gas_alpha, hondacan
from opendbc.car.honda.bosch_longitudinal import BoschLongitudinal
from opendbc.car.honda.values import CAR, CarControllerParams, HondaFlags, HondaSafetyFlags, insight_gas_offset_eligible, insight_gas_offset_enabled


@pytest.fixture(autouse=True)
def isolated_gas_alpha(tmp_path, monkeypatch):
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))

SM = structs.CarParams.SafetyModel
ANGLE_WORD = HondaSafetyFlags.BOSCH_LONG | HondaSafetyFlags.ANGLE | (1 << 13)


def make_cp(model=SM.hondaBosch, param=HondaSafetyFlags.BOSCH_LONG, car=CAR.HONDA_INSIGHT, **over):
  cp = structs.CarParams()
  cp.brand = "honda"
  cp.carFingerprint = car
  cp.fingerprintSource = structs.CarParams.FingerprintSource.can
  cp.openpilotLongitudinalControl = True
  cp.flags = int(HondaFlags.BOSCH)
  cfg = structs.CarParams.SafetyConfig()
  cfg.safetyModel = model
  cfg.safetyParam = int(param)
  cp.safetyConfigs = [cfg]
  for k, v in over.items():
    setattr(cp, k, v)
  return cp


def test_eligibility_and_enabled_are_disjoint_and_exact():
  for param in (HondaSafetyFlags.BOSCH_LONG, ANGLE_WORD):
    assert insight_gas_offset_eligible(make_cp(SM.hondaBosch, param))
    assert not insight_gas_offset_enabled(make_cp(SM.hondaBosch, param))
    assert insight_gas_offset_enabled(make_cp(SM.hondaInsightGasOffset, param))
    assert not insight_gas_offset_eligible(make_cp(SM.hondaInsightGasOffset, param))


@pytest.mark.parametrize("over", [
  {"carFingerprint": CAR.HONDA_CIVIC_BOSCH}, {"carFingerprint": CAR.HONDA_ACCORD}, {"carFingerprint": CAR.HONDA_CRV_HYBRID},
  {"fingerprintSource": structs.CarParams.FingerprintSource.fixed}, {"fuzzyFingerprint": True},
  {"openpilotLongitudinalControl": False}, {"pcmCruise": True}, {"dashcamOnly": True},
  {"flags": int(HondaFlags.BOSCH | HondaFlags.BOSCH_RADARLESS)}, {"flags": int(HondaFlags.BOSCH | HondaFlags.BOSCH_CANFD)},
  {"flags": 0}, {"brand": "toyota"},
])
def test_other_cars_and_configs_never_eligible(over):
  assert not insight_gas_offset_eligible(make_cp(**over))
  assert not insight_gas_offset_enabled(make_cp(SM.hondaInsightGasOffset, **over))


@pytest.mark.parametrize("param", [HondaSafetyFlags.BOSCH_LONG | HondaSafetyFlags.RADARLESS, HondaSafetyFlags.BOSCH_LONG | HondaSafetyFlags.ALT_BRAKE,
                                   HondaSafetyFlags.BOSCH_LONG | HondaSafetyFlags.ANGLE, 0])
def test_other_safety_params_not_eligible(param):
  assert not insight_gas_offset_eligible(make_cp(param=param))


def _acc(cp, use_offset, gas, *, enabled=True, active=True, gas_force=300., accel=0.5, braking=False, pt=1, **kw):
  can = type("C", (), {"pt": pt})()
  out = hondacan.create_acc_commands(CANPacker("honda_insight_ex_2019_can_generated"), can, enabled, active, accel, gas, 0, cp,
                                     gas_force=gas_force, braking=braking, coast_hold=False, use_offset=use_offset, **kw)
  return [c for c in out if c[0] == 0x1DF][0][1]


def word(frame):
  return int.from_bytes(frame[:2], "big", signed=True)


def test_offset_off_is_the_original_word_everywhere():
  cp_on = make_cp(SM.hondaInsightGasOffset)
  cp_off = make_cp(SM.hondaBosch)
  for gas in (0, 5, 100, 127, 128, 900, 2000):
    assert word(_acc(cp_off, False, gas)) == gas
    assert word(_acc(cp_on, False, gas)) == gas
    assert word(_acc(cp_off, True, gas)) == gas  # use_offset requested but the model is plain hondaBosch: no shift
  # non-Insight cars: no shift even if the flag were passed
  assert word(_acc(make_cp(SM.hondaBosch, car=CAR.HONDA_CIVIC_BOSCH), True, 50)) == 50


def test_offset_on_shifts_exactly_by_128_in_the_coast_band():
  cp = make_cp(SM.hondaInsightGasOffset)
  assert word(_acc(cp, True, 0)) == -128
  assert word(_acc(cp, True, 100)) == -28
  assert word(_acc(cp, True, 127)) == -1
  assert word(_acc(cp, True, 900)) == 772


def test_offset_on_keeps_inactive_sentinel_and_precedence():
  cp = make_cp(SM.hondaInsightGasOffset)
  assert word(_acc(cp, True, 100, active=False)) == -30000
  assert word(_acc(cp, True, 100, gas_force=0.)) == -30000  # inactive when gas_force <= 0 with offset on
  assert word(_acc(cp, True, 100, pt=0)) == 100  # only the Insight powertrain bus 1 is shifted
  can = type("C", (), {"pt": 1})()
  out = hondacan.create_acc_commands(CANPacker("honda_insight_ex_2019_can_generated"), can, True, True, 0.5, 100, 0, cp,
                                     gas_force=300., braking=True, coast_hold=False, use_offset=True)
  assert word([c for c in out if c[0] == 0x1DF][0][1]) == -30000
  out = hondacan.create_acc_commands(CANPacker("honda_insight_ex_2019_can_generated"), can, True, True, 0.5, 100, 0, cp,
                                     gas_force=300., braking=False, coast_hold=True, use_offset=True)
  assert word([c for c in out if c[0] == 0x1DF][0][1]) == -30000


AOL_PAIR = int(HondaSafetyFlags.CLASSIC_LONG_AOL | HondaSafetyFlags.AOL_BOSCH_LONG)  # 0x820


@pytest.mark.parametrize("base", [int(HondaSafetyFlags.BOSCH_LONG), int(ANGLE_WORD)])
def test_offset_stays_on_with_exactly_the_aol_pair(base):
  assert insight_gas_offset_enabled(make_cp(SM.hondaInsightGasOffset, base | AOL_PAIR))


@pytest.mark.parametrize("extra", [0x20, 0x800, 0x400, 0x20 | 0x400])
def test_offset_is_off_for_any_other_aol_bits(extra):
  for base in (int(HondaSafetyFlags.BOSCH_LONG), int(ANGLE_WORD)):
    assert not insight_gas_offset_enabled(make_cp(SM.hondaInsightGasOffset, base | extra))


def test_aol_marked_insight_with_offset_is_qualified_by_stock_aol():
  from opendbc.car.honda import stock_aol
  cp = make_cp(SM.hondaInsightGasOffset, HondaSafetyFlags.BOSCH_LONG | AOL_PAIR, alternativeExperience=32,
               transmissionType=structs.CarParams.TransmissionType.automatic)
  assert insight_gas_offset_enabled(cp)
  assert stock_aol.qualified(cp, marked_only=True)


def test_non_insight_on_the_offset_model_is_not_aol_qualified():
  from opendbc.car.honda import stock_aol
  for car in (CAR.HONDA_CIVIC_BOSCH, CAR.HONDA_ACCORD, CAR.HONDA_CRV_5G):
    cp = make_cp(SM.hondaInsightGasOffset, HondaSafetyFlags.BOSCH_LONG | AOL_PAIR, car=car, alternativeExperience=32,
                 transmissionType=structs.CarParams.TransmissionType.automatic)
    assert not stock_aol.qualified(cp, marked_only=True)
    assert not stock_aol.qualified(cp)


def _make_ctrl(cp, gas_alpha=0.2):
  ctrl = BoschLongitudinal(cp, CarControllerParams(cp))
  ctrl.set_factors(1.0, 1.0)
  ctrl.gas_alpha = gas_alpha
  return ctrl


def _pid_inputs(v_ego=13.0, a_ego=0.0):
  cc = structs.CarControl(enabled=True, longActive=True)
  cc.actuators.longControlState = structs.CarControl.Actuators.LongControlState.pid
  cs = SimpleNamespace(out=SimpleNamespace(vEgo=v_ego, aEgo=a_ego, gasPressed=False, brakePressed=False))
  return cc, cs


def test_insight_offset_gas_continuity():
  cp = make_cp(SM.hondaInsightGasOffset)
  ctrl = _make_ctrl(cp, gas_alpha=0.2)
  prev_wire = None
  active_pairs = 0
  print()
  print(f"{'accel':>6} {'gas_force':>10} {'internal_gas':>13} {'wire_word':>10} {'braking':>8}")
  for i in range(-60, 61):
    accel = round(i * 0.01, 2)
    cc, cs = _pid_inputs(v_ego=13.0, a_ego=accel)
    out_accel, gas, gas_force, braking = ctrl.update(cc, cs, accel)
    wire = word(_acc(cp, True, gas, accel=out_accel, gas_force=gas_force, braking=braking))
    if prev_wire is not None and prev_wire != -30000 and wire != -30000:
      assert abs(wire - prev_wire) <= 40, f"accel={accel}: wire jumped {prev_wire} -> {wire}"
      active_pairs += 1
    prev_wire = wire
    if -0.3 <= accel <= 0.3:
      print(f"{accel:6.2f} {gas_force:10.4f} {gas:13.4f} {wire:10d} {str(braking):>8}")
  assert active_pairs > 0


def test_insight_offset_mild_decel_no_braking():
  cp = make_cp(SM.hondaInsightGasOffset)
  for v_ego in (13.0, 0.0):
    ctrl = _make_ctrl(cp, gas_alpha=0.2)
    cc, cs = _pid_inputs(v_ego=v_ego, a_ego=-0.15)
    _, _, _, braking = ctrl.update(cc, cs, -0.15)
    assert braking is False


def test_insight_offset_gas_just_above_zero_force():
  cp = make_cp(SM.hondaInsightGasOffset)
  ctrl = _make_ctrl(cp, gas_alpha=0.2)
  cc, cs = _pid_inputs(v_ego=0.0, a_ego=-0.19)
  _, gas, gas_force, _ = ctrl.update(cc, cs, -0.19)
  assert 0.0 < gas_force < 0.02
  assert 0.0 < gas < 20.0


@pytest.mark.parametrize("car,gas_alpha,expected_gas,expected_force", [
  (CAR.HONDA_ACCORD, 0.0, 398.2089552238806, 0.3475373134328358),
  (CAR.HONDA_ACCORD, 0.2, 543.663500678426, 0.3475373134328358),
  (CAR.HONDA_CIVIC_BOSCH, 0.0, 291.7007305305275, 0.3475373134328358),
  (CAR.HONDA_INSIGHT, 0.2, 543.663500678426, 0.3475373134328358),
])
def test_other_cars_unchanged_gas_at_fixed_accel(car, gas_alpha, expected_gas, expected_force):
  cp = make_cp(SM.hondaBosch, car=car)
  ctrl = _make_ctrl(cp, gas_alpha=gas_alpha)
  cc, cs = _pid_inputs(v_ego=13.0, a_ego=0.3)
  for _ in range(15):
    _, gas, gas_force, _ = ctrl.update(cc, cs, 0.3)
  assert gas == pytest.approx(expected_gas)
  assert gas_force == pytest.approx(expected_force)


@pytest.mark.parametrize("gas_force", [-0.19, -0.1, -0.01, 0.0])
def test_insight_offset_inactive_in_negative_band(gas_force):
  cp_on = make_cp(SM.hondaInsightGasOffset)
  cp_off = make_cp(SM.hondaBosch)
  assert word(_acc(cp_on, True, 100, gas_force=gas_force)) == -30000
  assert word(_acc(cp_off, False, 100, gas_force=gas_force)) == 100
  assert word(_acc(cp_off, True, 100, gas_force=gas_force)) == 100
  assert word(_acc(cp_on, False, 100, gas_force=gas_force)) == 100
