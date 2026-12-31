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
date (construction, repainting) and the camera is the authority on what is there now. Its share falls to none on the
way there, from AGREE_DIST on: into a bend a car placed a few metres too far back has the map's lines run wide of the
camera's, and at full share up to GATE_DIST they held the car out of the bend, then let go all at once (route 91).

A line's share of the map never jumps: it takes FADE_IN to come and FADE_OUT to go. Once the map cannot be used, what
it last added to the line is what fades.
"""
import math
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
AGREE_DIST = 0.2             # m of that up to which the map has its whole share
GATE_HOLD = 2.0              # s
FADE_IN, FADE_OUT = 1.0, 0.5 # s from none of the map to all of it, and back
MAX_DT = 0.5                 # s between frames; past it the shares start over
MIN_MAP_POINTS = 8           # finite map points from x = 0 for a line to be used (X_IDXS[7] is 9 m, [12] 27 m)
WIN = (X_IDXS >= DISAGREE_X[0]) & (X_IDXS <= DISAGREE_X[1])


@dataclass
class AssistState:
  used: bool = False
  filled: tuple[bool, bool] = (False, False)
  blend_weight: float = 0.0  # the larger of the two lines' shares of the map
  reason: str = 'off'        # why the map was not used, or 'used'


def _map_lines(state) -> np.ndarray | None:
  lines = state.laneLines
  if len(lines) != 4 or any(len(line.y) != len(X_IDXS) for line in lines):
    return None
  return np.array([np.asarray(line.y, dtype=np.float64) for line in lines])


class MapAssist:
  def __init__(self):
    self.reset()

  def reset(self):
    self.hold_until = 0.0
    self.state = AssistState()
    self.t: float | None = None
    self.share = np.zeros(2)                       # of the map in the left and right line, 0..1
    self.fill = np.zeros(2)                        # and in how sure those are
    self.offset = np.zeros((2, len(X_IDXS)))       # m, map minus model where the map last had the line; 0 where it had none
    self.known = np.zeros((2, len(X_IDXS)), dtype=bool)    # where it had it
    self.prob = np.zeros(2)                        # the map's certainty then

  def lines(self, model_output: dict[str, np.ndarray], lane_map, lane_map_mono_ns: int, now_ns: int,
            opts: LaneMapSettings, valid: bool = True) -> dict[str, np.ndarray]:
    """model_output, or a copy whose lane line arrays carry the map's lines."""
    self.state = AssistState()
    if not opts.control:
      self.reset()
      return model_output
    now = now_ns * 1e-9
    dt = 0.0 if self.t is None else now - self.t
    if not 0.0 <= dt <= MAX_DT:
      self.share[:] = self.fill[:] = 0.0
      dt = 0.0
    self.t = now

    y = model_output['lane_lines'][0, :, :, 0]
    stds = model_output['lane_lines_stds'][0, :, :, 0]
    probs = model_output['lane_lines_prob'][0, 1::2]
    reason, want, want_fill = self._wanted(y, stds, probs, lane_map, lane_map_mono_ns, now_ns, opts, valid)
    for value, target in ((self.share, want), (self.fill, want_fill)):
      value += np.clip(target - value, -dt / FADE_OUT, dt / FADE_IN)
    self.state = AssistState(bool(self.share.any()), (bool(want_fill[0]), bool(want_fill[1])), float(self.share.max()), reason)
    if not self.share.any():
      return model_output

    out = dict(model_output)
    lines = model_output['lane_lines'].copy()
    line_stds = model_output['lane_lines_stds'].copy()
    line_probs = model_output['lane_lines_prob'].copy()
    for n, i in enumerate(EGO):
      lines[0, i, :, 0] = y[i] + self.share[n] * self.offset[n]
      f = self.fill[n]
      if f > 0.0:
        # Mark unverified tail points with high std so Blendful does not trust an unsure model tail
        line_stds[0, i, :, 0] = np.where(self.known[n], (1.0 - f) * stds[i] + f * MAP_STD, 10.0)
        p = (1.0 - f) * float(probs[i]) + f * self.prob[n]
        line_probs[0, 2 * i + 1], line_probs[0, 2 * i] = p, 1.0 - p
    out['lane_lines'], out['lane_lines_stds'], out['lane_lines_prob'] = lines, line_stds, line_probs
    return out

  def _wanted(self, y: np.ndarray, stds: np.ndarray, probs: np.ndarray, lane_map, mono_ns: int, now_ns: int, opts: LaneMapSettings,
              valid: bool) -> tuple[str, np.ndarray, np.ndarray]:
    """Why the map is not used, or 'used', and what share of it the two lines are to have, in place and in certainty."""
    want, want_fill = np.zeros(2), np.zeros(2)
    reason = self._unusable(lane_map, mono_ns, now_ns, valid)
    if reason:
      return reason, want, want_fill
    mp = _map_lines(lane_map)
    if mp is None:
      return 'malformed', want, want_fill
    now, apart = now_ns * 1e-9, 0.0
    for i in range(4):
      std_win = float(np.nanmean(stds[i, WIN])) if stds.shape[1] == len(X_IDXS) else float(stds[i, 0])
      if probs[i] > GATE_PROB and std_win < GATE_STD:
        d = mp[i, WIN] - y[i, WIN]
        if np.isfinite(d).sum() >= 2:
          apart = max(apart, abs(float(np.nanmean(d))))
    if apart > GATE_DIST:
      self.hold_until = now + GATE_HOLD
    if now < self.hold_until:
      return 'disagrees', want, want_fill
    agree = float(np.interp(apart, (AGREE_DIST, GATE_DIST), (1.0, 0.0)))

    confidence = min(max(float(lane_map.confidence), 0.0), 1.0)
    for n, i in enumerate(EGO):
      ok = np.isfinite(mp[i])
      if not ok[:MIN_MAP_POINTS].all():
        continue
      unsure = probs[i] < FILL_BELOW or stds[i, 0] > FILL_STD
      if unsure and opts.fill_gaps:
        want[n] = want_fill[n] = agree
      elif not unsure and opts.blend:
        want[n] = opts.blend_strength * confidence * agree
      else:
        continue
      offset = np.where(ok, mp[i] - y[i], 0.0)
      if not unsure and not ok.all():
        # Taper smoothly over the last 2 finite points before a map dropout to avoid a step discontinuity
        last_ok = int(np.flatnonzero(ok)[-1])
        offset[last_ok] *= 0.33
        offset[last_ok - 1] *= 0.67
      self.offset[n], self.known[n], self.prob[n] = offset, ok, min(confidence, MAX_FILL_PROB)
    return 'used' if want.any() else 'nothing to do', want, want_fill

  @staticmethod
  def _unusable(lane_map, mono_ns: int, now_ns: int, valid: bool = True) -> str:
    if lane_map is None or mono_ns <= 0:
      return 'no map state'
    if not valid:
      return 'invalid'
    model_mono = int(getattr(lane_map, 'modelMonoTime', 0) or 0)
    ref_mono = model_mono if model_mono > 0 else mono_ns
    if not 0 <= now_ns - ref_mono <= MAX_AGE_NS:
      return 'stale'
    if lane_map.version != VERSION:
      return 'version'
    if not lane_map.valid:
      return str(lane_map.status)
    conf = float(lane_map.confidence)
    if not (math.isfinite(conf) and conf >= MIN_CONFIDENCE):
      return 'low confidence'
    return ''
