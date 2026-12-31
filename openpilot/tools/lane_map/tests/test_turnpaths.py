import json
import math

import numpy as np
import pytest

from openpilot.starpilot.lane_map import turns
from openpilot.starpilot.lane_map.extract import MV_X
from openpilot.starpilot.lane_map.geometry import LEVER, consensus
from openpilot.tools.lane_map import turnpaths
from openpilot.tools.lane_map.export import split_by_tile
from openpilot.tools.lane_map.merge import Drive

R, IN, OUT, V = 12.0, 60.0, 60.0, 5.0
CURB = 2.0            # m right of the centered path


def right_turn(shift=0.0, human=True, tight=0.0, name='d') -> Drive:
  """A drive north, 90 degrees right at radius R and on east, its rear axle `shift` right of the path the others take and
  `tight` more of it in the turn (negative: wide)."""
  arc = R * math.pi / 2
  s = np.arange(0.0, IN + arc + OUT, V / 20)
  h = math.pi / 2 - np.clip((s - IN) / R, 0.0, math.pi / 2)
  mid = (h[1:] + h[:-1]) / 2
  path = np.r_[[[0.0, 0.0]], np.cumsum(np.c_[np.cos(mid), np.sin(mid)] * V / 20, axis=0)]
  off = shift + tight * np.exp(-((s - IN - arc / 2) / 8.0) ** 2)
  axle = path + off[:, None] * np.c_[np.sin(h), -np.cos(h)]
  step = np.gradient(axle, axis=0)
  psi = np.unwrap(np.arctan2(step[:, 1], step[:, 0]))
  n = len(s)
  t = np.arange(n) / 20
  edges = np.full((n, 2, len(MV_X)), np.nan)
  edges[:, 0, 0], edges[:, 1, 0] = -6.0 - off, CURB - off      # at the device; further on they bend away unseen
  d = {'mv_t': t, 'cs_t': t, 'cs_v': np.full(n, V), 'mv_x': np.array(MV_X), 'mv_edges': edges, 'mv_edge_stds': np.full((n, 2), 0.2),
       'cs_lat_active': np.full(n, 0.0 if human else 1.0), 'cs_steer_pressed': np.zeros(n)}
  return Drive(name, 32617, axle + LEVER * np.c_[np.cos(psi), np.sin(psi)], psi, np.r_[0.0, np.cumsum(np.hypot(*np.diff(axle, axis=0).T))], np.ones(n, bool), d)


def test_one_turn_from_every_pass():
  t, = turnpaths.build([right_turn(-0.2), right_turn(0.0), right_turn(0.2)])
  assert (t.n, t.human) == (3, 3)
  assert math.degrees(t.turned) == pytest.approx(-90, abs=6)
  inner = t.curv[t.core[0] + 4:t.core[1] - 4]
  assert np.allclose(inner, -1 / R, rtol=0.08)                            # as tight as it was driven
  middle = t.xy[(t.core[0] + t.core[1]) // 2]
  assert np.hypot(*(middle - [R, IN])) == pytest.approx(R, abs=0.15)      # and the rear axle's path, not the device's
  assert t.spread < 0.35


def backing(at, length=4.0) -> Drive:
  """right_turn, but `at` metres in the car goes back `length` and forward again, pointing the same way throughout."""
  d = right_turn()
  i = int(np.argmin(np.abs(d.s - at)))
  back = np.interp(d.s, [at, at + length, at + 2 * length], [0.0, 2 * length, 2 * length])
  d.xy = d.xy - back[:, None] * np.c_[np.cos(d.psi[i]), np.sin(d.psi[i])]
  return d


def test_backing_up_is_not_part_of_a_turn():
  assert not turnpaths.find(backing(IN + 5.0))                            # in the turn: no pass at all
  p, = turnpaths.find(backing(IN - 20.0))                                 # before it: the lead-in begins after it
  step = np.diff(p.xy, axis=0)
  assert (np.sum(step * np.c_[np.cos(p.psi[:-1]), np.sin(p.psi[:-1])], axis=1) > 0).all()
  assert p.core[0] * turnpaths.GRID < 20.0


def test_the_cars_own_wide_passes_do_not_outvote_the_driver():
  wide = [right_turn(human=False, tight=-1.0) for _ in range(3)]
  t, = turnpaths.build([*wide, right_turn(), right_turn(0.1)])
  assert t.human == 2
  middle = t.xy[(t.core[0] + t.core[1]) // 2]
  assert np.hypot(*(middle - [R, IN])) == pytest.approx(R, abs=0.4)


def test_who_steered_is_unknown_in_older_extracts():
  d = right_turn()
  del d.d['cs_lat_active'], d.d['cs_steer_pressed']
  t, = turnpaths.build([d])
  assert (t.n, t.human) == (1, 0)


def test_another_lane_is_another_turn():
  assert len(turnpaths.build([right_turn(), right_turn(-3.5)])) == 2


def test_curbs_are_measured_from_the_path():
  t, = turnpaths.build([right_turn(-0.2), right_turn(0.2)])
  assert np.nanmedian(t.edges[:t.core[0], 1]) == pytest.approx(CURB, abs=0.15)
  assert np.nanmedian(t.edges[:t.core[0], 0]) == pytest.approx(-6.0, abs=0.15)


def test_the_curb_of_the_road_being_left_does_not_cross_the_turn():
  d = right_turn()
  before = np.sin(d.psi) > 0.9                     # still on the first road: its curb, drawn 10 m on across the corner
  d.d['mv_edges'][before, 1, 1] = ((CURB - d.xy[:, 0] - 10.0 * np.cos(d.psi)) / np.sin(np.maximum(d.psi, 0.2)))[before]
  d.d['mv_edges'][(np.sin(d.psi) < 0.999) & (np.cos(d.psi) < 0.99), 1, 0] = np.nan       # and none seen beside the car in the turn
  t, = turnpaths.build([d])
  curb = t.edges[:, 1]
  assert np.nanmin(curb) > CURB - 0.3
  assert np.isfinite(curb[5:t.core[0] - 2]).all() and np.isfinite(curb[t.core[1] + 6:-3]).all()     # the real ones stay


def test_only_the_slope_to_what_is_driven_over_goes():
  nan = np.nan
  dist = np.array([2.0, 2.0, 1.6, 1.2, 0.6, -0.4, nan, nan, 0.5, 1.4, 1.8, 1.8, 0.9, 0.9, 1.8])
  assert turnpaths.drop_driven_over(dist).tolist() == pytest.approx(
    [2.0, nan, nan, nan, nan, nan, nan, nan, nan, nan, nan, 1.8, 0.9, 0.9, 1.8], nan_ok=True)


LINE = 1.7            # m left of the path on the way out


def oncoming_drive(line=True, y=IN + R + 3.6) -> Drive:
  """A drive west, toward the turn's exit, in the lane left of it. It sees the line between the two on its left."""
  x = np.arange(120.0, -60.0, -0.4)
  n = len(x)
  t = np.arange(n) / 20
  lanes = np.full((n, 4, len(MV_X)), np.nan)
  lanes[:, 1, :2] = -(y - (IN + R + LINE))
  probs = np.zeros((n, 4))
  probs[:, 1] = 0.9 if line else 0.1
  d = {'mv_t': t, 'cs_t': t, 'cs_v': np.full(n, 8.0), 'mv_x': np.array(MV_X), 'mv_lanes': lanes, 'mv_lane_probs': probs,
       'mv_lane_stds': np.full((n, 4), 0.1), 'mv_edges': np.full((n, 2, len(MV_X)), np.nan), 'mv_edge_stds': np.full((n, 2), 1.0)}
  return Drive('o', 32617, np.c_[x, np.full(n, y)], np.full(n, math.pi), 120.0 - x, np.ones(n, bool), d)


def test_the_oncoming_lane_is_known_on_the_way_out_only():
  t, = turnpaths.build([right_turn(), right_turn(), oncoming_drive()])
  assert np.isnan(t.oncoming[:(t.core[0] + t.core[1]) // 2]).all()
  assert np.nanmedian(t.oncoming) == pytest.approx(-LINE, abs=0.1) and np.isfinite(t.oncoming[t.core[1] + 2:]).all()


@pytest.mark.parametrize('other', [[], [oncoming_drive(line=False)]])
def test_no_oncoming_lane_without_a_car_in_it_and_a_line(other):
  t, = turnpaths.build([right_turn(), *other])
  assert np.isnan(t.oncoming).all()
  assert 'o' not in turnpaths.features([t], lambda e, n: (n / 1e6, e / 1e6))[0]


def test_a_path_too_near_the_line_is_moved_to_its_own_side():
  near = right_turn(-0.9)                                    # 0.8 m from the line: the body is over it
  plain, = turnpaths.build([near])
  t, = turnpaths.build([near, oncoming_drive()])
  assert np.nanmax(t.oncoming[t.core[1] + 6:]) == pytest.approx(-turnpaths.KEEP_CLEAR, abs=0.1)
  assert np.allclose(t.xy[:t.core[0]], plain.xy[:t.core[0]], atol=0.02)      # the way in is as driven
  assert np.abs(np.diff(t.heading - plain.heading)).max() < 0.05


def test_it_is_not_moved_into_the_right_curb():
  near = right_turn(-0.9)
  near.d['mv_edges'][:, 1, 0] = 1.3
  t, = turnpaths.build([near, oncoming_drive()])
  assert np.nanmin(t.edges[t.core[1] + 6:, 1]) > turnpaths.CURB_CLEAR - 0.1


def test_the_car_reads_the_oncoming_line_as_its_left_limit():
  t, = turnpaths.build([right_turn(), right_turn(), oncoming_drive()])
  feature, = turnpaths.features([t], lambda e, n: (40.0 + n / 111320.0, -80.0 + e / (111320.0 * math.cos(math.radians(40.0)))))
  feature = json.loads(json.dumps(feature))
  back, = turns.parse([feature], 40.0, -80.0)
  assert back.edges[-3, 0] == pytest.approx(-LINE, abs=0.1)
  assert back.edges[5, 0] == pytest.approx(-6.0, abs=0.15)          # the curb, on the way in
  before, = turns.parse([{k: v for k, v in feature.items() if k != 'o'}], 40.0, -80.0)      # a map from before
  assert before.edges[5, 0] == back.edges[5, 0]


def test_a_turn_goes_whole_into_one_tile_and_reads_back(monkeypatch):
  monkeypatch.setattr('openpilot.starpilot.lane_map.turns.even', lambda t: t)       # what is written is what is read
  path = turnpaths.build([right_turn(), right_turn(0.1)])
  feature, = turnpaths.features(path, lambda e, n: (n / 1e3 / 1.11, e / 1e3 / 1.11))       # big enough to cross tiles
  tiles = split_by_tile([feature])
  assert [len(f) for f in tiles.values()] == [1] and len(next(iter(tiles.values()))[0]['p']) == len(path[0].xy)
  real, = turnpaths.features(path, lambda e, n: (40.0 + n / 111320.0, -80.0 + e / (111320.0 * math.cos(math.radians(40.0)))))
  back, = turns.parse(json.loads(json.dumps([real])), 40.0, -80.0)
  assert (back.passes, back.human) == (2, 2)
  assert np.allclose(back.xy, path[0].xy, atol=0.3) and np.allclose(back.heading, path[0].heading, atol=1e-3)


def test_a_drive_half_a_metre_off_does_not_pull_the_line():
  lat = np.array([0.0, 0.05, -0.05, 0.6])
  w = consensus(np.zeros(4, int), np.arange(4), lat, np.ones(4))
  assert w[:3].tolist() == [1.0, 1.0, 1.0] and w[3] < 0.3
  assert (consensus(np.zeros(2, int), np.arange(2), lat[[0, 3]], np.ones(2)) == 1.0).all()   # of two, neither is known wrong
