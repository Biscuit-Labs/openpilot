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
  Route    with LaneMapRoute on and navigation guiding, the next mapped turn on the route (route.py) counts as wanted without the
           blinker, and is slowed for from as far off as navigation does, at its braking. Only where navigation has a maneuver
           to that side (MANEUVER): bends of the road are on the route too. The other blinker ends it.
  Trust    as for steering, the car has to be on the path; how the turn was driven does not matter, its shape does.
  Driver   the gas or the brake ends it until the turn is behind.
"""
import math
from dataclasses import dataclass

import numpy as np

from openpilot.cereal import log
from openpilot.starpilot.lane_map.localize import VERSION
from openpilot.starpilot.lane_map.turns import AHEAD, TurnState, read
from openpilot.starpilot.navigation.intent import approach_speed, current_instruction
from openpilot.starpilot.navigation.slowdown import DEFAULT_SLOWDOWN_PERCENT

SERVICE = 'starpilotLaneMapState'
MAX_AGE_NS = 300_000_000
MAX_LAT = 2.5             # m/s^2: half a m/s^2 under controlsd's limit, for the correction
DECEL = 1.0               # m/s^2, no more than the planner brakes for a navigation turn (intent.NAVIGATION_BRAKE_MAGNITUDE)
MIN_TARGET = 3.0          # m/s
MAX_SPREAD = 1.2          # m, passes further apart than this do not agree on the shape
MAX_OFFSET = 2.0          # m
MAX_NEED = 4.0            # m/s^2 of braking to reach the turn's speed in time: a car needing more is not taking it
MIN_TURN = 0.008          # 1/m: peak curvature required in the horizon before latching a turn (ignores straight lead-in)
FORGET = 5.0              # s a turn being approached is remembered while the live match loses it
MANEUVER = (-20.0, 50.0)   # m from where the mapped turn begins to navigation's maneuver, the middle of the junction
ROUTE_SETTLE = 5.0        # m before the turn at which its speed is reached
MARGIN = 0.25             # m/s under the set speed for it to count


def speeds(turn: TurnState) -> np.ndarray:
  """m/s at AHEAD: what takes the turn at MAX_LAT."""
  return curve_speeds(turn.curvature)


def curve_speeds(curvature: np.ndarray) -> np.ndarray:
  """m/s per metre of a path: what takes it at MAX_LAT."""
  k = np.abs(np.convolve(np.pad(curvature, 1, mode='edge'), np.ones(3) / 3, mode='valid'))
  return np.maximum(np.sqrt(MAX_LAT / np.maximum(k, 1e-4)), MIN_TARGET)


def turn_ceiling(turn: TurnState) -> float:
  """m/s: the most the car may do now to be at those speeds there."""
  return float(np.min(np.sqrt(speeds(turn) ** 2 + 2.0 * DECEL * AHEAD)))


def approaching(turn: TurnState, v: float) -> bool:
  if not (0.0 < turn.start <= AHEAD[-1] - 2.0):
    return False
  # Require actual curve curvature to appear in AHEAD so straight lead-ins never false-latch into self.taking
  if float(np.max(np.abs(turn.curvature))) < MIN_TURN:
    return False
  need = (v ** 2 - speeds(turn) ** 2) / (2.0 * np.maximum(AHEAD, 1.0))
  return float(np.max(need)) <= MAX_NEED


def wanted(turn: TurnState, left: bool, right: bool, route: bool = False) -> bool:
  """route: the navigation route takes it."""
  toward = left if turn.turned > 0.0 else right
  other = right if turn.turned > 0.0 else left
  return (toward or route) and not other and turn.end > 0.0 and turn.spread <= MAX_SPREAD and abs(turn.offset) <= MAX_OFFSET


def which(turn: TurnState) -> tuple:
  return round(turn.turned, 4), round(turn.end - turn.start, 1), round(turn.spread, 3), turn.passes


@dataclass(frozen=True)
class RouteTurn:
  """The next mapped turn on the navigation route, where navigation has a maneuver for it."""
  distance: float     # m to where it begins, now
  published: float    # m, as the live state has it: how a live turn is told to be this one
  speed: float        # m/s
  left: bool


def route_turn(sm, now_ns: int) -> RouteTurn | None:
  state, nav = sm[SERVICE], current_instruction(sm, now_ns)
  distance, speed, turned = float(state.routeTurnDistance), float(state.routeTurnSpeed), float(state.routeTurnAngle)
  if nav is None or not all(math.isfinite(v) for v in (distance, speed, turned)) or speed <= 0.0 or turned == 0.0:
    return None
  left, v = turned > 0.0, float(sm['carState'].vEgo)
  since = max(now_ns - int(state.modelMonoTime), 0) * 1e-9
  for maneuver in (nav.instruction, nav.nextManeuver):
    # its distance is from the last location fix
    apart = maneuver.distanceMeters - v * (now_ns - nav.locationMonoTime) * 1e-9 - (distance - v * since)
    side = str(maneuver.maneuverModifier).lower()
    if (maneuver.maneuverType not in ('arrive', 'depart') and MANEUVER[0] <= apart <= MANEUVER[1] and
        (('left' if left else 'right') in side or (side == 'uturn' and abs(turned) > math.radians(120)))):
      return RouteTurn(distance - v * since, distance, speed, left)
  return None


class TurnSpeed:
  def __init__(self):
    self.enabled = False
    self.route = False                      # LaneMapRoute
    self.on_route: set[tuple] = set()       # turns approached that the route takes; navigation drops its maneuver in mid-turn
    self.released: set[tuple] = set()       # turns the driver took over (per-turn key)
    self.taking: dict[tuple, int] = {}      # turns approached, and when last seen (ns)
    self.target: float | None = None

  def reset(self):
    self.released.clear()
    self.taking.clear()
    self.on_route.clear()
    self.target = None

  def ceiling(self, sm, now_ns: int, cruise_mps: float, *, min_steer_speed: float = 0.0,
              slowdown_percent: int = DEFAULT_SLOWDOWN_PERCENT) -> float | None:
    """The speed to plan for (m/s), or None to leave it alone. The last two are navigation's, for a turn on its route."""
    self.target = None
    if not (self.enabled or self.route):
      self.reset()
      return None
    self.taking = {k: t for k, t in self.taking.items() if 0 <= now_ns - t <= FORGET * 1e9}
    self.released = {k for k in self.released if k in self.taking}
    self.on_route = {k for k in self.on_route if k in self.taking}
    try:
      seen = getattr(sm, 'seen', None)
      if seen is not None and not seen.get(SERVICE, False):
        return None
      state, car = sm[SERVICE], sm['carState']
      model_mono = int(getattr(state, 'modelMonoTime', 0) or 0)
      ref_mono = model_mono if model_mono > 0 else sm.logMonoTime[SERVICE]
      if not sm.valid[SERVICE] or not 0 <= now_ns - ref_mono <= MAX_AGE_NS or state.version != VERSION:
        return None
      if sm['modelV2'].meta.laneChangeState in (log.LaneChangeState.preLaneChange,
                                                log.LaneChangeState.laneChangeStarting,
                                                log.LaneChangeState.laneChangeFinishing):
        return None
      left, right = bool(car.leftBlinker), bool(car.rightBlinker)
      ahead = route_turn(sm, now_ns) if self.route else None
      if ahead is not None and (right if ahead.left else left):
        ahead = None
      turns = []
      for t in (read(m) for m in state.turns):
        if t is None:
          continue
        key = which(t)
        on_route = self.route and (key in self.on_route or ahead is not None and (t.turned > 0.0) == ahead.left and abs(t.start - ahead.published) < 0.1)
        if wanted(t, left and self.enabled, right and self.enabled, on_route) and not (right if t.turned > 0.0 else left):
          turns.append(t)
          if on_route:
            self.on_route.add(key)
      v = float(car.vEgo)
      driver = bool(car.gasPressed or car.brakePressed)
    except (KeyError, AttributeError, TypeError, ValueError):
      return None
    if not math.isfinite(v):
      return None
    for t in turns:
      key = which(t)
      if key in self.taking or approaching(t, v):
        self.taking[key] = now_ns
    self.on_route = {k for k in self.on_route if k in self.taking}
    turns = [t for t in turns if which(t) in self.taking]
    if not turns:
      if self.released & self.on_route:      # the driver has that turn, and the live match lost it for a moment
        return None
      return self._far(ahead, driver, cruise_mps, min_steer_speed, slowdown_percent)
    if driver:
      for t in turns:
        self.released.add(which(t))
    active = [t for t in turns if which(t) not in self.released]
    if not active or not math.isfinite(cruise_mps):
      return None
    target = min(turn_ceiling(t) for t in active)
    if not math.isfinite(target) or target + MARGIN >= cruise_mps:
      return None
    self.target = target
    return target

  def _far(self, ahead: RouteTurn | None, driver: bool, cruise_mps: float, min_steer_speed: float, slowdown_percent: int) -> float | None:
    """The route's turn before the car is on its path."""
    if ahead is None or driver or ahead.distance <= 0.0 or not math.isfinite(cruise_mps) or not math.isfinite(min_steer_speed):
      return None
    target = approach_speed(max(ahead.speed, min_steer_speed), ahead.distance - ROUTE_SETTLE, slowdown_percent)
    if target + MARGIN >= cruise_mps:
      return None
    self.target = target
    return target
