"""The navigation route on the lane map: which mapped turns it takes, and the next one's distance and speed. Pure numpy.

Navigation knows which way the car is going long before the turn, but only roughly where the turn is and nothing of its
shape. The map knows the shape, but not whether the car will take it. live.py joins them here:

  Choice   of mapped paths that overlap on the way in, TurnIndex.near prefers one that leaves along the route.
  Speed    the next turn on the route is published (routeTurn*) from AHEAD metres on, not from the 25 m of a live turn, and
           turn_speed.py slows for it as navigation does.

A mapped path is on the route if where it begins and where it ends lie beside the route, facing its way, in that order and
about as far apart. The route is the map service's line for the road, not for the lane, so beside is SIDE metres.
Nothing here starts a turn or steers: that still takes the model (turn_assist.py).
"""
import math
from dataclasses import dataclass

import numpy as np

from openpilot.starpilot.lane_map.geometry import latlon_to_enu
from openpilot.starpilot.lane_map.turn_speed import curve_speeds
from openpilot.starpilot.navigation.wire import navigation_state

MAX_AGE_NS = 2_500_000_000     # navigationd publishes at 1 Hz (intent.MAX_AGE_NS)
SIDE = 12.0                    # m, a lane from the route's line: the third lane of a road drawn as one line, and the line's error
FACING = math.radians(40)
AFTER_TURN = 5.0               # m past the turn at which its way out is looked at
LENGTH = 25.0                  # m the way along the route may differ from the way along the path: the route has square corners
CAR_SIDE = 25.0                # m from the route the car is still on it
AHEAD = 200.0                  # m
SAME_TURN = 15.0               # m apart along the route, paths are of the same turn
REACH = 50.0                   # m around the mapped turns that the route is kept for
PLACE_SIGMA = 8.0              # m, the car's place must be known this well


def wrap(a):
  return (a + np.pi) % (2 * np.pi) - np.pi


@dataclass
class RouteTurn:
  distance: float    # m along the route to where it begins; negative in it
  speed: float       # m/s, that takes its tightest part (turn_speed.curve_speeds)
  turned: float      # rad, left-positive


def guiding(sm, now_ns: int, service: str = 'starpilotNavigation'):
  """The navigation state while it guides and the car is on its route, else None."""
  try:
    if not sm.seen[service] or not sm.valid[service]:
      return None
    nav = navigation_state(sm[service])
    if (nav is None or not nav.enabled or not nav.controlValid or nav.status != 'guiding' or
        not 0 <= now_ns - nav.frameMonoTime <= MAX_AGE_NS or len(nav.route) < 2):
      return None
    return nav
  except (KeyError, AttributeError, TypeError):
    return None


class MapRoute:
  """One route on one MapIndex; worked out again only when either changes."""

  def __init__(self):
    self.reset()

  def reset(self):
    self.key = None
    self.index = None
    self.turns: dict[int, float] = {}     # path in TurnIndex.paths -> m along the route where its turn begins
    self.a = self.d = np.zeros((0, 2))    # segments: start, unit direction ...
    self.length = self.s = self.heading = np.zeros(0)     # ... length, distance along the route, rad ENU
    self.at: float | None = None          # m along the route, the car

  @property
  def paths(self) -> frozenset[int]:
    return frozenset(self.turns)

  def update(self, nav, index):
    """nav: guiding()'s. index: the localize.MapIndex in use."""
    if nav is None or index is None:
      self.reset()
      return
    route = nav.route
    n = len(route)
    # the points themselves are only read for a new route: there are up to 512 of them, and this runs with every frame
    key = (nav.sessionId, nav.revision, n, *((route[i].latitude, route[i].longitude) for i in (0, n // 3, 2 * n // 3, n - 1)))
    if key == self.key and index is self.index:
      return
    self.reset()
    self.key, self.index = key, index
    points = np.array([(p.latitude, p.longitude) for p in route], dtype=np.float64)
    if np.isfinite(points).all():
      self._lay(np.c_[latlon_to_enu(points[:, 0], points[:, 1], *index.ref)], index.turns.paths)

  def _lay(self, xy: np.ndarray, paths: list):
    step = np.diff(xy, axis=0)
    length = np.hypot(*step.T)
    s = np.r_[0.0, np.cumsum(length)][:-1]
    keep = length > 0.01
    if paths:
      low = np.min([p.xy.min(axis=0) for p in paths], axis=0) - REACH - AHEAD
      high = np.max([p.xy.max(axis=0) for p in paths], axis=0) + REACH + AHEAD
      keep &= np.all((np.maximum(xy[:-1], xy[1:]) > low) & (np.minimum(xy[:-1], xy[1:]) < high), axis=1)
    self.a, self.length, self.s = xy[:-1][keep], length[keep], s[keep]
    self.d = step[keep] / self.length[:, None]
    self.heading = np.arctan2(self.d[:, 1], self.d[:, 0])
    if not len(self.a):
      return
    for i, p in enumerate(paths):
      first, last = p.core
      out = min(last + int(AFTER_TURN), len(p.xy) - 1)
      for begins in self._beside(p.xy[first], float(p.heading[first])):
        way = out - first
        if any(abs(ends - begins - way) <= LENGTH and ends > begins for ends in self._beside(p.xy[out], float(p.heading[out]))):
          self.turns[i] = begins
          break

  def _beside(self, q: np.ndarray, heading: float, side: float = SIDE) -> list[float]:
    """Where along the route q is beside it and faces its way, nearest first: a route can pass one place twice."""
    if not len(self.a):
      return []
    along = np.clip(np.sum((q - self.a) * self.d, axis=1), 0.0, self.length)
    gap = np.hypot(*(q - self.a - along[:, None] * self.d).T)
    ok = np.flatnonzero((gap < side) & (np.abs(wrap(self.heading - heading)) < FACING))
    out: list[float] = []
    for k in ok[np.argsort(gap[ok], kind='stable')]:
      s = float(self.s[k] + along[k])
      if all(abs(s - o) > LENGTH for o in out):
        out.append(s)
    return out

  def next(self, place) -> RouteTurn | None:
    """The next mapped turn on the route within AHEAD. place: localize's place.Place."""
    if self.index is None or not self.turns or not place.ready or place.sigma > PLACE_SIGMA:
      self.at = None
      return None
    here = self._beside(place.p, place.psi, CAR_SIDE)
    if not here:       # also in the turn itself, where the car faces neither road: the live turn has it there
      return None
    self.at = here[0] if self.at is None else min(here, key=lambda s: abs(s - self.at))
    ahead = {i: s - self.at for i, s in self.turns.items() if 0.0 < s - self.at <= AHEAD}
    if not ahead:
      return None
    nearest = min(ahead.values())
    paths = self.index.turns.paths
    # one turn has a path per lane: the one the driver knows best
    i = max((i for i, d in ahead.items() if d - nearest <= SAME_TURN), key=lambda i: (min(paths[i].human, 1), paths[i].passes, -ahead[i]))
    return self._turn(i, ahead[i])

  def _turn(self, i: int, distance: float) -> RouteTurn:
    path = self.index.turns.paths[i]
    return RouteTurn(distance, float(np.min(curve_speeds(path.curv[path.core[0]:path.core[1]]))), path.turned)

  def ahead(self, place, live: list) -> RouteTurn | None:
    """next(), by the live turn (turns.TurnState) once the car is on its path: that knows the distance to decimetres."""
    on = [t for t in live if t.path in self.turns and t.end > 0.0]
    if on:
      t = min(on, key=lambda t: t.start)
      return self._turn(t.path, t.start)
    return self.next(place)
