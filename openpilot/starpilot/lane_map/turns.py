"""Turns on the live map: which mapped turn paths the car is on or coming up to, and where it is on them. Pure numpy.

The tiles' 'turn' features (tools/lane_map/turnpaths.py) are paths of the rear axle through a turn, a point every metre,
with heading, curvature and curbs. localize.Localizer hands Turns the car's place on the map each frame and publishes
what it returns; turn_assist.py steers by it.

That place is place.Place's, which knows it along the road too.
"""
import math
from dataclasses import dataclass, field, replace

import numpy as np

from openpilot.starpilot.lane_map.geometry import LEVER, latlon_to_enu
from openpilot.starpilot.lane_map.place import Place

AHEAD = np.arange(0.0, 25.0)   # m along the path at which it is published
STEP = 1.0                     # m between path points (turnpaths.STEP)

# evening out a path (even)
EVEN_TOL = 0.05                # m it may be moved sideways. More makes the steering no calmer (README, "An even path")
EVEN_LENGTHS = (8.0, 6.5, 5.0, 4.0, 3.2, 2.5, 2.0, 1.5, 1.0)     # m, tried from the longest: unevenness shorter than about 6 times that goes

# being on a turn's path
UNSTEERED = 1.0                # m of score a path no person steered must be better by
HOLD = 0.5                     # m of score another path must be better by than the one held
NEAR = 2.2                     # m sideways
HEADING = math.radians(30)
SIGMA_MAX = 1.2                # m, the place must be known this well (localize: across the path)
READ_SIGMA = 1.8               # m, and this well for the turn to say where along it the car is (place.Place.turn)
ROUTE = 2.0                    # m of score a path that leaves along the navigation route (route.py) is worth over one that does not
FAR = 60.0                     # m before a path begins that its turn is already told of, if the road goes straight there
FAR_HEADING = math.radians(15)
FAR_WIDEN = 0.05               # m sideways per metre of that: the way there is a line, not a path that was driven
AFTER = 5.0                    # m past its end a turn is still published, for steering to let go of it over


def wrap(a):
  return (a + np.pi) % (2 * np.pi) - np.pi


@dataclass
class TurnPath:
  xy: np.ndarray        # (n, 2) m, ENU, the rear axle
  heading: np.ndarray   # (n,) rad, ENU, unwrapped
  curv: np.ndarray      # (n,) 1/m, left-positive
  edges: np.ndarray     # (n, 2) m from the path, right-positive, [left, right]; NaN unknown. Left is the oncoming lane's
                        # line where the map has one nearer than the curb
  core: tuple[int, int]  # first and last point of the turn itself
  turned: float         # rad, left-positive
  passes: int
  human: int
  spread: float         # m
  curbs: np.ndarray | None = None   # edges before the oncoming lane's line went in: what the camera can see (Place.curb)


@dataclass
class TurnState:
  """The car on one turn's path. Offsets are right-positive, angles and curvatures left-positive."""
  turned: float
  offset: float                 # m, the rear axle from the path
  heading_error: float          # rad, the car's heading minus the path's
  start: float                  # m to where the turn begins; negative in it
  end: float                    # m to where it ends
  sigma: float                  # m, how well the car's place across the path is known
  spread: float
  passes: int
  human: int
  curvature: np.ndarray = field(default_factory=lambda: np.zeros(len(AHEAD)))
  left: np.ndarray = field(default_factory=lambda: np.full(len(AHEAD), np.nan))     # the curbs from the path
  right: np.ndarray = field(default_factory=lambda: np.full(len(AHEAD), np.nan))
  path: int = -1                # in TurnIndex.paths; not published


_SAME = ('turned', 'offset', 'start', 'end', 'sigma', 'spread')
_AHEAD = ('curvature', 'left', 'right')


def fill(builder, turn: TurnState):
  """turn into a StarPilotLaneMapState.Turn."""
  for name in _SAME:
    setattr(builder, name, float(getattr(turn, name)))
  builder.headingError = float(turn.heading_error)
  builder.passes, builder.human = max(0, min(int(turn.passes), 255)), max(0, min(int(turn.human), 255))
  for name in _AHEAD:
    setattr(builder, name, [float(v) for v in getattr(turn, name)])


def read(message) -> TurnState | None:
  """And back; None for one that is not whole."""
  ahead = [np.array(getattr(message, name), dtype=np.float64) for name in _AHEAD]
  numbers = {name: float(getattr(message, name)) for name in _SAME}
  heading_error = float(message.headingError)
  if any(len(a) != len(AHEAD) for a in ahead) or not np.isfinite([*numbers.values(), heading_error, *ahead[0]]).all():
    return None
  return TurnState(heading_error=heading_error, passes=int(message.passes), human=int(message.human),
                   curvature=ahead[0], left=ahead[1], right=ahead[2], **numbers)


def even(t: TurnPath) -> TurnPath:
  """The path with the most even curvature that stays within EVEN_TOL of it.

  A path is fused from a few passes, each with the small corrections of whoever steered. Sideways they are centimetres, but the
  curvature steering is asked for shows them in full: on route 91 it went 0.012-0.016 1/m to and fro in a steady bend.
  With d the metres it is moved to its right, the curvature is curv - d''. What is least is d^2 + length^6 (curvature')^2."""
  n = len(t.curv)
  third = np.diff(np.eye(n), 3, axis=0) / STEP ** 3
  rough, pull = third.T @ third, third.T @ (np.diff(t.curv)[1:-1] / STEP)
  for length in EVEN_LENGTHS:
    d = np.linalg.solve(np.eye(n) + length ** 6 * rough, length ** 6 * pull)
    if np.abs(d).max() <= EVEN_TOL:
      break
  else:
    return t
  slope = np.gradient(d, STEP)
  return replace(t, xy=t.xy + d[:, None] * np.c_[np.sin(t.heading), -np.cos(t.heading)], heading=t.heading - np.arctan(slope),
                 curv=t.curv - np.gradient(slope, STEP), edges=t.edges - d[:, None],
                 curbs=None if t.curbs is None else t.curbs - d[:, None])


def parse(features: list[dict], ref_lat: float, ref_lon: float) -> list[TurnPath]:
  out = []
  for f in features:
    try:
      p = np.asarray(f['p'], dtype=np.float64).reshape(-1, 2)
      n = len(p)
      h = np.asarray(f['h'], dtype=np.float64)
      c = np.asarray(f['c'], dtype=np.float64)
      e = np.array([[np.nan if v is None else float(v) for v in pair] for pair in f['e']]).reshape(-1, 2)
      a, b = (int(v) for v in f['ap'])
      ang = float(f['a'])
      passes, human = int(f['n']), int(f['nh'])
      spread = float(f['sd'])
      curbs = e.copy()
      if 'o' in f:      # the line to the oncoming lane, on the way out: kept clear of like a curb on the left
        o = np.array([np.nan if v is None else float(v) for v in f['o']])
        if len(o) == len(e):
          e[:, 0] = np.fmax(e[:, 0], o)
      if (n < 10 or len(h) != n or len(c) != n or len(e) != n or not 0 <= a < b < n or
          not np.isfinite(p).all() or not np.isfinite(h).all() or not np.isfinite(c).all() or
          not (math.isfinite(ang) and math.isfinite(spread) and spread >= 0.0 and passes >= 0 and human >= 0)):
        continue
      east, north = latlon_to_enu(p[:, 0], p[:, 1], ref_lat, ref_lon)
      out.append(even(TurnPath(np.c_[east, north], np.unwrap(np.radians(90.0 - h)), c, e, (a, b), math.radians(ang),
                               passes, human, spread, curbs)))
    except (KeyError, TypeError, ValueError, np.linalg.LinAlgError):
      continue
  return out


class TurnIndex:
  def __init__(self, paths: list[TurnPath]):
    self.paths = paths
    self.held: dict[bool, int] = {}   # by left, the path chosen last
    self.route: frozenset[int] = frozenset()      # paths on the navigation route, as of before the turn the car is in
    self.in_turn = False
    if paths:
      reach = NEAR + STEP
      self.low = np.array([t.xy.min(axis=0) for t in paths]) - reach
      self.high = np.array([t.xy.max(axis=0) for t in paths]) + reach
      self.first = np.array([t.xy[0] for t in paths])
      self.first_heading = np.array([t.heading[0] for t in paths])

  def near(self, place: Place, sigma_max: float = SIGMA_MAX, route: frozenset[int] = frozenset()) -> list[TurnState]:
    """The best left and the best right turn whose path the car is on. route: the paths that the navigation route takes."""
    if not self.in_turn:      # a new route, or none, does not change the path in the middle of a turn
      self.route = route
    if not self.paths or not place.ready or place.sigma > sigma_max:
      self.in_turn = False
      return []
    device, psi = place.p, place.psi
    fwd = np.array([math.cos(psi), math.sin(psi)])
    q = device - LEVER * fwd
    best: dict[bool, tuple[float, TurnState, int]] = {}
    for i in np.flatnonzero(np.all((self.low < q) & (q < self.high), axis=1)):
      t = self.paths[int(i)]
      d2 = np.sum((t.xy - q) ** 2, axis=1)
      ok = np.flatnonzero((d2 < (NEAR + STEP) ** 2) & (np.cos(t.heading - psi) > math.cos(HEADING)))
      if not len(ok):
        continue
      k = int(ok[np.argmin(d2[ok])])
      if k > t.core[1] + AFTER / STEP:
        continue
      s, offset, path_psi = self._project(t, k, q)
      if s < 0.0 or abs(offset) > NEAR:
        continue
      err = float(wrap(psi - path_psi))
      at = s + AHEAD
      n = np.arange(len(t.xy)) * STEP
      right = np.array([math.sin(path_psi), -math.cos(path_psi)])
      # across the path here and not at its apex too: that costs more in lost help than it saves (README, "Which path is followed")
      st = TurnState(t.turned, offset, err, t.core[0] * STEP - s, t.core[1] * STEP - s, place.sigma_along(right), t.spread,
                     t.passes, t.human, np.interp(at, n, t.curv, right=0.0),
                     np.interp(at, n, t.edges[:, 0], right=np.nan), np.interp(at, n, t.edges[:, 1], right=np.nan), int(i))
      score = abs(offset) + 4.0 * abs(err) + 0.3 * t.spread - 0.1 * min(t.human, 3)
      left = t.turned > 0
      if t.human == 0:
        score += UNSTEERED
      if self.held.get(left) == int(i):
        score -= HOLD
      if int(i) in self.route:
        score -= ROUTE
      if left not in best or score < best[left][0]:
        best[left] = (score, st, int(i))
    self.held = {left: i for left, (_, _, i) in best.items()}
    self.in_turn = any(st.start < 0.0 < st.end and st.path in self.route for _, st, _ in best.values())
    return [st for _, st, _ in best.values()]

  def coming(self, place: Place, on: list[TurnState], sigma_max: float = SIGMA_MAX) -> list[TurnState]:
    """The next left and right turn the car is not on the path of yet (on: near()'s), up to FAR before that begins. Only where it
    is: no curvature and no curbs, so nothing is steered or slowed by it. turn_hold.py waits for it."""
    if not self.paths or not place.ready or place.sigma > sigma_max:
      return []
    q = place.p - LEVER * np.array([math.cos(place.psi), math.sin(place.psi)])
    d = self.first - q
    c, s = np.cos(self.first_heading), np.sin(self.first_heading)
    along, offset = d[:, 0] * c + d[:, 1] * s, d[:, 1] * c - d[:, 0] * s      # offset: the car to the right of the path's line
    ok = ((along > 0.0) & (along <= FAR) & (np.abs(offset) < NEAR + FAR_WIDEN * along) &
          (np.cos(self.first_heading - place.psi) > math.cos(FAR_HEADING)))
    best: dict[bool, TurnState] = {}
    for i in np.flatnonzero(ok):
      t = self.paths[int(i)]
      left, start = t.turned > 0, float(along[i]) + t.core[0] * STEP
      if any((u.turned > 0) == left for u in on) or left in best and best[left].start <= start:
        continue
      right = np.array([s[i], -c[i]])
      best[left] = TurnState(t.turned, float(offset[i]), float(wrap(place.psi - t.heading[0])), start, start + (t.core[1] - t.core[0]) * STEP,
                             place.sigma_along(right), t.spread, t.passes, t.human, path=int(i))
    return list(best.values())

  @staticmethod
  def _project(t: TurnPath, k: int, q: np.ndarray) -> tuple[float, float, float]:
    """(distance along the path, offset to its right, its heading) at q, from the nearest point k."""
    s = float(k)
    n_last = len(t.xy) - 1
    heading, xy = t.heading, t.xy
    ds = 0.0
    h = float(heading[min(max(k, 0), n_last)])
    foot = xy[min(max(k, 0), n_last)]
    for _ in range(3):
      i = min(max(int(s), 0), max(n_last - 1, 0))
      f = min(max(s - i, 0.0), 1.0)
      i1 = min(i + 1, n_last)
      h = float(heading[i] + f * (heading[i1] - heading[i]))
      fx = float(xy[i, 0] + f * (xy[i1, 0] - xy[i, 0]))
      fy = float(xy[i, 1] + f * (xy[i1, 1] - xy[i, 1]))
      foot = np.array([fx, fy])
      ds = float((q - foot) @ [math.cos(h), math.sin(h)])
      s = min(max(s + ds / STEP, 0.0), float(n_last))
    return (s * STEP if abs(ds) < 1.5 else -1.0), float((q - foot) @ [math.sin(h), -math.cos(h)]), h
