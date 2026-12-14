"""Insight gas offset (ported from 43100fb): opt-in via the hondaInsightGasOffset safety model, Insight only."""
import pytest

from opendbc.can import CANPacker
from opendbc.car import structs
from opendbc.car.honda import hondacan
from opendbc.car.honda.values import CAR, HondaFlags, HondaSafetyFlags, insight_gas_offset_eligible, insight_gas_offset_enabled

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


def _acc(cp, use_offset, gas, *, enabled=True, active=True, gas_force=300., accel=0.5, pt=1, **kw):
  can = type("C", (), {"pt": pt})()
  out = hondacan.create_acc_commands(CANPacker("honda_insight_ex_2019_can_generated"), can, enabled, active, accel, gas, 0, cp,
                                     gas_force=gas_force, braking=False, coast_hold=False, use_offset=use_offset, **kw)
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
  assert word(_acc(cp, True, 100, gas_force=0.)) == 100  # not shifted when gas_force is not positive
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
