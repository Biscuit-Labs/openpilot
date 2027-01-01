import math

import numpy as np
import pytest

from openpilot.starpilot.lane_map.geometry import GPS_POS_LAG, LEVER, WHEEL_SCALE, TIRE_GROWTH, ground_speed
from openpilot.starpilot.lane_map.place import BE, BIAS_DOUBT, JUMP_READS, Place, wrap
from openpilot.starpilot.lane_map.turns import TurnPath

DT = 0.05


class Road:
  def __init__(self, curv):
    self.s, self.curv = np.arange(0.0, 5000.0, 10.0), np.full(500, curv)


def wheel(v):
  """What the wheels read at a ground speed of v."""
  return v / (1.0 + WHEEL_SCALE + TIRE_GROWTH * v * v)


def drive(place, legs, bias=(0.0, 0.0), yaw_bias=0.0, lines=True, noise=0.0, seed=0):
  """legs: (seconds, speed, yaw rate). Straights are roads with lines (offset 0). Returns the true device pose."""
  rng = np.random.default_rng(seed)
  axle, psi, t, track = np.zeros(2), 0.0, 0.0, []
  place.ref = (40.0, -80.0)
  for seconds, v, rate in legs:
    start, h0 = axle.copy(), psi
    for i in range(round(seconds / DT)):
      psi += rate * DT
      axle = axle + v * DT * np.array([math.cos(psi - rate * DT / 2), math.sin(psi - rate * DT / 2)])
      t += DT
      dev = axle + LEVER * np.array([math.cos(psi), math.sin(psi)])
      track.append((t, *dev, psi))
      place.predict(t, DT, wheel(v), rate - yaw_bias)
      if i % 20 == 0 and t > 1:
        a = np.array(track)
        z = np.array([np.interp(t - GPS_POS_LAG, a[:, 0], a[:, k]) for k in (1, 2)]) + bias + rng.normal(0, noise, 2)
        place.fix(t, v, z, float(np.interp(t - 0.5, a[:, 0], a[:, 3])), v, t)
      if lines and rate == 0.0 and place.ready:
        u, n = np.array([math.cos(h0), math.sin(h0)]), np.array([math.sin(h0), -math.cos(h0)])
        place.road(Road(0.0), lambda q, u=u, n=n, o=start, h=h0: (float((q - o) @ u), float((q - o) @ n), h), 0.0, 0.0)
  return track[-1]


def test_a_corner_tells_where_along_the_road_it_was():
  """GPS 2 m off both ways: the lines give the metres across the first road, and after a right angle those along it."""
  place = Place()
  at = drive(place, [(30, 10.0, 0.0)], bias=(2.0, -2.0))
  along = abs(place.p[0] - at[1])
  assert abs(place.p[1] - at[2]) < 0.3 and along > 0.8                         # across is known, along is GPS's
  place = Place()
  at = drive(place, [(30, 10.0, 0.0), (math.pi / 2 / 0.5, 5.0, 0.5), (5, 10.0, 0.0)], bias=(2.0, -2.0))
  assert np.hypot(*(place.p - at[1:3])) < 0.5
  assert abs(wrap(place.psi - at[3])) < math.radians(1.0)


def test_it_knows_how_well_it_knows():
  place = Place()
  assert not place.ready and place.sigma == math.inf
  drive(place, [(30, 10.0, 0.0)], noise=0.3)
  across, along = place.sigma_along(np.array([0.0, 1.0])), place.sigma_along(np.array([1.0, 0.0]))
  assert across < 0.3 < along
  drive(place, [(1, 10.0, 0.0)], lines=False)
  assert place.sigma >= along - 0.05


def test_a_gyro_bias_is_found():
  place = Place()
  at = drive(place, [(120, 12.0, 0.0)], yaw_bias=math.radians(0.05), noise=0.3)
  assert abs(wrap(place.psi - at[3])) < math.radians(0.5)
  assert np.hypot(*(place.p - at[1:3])) < 1.0


def test_it_starts_over_when_gps_is_elsewhere():
  place = Place()
  drive(place, [(10, 10.0, 0.0)])
  place.fix(1e3, 10.0, np.array([5e3, 5e3]), 0.0, 10.0, 1e3)                   # one wild fix is ignored
  assert place.ready and np.hypot(*place.p) < 500
  for i in range(3):
    place.fix(1e3 + i, 10.0, np.array([5e3, 5e3]), 0.0, 10.0, 1e3 + i)
  place.fix(1e3 + 4, 10.0, np.array([5e3, 5e3]), 0.0, 10.0, 1e3 + 4)
  assert np.hypot(*(place.p - 5e3)) < 50


@pytest.mark.parametrize('v', [5.0, 15.0, 32.0])
def test_wheels_and_ground(v):
  assert ground_speed(wheel(v)) == pytest.approx(v, rel=1e-4)


def read(place, offset, n=1):
  """n readings, 5 m apart, that put the car `offset` right of a straight road along +x."""
  for _ in range(n):
    place.driven += 5.0
    place.road(Road(0.0), lambda q: (float(q[0]), float(-q[1]), 0.0), offset, 0.0)


def test_one_reading_a_lane_off_moves_nothing_but_the_doubt():
  """The matcher, just round a corner, took the wrong lane for one reading. The place went 3.5 m with it and was sure."""
  place = Place()
  drive(place, [(30, 10.0, 0.0)])
  y, n = place.p[1], np.array([0.0, 1.0])
  before = place.sigma_along(n)
  read(place, 3.6)
  assert abs(place.p[1] - y) < 0.05
  assert place.sigma_along(n) > 1.5 > before                                  # and nothing steers by it meanwhile
  read(place, 0.0, 2)
  assert abs(place.p[1]) < 0.2 and place.sigma_along(n) < 0.5


def test_readings_that_agree_move_it():
  place = Place()
  drive(place, [(30, 10.0, 0.0)])
  read(place, 3.6, JUMP_READS - 1)
  assert abs(place.p[1]) < 0.3
  read(place, 3.6, 2)
  assert place.p[1] == pytest.approx(-3.6, abs=0.3)                           # right of +x is -y


def test_a_wild_gps_makes_it_less_sure():
  place = Place()
  drive(place, [(30, 10.0, 0.0)])
  place.x[BE:BE + 2] = 0.0
  sure = place.sigma
  place.x[BE] = 2.0 * BIAS_DOUBT
  assert place.sigma == pytest.approx(2.0 * sure)


def test_a_turn_says_how_far_along_it_the_car_is_but_makes_it_no_surer():
  p = Place()
  p.x = np.zeros(7)
  p.P = np.diag([1.0, 1.0, math.radians(1) ** 2, 0.1, 0.1, 1e-6, 1e-6])
  p.track.append((0.0, 0.0, 0.0, -0.3))        # it has turned left by 0.3 rad
  before = p.P.copy()
  p.turn(1 / 10, math.radians(10))             # turned further than the path has where it is thought to be: it is further on
  assert 0.2 < p.x[0] < 1.8 and abs(p.x[1]) < 0.1
  assert np.array_equal(p.P, before)
  at = p.x.copy()
  p.turn(1 / 10, math.radians(10))             # nothing new until it has driven on
  assert np.array_equal(p.x, at)


@pytest.mark.parametrize('curvature', [-1 / 10, 1 / 100])
def test_a_car_not_taking_the_turn_is_not_placed_by_it(curvature):
  p = Place()
  p.x, p.P = np.zeros(7), np.eye(7)
  p.track.append((0.0, 0.0, 0.0, -0.3))
  p.turn(curvature, 0.2)
  assert not p.x.any()


def corner(n=60, straight=20, r=12.0):
  """A right turn's path, a point every metre from (0, 0) heading north, with a curb 2.5 m to its right."""
  curv = np.where((np.arange(n) >= straight) & (np.arange(n) < straight + math.pi / 2 * r), -1.0 / r, 0.0)
  heading = math.pi / 2 + np.r_[0.0, np.cumsum(curv[:-1])]
  xy = np.r_[[[0.0, 0.0]], np.cumsum(np.c_[np.cos(heading), np.sin(heading)][:-1], axis=0)]
  curbs = np.c_[np.full(n, np.nan), np.full(n, 2.5)]
  return TurnPath(xy, heading, curv, curbs.copy(), (straight, straight + 19), -math.pi / 2, 2, 2, 0.2, curbs)


X = np.linspace(0.0, 12.0, 9)


def seen(path, device, psi):
  """The right curb as the model would give it from there: m to the right at X ahead. None on the left."""
  c = path.xy + 2.5 * np.c_[np.sin(path.heading), -np.cos(path.heading)] - device
  ahead, right = c @ [math.cos(psi), math.sin(psi)], c @ [math.sin(psi), -math.cos(psi)]
  ok = np.maximum.accumulate(ahead) <= ahead
  return np.array([np.full(len(X), np.nan), np.interp(X, ahead[ok], right[ok], right=np.nan)])


def at_corner(off, k=18):
  path, place = corner(), Place()
  psi = float(path.heading[k])
  device = path.xy[k] + LEVER * np.array([math.cos(psi), math.sin(psi)])
  place.ref = (40.0, -80.0)
  place.x = np.array([*(device + off), psi, 0.0, 0.0, 0.0, 0.0])
  place.P = np.diag([0.8 ** 2, 0.8 ** 2, math.radians(1) ** 2, 1.0, 1.0, 1e-6, 1e-6])
  place.track.append((0.0, *place.x[:3]))
  return path, place, device, psi


@pytest.mark.parametrize('off', [(0.5, 0.0), (-0.5, 0.0), (0.0, 0.7), (0.4, -0.5)])
def test_a_curb_round_the_corner_places_the_car_across_and_along(off):
  path, place, device, psi = at_corner(off)
  sigma = place.sigma
  for _ in range(6):
    place.curb(path, X, seen(path, device, psi), np.array([2.0, 0.2]))
    place.driven += 2.0
  assert np.hypot(*(place.p - device)) < 0.5 * math.hypot(*off)
  assert place.sigma < sigma


@pytest.mark.parametrize('spoil', ['unsure', 'another', 'unmapped', 'too soon', 'not finite'])
def test_a_curb_that_says_nothing_moves_nothing(spoil):
  path, place, device, psi = at_corner((0.5, 0.0))
  edges, stds = seen(path, device, psi), np.array([2.0, 0.2])
  if spoil == 'unsure':
    stds[1] = 0.8
  elif spoil == 'another':
    edges = edges + 3.0
  elif spoil == 'unmapped':
    path.curbs = None
  elif spoil == 'too soon':
    place.curb_at = place.driven - 1.0
  else:
    edges[:] = np.nan
  x, P = place.x.copy(), place.P.copy()
  assert not place.curb(path, X, edges, stds)
  assert np.array_equal(place.x, x) and np.array_equal(place.P, P)
