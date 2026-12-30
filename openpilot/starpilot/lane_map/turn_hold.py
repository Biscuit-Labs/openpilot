"""Not turning left into the curb beside a turn lane: the left turn is asked for where the map has it, not before.

Below the turn desire speed the blinker alone asks the model for a left turn (navigation/intent.py). In a turn lane beside a
median that is long before the junction: on route 75 (S.O.M. Center Road onto Vine Street) 57 m before the turn, with the curb
2 m to the left. The model turned toward it, up to 20 degrees of wheel at walking pace, until the driver pulled it back.

  Hold     the turn desire is withheld while the map has both a left turn from this lane still ahead, further than RELEASE, and a
           curb running beside the car for the next REACH metres. Either alone changes nothing, nor does a place without a map.
  Cap      meanwhile the request may not take the body nearer that curb than CLEAR (or than it is already). It takes left
           steering away and never adds any to the right.
  Release  near the turn, once the curb ends, without the map for COAST, or when the driver steers left. Near the turn and by
           the driver it is for good, until the blinker is off.

Only left turns, and only where traffic keeps right: a right turn has its curb beside it all the way in.
"""
import math

import numpy as np

from openpilot.cereal import log
from openpilot.common.swaglog import cloudlog
from openpilot.starpilot.lane_map.localize import VERSION, X_IDXS
from openpilot.starpilot.lane_map.turn_assist import CLEAR, HALF_WIDTH, MAX_AGE, SERVICE, inputs_live
from openpilot.starpilot.lane_map.turns import read

DT = 0.05
RELEASE, RELEASE_TIME = 10.0, 1.5   # m, s before the turn: the later of the two
MIN_CONFIDENCE = 0.5
BESIDE = 3.2                        # m from the middle of the car: a lane further, it is not this lane's curb
REACH = 10.0                        # m ahead it has to go on
CAP_REACH = 20.0                    # m ahead the request is kept off it
COAST = 3.0                         # m driven, not s: it has to last through a stop
MAX_JERK = 2.0                      # m/s^3


class TurnHold:
  def __init__(self):
    self.active = False
    self.let_go = False
    self.unseen = math.inf                   # m driven since the map last said to hold
    self.curb: np.ndarray | None = None      # m, right-positive, at X_IDXS
    self.curvature = 0.0                     # 1/m, right-positive, never negative: the correction

  @staticmethod
  def _map(sm, now: float) -> tuple[float, np.ndarray] | None:
    """(m to the left turn, the left curb at X_IDXS) from the live map, or None."""
    if not (sm.seen[SERVICE] and sm.valid[SERVICE]):
      return None
    state = sm[SERVICE]
    # not state.valid: that needs 3 m/s, and this is for cars that creep
    if (state.version != VERSION or not 0.0 <= now - state.modelMonoTime * 1e-9 <= MAX_AGE or str(state.status) != 'matched' or
        not state.confidence >= MIN_CONFIDENCE or len(state.roadEdges) != 2):
      return None
    curb = np.array(state.roadEdges[0].y, dtype=np.float64)
    ahead = [t.start for t in (read(m) for m in state.turns) if t is not None and t.turned > 0.0 and t.end > 0.0]
    return (min(ahead), curb) if ahead and len(curb) == len(X_IDXS) else None

  def update(self, desire, otherwise, sm, *, now: float, v: float, enabled: bool):
    """The desire to give the model. otherwise: what it is without the turn (the lane change's)."""
    car = sm['carState']
    if not enabled or sm['driverMonitoringState'].isRHD or not math.isfinite(v) or not inputs_live(sm):
      self.active, self.let_go, self.unseen, self.curvature = False, False, math.inf, 0.0
      return desire
    # kept up without the blinker too: a car standing in the queue is told of no turns (localize.TURN_MIN_SPEED)
    self.unseen += v * DT
    found = self._map(sm, now)
    near_turn = found is not None and found[0] <= max(RELEASE, RELEASE_TIME * v)
    if near_turn:
      self.unseen = math.inf
    elif found is not None:
      near = found[1][X_IDXS <= REACH]
      if np.isfinite(near).all() and near.max() < 0.0 and near.min() > -BESIDE:
        self.unseen, self.curb = 0.0, found[1]

    if not car.leftBlinker or car.rightBlinker or not sm['carControl'].latActive:
      self.active = self.let_go = False
      return desire
    if near_turn or (self.active and car.steeringPressed and car.steeringTorque > 0.0):
      self.let_go = True
    was, self.active = self.active, desire == log.Desire.turnLeft and not self.let_go and self.unseen <= COAST
    if self.active != was:
      cloudlog.info(f"lane map turn hold {'on' if self.active else 'off'}: {found[0] if found is not None else math.nan:.0f} m to the turn")
    return otherwise if self.active else desire

  def _cap(self) -> float:
    """1/m: the most left curvature that keeps the body off the curb."""
    assert self.curb is not None
    room = -self.curb
    ok = np.isfinite(room) & (X_IDXS > 2.0) & (X_IDXS <= CAP_REACH)
    # a curb the map has nearer than that is no reason to steer away from it, only not to come closer
    clear = min(HALF_WIDTH + CLEAR, float(room[0]))
    return max(float(np.min(2.0 * (room[ok] - clear) / X_IDXS[ok] ** 2)), 0.0) if ok.any() else 0.0

  def on_top_of(self, inner, v: float):
    """`inner`'s correction to the model's curvature (right-positive) with the cap's added."""
    def correct(curvature: float) -> float:
      base = inner(curvature)
      target = max(-(curvature + base) - self._cap(), 0.0) if self.active else 0.0
      if not math.isfinite(target):
        target = 0.0
      rate = MAX_JERK / max(v, 1.0) ** 2 * DT
      self.curvature = min(max(target, self.curvature - rate), self.curvature + rate)
      return base + self.curvature
    return correct
