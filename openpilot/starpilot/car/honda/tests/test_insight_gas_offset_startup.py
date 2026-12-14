"""Insight gas offset startup and learner persistence: Insight only, opt-in, separate learner key."""
import pytest

from opendbc.car import structs
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, CarControllerParams, insight_gas_offset_enabled, insight_gas_offset_eligible
from opendbc.car.honda.bosch_longitudinal import BoschLongitudinal
from opendbc.car import gen_empty_fingerprint
from openpilot.starpilot.car.honda import honda_meps_angle_mode as startup
from openpilot.starpilot.car.honda.longitudinal import BoschLearningParams, INSIGHT_OFFSET_DEFAULTS, INSIGHT_OFFSET_KEY

SM = structs.CarParams.SafetyModel


class Params:
  # Registry defaults as in params_keys.h: HondaInsightGasOffset is now on by default.
  defaults = {"HondaInsightGasOffset": True}

  def __init__(self, **values):
    self.values = dict(values)
    self.puts = []
    self.reads = []

  def get(self, key, return_default=False):
    self.reads.append(key)
    if key not in self.values:
      if return_default and key in ("HondaMepsAngleMode", "HondaAccordT2FAngleEps", "HondaInsightGasOffset"):
        return self.defaults.get(key, False)
      raise KeyError(key)
    return self.values[key]

  def put(self, key, value):
    self.puts.append(key)
    self.values[key] = value

  def remove(self, key):
    self.values.pop(key, None)


def car(identity, alpha_long=True):
  return CarInterface.get_params(identity, gen_empty_fingerprint(), [], alpha_long, False, False)


def insight():
  return car(CAR.HONDA_INSIGHT)


def test_toggle_on_moves_only_an_eligible_insight_to_the_offset_model():
  cp = insight()
  assert insight_gas_offset_eligible(cp)
  before = cp.safetyConfigs[0].safetyParam
  cp = startup.prepare(cp, Params(HondaInsightGasOffset=True))
  assert cp.safetyConfigs[0].safetyModel == SM.hondaInsightGasOffset and cp.safetyConfigs[0].safetyParam == before
  assert insight_gas_offset_enabled(cp)


def test_default_params_select_the_offset_model_on_an_insight():
  cp = startup.prepare(insight(), Params())
  assert cp.safetyConfigs[0].safetyModel == SM.hondaInsightGasOffset and insight_gas_offset_enabled(cp)


def test_explicit_false_keeps_the_insight_on_hondabosch():
  cp = startup.prepare(insight(), Params(HondaInsightGasOffset=False))
  assert cp.safetyConfigs[0].safetyModel == SM.hondaBosch and not insight_gas_offset_enabled(cp)


def test_unreadable_key_falls_back_to_hondabosch():
  class Broken(Params):
    def get(self, key, return_default=False):
      raise RuntimeError("params library not rebuilt")
  cp = startup.prepare(insight(), Broken())
  assert cp.safetyConfigs[0].safetyModel == SM.hondaBosch


@pytest.mark.parametrize("identity", [CAR.HONDA_CIVIC_BOSCH, CAR.HONDA_CRV_5G, CAR.HONDA_ACCORD, CAR.HONDA_ODYSSEY_5G_MMR,
                                      CAR.HONDA_CIVIC, CAR.HONDA_CLARITY])
def test_non_insight_with_default_params_keeps_its_safety_model_and_never_reads_the_key(identity):
  base = car(identity)
  p = Params()
  cp = startup.prepare(car(identity), p)
  assert cp.safetyConfigs[0].safetyModel == base.safetyConfigs[0].safetyModel != SM.hondaInsightGasOffset
  assert cp.to_bytes() == startup.prepare(car(identity), Params(HondaInsightGasOffset=False)).to_bytes()
  assert "HondaInsightGasOffset" not in p.reads and not insight_gas_offset_enabled(cp)


@pytest.mark.parametrize("identity", [CAR.HONDA_CIVIC_BOSCH, CAR.HONDA_CRV_5G, CAR.HONDA_ACCORD, CAR.HONDA_ODYSSEY_5G_MMR,
                                      CAR.HONDA_CIVIC, CAR.HONDA_CLARITY])
def test_every_other_car_ignores_the_toggle(identity):
  base = car(identity)
  cp = startup.prepare(car(identity), Params(HondaInsightGasOffset=True))
  assert cp.to_bytes() == startup.prepare(car(identity), Params()).to_bytes()
  assert cp.safetyConfigs[0].safetyModel == base.safetyConfigs[0].safetyModel
  assert not insight_gas_offset_enabled(cp)


def test_stock_long_insight_is_not_eligible():
  cp = car(CAR.HONDA_INSIGHT, alpha_long=False)
  assert not insight_gas_offset_eligible(cp)
  assert startup.prepare(cp, Params(HondaInsightGasOffset=True)).safetyConfigs[0].safetyModel == cp.safetyConfigs[0].safetyModel


def test_offset_off_drops_the_offset_learner_dict_only_on_an_eligible_insight():
  p = Params(**{INSIGHT_OFFSET_KEY: {"gasfactor": 1.4, "gasalpha": 0.0, "windfactor": 0.8}}, HondaInsightGasOffset=False)
  startup.prepare(insight(), p)
  assert INSIGHT_OFFSET_KEY not in p.values
  q = Params(**{INSIGHT_OFFSET_KEY: {"gasfactor": 1.4}})
  startup.prepare(car(CAR.HONDA_CIVIC_BOSCH), q)
  assert INSIGHT_OFFSET_KEY in q.values
  r = Params(**{INSIGHT_OFFSET_KEY: {"gasfactor": 1.4}}, HondaInsightGasOffset=True)
  startup.prepare(insight(), r)
  assert r.values[INSIGHT_OFFSET_KEY] == {"gasfactor": 1.4}


def owner(identity=CAR.HONDA_INSIGHT):
  cp = car(identity)
  return BoschLongitudinal(cp, CarControllerParams(cp))


def test_offset_learner_reads_and_writes_only_its_own_key(tmp_path):
  p = Params(HondaGasFactorParams=1.3, HondaWindFactorParams=0.9,
             **{INSIGHT_OFFSET_KEY: {"gasfactor": 1.1, "gasalpha": 0.5, "windfactor": 1.2}})
  o = owner()
  learning = BoschLearningParams(p, o, meta_path=str(tmp_path / "m.json"), insight_offset=True)
  assert (o.bosch_gas_factor, o.bosch_wind_factor) == (1.1, 1.2)
  learning._put_factors(1.5, 0.7)
  assert p.values[INSIGHT_OFFSET_KEY] == {"gasfactor": 1.5, "gasalpha": 0.0, "windfactor": 0.7}  # gasalpha stays constant
  assert p.values["HondaGasFactorParams"] == 1.3 and p.values["HondaWindFactorParams"] == 0.9  # legacy untouched
  assert not [k for k in p.puts if k.startswith(("HondaGas", "HondaWind"))]


def test_offset_learner_defaults_and_bad_values(tmp_path):
  for stored in (None, "x", {}, {"gasfactor": float("nan"), "windfactor": "bad"}):
    p = Params(**({INSIGHT_OFFSET_KEY: stored} if stored is not None else {}))
    o = owner()
    BoschLearningParams(p, o, meta_path=str(tmp_path / "m.json"), insight_offset=True)
    assert (o.bosch_gas_factor, o.bosch_wind_factor) == (1.0, 1.0)
  assert INSIGHT_OFFSET_DEFAULTS == {"gasfactor": 1.0, "gasalpha": 0.0, "windfactor": 1.0}


def test_offset_off_uses_the_legacy_keys_exactly_as_before(tmp_path):
  p = Params(HondaGasFactorParams=1.3, HondaWindFactorParams=0.9, **{INSIGHT_OFFSET_KEY: {"gasfactor": 1.1}})
  o = owner()
  BoschLearningParams(p, o, meta_path=str(tmp_path / "m.json"))
  assert (o.bosch_gas_factor, o.bosch_wind_factor) == (1.3, 0.9)
  assert p.puts == []


AOL_PAIR = 0x820


def _aol_applied(cp):
  """Mirror card.py: the AOL policy ORs its safety word and alternativeExperience into safetyConfigs[0]."""
  from openpilot.starpilot.car.honda import aol
  policy = aol.policy_for(cp)
  assert policy.intent_supported
  cp.safetyConfigs[0].safetyParam |= policy.safety_param_addition
  cp.alternativeExperience |= policy.alternative_experience_addition
  return cp, policy


def test_offset_and_aol_are_both_on_after_prepare_and_the_aol_addition():
  from opendbc.car.honda import stock_aol
  from openpilot.starpilot.car.honda import aol
  cp = startup.prepare(insight(), Params())
  assert cp.safetyConfigs[0].safetyModel == SM.hondaInsightGasOffset
  before = cp.safetyConfigs[0].safetyParam
  cp, policy = _aol_applied(cp)
  assert policy.safety_param_addition == AOL_PAIR and cp.safetyConfigs[0].safetyParam == before | AOL_PAIR
  assert cp.safetyConfigs[0].safetyModel == SM.hondaInsightGasOffset
  assert insight_gas_offset_enabled(cp)
  assert stock_aol.qualified(cp, marked_only=True)
  assert aol.policy_for(cp).intent_supported
  assert aol.native_profile_supported(int(SM.hondaInsightGasOffset), int(cp.safetyConfigs[0].safetyParam))
  assert aol.native_accepts_cp(cp, int(SM.hondaInsightGasOffset), int(cp.safetyConfigs[0].safetyParam))


@pytest.mark.parametrize("word", [0x822, 0x3822])
def test_native_profile_accepts_the_offset_model_aol_words(word):
  from openpilot.starpilot.car.honda import aol
  assert aol.native_profile_supported(int(SM.hondaInsightGasOffset), word)


def test_native_profile_still_refuses_unrelated_models():
  from openpilot.starpilot.car.honda import aol
  assert not aol.native_profile_supported(int(SM.silent), 0x822)


def test_non_insight_on_the_offset_model_is_not_qualified():
  from opendbc.car.honda import stock_aol
  from openpilot.starpilot.car.honda import aol
  cp = car(CAR.HONDA_CIVIC_BOSCH)
  cp.safetyConfigs[0].safetyModel = SM.hondaInsightGasOffset
  cp.safetyConfigs[0].safetyParam |= AOL_PAIR
  cp.alternativeExperience |= 32
  assert not stock_aol.qualified(cp, marked_only=True) and not stock_aol.qualified(cp)
  assert not aol.qualified_honda(cp)


def test_unmarked_aol_word_0x22_leaves_the_offset_off():
  cp = startup.prepare(insight(), Params())
  cp.safetyConfigs[0].safetyParam |= 0x20
  assert not insight_gas_offset_enabled(cp)
