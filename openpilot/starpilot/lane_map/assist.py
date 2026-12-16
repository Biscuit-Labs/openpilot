"""The lane map attached to the model: the lane lines Blendful steers by, with the map's filled in or blended in.

modeld calls MapAssist.lines() each frame with the model's outputs and the latest starpilotLaneMapState, and hands
the result to Blendful in place of the model's own lines. The model's outputs and modelV2 are never changed, and
nothing here steers by itself: Blendful's own trust, jerk limits and yielding around obstacles still apply, and it
runs only where it would anyway (custom model, Lane Centering off, no lane change).

  Fill gaps (LaneMapFillGaps)  the left or right line the model is unsure of (probability under FILL_BELOW or std over
                               FILL_STD) is replaced by the map's, at the map's confidence.
  Blend (LaneMapBlend)         a line the model does see is mixed with the map's, the map's share being
                               LaneMapBlendStrength times the map's confidence.

The map is used only while lane_map_live calls it valid, confident (MIN_CONFIDENCE) and fresh (MAX_AGE_NS), and not
for GATE_HOLD after any confident model line disagreed with the map's by more than GATE_DIST: the map can be out of
date (construction, repainting) and the camera is the authority on what is there now.
"""
from dataclasses import dataclass

import numpy as np

from openpilot.starpilot.lane_map.localize import DISAGREE_X, VERSION, X_IDXS
from openpilot.starpilot.lane_map.settings import LaneMapSettings

EGO = (1, 2)
MAX_AGE_NS = 300_000_000
MIN_CONFIDENCE = 0.3
FILL_BELOW = 0.5
FILL_STD = 0.6               # Blendful gives a line no weight past this (LINE_STD)
MAP_STD = 0.2                # std given to a filled line: full weight in Blendful once probable
MAX_FILL_PROB = 0.9
GATE_PROB = 0.7
GATE_STD = 0.3
GATE_DIST = 0.5              # m, mean over DISAGREE_X
GATE_HOLD = 2.0              # s
MIN_MAP_POINTS = 8           # finite map points from x = 0 for a line to be used (X_IDXS[7] is 9 m, [12] 27 m)
WIN = (X_IDXS >= DISAGREE_X[0]) & (X_IDXS <= DISAGREE_X[1])


@dataclass
class AssistState:
  used: bool = False
  filled: tuple[bool, bool] = (False, False)
  blend_weight: float = 0.0
  reason: str = 'off'        # why the map was not used, or 'used'


def _map_lines(state) -> np.ndarray | None:
  lines = state.laneLines
  if len(lines) != 4 or any(len(line.y) != len(X_IDXS) for line in lines):
    return None
  return np.array([np.asarray(line.y, dtype=np.float64) for line in lines])


class MapAssist:
  def __init__(self):
    self.hold_until = 0.0
    self.state = AssistState()

  def lines(self, model_output: dict[str, np.ndarray], lane_map, lane_map_mono_ns: int, now_ns: int,
            opts: LaneMapSettings) -> dict[str, np.ndarray]:
    """model_output, or a copy whose lane line arrays carry the map's lines."""
    self.state = AssistState()
    if not opts.control:
      return model_output
    reason = self._unusable(lane_map, lane_map_mono_ns, now_ns)
    if reason:
      self.state.reason = reason
      return model_output
    mp = _map_lines(lane_map)
    if mp is None:
      self.state.reason = 'malformed'
      return model_output

    y = model_output['lane_lines'][0, :, :, 0]
    stds = model_output['lane_lines_stds'][0, :, :, 0]
    probs = model_output['lane_lines_prob'][0, 1::2]
    now = now_ns * 1e-9
    for i in range(4):
      if probs[i] > GATE_PROB and stds[i, 0] < GATE_STD:
        d = mp[i, WIN] - y[i, WIN]
        if np.isfinite(d).sum() >= 2 and abs(np.nanmean(d)) > GATE_DIST:
          self.hold_until = now + GATE_HOLD
    if now < self.hold_until:
      self.state.reason = 'disagrees'
      return model_output

    confidence = float(lane_map.confidence)
    out = dict(model_output)
    lines = model_output['lane_lines'].copy()
    line_stds = model_output['lane_lines_stds'].copy()
    line_probs = model_output['lane_lines_prob'].copy()
    filled = [False, False]
    weight = 0.0
    for n, i in enumerate(EGO):
      m = mp[i]
      ok = np.isfinite(m)
      if ok[:MIN_MAP_POINTS].sum() < MIN_MAP_POINTS:
        continue
      unsure = probs[i] < FILL_BELOW or stds[i, 0] > FILL_STD
      if unsure and opts.fill_gaps:
        lines[0, i, ok, 0] = m[ok]
        line_stds[0, i, :, 0] = np.where(ok, MAP_STD, line_stds[0, i, :, 0])
        p = min(confidence, MAX_FILL_PROB)
        line_probs[0, 2 * i + 1], line_probs[0, 2 * i] = p, 1.0 - p
        filled[n] = True
      elif not unsure and opts.blend:
        weight = opts.blend_strength * confidence
        lines[0, i, ok, 0] = (1.0 - weight) * y[i, ok] + weight * m[ok]
    if not (any(filled) or weight > 0.0):
      self.state.reason = 'nothing to do'
      return model_output
    out['lane_lines'], out['lane_lines_stds'], out['lane_lines_prob'] = lines, line_stds, line_probs
    self.state = AssistState(True, (filled[0], filled[1]), weight, 'used')
    return out

  @staticmethod
  def _unusable(lane_map, mono_ns: int, now_ns: int) -> str:
    if lane_map is None or mono_ns <= 0:
      return 'no map state'
    if not 0 <= now_ns - mono_ns <= MAX_AGE_NS:
      return 'stale'
    if lane_map.version != VERSION:
      return 'version'
    if not lane_map.valid:
      return str(lane_map.status)
    if not lane_map.confidence >= MIN_CONFIDENCE:
      return 'low confidence'
    return ''
