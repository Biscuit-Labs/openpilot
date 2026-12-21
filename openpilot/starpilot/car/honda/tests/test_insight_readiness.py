"""Exercise the Insight's Panda receipt through the standard engagement and disengagement events."""
import time
from types import SimpleNamespace

import pytest

from opendbc.car import gen_empty_fingerprint, structs
from opendbc.car.honda.carcontroller import CarController
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR
from openpilot.cereal import log
from openpilot.selfdrive.car.car_events import CarEvents
from openpilot.selfdrive.selfdrived.events import ET
from openpilot.selfdrive.selfdrived.state import StateMachine
from openpilot.starpilot.car.honda import insight


class Telemetry(dict):
  def __init__(self):
    super().__init__(pandaStates=[])
    self.valid = {"pandaStates": True}
    self.freq_ok = {"pandaStates": True}
    self.logMonoTime = {"pandaStates": time.clock_gettime_ns(time.CLOCK_BOOTTIME)}


@pytest.fixture
def card():
  cp = CarInterface.get_params(CAR.HONDA_INSIGHT, gen_empty_fingerprint(), [], True, False, False)
  assert insight.prepare(cp, {}, lambda: True)
  ci = CarInterface(cp)
  ci.update([])
  return SimpleNamespace(CP=cp, CI=ci, sm=Telemetry())


def panda():
  return SimpleNamespace(pandaType="cuatro", hondaInsightGasOffsetSupported=True, safetyModel="hondaBosch",
                         safetyParam=514, alternativeExperience=0, controlsAllowed=True, safetyRxChecksInvalid=False, heartbeatLost=False)


def events_for(card, *, enable=False, **kwargs):
  state = structs.CarState(canValid=True, gearShifter="drive", vEgo=10., **kwargs)
  state.cruiseState.available = True
  insight.update_state(card, state)
  events = CarEvents(card.CP).update(state, state, structs.CarControl())
  if enable:
    events.add(log.OnroadEvent.EventName.buttonEnable)
  return events


def test_no_entry_until_panda_match_and_preserve_factory_fault(card):
  machine = StateMachine()
  before = events_for(card, enable=True)
  assert log.OnroadEvent.EventName.accFaulted in before.names
  assert machine.update(before) == (False, False) and ET.NO_ENTRY in machine.current_alert_types

  ps = panda()
  card.sm["pandaStates"] = [ps]
  ps.controlsAllowed = False  # normal before engagement and on driver override
  ready = events_for(card, enable=True)
  assert log.OnroadEvent.EventName.accFaulted not in ready.names
  assert card.CI.CC.insight_panda_ready and not card.CI.CC.insight_panda_authority
  assert machine.update(ready) == (True, True)
  assert log.OnroadEvent.EventName.accFaulted not in events_for(card, gasPressed=True).names
  assert log.OnroadEvent.EventName.accFaulted in events_for(card, accFaulted=True).names


@pytest.mark.parametrize("loss", ["mismatch", "firmware", "extra", "missing", "invalid", "stale", "future", "motion"])
def test_profile_loss_immediately_disengages(card, loss):
  ps = panda()
  card.sm["pandaStates"] = [ps]
  machine = StateMachine()
  assert machine.update(events_for(card, enable=True)) == (True, True)
  assert card.CI.CC.insight_panda_ready and card.CI.CC.insight_panda_authority
  if loss == "mismatch":
    ps.safetyParam = 2
  elif loss == "firmware":
    ps.hondaInsightGasOffsetSupported = False
  elif loss == "extra":
    card.sm["pandaStates"].append(panda())
  elif loss == "missing":
    card.sm["pandaStates"].clear()
  elif loss == "invalid":
    card.sm.valid["pandaStates"] = False
  elif loss == "stale":
    card.sm.logMonoTime["pandaStates"] -= insight.MAX_AGE_NS + 1
  elif loss == "future":
    card.sm.logMonoTime["pandaStates"] += insight.MAX_AGE_NS
  elif loss == "motion":
    del card.CI.CS.lowspeed_source
  lost = events_for(card)
  assert not card.CI.CC.insight_panda_ready and not card.CI.CC.insight_panda_authority
  assert log.OnroadEvent.EventName.accFaulted in lost.names
  assert machine.update(lost) == (False, False)
  assert ET.IMMEDIATE_DISABLE in machine.current_alert_types


def test_card_adopts_latest_panda_before_publishing_car_state(card, monkeypatch):
  from openpilot.common.params import Params
  from openpilot.common.prefix import OpenpilotPrefix
  from openpilot.selfdrive.car import card as module

  monkeypatch.setenv("SIMULATION", "1")
  monkeypatch.setattr(module.messaging, "drain_sock_raw", lambda *args, **kwargs: [])
  monkeypatch.setattr(module, "can_capnp_to_list", lambda *args, **kwargs: [])
  with OpenpilotPrefix():
    saved = Params()
    saved.put_bool("OpenpilotEnabledToggle", True, block=True)
    saved.put_bool("AlphaLongitudinalEnabled", True, block=True)
    runtime = module.Car(CI=card.CI, RI=card.CI.RadarInterface(card.CP))
    assert isinstance(runtime.CI.CC, CarController)
    assert runtime.CI.CC.insight_gas_offset

    def receive(timeout):
      ps = panda()
      ps.hondaInsightGasOffsetSupported = supported
      ps.safetyParam = runtime.CP.safetyConfigs[0].safetyParam
      ps.alternativeExperience = runtime.CP.alternativeExperience
      runtime.sm.data["pandaStates"] = [ps]
      runtime.sm.valid["pandaStates"] = True
      runtime.sm.logMonoTime["pandaStates"] = time.clock_gettime_ns(time.CLOCK_BOOTTIME)

    monkeypatch.setattr(runtime.sm, "update", receive)
    for supported in (False, True, False):
      state, _ = runtime.state_update(defer_radar=True)
      assert runtime.CI.CC.insight_panda_ready == supported
      assert state.accFaulted == (not supported)
