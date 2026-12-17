"""Routing helpers for the manual-mode events the plannerds consume.

Moved verbatim from selfdrive/controls/plannerd.py so the upstream plannerd can use them without importing the whole
StarPilot planner stack (its longitudinal_planner and MPC). selfdrive.controls.plannerd re-exports both names."""
from openpilot.starpilot.conditional_mode.ui_action import observation as ui_manual_observation


def current_ui_manual_event(events, now_ns: int):
  while events:
    event = events.popleft()
    if ui_manual_observation(event, now_ns) is not None:
      return event
  return None


def current_manual_event(events, now_ns: int, car_state_ns: int):
  while events and (not events[0].valid or now_ns > int(events[0].slcCruiseEvent.manualMode.validUntilMonoTime)):
    events.popleft()
  return (events.popleft() if events and
          int(events[0].slcCruiseEvent.manualMode.observedMonoTime) <= now_ns and
          int(events[0].slcCruiseEvent.manualMode.sourceCarStateMonoTime) <= car_state_ns else None)
