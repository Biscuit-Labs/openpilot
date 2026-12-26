"""Honda angle EPS: one late carState must not interrupt the steering request (real FW/parser/Card/SelfdriveD/Controls/native).

Without the hold: carState 33 ms after the last, lateralActive off in one aolAxisState, one 0xE4 frame without the request,
2.05 s without steering."""
from dataclasses import replace
from types import SimpleNamespace as NS
from typing import Any
from unittest.mock import patch

import pytest

from opendbc.car import gen_empty_fingerprint, structs
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, HondaFlags
from openpilot.cereal import messaging
from openpilot.selfdrive.selfdrived.events import EventName
from openpilot.starpilot.aol import late_source_hold
from openpilot.starpilot.aol.late_source_hold import control_hold, held_intent
from openpilot.starpilot.aol.tests import test_honda_recovery_lifecycle as lifecycle

MS = 1_000_000


def step_controls(controls, axis_messages, now, curvature):
  """One Controls cycle on the late carState it already has, with a model that wants another curvature."""
  model = messaging.new_message('modelV2', valid=True, logMonoTime=now)
  model.modelV2 = controls.sm['modelV2'].as_builder()
  model.modelV2.action.desiredCurvature = curvature
  controls.sm.update_msgs((now + 1000) / 1e9, [*axis_messages, model.as_reader()])
  with (patch('openpilot.selfdrive.controls.controlsd.time.monotonic_ns', return_value=now + 2000),
        patch('openpilot.cereal.messaging.time.monotonic', return_value=(now + 2000) / 1e9)):
    return controls.state_control()[0]


class TestHondaLateSourceHold(lifecycle.TestHondaCurrentCaller):
  """The classic Bosch Accord with openpilot longitudinal. The car gate is opened by hand: its own test is below."""
  def setUp(self):
    super().setUp()
    self.held = 0
    gate = patch.object(late_source_hold, 'supported', return_value=True)
    gate.start()
    self.addCleanup(gate.stop)

  def late(self, check, **kwargs):
    kwargs = {'stale_grace_tick': 41} | kwargs   # clear of the simulated pandad's 100 ms polls, which a stall may not skip
    def counted(*args):
      self.held += 1
      check(*args)
    self.run_current_caller(candidate=CAR.HONDA_ACCORD, word=2082, alpha=True, held_source=counted, **kwargs)
    self.assertEqual(self.held, 1 + kwargs.get('stale_repeat', 0))

  def stays(self, sd, controls, driven, now, source):
    axis = driven['aolAxisState'].aolAxisState
    self.assertTrue(driven['aolAxisState'].valid and axis.qualified and axis.nativeAcknowledged, axis.to_dict())
    self.assertTrue(axis.lateralActive and axis.desiredLateral, axis.to_dict())
    self.assertEqual(str(axis.faultReason), 'none')
    self.assertEqual(axis.sourceCarStateMonoTime, source)
    engaged = sd.enabled
    late = now - source > 30 * MS
    self.assertEqual(axis.longitudinalActive, engaged and not late)   # longitudinal is withdrawn exactly as before
    before, curvature = controls.last_steering_angle_deg, controls.desired_curvature
    command = step_controls(controls, [driven[s] for s in ('aolAxisState', 'selfdriveState') if s in driven], now, 0.02)
    self.assertTrue(command.latActive)
    if late:   # the target must not move on the late carState, whatever the model wants
      self.assertEqual((command.actuators.steeringAngleDeg, controls.desired_curvature), (before, curvature))
      self.assertEqual(command.actuators.curvature, pytest.approx(curvature))

  def drops(self, sd, controls, driven, now, source):
    axis = driven['aolAxisState'].aolAxisState
    self.assertFalse(axis.lateralActive or axis.longitudinalActive, axis.to_dict())
    self.assertEqual(str(axis.faultReason), 'availabilityPause')
    self.assertEqual(axis.sourceCarStateMonoTime, 0)
    command = step_controls(controls, [driven[s] for s in ('aolAxisState', 'selfdriveState') if s in driven], now, 0.02)
    self.assertFalse(command.latActive)

  def test_29_ms(self):
    self.late(self.stays, stale_early_ns=11 * MS)

  def test_33_ms(self):
    self.late(self.stays, stale_early_ns=7 * MS)

  def test_45_ms(self):
    self.late(self.stays, stale_len=5)

  def test_just_under_50_ms(self):
    self.late(self.stays, stale_len=6, stale_early_ns=10 * MS + 10_000)   # Controls runs 2 us after SelfdriveD

  def test_just_over_50_ms_drops(self):
    self.late(self.drops, stale_len=6, stale_early_ns=10 * MS - 1000)

  def test_60_ms_drops(self):
    self.late(self.drops, stale_len=7, stale_early_ns=10 * MS)

  def test_two_late_frames_in_a_row(self):
    self.late(self.stays, stale_repeat=1, stale_early_ns=7 * MS, stale_grace_tick=61)

  def test_lateral_only(self):   # after the brake, on the AOL latch, stock-longitudinal events standing
    self.late(self.stays, stale_grace_tick=65)

  def test_the_latch_survives_a_held_axis_card_has_no_baseline_for(self):
    # right after the engage, and right after the brake turned both axes into lateral only
    for tick in (31, 55):
      with self.subTest(tick=tick):
        self.held = 0
        self.late(self.stays, stale_grace_tick=tick)

  def test_two_steps_inside_one_late_carstate(self):
    def twice(sd, controls, driven, now, source):
      self.stays(sd, controls, driven, now, source)
      self.assertIsNotNone(held_intent(sd, sd.CS_prev, now + 12 * MS))   # 47 ms: still the same late carState
      self.assertIsNone(held_intent(sd, sd.CS_prev, now + 16 * MS))      # 51 ms
    self.late(twice)

  def test_a_car_without_the_hold_withdraws_as_before(self):
    with patch.object(late_source_hold, 'supported', return_value=False):
      self.late(self.drops)

  def test_every_real_reason_still_withdraws_in_the_same_step(self):
    """The step's own objects, then one real reason to stop steering at a time."""
    def check(sd, controls, driven, now, source):
      self.stays(sd, controls, driven, now, source)
      CS = sd.CS_prev

      def withdrawn(state=CS):
        return held_intent(sd, state, now) is None
      self.assertFalse(withdrawn())

      for event in (EventName.buttonCancel, EventName.pedalPressed, EventName.steerUnavailable, EventName.canError,
                    EventName.controlsMismatch, EventName.doorOpen, EventName.wrongGear):
        names = list(sd.events.events)
        sd.events.add(event)
        self.assertTrue(withdrawn(), event)
        sd.events.events = names
      gears = structs.CarState.GearShifter
      for field, value in (('steerFaultTemporary', True), ('steerFaultPermanent', True), ('canValid', False),
                           ('gearShifter', gears.reverse), ('gearShifter', gears.neutral)):
        changed = CS.as_builder()
        setattr(changed, field, value)
        self.assertTrue(withdrawn(changed), field)
      # openpilot and the AOL latch off
      intent = sd.aol_ordinary_source_anchor[2]
      active, sd.active = sd.active, False
      anchor = sd.aol_ordinary_source_anchor
      sd.aol_ordinary_source_anchor = (anchor[0], anchor[1], replace(intent, allowedLatch=False), *anchor[3:])
      latest = sd.aol_intent_companion.latest
      sd.aol_intent_companion.latest = (latest[0], latest[1], replace(latest[2], allowedLatch=False))
      self.assertTrue(withdrawn())
      sd.active, sd.aol_ordinary_source_anchor, sd.aol_intent_companion.latest = active, anchor, latest
      # card already sent an intent that withdraws lateral; its carState is still on the way
      for change in ({'pauseLateral': True}, {'allowedLatch': not latest[2].allowedLatch}, {'settingsQualified': False}):
        sd.aol_intent_companion.latest = (latest[0], latest[1], replace(latest[2], **change))
        self.assertTrue(withdrawn(), change)
      sd.aol_intent_companion.latest = (latest[0], False, latest[2])
      self.assertTrue(withdrawn())
      sd.aol_intent_companion.latest = latest
      # panda permission
      from openpilot.starpilot.aol.runtime import current_native
      native = current_native(sd.sm, sd.CP, now_ns=now, axis_session_id=sd.aol_session_id)
      for answer in (None, replace(native, lateralAllowed=False), replace(native, requestedLateral=False)):
        with patch.object(late_source_hold, 'current_native', return_value=answer):
          self.assertTrue(withdrawn(), answer)
      # driver monitoring and the model
      for service in ('driverMonitoringState', 'modelV2'):
        valid, sd.sm.valid[service] = sd.sm.valid[service], False
        self.assertTrue(withdrawn(), service)
        sd.sm.valid[service] = valid
      # SelfdriveD itself found more than a late source
      for name, value in (('aol_stale_alert_deferred', False), ('aol_fault_reason', 'critical'), ('aol_authority_lost', True),
                          ('aol_selected_pair_future', True), ('car_state_queue_invalid', True), ('aol_session_id', 'other'),
                          ('car_state_last_received_ns', source + 10 * MS)):
        old = getattr(sd, name, None)
        setattr(sd, name, value)
        self.assertTrue(withdrawn(), name)
        setattr(sd, name, old)
      self.assertFalse(withdrawn())
    self.late(check)


class TestHondaAngleFrames(lifecycle.TestHondaCurrentCaller):
  """The Accord in angle mode, the car gate as it is: the real 0xE4 frames against the real panda angle rule."""
  def frames(self, **kwargs):
    lifecycle.TRACE.clear()
    self.run_current_caller(candidate=CAR.HONDA_ACCORD, word=6434, alpha=True, eps_firmware=b'39990+TVA+A160\x00\x00',
                            stale_grace_tick=34, **kwargs)
    return {row['tick']: tx for row in lifecycle.TRACE for tx in row['TX'] if tx['address'] == 0xE4}

  def test_one_late_carstate_keeps_every_frame_steering(self):
    targets = []

    def check(sd, controls, driven, now, source):
      self.assertTrue(driven['aolAxisState'].aolAxisState.lateralActive)
      before = controls.last_steering_angle_deg
      command = step_controls(controls, [driven[s] for s in ('aolAxisState', 'selfdriveState') if s in driven], now, 0.02)
      self.assertTrue(command.latActive)
      self.assertEqual(command.actuators.steeringAngleDeg, before)
      targets.append(before)
    sent = self.frames(held_source=check)
    self.assertEqual(len(targets), 1)
    for tick in (33, 34, 38, 39, 40, 41, 42, 43, 44):
      self.assertTrue(sent[tick]['accepted'], (tick, sent[tick]))
      self.assertEqual(bytes.fromhex(sent[tick]['bytes'])[2] & 0x4C, 0x4C, (tick, sent[tick]))   # DRIVE

  def test_a_real_withdrawal_sends_standby(self):
    # the same late step past the hold: Controls stops, as before
    def check(sd, controls, driven, now, source):
      self.assertFalse(driven['aolAxisState'].aolAxisState.lateralActive)
      command = step_controls(controls, [driven[s] for s in ('aolAxisState', 'selfdriveState') if s in driven], now, 0.02)
      self.assertFalse(command.latActive)
    with patch.object(late_source_hold, 'HOLD_MAX_AGE_NS', 32 * MS):
      self.frames(held_source=check)


def accord(eps: bytes, car=CAR.HONDA_ACCORD, angle=True):
  from openpilot.starpilot.car.honda import angle_mode_settings
  fw = [structs.CarParams.CarFw(ecu='eps', address=0x18DA30F1, fwVersion=eps, brand='honda')]
  cp = CarInterface.get_params(car, gen_empty_fingerprint(), fw, alpha_long=True, is_release=False, docs=False)
  cp.carFw = fw
  return angle_mode_settings.prepare(cp, NS(get=lambda key, return_default=False: angle if key == 'HondaMepsAngleMode' else None))


def test_only_the_accord_in_angle_mode_is_held():
  for image in (b'39990+TVA+A150\x00\x00', b'39990+TVA+A160\x00\x00', b'39990+TVA+A340\x00\x00'):
    cp = accord(image)
    assert cp.flags & HondaFlags.MEPS_ANGLE_MODE and late_source_hold.supported(cp)
  assert not late_source_hold.supported(accord(b'39990+TVA+A160\x00\x00', angle=False))   # its torque mode
  assert not late_source_hold.supported(accord(b'39990-TVA-A160\x00\x00'))                # stock EPS
  clarity: Any = NS(brand='honda', carFingerprint=CAR.HONDA_CLARITY, flags=int(HondaFlags.MEPS_ANGLE_MODE),
                    steerControlType=structs.CarParams.SteerControlType.angle)
  assert not late_source_hold.supported(clarity)
  other: Any = NS(brand='toyota', carFingerprint='TOYOTA_RAV4_TSS2_2023', flags=0xFFFFFFFF,
                  steerControlType=structs.CarParams.SteerControlType.angle)
  assert not late_source_hold.supported(other)


@pytest.mark.parametrize("age_ms,active,previous,expected", (
  (0, True, True, (True, False)), (30, True, True, (True, False)), (31, True, True, (True, True)), (50, True, True, (True, True)),
  (50.001, True, True, (False, False)), (125, True, True, (False, False)),
  (33, False, True, (False, False)),      # any gate already withdrew: never brought back
  (33, True, False, (False, False)),      # a late carState never starts steering
  (10, True, False, (True, False)),
))
def test_control_hold(age_ms, active, previous, expected):
  cp = accord(b'39990+TVA+A160\x00\x00')
  assert control_hold(cp, car_state_age_ns=int(age_ms * MS), lat_active=active, previous_active=previous) == expected


def test_control_hold_leaves_other_cars_alone():
  cp: Any = NS(brand='honda', carFingerprint=CAR.HONDA_CIVIC_BOSCH, flags=0, steerControlType=structs.CarParams.SteerControlType.torque)
  for age in (0, 31, 45, 55, 125):
    assert control_hold(cp, car_state_age_ns=age * MS, lat_active=True, previous_active=False) == (True, False)
