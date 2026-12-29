"""Honda, only lateral steering: a pedal or cancel press and one SelfdriveD step a little late (real FW/parser/Card/Controls/native).

2026-12-28, 60 mph, openpilot longitudinal, lateral on the AOL latch after a first brake press. The driver braked again; the
second step after that came 32 ms after the last axis, 2 ms past its 30 ms lease, with three carStates waiting, the last one
9 ms old. It raised controlsMismatch, and steering stayed off until the next engage.
"""
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import patch

from opendbc.car.honda.values import CAR
from openpilot.cereal import log
from openpilot.selfdrive.selfdrived import selfdrived as sd_mod
from openpilot.selfdrive.selfdrived.events import ET, EventName
from openpilot.selfdrive.selfdrived.selfdrived import AOL_LEASE_LATE_TOLERANCE_NS
from openpilot.starpilot.aol.tests import test_honda_recovery_lifecycle as lifecycle

MS = 1_000_000
State = log.SelfdriveState.OpenpilotState


class TestHondaLateLateralOnly(lifecycle.TestHondaCurrentCaller):
  """In this drive long ends at tick 50, the second pedal is down until tick 77 and pandad polls every tenth tick: a stall over
  a poll withdraws the native request, which is not what is tested here."""
  def late(self, check, *, stock=False, **kwargs):
    self.steps = 0
    kwargs = {'sd_stall_tick': 63, 'held_from': 62, 'sd_stall_len': 3, 'sd_late_ns': 2 * MS} | kwargs

    def step(sd, run):
      self.steps += 1
      return check(sd, run)
    car = {'candidate': CAR.HONDA_CRV_5G, 'word': 1} if stock else {'candidate': CAR.HONDA_ACCORD, 'word': 2082, 'alpha': True}
    self.run_current_caller(cancel=stock, sd_late_step=step, **car, **kwargs)
    self.assertEqual(self.steps, 1)

  def stays(self, sd, run):
    old = sd.aol_published_input_proof
    driven = run()
    axis = driven['aolAxisState'].aolAxisState
    self.assertEqual(str(axis.faultReason), 'none', (axis.to_dict(), sd.events.names))
    self.assertTrue(axis.lateralActive and axis.desiredLateral and axis.nativeAcknowledged, axis.to_dict())
    self.assertFalse(axis.longitudinalActive or axis.desiredLongitudinal or sd.enabled or sd.active)
    self.assertNotIn(EventName.controlsMismatch, sd.events.names)
    self.assertNotIn(ET.IMMEDIATE_DISABLE, sd.state_machine.current_alert_types)
    # the old lease did run out; this output rests on the newest carState and nothing else
    self.assertGreater(axis.observedMonoTime, old[3])
    self.assertGreater(axis.sourceCarStateMonoTime, old[1])
    self.assertEqual(axis.sourceCarStateMonoTime, sd.aol_car_state_log_ns)
    self.assertEqual(axis.validUntilMonoTime, axis.observedMonoTime + 30 * MS)
    return driven

  def critical(self, sd, run):
    axis = run()['aolAxisState'].aolAxisState
    self.assertEqual(str(axis.faultReason), 'critical', axis.to_dict())
    self.assertFalse(axis.lateralActive or axis.desiredLateral, axis.to_dict())
    self.assertIn(EventName.controlsMismatch, sd.events.names)

  def test_brake_as_logged(self):   # the press one step earlier, then three queued carStates, 2 ms late
    def check(sd, run):
      driven = self.stays(sd, run)
      self.assertEqual(sd.events.names.count(EventName.pedalPressed), 3)
      return driven
    self.late(check, held_pedal='brake')

  def test_gas_held_since_an_earlier_step(self):   # the held gas is no event: was fine before
    self.late(self.stays, held_pedal='gas')

  def test_new_press_inside_the_late_step(self):
    for pedal in ('brake', 'gas'):
      with self.subTest(pedal=pedal):
        def check(sd, run):
          self.assertFalse(sd.CS_prev.brakePressed or sd.CS_prev.gasPressed)
          return self.stays(sd, run)
        self.late(check, held_pedal=pedal, held_from=64)

  def test_cancel(self):
    self.late(self.stays, cancel_ticks=(64, 65))

  def test_cancel_with_the_brake_down(self):
    def check(sd, run):
      driven = self.stays(sd, run)
      self.assertIn(EventName.buttonCancel, sd.events.names)
      self.assertIn(EventName.pedalPressed, sd.events.names)
      return driven
    self.late(check, held_pedal='brake', cancel_ticks=(64, 65))

  def test_stock_acc_off(self):   # cruiseDisabled stands on every frame; a pedal edge needs no more than that
    for pedal in ('brake', 'gas'):
      for held_from in (62, 64):
        with self.subTest(pedal=pedal, held_from=held_from):
          self.late(self.stays, stock=True, held_pedal=pedal, held_from=held_from)

  def test_tolerance(self):
    self.late(self.stays, held_pedal='brake', sd_stall_len=4, sd_late_ns=5 * MS)
    self.late(self.critical, held_pedal='brake', sd_stall_len=4, sd_late_ns=5 * MS + 1)

  def test_lease_runs_out_while_the_axis_is_published(self):
    def check(sd, run):
      expire, seen = sd._expire_axis_continuity, []

      def late(CS, now_ns):
        seen.append(expire(CS, now_ns + (3 * MS if seen else 0)))
        return seen[-1]
      with patch.object(sd, '_expire_axis_continuity', side_effect=late):
        axis = run()['aolAxisState'].aolAxisState
      self.assertEqual(seen, [False, False])
      self.assertTrue(axis.lateralActive and str(axis.faultReason) == 'none', axis.to_dict())
    self.late(check, held_pedal='brake', sd_stall_len=2, sd_late_ns=8 * MS)

  def test_pause_on_brake_pauses_without_a_fault(self):   # the same as in a step on time
    def check(sd, run):
      sd.aol_settings = replace(sd.aol_settings, pause_brake_mps=20.0)
      axis = run()['aolAxisState'].aolAxisState
      self.assertFalse(axis.lateralActive or axis.desiredLateral, axis.to_dict())
      self.assertEqual(str(axis.faultReason), 'none')
      self.assertNotIn(EventName.controlsMismatch, sd.events.names)
    self.late(check, held_pedal='brake', held_from=64)

  def test_every_guard(self):
    """The late step's own objects, then one real reason at a time; each must end as before."""
    def check(sd, run):
      proof = sd.aol_published_input_proof
      native_before = sd.aol_published_input_native
      kept = {}
      expire = sd._expire_axis_continuity

      def capture(CS, now_ns):
        if not kept:
          kept.update(CS=CS, now=now_ns, decision=sd.aol_axis_decision, started=sd.aol_step_started_enabled)
        return expire(CS, now_ns)
      with patch.object(sd, '_expire_axis_continuity', side_effect=capture):
        self.stays(sd, run)
      CS, now, intent = kept['CS'], kept['now'], sd.aol_last_intent
      source, samples, events = sd.aol_car_state_log_ns, sd.car_state_samples, list(sd.events.events)
      native = sd_mod.current_native(sd.sm, sd.CP, now_ns=now, axis_session_id=sd.aol_session_id)
      self.assertTrue(native.requestedLateral and native.lateralAllowed)

      def lost(*add, at=now, state=CS, grant=native, qualified=True, **fields):
        sd.aol_step_input_proof, sd.aol_published_input_native = proof, native_before
        sd.aol_axis_decision, sd.aol_step_started_enabled = kept['decision'], kept['started']
        sd.aol_last_intent, sd.aol_car_state_log_ns, sd.car_state_samples = intent, source, samples
        sd.events.events, sd.enabled, sd.active = list(events), False, False
        sd.aol_authority_lost, sd.aol_fault_reason, sd.conditional_car_state_valid = False, 'none', True
        sd.aol_availability_long_inhibit = False
        sd.state_machine.state, sd.state_machine.current_alert_types = State.disabled, []
        for name in add:
          sd.events.add(name)
        for name, value in fields.items():
          setattr(sd, name, value)
        with patch.object(sd_mod, 'current_native', return_value=grant), \
             patch.object(sd_mod, 'honda_aol_qualified', return_value=qualified):
          gone = expire(state, at)
        if gone:
          self.assertFalse(sd.aol_axis_decision.lateral_active)
          self.assertEqual(sd.aol_fault_reason, 'critical')
          self.assertTrue(sd.aol_authority_lost and EventName.controlsMismatch in sd.events.names)
          self.assertIn(ET.IMMEDIATE_DISABLE, sd.state_machine.current_alert_types)
        return gone

      def queued(**fields):
        changed = samples[0][0].as_builder()
        for name, value in fields.items():
          setattr(changed, name, value)
        return ((changed.as_reader(), True), *samples[1:])
      self.assertFalse(lost())
      self.assertFalse(lost(EventName.buttonCancel))
      self.assertFalse(lost(at=proof[3] + AOL_LEASE_LATE_TOLERANCE_NS))
      self.assertTrue(lost(at=proof[3] + AOL_LEASE_LATE_TOLERANCE_NS + 1))
      # carState: late, no CAN, a bad one in the queue
      self.assertTrue(lost(aol_car_state_log_ns=proof[1]))
      self.assertTrue(lost(aol_car_state_log_ns=now - 30 * MS - 1))
      self.assertTrue(lost(conditional_car_state_valid=False))
      for name, value in (('canValid', False), ('canTimeout', True)):
        changed = CS.as_builder()
        setattr(changed, name, value)
        self.assertTrue(lost(state=changed.as_reader()), name)
      self.assertTrue(lost(car_state_samples=((samples[0][0], False), *samples[1:])))
      for name, value in (('canValid', False), ('canTimeout', True), ('steerFaultTemporary', True), ('steerFaultPermanent', True)):
        self.assertTrue(lost(car_state_samples=queued(**{name: value})), name)
      self.assertFalse(lost(car_state_samples=queued()))
      # another event: soft, immediate, or a user disable that is no pedal and no cancel
      for name in (EventName.doorOpen, EventName.steerTempUnavailable, EventName.selfdrivedLagging, EventName.canError,
                   EventName.steerUnavailable, EventName.steerDisengage, EventName.parkBrake, EventName.wrongCarMode):
        self.assertTrue(lost(name), name)
      # panda: no answer, no request, no grant, another panda
      for answer in (None, replace(native, requestedLateral=False), replace(native, lateralAllowed=False),
                     replace(native, pandaSerial='other'), replace(native, observedMonoTime=native_before.observedMonoTime - 1)):
        self.assertTrue(lost(grant=answer))
      # not lateral alone, or openpilot was on when the step began
      self.assertTrue(lost(aol_step_input_proof=(*proof[:7], True, *proof[8:])))
      self.assertTrue(lost(aol_step_input_proof=(*proof[:9], True)))
      self.assertTrue(lost(aol_axis_decision=replace(kept['decision'], desired_longitudinal=True)))
      # the intent: latch, arm, pause, another card
      for change in ({'allowedLatch': False}, {'lateralArmed': False}, {'pauseLateral': True}, {'settingsQualified': False},
                     {'producerSessionId': 'other'}, {'carStateLogMonoTime': source - 1}):
        self.assertTrue(lost(aol_last_intent=replace(intent, **change)), change)
      self.assertTrue(lost(qualified=False))
      self.assertTrue(lost(aol_authority_lost=True))
      # openpilot on at the start of the step keeps its own rule (issue 140): a plain disable
      with self.assertRaises(AssertionError):
        lost(aol_step_started_enabled=True)
      self.assertEqual(sd.aol_fault_reason, 'none')
      self.assertFalse(sd.aol_axis_decision.lateral_active)
      self.assertFalse(lost())
    self.late(check, held_pedal='brake')

  def test_stock_acc_still_on_is_no_lateral_only_press(self):
    def check(sd, run):
      driven = self.stays(sd, run)
      proof = (*sd.aol_published_input_proof[:3], driven['aolAxisState'].aolAxisState.observedMonoTime - 2 * MS,
               *sd.aol_published_input_proof[4:])
      now = proof[3] + 2 * MS
      self.assertTrue(sd.late_lateral_only_users(sd.CS_prev, proof, now))
      on = NS(canValid=True, canTimeout=False, steerFaultTemporary=False, steerFaultPermanent=False, cruiseState=NS(enabled=True))
      self.assertFalse(sd.late_lateral_only_users(on, proof, now))
      sd.aol_last_intent = None
      self.assertFalse(sd.late_lateral_only_users(sd.CS_prev, proof, now))
    self.late(check, stock=True, held_pedal='brake')


for _name in dir(lifecycle.TestHondaCurrentCaller):   # the drives of the base class run in their own file
  if _name.startswith('test_'):
    setattr(TestHondaLateLateralOnly, _name, None)
