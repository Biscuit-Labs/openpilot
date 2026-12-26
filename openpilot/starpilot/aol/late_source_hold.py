"""Honda angle steering rides out one late carState.

The Accord's angle-mode EPS answers a single 0xE4 frame without the steering request with a fixed 2.05 s without steering.
AOL withdraws lateral once carState is 30 ms old, so one carState published a few ms late costs 2 s of steering and raises
steerTempUnavailable. A frame that is only missing does not: the EPS keeps steering through 0xE4 gaps up to 125 ms.

Here lateral stays published until carState is HOLD_MAX_AGE_NS old, for that car only and only when the late carState is the
one reason to withdraw: SelfdriveD's own bookkeeping of the late source is unchanged, and every other gate (events, driver
monitoring, native permission, model, faults, intent) is evaluated again in the same step on the last accepted carState.
Longitudinal is withdrawn as before. Controls keeps the last target while carState is late.
"""
from opendbc.car.honda.values import CAR, HondaFlags
from opendbc.car.structs import car
from openpilot.starpilot.aol.runtime import AXIS_MAX_AGE_NS, INTENT_MAX_AGE_NS, current_native

HOLD_MAX_AGE_NS = 50_000_000
_CARS = frozenset((CAR.HONDA_ACCORD,))   # the EPS the 2.05 s loss was measured on


def supported(CP) -> bool:
  return bool(CP.brand == 'honda' and CP.carFingerprint in _CARS and int(CP.flags) & int(HondaFlags.MEPS_ANGLE_MODE) and
              CP.steerControlType == car.CarParams.SteerControlType.angle)


def is_held(CP, axis) -> bool:
  """Card: this axis only rides out a late carState. It is no evidence for or against the native transport (card takes its
  baseline from an axis on a fresh carState only), so the check waits for the next one."""
  return bool(axis.lateralActive and str(axis.faultReason) == 'none' and
              axis.observedMonoTime - axis.sourceCarStateMonoTime > AXIS_MAX_AGE_NS and supported(CP))


def held_intent(sd, CS, now_ns: int):
  """SelfdriveD, at publication: the accepted intent of the late carState while lateral may stay published, else None."""
  if (not supported(sd.CP) or not getattr(sd, 'aol_stale_alert_deferred', False) or
      getattr(sd, 'aol_fault_reason', 'none') != 'availabilityPause' or
      getattr(sd, 'aol_authority_lost', False) or getattr(sd, 'aol_selected_pair_future', False) or
      getattr(sd, 'car_state_queue_invalid', False) or not getattr(sd, 'aol_step_intent_drain_ok', True)):
    return None
  anchor = getattr(sd, 'aol_ordinary_source_anchor', None)
  companion = getattr(sd, 'aol_intent_companion', None)
  if anchor is None or anchor[2] is None or companion is None or not companion.last_drain_ok:
    return None
  proof, _, intent, _, _ = anchor
  # the last axis published on a fresh carState, and it steered; nothing newer than that carState was received since
  session, source_ns, _, _, producer, epoch, desired, _, active, _ = proof
  if (session != sd.aol_session_id or not desired or not active or
      source_ns != int(getattr(sd, 'car_state_last_received_ns', 0)) or source_ns != intent.carStateLogMonoTime or
      not INTENT_MAX_AGE_NS < now_ns - source_ns <= HOLD_MAX_AGE_NS):
    return None
  # card sends the intent just before its carState: one that already withdraws lateral counts at once
  latest = companion.latest
  if (companion.integrity_epoch != epoch or latest is None or not latest[1] or latest[2] is None or
      latest[2].producerSessionId != producer or not latest[2].settingsQualified or latest[2].pauseLateral or
      latest[2].allowedLatch != intent.allowedLatch or latest[2].lateralArmed != intent.lateralArmed):
    return None
  from openpilot.selfdrive.selfdrived.events import ET   # Controls imports this module and needs no event table
  # a request to stop, or a fault, is never held; a user disable that already stood while lateral steered on the AOL latch
  # (cruise off, the brake held) is no new one
  if sd.events.contains(ET.SOFT_DISABLE) or sd.events.contains(ET.IMMEDIATE_DISABLE) or any(
      ET.USER_DISABLE in sd.events.event_rules.get(name, {}) and name not in sd.events_prev for name in sd.events.names):
    return None
  native = current_native(sd.sm, sd.CP, now_ns=now_ns, axis_session_id=sd.aol_session_id)
  if native is None or not sd._decide_aol_axes(CS, intent, native, now_ns=now_ns).lateral_active:
    return None
  return intent


def control_hold(CP, *, car_state_age_ns: int, lat_active: bool, previous_active: bool) -> tuple[bool, bool]:
  """Controls: (latActive, keep the last target). A late carState never starts steering, never moves the target, and ends
  steering past the hold."""
  if not lat_active or car_state_age_ns <= AXIS_MAX_AGE_NS or not supported(CP):
    return lat_active, False
  if not previous_active or car_state_age_ns > HOLD_MAX_AGE_NS:
    return False, False
  return True, True
