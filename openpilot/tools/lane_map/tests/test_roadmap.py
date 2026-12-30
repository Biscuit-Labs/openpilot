import numpy as np
import pytest

from openpilot.tools.lane_map import align, mapmatch, merge, roadmap
from openpilot.tools.lane_map.export import split_by_tile
from openpilot.tools.lane_map.lanes import observe
from openpilot.tools.lane_map.odometry import Trajectory
from openpilot.tools.lane_map.tests.test_merge import EAST_LINES, EDGES, LENGTH, SPEED, drive, drives

GRADE = 0.03


def east_road(rs):
  return next(r for r in rs if np.cos(r.heading[0]) > 0.9)


@pytest.fixture(scope='module')
def roads():
  ds = drives()
  for d in ds:
    d.slope = np.full(len(d.s), -GRADE if np.cos(d.psi[0]) < 0 else GRADE)  # uphill eastbound
  return [roadmap.build(f) for f in merge.fuse(ds)]


def test_road_attributes_of_a_straight_carriageway(roads):
  assert len(roads) == 2
  r = east_road(roads)
  mid = slice(len(r.st) // 4, 3 * len(r.st) // 4)
  assert np.allclose(r.heading[mid], 0.0, atol=1e-3)                 # east
  assert np.abs(r.curv[mid]).max() < 1e-4
  assert np.allclose(r.grade[mid], GRADE, atol=1e-3)
  assert (r.lanes[mid] == 2).all()                                  # three lines, two lanes
  assert np.allclose(r.widths()[mid, :2], 3.6, atol=0.05)
  # the axis is on the road, between the edges, and the lines and edges sit where they are (north = left)
  axis_north = r.xy[mid, 1]
  assert (axis_north < EDGES['east'][0]).all() and (axis_north > EDGES['east'][1]).all()
  lines_north = axis_north[:, None] - r.line_y[mid, :3]
  assert np.allclose(np.sort(lines_north, 1), np.sort(EAST_LINES), atol=0.1)
  assert np.allclose(axis_north - r.edge_y[mid, 0], EDGES['east'][0], atol=0.1)
  west = next(x for x in roads if x is not r)
  assert np.allclose(west.grade[len(west.st) // 2], -GRADE, atol=1e-3)  # downhill the other way


def test_the_axis_ignores_the_reference_drives_lane_change():
  # the longest drive (the reference) changes lane halfway; the road is still straight
  a = drive('a', -1.8)
  b = drive('b', -5.4)
  lane_y = -1.8 - 3.6 * np.clip((a.s - 450.0) / 100.0, 0.0, 1.0)  # one lane right over 100 m
  for y in np.unique(lane_y):
    k = np.flatnonzero(lane_y == y)
    at = drive('tmp', float(y))
    a.xy[k], a.d['mv_lanes'][k], a.d['mv_edges'][k] = at.xy[k], at.d['mv_lanes'][k], at.d['mv_edges'][k]
  a.psi = np.arctan(np.gradient(lane_y, a.s))                      # the car yaws right through it
  a.s = a.s * 1.01                                                  # longest, so it is the reference
  r = east_road([roadmap.build(f) for f in merge.fuse([a, b])])
  inner = slice(10, len(r.st) - 10)
  assert np.abs(r.curv[inner]).max() < 2e-4                         # the lane change is not a curve
  assert np.ptp(r.xy[inner, 1]) < 0.5


def test_road_features_are_cut_with_their_points(roads):
  fs = roadmap.features(roads, lambda e, n: (n / 1e5, e / 1e5))     # ~1 m per 1e-5 degree: one road crosses tiles
  assert {f['k'] for f in fs} == {'road'}
  tiles = split_by_tile(fs)
  assert len(tiles) >= 2
  for pieces in tiles.values():
    for f in pieces:
      for k in roadmap.PER_POINT:
        assert len(f[k]) == len(f['p'])
  f = fs[0]
  assert f['nl'][len(f['nl']) // 2] in (1, 2)
  assert all(len(w) == len(y) - 1 for w, y in zip(f['w'], f['y'], strict=True) if f['nl'] and len(y) == 3)


def test_roads_save_and_load(roads, tmp_path):
  roadmap.save(tmp_path / 'roads.npz', roads, 32617)
  back, epsg = roadmap.load(tmp_path / 'roads.npz')
  assert epsg == 32617 and len(back) == len(roads)
  for a, b in zip(roads, back, strict=True):
    assert np.allclose(a.xy, b.xy) and np.array_equal(a.lanes, b.lanes)
    assert np.allclose(a.ref.at(a.st)[0], b.ref.at(b.st)[0])


def new_drive(lane_y: float, gps_north: float, only_its_lane: bool = False) -> align.Drive:
  """An eastbound drive in the lane centered at lane_y, placed gps_north metres too far north by its GPS. only_its_lane: it sees the two
  lines of that, and no more."""
  m = drive('new', lane_y)
  n = len(m.s)
  if only_its_lane:
    m.d['mv_lane_probs'][:, [0, 3]] = 0.0
    m.d['mv_edge_stds'][:] = 5.0
  t = np.arange(n) / 20.0
  d = {**m.d, 'mv_t': t, 'dm_t': t, 'dm_pitch': np.zeros(n), 'cs_t': t, 'cs_a': 0.1 * np.sin(t),
       'gps_t': t, 'gps_alt': np.zeros(n)}
  tn = t[::2]
  sn = tn * SPEED
  tr = Trajectory(tn, sn, np.full(len(tn), lane_y + gps_north), np.zeros(len(tn)), np.full(len(tn), SPEED), sn,
                  np.zeros(len(tn)), 32617, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, np.zeros(len(tn), bool))
  return align.Drive('new', '', observe(d, tr), align.road_profiles(d, tr), np.zeros((0, 2)))


@pytest.mark.parametrize('gps_north', [1.4, -4.0])
def test_a_new_drive_is_matched_to_the_maps_lines(roads, gps_north):
  D = new_drive(-5.4, gps_north)
  m, stats = mapmatch.match(D, roads)
  inner = (D.knots > 100) & (D.knots < LENGTH - 100)
  assert np.allclose(D.dxy[inner, 1], -gps_north, atol=0.1)          # more than a lane off: the edges decide
  assert np.abs(D.dxy[inner, 0]).max() < 0.5                         # nothing to tell along a straight flat road
  assert stats.get('ambiguous', 0) == 0


@pytest.mark.parametrize('gps_north', [1.4, -1.4])
def test_a_drive_whose_lines_fit_two_lanes_goes_to_the_nearer(roads, gps_north):
  D = new_drive(-5.4, gps_north, only_its_lane=True)
  mapmatch.match(D, roads)
  inner = (D.knots > 100) & (D.knots < LENGTH - 100)
  assert np.allclose(D.dxy[inner, 1], -gps_north, atol=0.1)


def test_the_likeliest_shift_is_the_one_its_neighbors_have():
  shifts = np.arange(-8.0, 8.0, 0.05)
  cost = 1.0 - np.cos(2 * np.pi * shifts / 3.6)                      # as good in every lane
  assert mapmatch.likeliest(cost, shifts, 40, [(0.0, 1.5)]) == pytest.approx(0.0, abs=0.06)
  assert mapmatch.likeliest(cost, shifts, 40, [(3.1, 0.6), (4.0, 1.0)]) == pytest.approx(3.6, abs=0.06)
  assert mapmatch.likeliest(cost + 3.0, shifts, 40, [(0.0, 1.5)]) is None                     # nothing of the map's fits


def test_a_drive_off_the_map_gets_no_measurements(roads):
  D = new_drive(-5.4, 0.0)
  D.obs.car_xy[:, 1] += 500.0
  D.prof['xy'][:, 1] += 500.0
  m, _ = mapmatch.match(D, roads)
  assert not m.value and np.allclose(D.dxy, 0.0)


def test_an_edge_only_one_of_many_drives_saw_is_not_the_roads():
  ds = [drive(f'd{i}', -1.8) for i in range(6)]
  one = ds[0]
  k = np.flatnonzero((one.s > 300.0) & (one.s < 500.0))
  one.d['mv_edges'][k, 0] -= 8.0                                     # a far verge taken for the left edge
  r = east_road([roadmap.build(f) for f in merge.fuse(ds)])
  mid = slice(len(r.st) // 4, 3 * len(r.st) // 4)
  assert np.allclose(r.xy[mid, 1] - r.edge_y[mid, 0], EDGES['east'][0], atol=0.4)
