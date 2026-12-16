"""The Lane Map page's settings: how the live lane map attaches to the driving model.

  LaneMapShadow         match the drive to the map and log how far the map's lines are from the model's (no effect)
  LaneMapOverlay        draw the map's lane lines and road edges on the driving view
  LaneMapFillGaps       Blendful: a lane line the model cannot see well is taken from the map
  LaneMapBlend          Blendful: the map's lane lines are mixed into the model's by LaneMapBlendStrength

Any of them runs lane_map_live while driving (it publishes starpilotLaneMapState). The two Blendful modes act only
through Blendful, so they need it on (custom model, Lane Centering off). All default off.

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
BOOL_KEYS = (SHADOW, OVERLAY, FILL_GAPS, BLEND)
KEYS = (*BOOL_KEYS, BLEND_STRENGTH)

BLEND_STRENGTH_DEFAULT = 0.3
BLEND_STRENGTH_RANGE = (0.05, 1.0)


@dataclass(frozen=True)
class LaneMapSettings:
  shadow: bool = False
  overlay: bool = False
  fill_gaps: bool = False
  blend: bool = False
  blend_strength: float = BLEND_STRENGTH_DEFAULT

  @property
  def control(self) -> bool:
    """Whether the map may change steering (through Blendful)."""
    return self.fill_gaps or self.blend

  @property
  def live(self) -> bool:
    """Whether lane_map_live has to run."""
    return self.shadow or self.overlay or self.control


def clamp_strength(value) -> float:
  try:
    strength = float(value)
  except (TypeError, ValueError):
    return BLEND_STRENGTH_DEFAULT
  if not math.isfinite(strength):
    return BLEND_STRENGTH_DEFAULT
  return min(max(strength, BLEND_STRENGTH_RANGE[0]), BLEND_STRENGTH_RANGE[1])


def _bool(params, key: str) -> bool:
  try:
    return bool(params.get_bool(key))
  except Exception:
    return False


def read(params) -> LaneMapSettings:
  try:
    raw = params.get(BLEND_STRENGTH)
  except Exception:
    raw = None
  if isinstance(raw, bytes):
    raw = raw.decode(errors='ignore')
  return LaneMapSettings(shadow=_bool(params, SHADOW), overlay=_bool(params, OVERLAY), fill_gaps=_bool(params, FILL_GAPS),
                         blend=_bool(params, BLEND), blend_strength=BLEND_STRENGTH_DEFAULT if raw is None else clamp_strength(raw))
