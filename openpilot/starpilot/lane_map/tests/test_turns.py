import math

import numpy as np
import pytest

from openpilot.cereal import custom
from openpilot.starpilot.lane_map import turns
from openpilot.starpilot.lane_map.geometry import LEVER, enu_to_latlon
from openpilot.starpilot.lane_map.turns import AFTER, AHEAD, TurnIndex, TurnPath, TurnState

R = 12.0
IN, ARC, OUT = 20, 19, 20      # m; the arc is 90 degrees


def right_turn(human=2) -> TurnPath:
  """North, a right turn of radius R, east."""
  curv = np.r_[np.zeros(IN), np.full(ARC, -1 / R), np.zeros(OUT)]
  heading = math.pi / 2 + np.r_[0.0, np.cumsum(curv[:-1])]
  mid = heading + curv / 2
  xy = np.r_[[[0.0, 0.0]], np.cumsum(np.c_[np.cos(mid), np.sin(mid)][:-1], axis=0)]
  edges = np.tile([-5.0, 2.0], (len(xy), 1))
  return TurnPath(xy, heading, curv, edges, (IN, IN + ARC), -ARC / R, 3, human, 0.2)


class Known:
  """A place.Place that is simply told where the car is: its rear axle and heading."""
  ready, sigma = True, 0.2

  def __init__(self, axle, psi, sigma=0.2):
    self.psi, self.sigma = psi, sigma
    self.p = np.asarray(axle) + LEVER * np.array([math.cos(psi), math.sin(psi)])

  def sigma_along(self, u):
    return self.sigma


def at(path, s, offset=0.0, turned=0.0, **kw):
  h = path.heading[s]
  return Known(path.xy[s] + offset * np.array([math.sin(h), -math.cos(h)]), h + turned, **kw)


def test_the_car_is_placed_on_the_path():
  path = right_turn()
  state, = TurnIndex([path]).near(at(path, IN + 5, offset=0.4, turned=0.1))
  assert state.offset == pytest.approx(0.4, abs=0.03)
  assert state.heading_error == pytest.approx(0.1, abs=0.02)
  assert state.start == pytest.approx(-5, abs=0.1) and state.end == pytest.approx(ARC - 5, abs=0.1)
  assert state.curvature[0] == pytest.approx(-1 / R) and state.curvature[-1] == 0.0
  assert state.right[0] == pytest.approx(2.0) and np.isfinite(state.left).all()


@pytest.mark.parametrize('kw', [{'offset': 3.0}, {'turned': 0.7}, {'sigma': 1.5}])
def test_a_car_elsewhere_is_not_on_it(kw):
  path = right_turn()
  assert TurnIndex([path]).near(at(path, IN, **kw)) == []


def test_it_is_dropped_once_well_past():
  path = right_turn()
  index = TurnIndex([path])
  assert index.near(at(path, path.core[1] + int(AFTER) - 1))
  assert not index.near(at(path, path.core[1] + int(AFTER) + 2))


def test_the_best_left_and_the_best_right():
  right = right_turn()
  left = TurnPath(right.xy * [-1, 1], math.pi - right.heading, -right.curv, -right.edges[:, ::-1], right.core, -right.turned, 1, 1, 0.6)
  worse = TurnPath(right.xy + [0.8, 0.0], right.heading, right.curv, right.edges, right.core, right.turned, 1, 0, 0.6)
  found = TurnIndex([worse, right, left]).near(at(right, IN - 5))
  assert sorted((u.turned > 0, u.human) for u in found) == [(False, 2), (True, 1)]


def test_a_path_a_person_steered_wins_over_a_nearer_one_nobody_did():
  driven = right_turn()
  other = TurnPath(driven.xy + [0.5, 0.0], driven.heading, driven.curv, driven.edges, driven.core, driven.turned, 1, 0, 0.6)
  state, = TurnIndex([other, driven]).near(at(other, IN - 5))
  assert state.human == driven.human


def test_the_place_counts_across_the_path_only():
  """On the way in, not knowing how far along the car is does not make its offset any less known."""
  path = right_turn()
  place = at(path, IN - 5)
  place.sigma_along = lambda u: math.hypot(0.2 * u[0], 1.0 * u[1])      # 0.2 m east, 1 m north, the way it drives
  assert TurnIndex([path]).near(place)[0].sigma == pytest.approx(0.2, abs=0.02)


def test_the_path_is_held_until_another_is_clearly_better():
  a = right_turn()
  b = TurnPath(a.xy + [0.8, 0.0], a.heading, a.curv, a.edges, a.core, a.turned, a.passes + 1, a.human, a.spread)
  index = TurnIndex([a, b])
  chosen = [index.near(at(a, IN - 5, offset=x))[0].passes for x in (0.0, 0.5, 0.8, 0.5, 0.0)]
  assert chosen == [a.passes, a.passes, b.passes, b.passes, a.passes]


def test_tile_features_and_malformed_ones(monkeypatch):
  monkeypatch.setattr(turns, 'even', lambda t: t)       # what is written is what is read
  path = right_turn()
  lat, lon = enu_to_latlon(path.xy[:, 0], path.xy[:, 1], 40.0, -80.0)
  good = {'p': np.c_[lat, lon].tolist(), 'h': (90 - np.degrees(path.heading)).tolist(), 'c': path.curv.tolist(),
          'e': [[-5.0, None]] * len(lat), 'ap': list(path.core), 'a': math.degrees(path.turned), 'n': 3, 'nh': 2, 'sd': 0.2}
  out = turns.parse([good, {}, {**good, 'h': good['h'][:-1]}, {**good, 'ap': [5, 500]}, {**good, 'c': ['x'] * len(lat)}], 40.0, -80.0)
  assert len(out) == 1
  assert np.allclose(out[0].xy, path.xy, atol=0.01) and np.allclose(out[0].heading, path.heading) and np.isnan(out[0].edges[:, 1]).all()


def test_the_oncoming_line_is_kept_clear_of_but_is_no_curb():
  """The camera's road edge is matched with the curb (Place.curb), never with the line that steering treats as one."""
  path = right_turn()
  lat, lon = enu_to_latlon(path.xy[:, 0], path.xy[:, 1], 40.0, -80.0)
  n = len(lat)
  f = {'p': np.c_[lat, lon].tolist(), 'h': (90 - np.degrees(path.heading)).tolist(), 'c': path.curv.tolist(), 'e': [[-5.0, 2.0]] * n,
       'o': [None] * 30 + [-1.5] * (n - 30), 'ap': list(path.core), 'a': math.degrees(path.turned), 'n': 3, 'nh': 2, 'sd': 0.2}
  out = turns.parse([f], 40.0, -80.0)[0]
  assert np.allclose(out.edges[30:, 0], -1.5, atol=turns.EVEN_TOL + 1e-6)
  assert np.allclose(out.curbs[:, 0], -5.0, atol=turns.EVEN_TOL + 1e-6)
  assert np.allclose(out.curbs[:, 1], out.edges[:, 1])


def test_the_message_carries_it_whole():
  state = TurnState(-1.5, 0.4, 0.1, -5.0, 14.0, 0.2, 0.3, 3, 2, np.linspace(0, -0.1, len(AHEAD)))
  msg = custom.StarPilotLaneMapState.new_message()
  turns.fill(msg.init('turns', 1)[0], state)
  back = turns.read(msg.as_reader().turns[0])
  assert (back.passes, back.human) == (3, 2) and back.offset == pytest.approx(0.4) and back.heading_error == pytest.approx(0.1)
  assert np.allclose(back.curvature, state.curvature) and np.isnan(back.left).all()


def test_a_message_that_is_not_whole_is_refused():
  msg = custom.StarPilotLaneMapState.new_message()
  assert turns.read(msg.init('turns', 1)[0]) is None
  bad = TurnState(-1.5, math.nan, 0.1, -5.0, 14.0, 0.2, 0.3, 3, 2)
  turns.fill(msg.init('turns', 1)[0], bad)
  assert turns.read(msg.turns[0]) is None


def driven(wobble, n=90, k=0.013, size=0.03, length=12.0):
  """A bend driven with small corrections: `size` metres to and fro, every `length` metres."""
  s = np.arange(n) * 1.0
  curv = -k * np.clip((s - 15) / 15, 0, 1) * np.clip((75 - s) / 15, 0, 1)
  heading = np.r_[0.0, np.cumsum((curv[1:] + curv[:-1]) / 2)]
  mid = (heading[1:] + heading[:-1]) / 2
  xy = np.r_[[[0.0, 0.0]], np.cumsum(np.c_[np.cos(mid), np.sin(mid)], axis=0)]
  w, d = 2 * np.pi / length, wobble * size * np.sin(2 * np.pi * s / length)
  return TurnPath(xy + d[:, None] * np.c_[np.sin(heading), -np.cos(heading)], heading - wobble * size * w * np.cos(w * s),
                  curv + w * w * d, np.tile([-5.0, 2.0], (n, 1)) - d[:, None], (18, 72), -0.6, 2, 2, 0.2)


def test_small_corrections_are_taken_out_of_a_path():
  clean, rough = driven(0.0), driven(1.0)
  got, core = turns.even(rough), slice(18, 73)
  before, after = (np.abs(p.curv - clean.curv)[core].max() for p in (rough, got))
  assert before > 0.008 and after < 0.25 * before
  assert np.hypot(*(got.xy - rough.xy).T).max() <= turns.EVEN_TOL + 1e-9
  # what belongs together stays together: the path, its heading, its curvature, and the curbs, which do not move
  way = np.unwrap(np.arctan2(*np.diff(got.xy, axis=0).T[::-1]))
  assert way == pytest.approx((got.heading[1:] + got.heading[:-1]) / 2, abs=0.004)
  assert np.gradient(got.heading)[core] == pytest.approx(got.curv[core], abs=0.001)
  curbs = [p.xy + p.edges[:, 1:] * np.c_[np.sin(p.heading), -np.cos(p.heading)] for p in (got, rough)]
  assert np.hypot(*(curbs[0] - curbs[1]).T).max() < 0.05


def test_a_tight_turn_keeps_its_shape():
  path = right_turn()
  got = turns.even(path)
  assert np.hypot(*(got.xy - path.xy).T).max() <= turns.EVEN_TOL + 1e-9
  assert np.median(got.curv[IN + 4:IN + ARC - 4]) == pytest.approx(-1 / R, rel=0.05)
  assert got.heading[-1] - got.heading[0] == pytest.approx(path.heading[-1] - path.heading[0], abs=0.02)
