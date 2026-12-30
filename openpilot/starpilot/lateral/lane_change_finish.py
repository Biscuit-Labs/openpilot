"""A small push toward the target lane while a highway lane change stalls before the line (Accord angle mode, default Off).

The model steers the change. While the bend changes, its action can steer less than its own plan 1 s ahead, or let the sideways speed
fade, and it then gives the change up. This adds the missing part, one-sided and capped, until the car centre is on the line.
"""

import math

import numpy as np

from openpilot.cereal import log
from openpilot.common.realtime import DT_CTRL
from openpilot.selfdrive.controls.lib.drive_helpers import get_curvature_from_plan
from openpilot.selfdrive.modeld.constants import ModelConstants

MIN_SPEED = 26.8  # m/s, 60 mph
START_S, END_S = 1.0, 6.0  # after the change started; the slowest logged change without a push reached the line at 5.3 s
LINE_S = 4.3  # reach the line by then: logged changes at 60+ mph took 3.5 s (median), 90% at most 4.2 s
MAX_ACCEL = 0.4  # m/s^2: about 1.4 deg at the wheel at 88 mph; the two logged stalls needed 0.25-0.4 from 2 s on
RAMP_UP, RAMP_DOWN = 0.6, 1.2  # m/s^3; the default lane change pace lets curvature build at 0.73
PLAN_DEADBAND = 0.15  # m/s^2
MIN_RATE, MAX_RATE = 0.6, 0.85  # m/s toward the target; the lowest speed before the line was 0.64-0.88 in changes that went well
RATE_GAIN, RATE_LEAD_S = 1.5, 0.5
LOOK_AHEAD_S = 2.0
MIN_PLAN_MOVE = 0.3  # m toward the target the model still plans within 2 s
OPPOSING_TORQUE = 700  # raw driver torque against the change; hands resting on the wheel stayed below 400, once 665


class LaneChangeFinish:
  def __init__(self):
    self.reset()

  def reset(self):
    self.start_ns = self.model_ns = 0
    self.done = False
    self.accel = self.target = 0.0
    self.closest = math.inf
    self.road = self.rate = self.gain = self.gap = 0.0

  def update(self, *, enabled, active, model, model_ns, CS, curvature) -> float:
    """Curvature to add to the model's, for this control step."""
    if model.meta.laneChangeState != log.LaneChangeState.laneChangeStarting:
      if self.start_ns or self.done:
        self.reset()
      return 0.0
    if not enabled:
      self.done = True  # switched on during a change: only from the next one, this one's start is not known
      self.accel = 0.0
      return 0.0
    side = -1 if model.meta.laneChangeDirection == log.LaneChangeDirection.left else 1  # curvature and y are positive to the right
    blinker, other = (CS.leftBlinker, CS.rightBlinker) if side < 0 else (CS.rightBlinker, CS.leftBlinker)
    blindspot = CS.leftBlindspot if side < 0 else CS.rightBlindspot
    stop = not active or not blinker or other or blindspot or CS.steeringTorque * side > OPPOSING_TORQUE
    self.done |= stop  # not again in this change
    if model_ns != self.model_ns:
      self.start_ns = self.start_ns or model_ns
      if not self.done:
        try:
          self._model_step(side, model, model_ns, CS.vEgo, curvature)
        except (IndexError, TypeError, ValueError, np.linalg.LinAlgError):
          self.done = True
      self.model_ns = model_ns
    if stop or CS.steeringPressed:
      self.accel = 0.0  # at once, the curvature limits after this bound the step
    else:
      target = 0.0 if self.done else self.target
      self.accel += min(max(target - self.accel, -RAMP_DOWN * DT_CTRL), RAMP_UP * DT_CTRL)
    return side * self.accel / max(CS.vEgo, MIN_SPEED) ** 2

  def _model_step(self, side, model, model_ns, speed, curvature):
    if speed < MIN_SPEED:
      self.done = True
      return
    first = not self.model_ns
    dt = 0.05 if first else (model_ns - self.model_ns) * 1e-9
    inner, outer, edge, desire = (1, 0, 0, log.Desire.laneChangeLeft) if side < 0 else (2, 3, 1, log.Desire.laneChangeRight)
    x = np.array(model.laneLines[1].x)
    lines = np.array([model.laneLines[i].y for i in (1, 2)])
    stds = np.array(model.laneLineStds)
    near = x <= 1.5 * speed
    weights = 1 / np.maximum(stds[1:3], 0.03) ** 2
    bend, slope, _ = np.polyfit(x[near], lines[:, near].T, 2) @ weights / weights.sum()  # road seen from the car
    distance = side * model.laneLines[inner].y[0]
    # beside the car and where it will be in 2 s: a lane that ends ahead is no target
    room = [0, max(int(np.searchsorted(x, LOOK_AHEAD_S * speed, side="right")) - 1, 0)]
    width = side * (np.array(model.laneLines[outer].y)[room] - np.array(model.laneLines[inner].y)[room])
    beyond = side * (np.array(model.roadEdges[edge].y)[room] - np.array(model.laneLines[inner].y)[room])
    yaws, yaw_rates, times = model.orientation.z, model.orientationRate.z, ModelConstants.T_IDXS
    plan = get_curvature_from_plan(yaws, yaw_rates, times, speed, 1.0)
    ahead = np.interp(2.0, times, model.position.x)
    middle = np.interp(ahead, x, lines.mean(axis=0)) - lines[:, 0].mean()
    plan_move = side * (np.interp(2.0, times, model.position.y) - middle)
    if not (0 < dt < 0.15 and np.isfinite((bend, slope, distance, *width, *beyond, plan, plan_move, curvature, *stds)).all()):
      self.done = True
      return

    # sideways speed toward the target lane and its change: line heading, helped by the measured curvature against the road's
    v2 = speed ** 2
    if first:
      self.road, self.rate = 2 * bend, -side * slope * speed
    self.road += (2 * bend - self.road) * dt / 0.3
    accel = side * (curvature - self.road) * v2
    self.rate += accel * dt
    self.rate += (-side * slope * speed - self.rate) * dt / 0.4
    self.gain += (accel - self.gain) * dt / 0.3
    self.gap += (side * (plan - model.action.desiredCurvature) * v2 - self.gap) * dt / 0.3

    # on the line, or the lines were renumbered after crossing it: the model finishes alone
    self.closest = min(self.closest, distance)
    if distance <= 0.05 or distance > self.closest + 1.0:
      self.done = True
      return
    t = (model_ns - self.start_ns) * 1e-9
    self.target = 0.0
    if (START_S <= t <= END_S and stds[1:3].max() < 0.2 and stds[outer] < 0.5 and width.min() > 2.5 and
        width[0] < 5.0 and beyond.min() > 2.4 and model.meta.desireState[desire] > 0.5 and plan_move > MIN_PLAN_MOVE and self.rate < MAX_RATE):
      wanted = min(max(distance / max(LINE_S - t, 0.3), MIN_RATE), MAX_RATE) * min(t - START_S, 1.0)
      slow = RATE_GAIN * (wanted - self.rate - RATE_LEAD_S * self.gain)
      gap = (self.gap - PLAN_DEADBAND) * min((MAX_RATE - self.rate) / 0.2, 1.0)  # tapered, or it would switch on and off at MAX_RATE
      self.target = float(min(max(slow, gap, 0.0), MAX_ACCEL))
