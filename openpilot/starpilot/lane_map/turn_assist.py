"""Steering through turns by the paths cars drove through them before: a curvature correction on the model's own.

On 15 RDX drives the driver took over in 92 turns, in 68 of them to steer further in. The car tracked what it was asked
for (yaw 1.00-1.04 of the request); the request was too small, often well under what the turn needed. The map knows what
it needs: turns.TurnState is the car's place on the fused path of the passes a person drove (tools/lane_map/turnpaths.py).

modeld adds TurnAssist's correction to the model's curvature each frame, on top of Blendful's, inside the action's own
smoothing and ahead of controlsd's jerk and acceleration limits. All of it is right-positive, as the model's outputs.

  Law      the car is carried forward over the delay by the curvatures already asked for, then steered onto the path:
           k = k_path - 2/L * heading - offset/L^2, critically damped over a distance L. The correction is a share of
           what separates that from the model's own request (strength, and how well turn and place are known).
  Intent   the correction exists only while the model's own plan turns the same way (INTENT, of the path's curvature over
           the same distance). Cars that drove straight past a mapped turn planned at most 0.04 of it; the ones that took
           it, 1.2. So the map never starts a turn, and a model that gives one up takes the map with it.
  Curbs    it does not steer in past where the inside curb, the map's or the one the model sees, leaves CLEAR to the
           body, nor out toward the outside one; and where the map's inside curb is closer than that it steers out.
           Off the inside curb, it does not straighten a car that turns in early for a bend just ahead.
  Limits   MAX_ACCEL and MAX_CURV on the correction, MAX_TOTAL on what the turn is asked for with it, MAX_JERK on its rate.
  Driver   a hand on the wheel against it ends it; a hand with it keeps it from growing. Off while not steering.
"""
import math
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from openpilot.selfdrive.modeld.constants import Plan
from openpilot.starpilot.lane_map.geometry import LEVER
from openpilot.starpilot.lane_map.localize import VERSION, X_IDXS
from openpilot.starpilot.lane_map.turns import AHEAD, TurnState, read

SERVICE = 'starpilotLaneMapState'
DT = 0.05
MAX_AGE = 0.3                  # s, of the live state
MIN_SPEED, MAX_SPEED = 1.0, 20.0     # m/s
SPEED_FADE = 3.0               # m/s below MAX_SPEED over which it fades

# how well the turn is known: full up to the first, none from the second
SIGMA = (0.4, 0.9)             # m, the car's place across the path
SPREAD = (0.5, 1.2)            # m, the passes among each other
SUPPORT = {0: 0.0, 1: 0.7, 2: 0.9}   # by passes a person steered (more: 1): the car's own ones would teach it its understeer
OFFSET = (1.2, 2.0)            # m from the path: past that it is another way through
HEADING = (math.radians(15), math.radians(28))
INTENT = (0.16, 0.36)          # the model's planned curvature over the path's
INTENT_DIST = (6.0, 12.0)      # m ahead at which they are compared, 1.5 s within these
MIN_TURN = 0.01                # 1/m, a path gentler than this over that distance has no turn to compare yet
START = (3.0, 10.0)            # m before the turn: full from the first, none at the second
AFTER = 5.0                    # m after its end over which it lets go (turns.AFTER)

# the law
SETTLE = 0.9                   # s of travel for L ...
SETTLE_DIST = (4.5, 14.0)      # m ... within these
MAX_OFFSET = 1.0               # m
MAX_HEADING = math.radians(15)

MAX_ACCEL = 2.0                # m/s^2 of correction
MAX_CURV = 0.08                # 1/m
OUT_SHARE = 0.6                # of those limits, and of the model's own request, when it steers out of the turn
MAX_TOTAL = 3.0                # m/s^2, asked for in all: controlsd allows no more (drive_helpers.MAX_LATERAL_ACCEL_NO_ROLL)
MAX_JERK = 4.0                 # m/s^3
MAX_RATE = 0.05                # 1/m/s: 130 deg/s of an RDX's wheel, whose EPS turns it at 170 at most. Asked for faster it only falls behind
RELEASE = 2.0                  # times that when it lets go

# the car against curbs
HALF_WIDTH = 0.95              # m
NOSE = 3.7                     # m from the rear axle to the front bumper: its outer corner swings wide by NOSE^2/2R
CLEAR = 0.3                    # m the body is kept from it, and further by as much as the car's place is uncertain
CURB_BAND = 0.25               # m of that over which steering in fades to none
CURB_AHEAD = 6                 # m along the path
CURB_HOLD = 1.0                # m driven over which the nearest curb counts: the live state has the curbs at whole metres from the car, so
                               # beside a gap or a corner in one the nearest comes and goes once a metre (route 9d)
CURB_SHIFT = 0.5               # m the path is moved off an inside curb at most: a person drove it
SEEN_STD = 0.4                 # m, a model road edge surer than this is believed
SEEN_X = 9.0                   # m ahead of the rear axle, as far as it is looked at


@dataclass
class TurnAssistState:
  active: bool = False
  curvature: float = 0.0       # 1/m, right-positive: the correction
  path_curvature: float = 0.0  # what following the path would ask for
  weight: float = 0.0
  intent: float = 0.0
  curb: bool = False           # a curb limited it
  reason: str = 'off'


def ramp(x: float, full_none: tuple[float, float]) -> float:
  a, b = full_none
  return min(max((b - x) / (b - a), 0.0), 1.0)


def inputs_live(sm) -> bool:
  """carState and carControl are arriving and valid. Not all_checks: modeld reads these 100 Hz services at its own 20 Hz, which its
  SubMaster's frequency check takes for a service running slow, so in the car that is never true (routes 89 and 8a)."""
  return all(not callable(check := getattr(sm, name, None)) or check(['carState', 'carControl']) for name in ('all_alive', 'all_valid'))


def chord_curvature(x: np.ndarray, y: np.ndarray, dist: float) -> float | None:
  """The curvature of the circle from the origin, heading along x, to where the curve is `dist` away. None if it ends sooner."""
  r = np.hypot(x, y)
  far = np.flatnonzero(r >= dist)
  if not len(far):
    return None
  k = int(far[0])
  if k > 0 and r[k] > r[k - 1]:
    frac = (dist - r[k - 1]) / (r[k] - r[k - 1])
    yk = y[k - 1] + frac * (y[k] - y[k - 1])
    return float(2.0 * yk / (dist * dist))
  return float(2.0 * y[k] / max(r[k] ** 2, 1e-9))


def path_ahead(curvature: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
  """(x, y) of a path from its curvatures at AHEAD, right-positive, in the frame of its first point."""
  turned = np.r_[0.0, np.cumsum((curvature[1:] + curvature[:-1]) / 2)]
  mid = (turned[1:] + turned[:-1]) / 2
  return np.r_[0.0, np.cumsum(np.cos(mid))], np.r_[0.0, np.cumsum(np.sin(mid))]


class TurnAssist:
  """modeld's side of it: each frame the curvature it is given is corrected (on_top_of), and what was sent in the end
  comes back (sent)."""

  def __init__(self):
    self.curvature = 0.0
    self.asked: deque[tuple[float, float]] = deque()   # (t, curvature) sent, not all of it in effect yet
    self.driven = 0.0              # m
    self.rooms: deque[tuple[float, float, float]] = deque()   # (driven, room inside, room outside) over the last CURB_HOLD
    self.room_turn = 0.0           # the turn they are of
    self.state = TurnAssistState()

  def reset(self):
    self.curvature = 0.0
    self.asked.clear()             # with the driver steering, the car does not do what was asked
    self.rooms.clear()
    self.state = TurnAssistState()

  def sent(self, t: float, curvature: float):
    """What the car was asked for at t, all corrections in."""
    if math.isfinite(curvature):
      self.asked.append((t, curvature))
    while self.asked and t - self.asked[0][0] > 1.5:
      self.asked.popleft()

  def on_top_of(self, inner: Callable[[float], float], model_output: dict[str, np.ndarray], sm, *, lane_changing: bool, v: float,
                delay: float, now: float, strength: float, actuation_delay: float | None = None) -> Callable[[float], float]:
    """The correction `inner` (Blendful's) makes to the model's curvature, with the turn's added."""
    lane_map, car = sm[SERVICE], sm['carState']
    fresh = sm.seen[SERVICE] and sm.valid[SERVICE] and lane_map.version == VERSION
    found = [u for u in (read(t) for t in lane_map.turns) if u is not None] if fresh else []
    plan = model_output['plan'][0, :, Plan.POSITION]
    checks_ok = inputs_live(sm)
    can_ok = bool(getattr(car, 'canValid', True))
    gear = getattr(car, 'gearShifter', None)
    gear_ok = gear is None or str(gear) in ('drive', 'low', 'sport')

    def correct(curvature: float) -> float:
      base = inner(curvature)
      return base + self.update(curvature + base, found, now=now, state_t=lane_map.modelMonoTime * 1e-9 if fresh else -math.inf,
                                delay=delay, actuation_delay=actuation_delay,
                                v=v, plan=(plan[:, 0], plan[:, 1]), edges=model_output['road_edges'][0, :, :, 0],
                                edge_stds=model_output['road_edges_stds'][0, :, 0, 0], edge_x=X_IDXS, strength=strength,
                                steering=bool(sm['carControl'].latActive) and not lane_changing and checks_ok and can_ok and gear_ok,
                                driver=-float(car.steeringTorque) if car.steeringPressed else 0.0,
                                steering_pressed=bool(car.steeringPressed))
    return correct

  def update(self, model_curvature: float, turns: list[TurnState], *, now: float, state_t: float, delay: float, v: float,
             plan: tuple[np.ndarray, np.ndarray], edges: np.ndarray, edge_stds: np.ndarray, edge_x: np.ndarray,
             steering: bool, driver: float, strength: float, actuation_delay: float | None = None,
             steering_pressed: bool = False) -> float:
    """The correction to add to model_curvature (1/m, right-positive).

    turns, state_t: the live state and the time (s) of the frame it is about. delay: s from asking to turning.
    actuation_delay: s of pure actuation lag before a sent post-smoothing curvature takes effect (defaults to delay).
    plan: the model's (x, y). edges: (2, n) its road edges at edge_x. driver: the hand's torque, right-positive, 0 while
    there is none."""
    if not steering:
      self.reset()
      self.state = TurnAssistState(reason='not steering')
      return 0.0
    st = TurnAssistState(reason='no turn')
    target = 0.0
    self.driven += max(v, 0.0) * DT if math.isfinite(v) else 0.0
    if not math.isfinite(driver):
      driver = 0.0
    act_delay = delay if actuation_delay is None else actuation_delay
    if not (math.isfinite(model_curvature) and math.isfinite(v) and math.isfinite(delay) and math.isfinite(act_delay)):
      st.reason, v = 'not finite', v if math.isfinite(v) else MAX_SPEED      # lets go, at the slowest rate
    elif not 0.0 <= now - state_t <= MAX_AGE:
      st.reason = 'stale'
    elif not MIN_SPEED <= v < MAX_SPEED:
      st.reason = 'speed'
    elif turns:
      best = max(((self._intent(u, plan, v), u) for u in turns), key=lambda a: a[0])
      target = self._target(best[1], best[0], model_curvature, max(now - state_t + delay, 0.0), state_t - act_delay, v,
                            edges, edge_stds, edge_x, strength, st)

    if not math.isfinite(target):
      target, st.reason = 0.0, 'not finite'
    pressed = steering_pressed or driver != 0.0
    if driver * target < 0.0 or driver * self.curvature < 0.0 or (pressed and target * self.curvature < 0.0):
      target, st.reason = 0.0, 'driver'
    elif pressed and driver == 0.0:
      target, st.reason = 0.0, 'driver'
    elif driver != 0.0 and target * self.curvature >= 0.0:      # with it: the driver has the turn
      target = math.copysign(min(abs(target), abs(self.curvature)), target)
      st.reason = 'driver'
    rate = min(MAX_JERK / max(v, 1.0) ** 2, MAX_RATE) * DT
    k, letting_go = self.curvature, RELEASE * rate
    lo, hi = (k - rate, k + rate) if k == 0.0 else (max(k - letting_go, -rate), k + rate) if k > 0 else (k - rate, min(k + letting_go, rate))
    self.curvature = min(max(target, lo), hi)
    st.curvature, st.active = self.curvature, self.curvature != 0.0
    self.state = st
    return self.curvature

  @staticmethod
  def _intent(u: TurnState, plan: tuple[np.ndarray, np.ndarray], v: float) -> float:
    dist = min(max(1.5 * v, INTENT_DIST[0]), INTENT_DIST[1])
    path = chord_curvature(*path_ahead(-u.curvature), dist)
    model = chord_curvature(*plan, dist)
    if path is None or model is None or path * -u.turned < MIN_TURN * abs(u.turned):
      return 0.0
    return 1.0 - ramp(model / path, INTENT)

  @staticmethod
  def _interp_ahead(arr: np.ndarray, s: float) -> float:
    """O(1) linear interpolation on AHEAD = 0, 1, ..., len(arr)-1."""
    n = len(arr)
    if s <= 0.0:
      return float(arr[0])
    if s >= n - 1:
      return float(arr[n - 1])
    i = int(s)
    f = s - i
    return float(arr[i] + f * (arr[i + 1] - arr[i]))

  def _ahead(self, u: TurnState, since: float, horizon: float, v: float) -> tuple[float, float, float]:
    """(distance along the path, offset, heading), right-positive, once what is asked for now takes effect."""
    s, e, h = 0.0, u.offset, -u.heading_error
    path = -u.curvature
    if horizon <= 0.0:
      return s, e, h
    asked = self.asked
    n_asked = len(asked)
    n = max(int(math.ceil(horizon / DT)), 1)
    dt = horizon / n
    step = v * dt
    idx_a = 0
    for i in range(n):
      tq = since + (i + 0.5) * dt
      if n_asked == 0:
        k = 0.0
      elif tq <= asked[0][0]:
        k = asked[0][1]
      elif tq >= asked[-1][0]:
        k = asked[-1][1]
      else:
        while idx_a + 1 < n_asked and asked[idx_a + 1][0] < tq:
          idx_a += 1
        t0, k0 = asked[idx_a]
        t1, k1 = asked[idx_a + 1]
        k = k0 + (k1 - k0) * (tq - t0) / (t1 - t0) if t1 > t0 else k0
      k_p = self._interp_ahead(path, s)
      mid = h + 0.5 * step * (k - k_p)
      frenet = 1.0 / max(1.0 - k_p * e, 0.3)
      ds = step * math.cos(mid) * frenet
      k_mid = self._interp_ahead(path, s + 0.5 * ds)
      e += step * math.sin(mid)
      s += ds
      h += step * k - ds * k_mid
    return s, e, h

  def _steady(self, u: TurnState, inside: float, outside: float) -> tuple[float, float]:
    """The nearest the curbs have been to the turn's path over the last CURB_HOLD driven."""
    if self.room_turn != u.turned:
      self.rooms.clear()
      self.room_turn = u.turned
    self.rooms.append((self.driven, inside, outside))
    while self.driven - self.rooms[0][0] > CURB_HOLD:
      self.rooms.popleft()
    return min(r[1] for r in self.rooms), min(r[2] for r in self.rooms)

  def _target(self, u: TurnState, intent: float, model_curvature: float, horizon: float, since: float, v: float, edges: np.ndarray,
              edge_stds: np.ndarray, edge_x: np.ndarray, strength: float, st: TurnAssistState) -> float:
    way = -math.copysign(1.0, u.turned)          # 1: a right turn
    s, e, h = self._ahead(u, since, horizon, v)
    known = ramp(u.sigma, SIGMA) * ramp(u.spread, SPREAD) * SUPPORT.get(u.human, 1.0)
    on_it = ramp(abs(u.offset), OFFSET) * ramp(abs(u.heading_error), HEADING) * ramp(u.start - s, START) * min(max((u.end - s) / AFTER + 1.0, 0.0), 1.0)
    st.intent = intent
    st.weight = weight = strength * known * on_it * intent * min((MAX_SPEED - v) / SPEED_FADE, 1.0)
    if not weight > 0.0:
      st.reason = 'not turning' if intent <= 0.0 else 'not on the path' if on_it <= 0.0 else 'turn not known well'
      return 0.0

    # inside curb: room for the body between it and the path, over the next metres
    k_path = self._interp_ahead(-u.curvature, s)
    j = int(max(min(s, len(AHEAD) - CURB_AHEAD - 1), 0))
    inside = way * (u.right if way > 0 else u.left)[j:j + CURB_AHEAD + 1]
    outside = -way * (u.left if way > 0 else u.right)[j:j + CURB_AHEAD + 1]
    clear = HALF_WIDTH + CLEAR + u.sigma
    near_in, near_out = self._steady(u, *(float(np.nanmin(c)) if np.isfinite(c).any() else math.inf for c in (inside, outside)))
    room = max(near_in - clear, -CURB_SHIFT)       # a curb nearer than that to a path a person drove is misplaced (route 82)
    room_out = near_out - clear - NOSE ** 2 * abs(k_path) / 2
    aim = way * min(room, 0.0)

    settle = min(max(SETTLE * v, SETTLE_DIST[0]), SETTLE_DIST[1])
    off = min(max(e - aim, -MAX_OFFSET), MAX_OFFSET)
    turn = min(max(h, -MAX_HEADING), MAX_HEADING)
    k = k_path - 2.0 / settle * turn - off / settle ** 2
    st.path_curvature = k
    delta = way * weight * (k - model_curvature)          # positive: further into the turn
    if delta < 0.0 and way * e <= room and s < u.start + 4.0:
      # Drivers swing wide before a tight turn. A car already turning in then is early, not wrong: it is not straightened
      # for a bend that begins within the next metres (route 88: a right turn held at 0.008 of the 0.09 it needed)
      soon = float(np.max(way * np.interp(s + np.arange(CURB_AHEAD + 1), AHEAD, -u.curvature)))
      delta = min(delta + weight * max(soon - way * k_path, 0.0), 0.0)
    if delta > 0.0:
      limit = min(MAX_ACCEL / v ** 2, MAX_CURV, max(MAX_TOTAL / v ** 2 - way * model_curvature, 0.0))
      if way * e > room:                                   # nearer the inside curb than CLEAR
        limit, st.curb = limit * ramp(way * e - room, (0.0, CURB_BAND)), True
      seen = self._seen_limit(way, edges, edge_stds, edge_x)
      if seen - way * model_curvature < min(delta, limit):
        limit, st.curb = max(seen - way * model_curvature, 0.0), True
      delta = min(delta, limit)
    else:
      limit = OUT_SHARE * min(MAX_ACCEL / v ** 2, MAX_CURV, max(way * model_curvature, 0.0))
      if -way * e > room_out:
        limit, st.curb = 0.0, True
      delta = max(delta, -limit)
    st.reason = 'used'
    return way * delta

  @staticmethod
  def _seen_limit(way: float, edges: np.ndarray, edge_stds: np.ndarray, edge_x: np.ndarray) -> float:
    """The tightest turn that keeps the body CLEAR of the inside road edge the model sees, if it is sure of one."""
    i = 1 if way > 0 else 0
    if not edge_stds[i] < SEEN_STD:
      return math.inf
    x = np.asarray(edge_x, dtype=np.float64) + LEVER
    near = (x >= 0.0) & (x <= SEEN_X)
    y = way * np.asarray(edges[i], dtype=np.float64)[near]
    if not len(y) or not np.isfinite(y).all():
      return math.inf
    hc = HALF_WIDTH + CLEAR
    # Exact circle clearance: (x, y) stays at least hc from the axle-centered arc of curvature k
    den = x[near] ** 2 + y ** 2 - hc ** 2
    valid = den > 0.5
    if not valid.any():
      return math.inf
    return float(np.min(2.0 * (y[valid] - hc) / den[valid]))
