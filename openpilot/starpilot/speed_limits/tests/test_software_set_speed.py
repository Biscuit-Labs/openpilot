"""Optional software cruise modes: SLC writes SET, and a SET the driver chooses holds until the next limit."""
from dataclasses import replace
from typing import cast
from unittest.mock import Mock, patch

import pytest

from opendbc.car.hyundai.interface import CarInterface as HyundaiInterface
from opendbc.car.hyundai.values import CAR as Hyundai
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR
from openpilot.common.constants import CV
from openpilot.selfdrive.car import card
from openpilot.selfdrive.car.cruise import VCruiseHelper
from openpilot.starpilot.speed_limits import planner_host, tesla_set_speed_card
from openpilot.starpilot.speed_limits.planner_host import SavedSlcLifecycle
from openpilot.starpilot.speed_limits.runtime import Runtime
from openpilot.starpilot.speed_limits.runtime_settings import SetSpeedMode, parse, software_set_supported
from openpilot.starpilot.speed_limits.speed_domain import OffsetBand, OffsetSchedule
from openpilot.starpilot.speed_limits.tests import test_runtime_replay as replay_fixture
from openpilot.starpilot.speed_limits.tests import test_tesla_set_speed as tesla
from openpilot.starpilot.speed_limits.tests.test_runtime_replay import ReplaySM

MPH = CV.MPH_TO_MS
AUTOMATIC = {'SpeedLimitController': True, 'SLCPriority1': 'Dashboard'}


def cr_v(fingerprint=CAR.HONDA_CRV_5G, *, longitudinal=True):
  cp = CarInterface.get_non_essential_params(fingerprint)
  cp.openpilotLongitudinalControl = longitudinal
  cp.pcmCruise = not longitudinal
  return cp


class Loop:
  """The real controller and the real card side, passing commands and receipts as the two processes do."""

  def __init__(self, *, set_mph=60, limit=55, plus=5, **saved):
    fixture = replay_fixture.RuntimeReplayTests()
    fixture.setUp()
    self.sm, self.cp = fixture.sm, cr_v()
    settings = replace(parse({**AUTOMATIC, 'SLCSetSpeedMode': 2, **saved}), set_speed_rule=True,
                       offsets=OffsetSchedule((OffsetBand(0., None, plus * MPH),)))
    self.runtime = Runtime(settings, is_metric=False)
    owner = self.owner = card.Car.__new__(card.Car)
    owner.CP, owner.is_metric = self.cp, False
    vars(owner)['params'] = Mock()
    owner.slc_replay = owner.slc_control_enabled = owner.slc_transport_available = True
    owner.slc_configuration = (True, settings)
    owner.slc_producer_session, owner.slc_receipts = 'card-producer', []
    owner.v_cruise_helper = VCruiseHelper(self.cp)
    with patch.object(tesla_set_speed_card.messaging, 'sub_sock', return_value=object()):
      owner.slc_set_speed = tesla_set_speed_card.attach(owner)
    self.seconds, self.event_id, self.pending = 0., 0, []
    self.write(set_mph)
    self.limit(limit)

  @property
  def mph(self):
    return round(self.owner.v_cruise_helper.v_cruise_kph * CV.KPH_TO_MPH)

  def write(self, mph):
    helper = self.owner.v_cruise_helper
    helper.v_cruise_kph = helper.v_cruise_cluster_kph = round(mph * CV.MPH_TO_KPH, 1)

  def limit(self, mph):
    self.sm['slcDashboardObservation'].speedMps = mph * MPH

  def tick(self, event=None, *, long_active=True):
    self.seconds += .05
    self.sm['carState'].vCruise = self.sm['carState'].vCruiseCluster = self.owner.v_cruise_helper.v_cruise_kph
    if event is None and self.pending:
      event = self.pending.pop(0)
    output = tesla.tick(self.runtime, self.sm, self.cp, self.seconds, cruise_event=event)
    assert not output.message.slcState.hasCeiling
    self.owner.sm = cast(card.messaging.SubMaster, ReplaySM({'slcState': output.message.slcState}, int(output.message.slcState.frameMonoTime)))
    now = tesla.START + round(self.seconds * 1e9) + 10_000_000
    self.owner.slc_receipts = []
    tesla.deliver(self.owner, [output.command] if output.command is not None else [], now,
                  observation=tesla.dashboard_observation(self.sm), long_active=long_active)
    for receipt in self.owner.slc_receipts:
      self.event_id += 1
      # The receipt goes out with the next carState.
      event = tesla.receipt_event(self.owner, receipt, self.event_id)
      at = tesla.START + round((self.seconds + .05) * 1e9)
      self.pending.append(replace(event, car_state_log_ns=at))
    return output

  def run(self, ticks=10):
    for _ in range(ticks):
      output = self.tick()
    return output

  def driver(self, mph):
    before = self.owner.v_cruise_helper.v_cruise_kph
    self.write(mph)
    self.event_id += 1
    return self.tick(tesla.set_change(self.event_id, self.seconds + .05, before, self.owner.v_cruise_helper.v_cruise_kph))


def test_requires_software_set_and_openpilot_longitudinal():
  assert software_set_supported(cr_v())
  assert not software_set_supported(cr_v(longitudinal=False))
  assert software_set_supported(cr_v(CAR.HONDA_CIVIC_BOSCH))
  cp = cr_v()
  cp.pcmCruise = True
  assert not software_set_supported(cp)
  cp.pcmCruise, cp.passive = False, True
  assert not software_set_supported(cp)
  assert not software_set_supported(tesla.rule_cp())


@pytest.mark.parametrize('limit', [35, 55, 70])
def test_a_new_limit_moves_set_at_once_up_or_down(limit):
  loop = Loop(set_mph=65, limit=60)
  loop.run()
  loop.limit(limit)
  loop.tick()
  assert loop.mph == limit + 5
  state = loop.run().message.slcState
  assert loop.mph == limit + 5 and not state.driverOverrideActive and state.isLimitingMaxSet


@pytest.mark.parametrize('chosen', [50, 58, 75])
@pytest.mark.parametrize('limit', [35, 65])
def test_the_drivers_set_holds_until_the_next_limit(chosen, limit):
  loop = Loop(set_mph=60, limit=55)
  loop.run()
  loop.driver(chosen)
  state = loop.run(200).message.slcState
  assert loop.mph == chosen and state.driverOverrideActive
  loop.limit(limit)
  loop.run()
  assert loop.mph == limit + 5


def test_a_saved_adjustment_cannot_replace_the_cap_on_factory_cruise():
  loop = Loop()
  loop.cp.pcmCruise = True
  result = tesla.tick(loop.runtime, loop.sm, loop.cp, .05)
  assert result.command is None and result.message.slcState.hasCeiling


def test_the_same_limit_again_leaves_the_drivers_set():
  loop = Loop()
  loop.run()
  loop.driver(70)
  loop.sm['slcDashboardObservation'].status = 'unknown'
  loop.run(40)
  loop.sm['slcDashboardObservation'].status = 'valid'
  loop.sm['slcDashboardObservation'].episode += 1
  loop.run(40)
  assert loop.mph == 70


def test_the_accelerator_leaves_set_alone():
  loop = Loop()
  loop.run()
  loop.sm['carState'].gasPressed = True
  loop.sm['carState'].vEgo = loop.sm['carState'].vEgoRaw = loop.sm['carState'].vEgoCluster = 80 * MPH
  loop.run()
  loop.sm['carState'].gasPressed = False
  loop.run()
  assert loop.mph == 60


def test_a_command_missed_by_card_is_sent_again():
  loop = Loop(set_mph=65, limit=60)
  loop.run()
  loop.limit(45)
  loop.tick(long_active=False)
  assert loop.mph == 65
  loop.run()
  assert loop.mph == 50


def test_confirm_higher_still_asks_first_and_lower_is_automatic():
  loop = Loop(set_mph=60, limit=55, SLCConfirmation=3)
  loop.run()
  loop.limit(65)
  assert loop.run().message.slcState.hasPending and loop.mph == 60
  loop.limit(45)
  loop.run()
  assert loop.mph == 50


def test_card_drops_commands_while_the_controller_is_off():
  loop = Loop(set_mph=65, limit=60)
  loop.run()
  loop.owner.slc_control_enabled = False
  loop.limit(45)
  loop.run()
  assert loop.mph == 65


@pytest.mark.parametrize('mode,expected', [(0, 80.), (1, 80.), (2, 95.)])
def test_metric_software_cruise_on_another_brand(mode, expected):
  cp = HyundaiInterface.get_non_essential_params(Hyundai.HYUNDAI_IONIQ_6)
  cp.openpilotLongitudinalControl, cp.pcmCruise = True, False
  sm, _ = tesla.scene(cp)
  sm['carState'].vCruise = sm['carState'].vCruiseCluster = 80.
  sm['slcDashboardObservation'].speedMps = 90 / 3.6
  settings = replace(parse({**AUTOMATIC, 'SLCSetSpeedMode': mode}), set_speed_rule=True,
                     offsets=OffsetSchedule((OffsetBand(0., None, 5 / 3.6),)))
  result = tesla.tick(Runtime(settings, is_metric=True), sm, cp, .05)
  assert result.message.slcState.hasCeiling == (mode == 0)
  if expected == 80.:
    assert result.command is None
  else:
    assert result.command.slcCruiseCommand.targetMps * 3.6 == pytest.approx(expected)


def test_down_only_can_lower_but_cannot_raise_even_after_a_manual_change():
  loop = Loop(set_mph=55, limit=65, SLCSetSpeedMode=1)
  assert loop.run().command is None and loop.mph == 55
  loop.limit(35)
  loop.run()
  assert loop.mph == 40
  loop.driver(30)
  loop.limit(45)
  loop.run()
  assert loop.mph == 30
  loop.limit(20)
  loop.run()
  assert loop.mph == 25


@pytest.mark.parametrize('mode', [0, 1])
def test_card_rechecks_mode_before_applying_an_increase(mode):
  loop = Loop(set_mph=55, limit=65)
  loop.owner.slc_configuration = (True, parse({**AUTOMATIC, 'SLCSetSpeedMode': mode}))
  assert loop.tick().command is not None
  assert loop.mph == 55


@pytest.mark.parametrize('value', [None, 0, -1, 3, True, '2'])
def test_default_and_invalid_modes_keep_limit_only(value):
  assert parse({**AUTOMATIC, 'SLCSetSpeedMode': value}).set_speed_mode is SetSpeedMode.LIMIT_ONLY


@pytest.mark.parametrize('fingerprint', [CAR.HONDA_CRV_5G, CAR.HONDA_CIVIC_BOSCH])
@pytest.mark.parametrize('enabled,mode,rule', [(True, None, False), (True, 1, True), (True, 2, True), (False, 2, False)])
def test_planner_requires_opt_in(fingerprint, enabled, mode, rule):
  settings = parse({**AUTOMATIC, 'SpeedLimitController': enabled, **({'SLCSetSpeedMode': mode} if mode else {})})
  params = Mock(get_bool=Mock(return_value=False))
  with (patch.object(planner_host, 'read_slc_settings', return_value=settings),
        patch.object(planner_host, 'slc_runtime_settings', return_value=settings),
        patch.object(planner_host, 'feature_enabled', return_value=True),
        patch.object(planner_host, 'vision_control_enabled', return_value=True),
        patch.object(planner_host, 'read_saved', return_value=(None, True)),
        patch.object(planner_host.messaging, 'pub_sock') as sock):
    host = SavedSlcLifecycle(params, cr_v(fingerprint), {})
    runtime, _ = host.refresh(1)
  assert runtime.settings.set_speed_rule == rule
  assert sock.called
