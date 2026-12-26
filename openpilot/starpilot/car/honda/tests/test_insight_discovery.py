"""The offset depends on current Panda support and an exact vehicle match, independently of cached settings."""
import pytest

from opendbc.car import car_helpers, gen_empty_fingerprint, structs
from opendbc.car.honda import bosch_gas_alpha
from opendbc.car.honda.fingerprints import FW_VERSIONS
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, insight_gas_offset_enabled
from openpilot.starpilot.car.honda import insight


@pytest.mark.parametrize("cache_signed,live_support,match", [
  (False, False, "exact"), (False, True, "exact"), (True, False, "exact"),
  (True, True, "fuzzy"), (True, True, "other"), (True, True, "fixed"),
])
def test_insight_cache_is_reused_and_firmware_rematched(monkeypatch, tmp_path, cache_signed, live_support, match):
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))
  monkeypatch.setenv("FINGERPRINT", str(CAR.HONDA_INSIGHT) if match == "fixed" else "")
  monkeypatch.delenv("SKIP_FW_QUERY", raising=False)
  monkeypatch.delenv("DISABLE_FW_CACHE", raising=False)
  fp = gen_empty_fingerprint()
  fp[1][0x1A3] = 8
  cached = CarInterface.get_params(CAR.HONDA_INSIGHT, fp, [], True, False, False)
  cached.carVin = "1" * 17
  cached.fingerprintSource = "fw"
  if cache_signed:
    assert insight.prepare(cached, fp, lambda: True)
  model = CAR.HONDA_ACCORD if match == "other" else CAR.HONDA_INSIGHT
  cached.carFw = [structs.CarParams.CarFw(ecu=ecu, fwVersion=versions[0], address=addr, subAddress=sub or 0, bus=1, brand="honda")
                  for (ecu, addr, sub), versions in FW_VERSIONS[model].items()]
  if match == "fuzzy":
    cached.carFw[0].fwVersion = b"unknown"
    assert car_helpers.match_fw_to_car(list(cached.carFw), cached.carVin) == (False, {CAR.HONDA_INSIGHT})

  def prepare(cp, candidate, fingerprints, fw):
    insight.prepare(cp, fingerprints, lambda: live_support)
    return cp

  def no_vin_scan(*args, **kwargs):
    raise AssertionError("unnecessary firmware scan")

  monkeypatch.setattr(car_helpers, "get_vin", no_vin_scan)
  monkeypatch.setattr(car_helpers, "can_fingerprint", lambda *a, **kw: (None, fp))
  ci = car_helpers.get_car(lambda wait_for_one=False: [], lambda msgs: None, lambda enabled: None, True, False, cached,
                           pre_create_hook=prepare, forced_candidate=CAR.HONDA_INSIGHT)
  assert ci.CP.carVin == cached.carVin
  assert insight_gas_offset_enabled(ci.CP) == (live_support and match == "exact")


@pytest.mark.parametrize("angle,word", [(False, 2594), (True, 14882)])
def test_insight_native_admission_requires_the_matching_vehicle(angle, word):
  from openpilot.starpilot.aol import vehicle
  from openpilot.starpilot.car.honda import aol
  from opendbc.car.honda.meps.angle_mode import apply_angle_mode

  fp = gen_empty_fingerprint()
  fp[1][0x1A3] = 8
  fw = [structs.CarParams.CarFw(ecu="eps", address=0x18DA30F1, fwVersion=b"39990+TXM+A040\x00\x00", brand="honda")]
  cp = CarInterface.get_params(CAR.HONDA_INSIGHT, fp, fw, True, False, False)
  cp.carFw = fw
  cp = apply_angle_mode(cp, angle)
  assert insight.prepare(cp, fp, lambda: True)
  policy = aol.policy_for(cp)
  cp.safetyConfigs[0].safetyParam |= policy.safety_param_addition
  cp.alternativeExperience |= policy.alternative_experience_addition
  model = int(structs.CarParams.SafetyModel.hondaBosch)
  assert not aol.native_profile_supported(model, word)
  assert not vehicle.native_profile_supported(model, word)
  assert vehicle.monitoring_profile_supported(model, word)
  assert aol.native_profile_supported(model, word, cp=cp)
  assert vehicle.native_matches_cp(cp, model, word)
  assert not aol.native_profile_supported(model, word ^ 0x3000, cp=cp)
  cp.carFingerprint = CAR.HONDA_CIVIC_BOSCH
  assert not aol.native_profile_supported(model, word, cp=cp)
  assert not vehicle.native_matches_cp(cp, model, word)
