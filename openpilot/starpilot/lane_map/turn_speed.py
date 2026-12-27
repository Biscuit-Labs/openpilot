"""Slowing for a turn on the map to a speed it can be steered at.

Of the turns that still ended over the oncoming lane's line with Turn Assist, most were asked for more than the 3 m/s^2
controlsd allows: the car was too fast, and no steering helps there. The map knows how tight the turn is before the model
shows it. longitudinal_planner takes the ceiling given here as it takes a navigation turn's: it only ever lowers the set
speed, and leads, stops and the model's own braking still come first.

  Speed    MAX_LAT over the path's curvature, averaged over 3 m, at every metre ahead; before it, what braking at DECEL gets
           down to it. So nothing happens in a turn already taken slowly.
  Intent   only with the blinker on toward the turn: a car passing the turn by does not slow for it.
  Approach the turn has to be seen from before it begins, with room to slow for it (MAX_NEED). A car crossing a junction with
           the blinker on for something else is on the middle of its turns' paths for a moment: on 20 drives that gave 4 false
           slowdowns, by up to 10 m/s, each needing over 50 m/s^2 to make the turn. The real ones needed 1.3 (p97 3.4).
  Trust    as for steering, the car has to be on the path; how the turn was driven does not matter, its shape does.
  Driver   the gas or the brake ends it until the turn is behind.
"""
import math

import numpy as np

from openpilot.cereal import log
from openpilot.starpilot.lane_map.localize import VERSION
from openpilot.starpilot.lane_map.turns import AHEAD, TurnState, read

SERVICE = 'starpilotLaneMapState'
MAX_AGE_NS = 300_000_000
MAX_LAT = 2.5             # m/s^2: half a m/s^2 under controlsd's limit, for the correction
DECEL = 1.0               # m/s^2, no more than the planner brakes for a navigation turn (intent.NAVIGATION_BRAKE_MAGNITUDE)
MIN_TARGET = 3.0          # m/s
MAX_SPREAD = 1.2          # m, passes further apart than this do not agree on the shape
MAX_OFFSET = 2.0          # m
MAX_NEED = 4.0            # m/s^2 of braking to reach the turn's speed in time: a car needing more is not taking it
FORGET = 5.0              # s a turn being approached is remembered while the live match loses it
MARGIN = 0.25             # m/s under the set speed for it to count


def speeds(turn: TurnState) -> np.ndarray:
  """m/s at AHEAD: what takes the turn at MAX_LAT."""
  k = np.abs(np.convolve(np.pad(turn.curvature, 1, mode='edge'), np.ones(3) / 3, mode='valid'))
  return np.maximum(np.sqrt(MAX_LAT / np.maximum(k, 1e-4)), MIN_TARGET)


def turn_ceiling(turn: TurnState) -> float:
  """m/s: the most the car may do now to be at those speeds there."""
  return float(np.min(np.sqrt(speeds(turn) ** 2 + 2.0 * DECEL * AHEAD)))


def approaching(turn: TurnState, v: float) -> bool:
  need = (v ** 2 - speeds(turn) ** 2) / (2.0 * np.maximum(AHEAD, 1.0))
  return turn.start > 0.0 and float(np.max(need)) <= MAX_NEED


def wanted(turn: TurnState, left: bool, right: bool) -> bool:
  toward = left if turn.turned > 0.0 else right
  other = right if turn.turned > 0.0 else left
  return toward and not other and turn.end > 0.0 and turn.spread <= MAX_SPREAD and abs(turn.offset) <= MAX_OFFSET


def which(turn: TurnState) -> tuple:
  return round(turn.turned, 4), round(turn.spread, 3), turn.passes


class TurnSpeed:
  def __init__(self):
    self.enabled = False
    self.released = False       # the driver took this turn's speed over
    self.taking: dict[tuple, int] = {}   # turns approached, and when last seen (ns)
    self.target: float | None = None

  def ceiling(self, sm, now_ns: int, cruise_mps: float) -> float | None:
    """The speed to plan for (m/s), or None to leave it alone."""
    self.target = None
    self.taking = {k: t for k, t in self.taking.items() if 0 <= now_ns - t <= FORGET * 1e9} if self.enabled else {}
    self.released = self.released and bool(self.taking)
    if not self.enabled:
      return None
    try:
      state, car = sm[SERVICE], sm['carState']
      if not sm.valid[SERVICE] or not 0 <= now_ns - sm.logMonoTime[SERVICE] <= MAX_AGE_NS or state.version != VERSION:
        return None
      if sm['modelV2'].meta.laneChangeState in (log.LaneChangeState.laneChangeStarting, log.LaneChangeState.laneChangeFinishing):
        return None
      turns = [t for t in (read(m) for m in state.turns) if t is not None and wanted(t, bool(car.leftBlinker), bool(car.rightBlinker))]
      v = float(car.vEgo)
      driver = bool(car.gasPressed or car.brakePressed)
    except (KeyError, AttributeError, TypeError, ValueError):
      return None
    for t in turns:
      if which(t) in self.taking or approaching(t, v):
        self.taking[which(t)] = now_ns
    turns = [t for t in turns if which(t) in self.taking]
    if not turns:
      return None
    self.released |= driver
    if self.released or not math.isfinite(cruise_mps):
      return None
    target = min(turn_ceiling(t) for t in turns)
    if not math.isfinite(target) or target + MARGIN >= cruise_mps:
      return None
    self.target = target
    return target
