"""Blendful state transport.

``feedback_message`` builds the ``starpilotBlendfulState`` event modeld
publishes each frame. The onroad drawing lives in
``openpilot.starpilot.ui.blendful_renderer`` so this module stays importable
from the realtime modeld process. A port of sunnypilot's Blendful state
logging (sunnypilot/sunnypilot PR #2073).
"""

from openpilot.cereal import messaging

SERVICE = 'starpilotBlendfulState'
VERSION = 1


def feedback_message(blendful, *, model_valid: bool, model_mono_time: int, enabled: bool = False, lane_map=None,
                     turn=None, line_guard: float | None = None):
  """lane_map: the frame's lane_map.assist.AssistState, or None while the Lane Map's Blendful options are off.
  turn: its lane_map.turn_assist.TurnAssistState, or None while Turn Assist is off.
  line_guard: Line Guard's curvature, or None while it is off; it goes in front of turnAssistReason."""
  event = messaging.new_message(SERVICE, valid=model_valid)
  state = event.starpilotBlendfulState
  state.version = VERSION
  state.curvature = float(blendful.curvature)
  state.trust = float(blendful.trust)
  state.modelCurvature = float(blendful.model_curvature)
  state.goingAround = bool(blendful.going_around)
  state.leftProb = float(blendful.l_prob)
  state.rightProb = float(blendful.r_prob)
  state.laneWidth = float(blendful.lane_width.x)
  state.modelMonoTime = model_mono_time
  state.enabled = bool(enabled)
  if lane_map is not None:
    state.laneMapUsed = bool(lane_map.used)
    state.laneMapFilled = [bool(v) for v in lane_map.filled]
    state.laneMapBlendWeight = float(lane_map.blend_weight)
    state.laneMapReason = str(lane_map.reason)[:40]
  if turn is not None:
    state.turnAssistCurvature = float(turn.curvature)
    state.turnAssistPathCurvature = float(turn.path_curvature)
    state.turnAssistWeight = float(turn.weight)
    state.turnAssistIntent = float(turn.intent)
    state.turnAssistCurb = bool(turn.curb)
    state.turnAssistReason = str(turn.reason)[:40]
  if line_guard is not None:
    state.turnAssistReason = f'line {line_guard:.4f} {state.turnAssistReason}'[:40]
  return event


def lateral_active(sm) -> bool:
  return bool(sm.valid['carControl'] and sm['carControl'].latActive)
