"""The Lane Map page's settings: how the live lane map attaches to the driving model.

  LaneMapShadow         match the drive to the map and log how far the map's lines are from the model's (no effect)
  LaneMapOverlay        draw the map's lane lines and road edges on the driving view
  LaneMapFillGaps       Blendful: a lane line the model cannot see well is taken from the map
  LaneMapBlend          Blendful: the map's lane lines are mixed into the model's by LaneMapBlendStrength
  LaneMapTurnAssist     mapped turns are steered by the paths driven through them before, by LaneMapTurnStrength
                        (turn_assist.py)
  LaneMapTurnSpeed      the planner slows for mapped turns the blinker is on for (turn_speed.py)
  LaneMapRoute          with a navigation route: of overlapping mapped turns the one on the route is followed, and the planner slows
                        for the route's mapped turns by their shape (route.py)
  LaneMapLineGuard      turns are kept right of the line on their left, by the camera alone (line_guard.py)

Any of them but the last runs lane_map_live while driving (it publishes starpilotLaneMapState). The two Blendful modes act only
through Blendful, so they need it on (custom model, Lane Centering off); Turn Assist does not. All default off.
Turn Assist also brings turn_hold.py: no left turn asked for beside a curb while the mapped turn is still ahead.

The keys are new in params_keys.h: until libparams_c.so is rebuilt with them, reads here give the defaults rather
than raise, so a build without them behaves as if every option is off.
"""
import math
from dataclasses import dataclass

SHADOW = 'LaneMapShadow'
OVERLAY = 'LaneMapOverlay'
FILL_GAPS = 'LaneMapFillGaps'
BLEND = 'LaneMapBlend'
BLEND_STRENGTH = 'LaneMapBlendStrength'
TURN_ASSIST = 'LaneMapTurnAssist'
TURN_STRENGTH = 'LaneMapTurnStrength'
TURN_SPEED = 'LaneMapTurnSpeed'
LINE_GUARD = 'LaneMapLineGuard'
ROUTE = 'LaneMapRoute'
BOOL_KEYS = (SHADOW, OVERLAY, FILL_GAPS, BLEND, TURN_ASSIST, TURN_SPEED, ROUTE, LINE_GUARD)
KEYS = (*BOOL_KEYS, BLEND_STRENGTH, TURN_STRENGTH)

BLEND_STRENGTH_DEFAULT = 0.3
BLEND_STRENGTH_RANGE = (0.05, 1.0)
TURN_STRENGTH_DEFAULT = 0.7
TURN_STRENGTH_RANGE = (0.1, 1.0)


@dataclass(frozen=True)
class LaneMapSettings:
  shadow: bool = False
  overlay: bool = False
  fill_gaps: bool = False
  blend: bool = False
  blend_strength: float = BLEND_STRENGTH_DEFAULT
  turn_assist: bool = False
  turn_strength: float = TURN_STRENGTH_DEFAULT
  turn_speed: bool = False
  line_guard: bool = False
  route: bool = False

  @property
  def control(self) -> bool:
    """Whether the map may change steering through Blendful (Turn Assist does so on its own)."""
    return self.fill_gaps or self.blend

  @property
  def live(self) -> bool:
    """Whether lane_map_live has to run."""
    return self.shadow or self.overlay or self.control or self.turn_assist or self.turn_speed or self.route


def clamp_strength(value, default: float = BLEND_STRENGTH_DEFAULT, limits: tuple[float, float] = BLEND_STRENGTH_RANGE) -> float:
  try:
    strength = float(value)
  except (TypeError, ValueError):
    return default
  if not math.isfinite(strength):
    return default
  return min(max(strength, limits[0]), limits[1])


def _bool(params, key: str) -> bool:
  try:
    return bool(params.get_bool(key))
  except Exception:
    return False


def _strength(params, key: str, default: float, limits: tuple[float, float]) -> float:
  try:
    raw = params.get(key)
  except Exception:
    raw = None
  if isinstance(raw, bytes):
    raw = raw.decode(errors='ignore')
  return default if raw is None else clamp_strength(raw, default, limits)


def read(params) -> LaneMapSettings:
  return LaneMapSettings(shadow=_bool(params, SHADOW), overlay=_bool(params, OVERLAY), fill_gaps=_bool(params, FILL_GAPS),
                         blend=_bool(params, BLEND), blend_strength=_strength(params, BLEND_STRENGTH, BLEND_STRENGTH_DEFAULT, BLEND_STRENGTH_RANGE),
                         turn_assist=_bool(params, TURN_ASSIST),
                         turn_strength=_strength(params, TURN_STRENGTH, TURN_STRENGTH_DEFAULT, TURN_STRENGTH_RANGE),
                         turn_speed=_bool(params, TURN_SPEED), line_guard=_bool(params, LINE_GUARD), route=_bool(params, ROUTE))
