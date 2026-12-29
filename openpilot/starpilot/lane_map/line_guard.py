"""Keeping a turn from ending over the line on its left, from what the camera sees. Needs no map.

In 11 of 29 left turns the car made with its left line in clear view on the way out, the body went over that line, by 0.1 to
0.6 m and for up to a second; the model's own plan went over it too. After right turns it is rarer, once in 35 by 0.1 m, then on
route 88 by 0.2 m for 0.8 s: the turn ran wide toward the oncoming lane. It acts after both, and only to the right.

It shortens this rather than prevents it: in every one of those turns the car was over the line when the camera first saw it.
Simulated, the time over it went from 9.2 to 7.8 s in all, and at twice the strength to 7.2.

  When     within AFTER metres of having turned by TURNED either way, the left line sure and running along the car's way (a line
           still being crossed is not one to keep to), in view for HOLD frames.
  Law      the plan is to pass the line with half a car and CLEAR between them. What it lacks, up to MAX_SHIFT and to the room
           on the right (road edge or lane line, if seen), over a distance L: k = 2 * lack / L^2.
  Limits   MAX_ACCEL, MAX_JERK, nothing past MAX_TOTAL in all. A hand on the wheel or a lane change ends it.

The lines are the model's: a car far enough over takes the oncoming lane's for its own, and then this has nothing to see.
"""
import math
from collections import deque
from collections.abc import Callable

import numpy as np

from openpilot.selfdrive.modeld.constants import Plan
from openpilot.starpilot.lane_map.localize import X_IDXS

DT = 0.05
MIN_SPEED, MAX_SPEED = 1.0, 15.0    # m/s
TURNED = math.radians(35)
WINDOW = 25.0                       # m over which that is counted
AFTER = 25.0                        # m
LINE_PROB, LINE_STD = 0.5, 0.3
ALONG = 1.2                         # m the line may move sideways over 10 m
LINE_MAX = 0.0                      # m: a "left" line right of the middle of the car is not this one
HOLD = 3                            # frames
HALF_WIDTH, CLEAR = 0.95, 0.15      # m
MAX_SHIFT = 0.6                     # m
RIGHT_CLEAR = 0.3                   # m
EDGE_STD = 0.4                      # m
NEAR = (2.5, 10.0)                  # m ahead
SETTLE, SETTLE_DIST = 1.2, 7.0      # s, m
MAX_ACCEL, MAX_JERK, MAX_TOTAL = 1.0, 2.0, 3.0   # m/s^2, m/s^3, m/s^2
MAX_CURV = 0.03                     # 1/m


class LineGuard:
  def __init__(self):
    self.reset()

  def reset(self):
    self.curvature = 0.0            # 1/m, right-positive, never negative
    self.lack = 0.0                 # m
    self.track: deque[tuple[float, float]] = deque()   # (m driven, rad turned left) per frame, over WINDOW
    self.since_turn = math.inf      # m since it had turned by TURNED
    self.seen = 0

  def _turning(self, v: float, turned: float):
    """Count this frame's metres and radians (left-positive)."""
    self.track.append((v * DT, turned))
    while self.track and sum(d for d, _ in self.track) > WINDOW:
      self.track.popleft()
    self.since_turn = 0.0 if abs(sum(a for _, a in self.track)) > TURNED else self.since_turn + v * DT

  @staticmethod
  def _lack(plan: tuple[np.ndarray, np.ndarray], lines: np.ndarray, probs: np.ndarray, stds: np.ndarray, edges: np.ndarray,
            edge_stds: np.ndarray, x: np.ndarray) -> float | None:
    """m to the right the plan would have to be, 0 for a plan that is fine; None without a line to say."""
    left = lines[1]
    ten = float(np.interp(10.0, x, left))
    if not (probs[1] > LINE_PROB and stds[1] < LINE_STD and left[0] < LINE_MAX and abs(ten - left[0]) < ALONG):
      return None
    at = x[(x >= NEAR[0]) & (x <= NEAR[1])]
    y = np.interp(at, plan[0], plan[1], right=np.nan)
    gap = np.append(y - np.interp(at, x, left), -left[0])
    if not np.isfinite(gap[0]):
      return None
    lack = HALF_WIDTH + CLEAR - float(np.nanmin(gap))
    rights = [lines[2]] if probs[2] > LINE_PROB and stds[2] < LINE_STD else []
    rights += [edges[1]] if edge_stds[1] < EDGE_STD else []
    if not rights:
      # Without a confirmed right boundary, do not push right if the plan is actively steering left (obstacle yield)
      far_y = float(np.nanmean(y[-3:])) if np.isfinite(y).any() else 0.0
      if far_y < -0.5:
        return None
    for r in rights:
      lack = min(lack, float(np.nanmin(np.append(np.interp(at, x, r) - y, r[0]))) - HALF_WIDTH - RIGHT_CLEAR)
    return min(max(lack, 0.0), MAX_SHIFT) if math.isfinite(lack) else None

  def update(self, model_curvature: float, *, v: float, turned: float, steering: bool, driver: bool, plan, lines, probs, stds, edges,
             edge_stds, x, rhd: bool = False, turn_assist_active: bool = False) -> float:
    """The correction to add to model_curvature (1/m, right-positive). turned: rad the car turned left since the last frame."""
    if not (steering and not rhd and math.isfinite(model_curvature) and math.isfinite(v) and math.isfinite(turned)):
      self.reset()
      return 0.0
    self._turning(v, turned)
    lack = None
    if not turn_assist_active and self.since_turn < AFTER and MIN_SPEED <= v < MAX_SPEED and not driver:
      lack = self._lack(plan, lines, probs, stds, edges, edge_stds, x)
    self.seen = self.seen + 1 if lack is not None else 0
    self.lack = lack if lack is not None and self.seen >= HOLD else 0.0
    v2 = max(v, 1.0) ** 2
    target = 2.0 * self.lack / max(SETTLE * v, SETTLE_DIST) ** 2
    target = min(target, MAX_ACCEL / v2, MAX_CURV, max(MAX_TOTAL / v2 - model_curvature, 0.0))
    rate = MAX_JERK / v2 * DT
    self.curvature = min(max(target, self.curvature - 2.0 * rate), self.curvature + rate)
    return self.curvature

  def on_top_of(self, inner: Callable[[float], float], model_output: dict[str, np.ndarray], sm, *, lane_changing: bool, v: float,
                previous: float, turn_assist_active: bool = False) -> Callable[[float], float]:
    """`inner`'s correction to the model's curvature with this one's added. previous: the curvature last asked for."""
    plan = model_output['plan'][0, :, Plan.POSITION]
    car = sm['carState']
    all_checks = getattr(sm, 'all_checks', None)
    checks_ok = all_checks(['carState', 'carControl']) if callable(all_checks) else True
    can_ok = bool(getattr(car, 'canValid', True))
    gear = getattr(car, 'gearShifter', None)
    gear_ok = gear is None or str(gear) in ('drive', 'low', 'sport')
    yaw = float(getattr(car, 'yawRate', 0.0) or 0.0)
    turned = yaw * DT if math.isfinite(yaw) and yaw != 0.0 else -previous * v * DT
    dm = sm['driverMonitoringState'] if (hasattr(sm, '__contains__') and 'driverMonitoringState' in sm) else None
    is_rhd = bool(getattr(dm, 'isRHD', False)) if dm is not None else False
    near = (X_IDXS >= NEAR[0]) & (X_IDXS <= NEAR[1])
    stds_arr = np.nanmean(model_output['lane_lines_stds'][0, :, near, 0], axis=1)
    edge_stds_arr = np.nanmean(model_output['road_edges_stds'][0, :, near, 0], axis=1)

    def correct(curvature: float) -> float:
      base = inner(curvature)
      return base + self.update(curvature + base, v=v, turned=turned,
                                steering=bool(sm['carControl'].latActive) and not lane_changing and checks_ok and can_ok and gear_ok,
                                driver=bool(car.steeringPressed), plan=(plan[:, 0], plan[:, 1]),
                                lines=model_output['lane_lines'][0, :, :, 0], probs=model_output['lane_lines_prob'][0, 1::2],
                                stds=stds_arr, edges=model_output['road_edges'][0, :, :, 0],
                                edge_stds=edge_stds_arr, x=X_IDXS, rhd=is_rhd, turn_assist_active=turn_assist_active)
    return correct
