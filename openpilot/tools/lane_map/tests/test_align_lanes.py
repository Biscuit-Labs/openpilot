"""How many lanes apart two drives are: a miscounted lane change must not carry down the road, and between two lanes none is.
And the center line, which ties the two directions of a road."""
import numpy as np
import pytest

from openpilot.tools.lane_map import align
from openpilot.tools.lane_map.align import MAX_LATERAL_RATE, STREET_RATE, parallel_roads, stretches
from openpilot.tools.lane_map.lanes import lane_changes, observe
from openpilot.tools.lane_map.odometry import Trajectory

W, V, DT = 3.6, 20.0, 0.05


def road(center, seen=None):
  """A straight drive east whose model has the ego lane's center `center` (m, right-positive) at each frame."""
  n = len(center)
  t = np.arange(n) * DT
  tr = Trajectory(t, V * t, np.zeros(n), np.zeros(n), np.full(n, V), V * t, np.zeros(n), 32617, 0.5, 0.0, 0.0, 0.0, 1.0, 1.0, np.zeros(n, bool))
  xs = np.array([0.0, 5.0, 10.0, 20.0])
  lines = np.repeat((np.asarray(center)[:, None] + W * np.array([-1.5, -0.5, 0.5, 1.5]))[:, :, None], len(xs), axis=2)
  probs = np.full((n, 4), 0.9)
  if seen is not None:
    probs[~seen] = 0.1
  return {'mv_t': t, 'mv_x': xs, 'mv_lanes': lines, 'mv_edges': np.zeros((n, 2, len(xs))), 'mv_lane_probs': probs,
          'mv_edge_stds': np.full((n, 2), 0.3)}, tr


def test_lines_that_jump_a_lane_are_a_lane_change():
  """The model takes up the next pair of lines from one frame to the next, sure of them all along."""
  o = observe(*road(np.r_[np.zeros(200), np.full(200, W)]))
  assert [n for _, n in lane_changes(o)] == [1]


@pytest.mark.parametrize('gap_m, joined', [(60.0, True), (300.0, False)])
def test_only_short_gaps_are_bridged(gap_m, joined):
  k = round(gap_m / V / DT)
  seen = np.r_[np.ones(200, bool), np.zeros(k, bool), np.ones(200, bool)]
  o = observe(*road(np.r_[np.zeros(200 + k), np.full(200, W)], seen))
  assert (o.group[-1] == o.group[0]) == joined
  if joined:
    assert o.lane_rel[-1] - o.lane_rel[0] == 1


def test_stretches_split_where_the_edges_do():
  s = np.arange(0.0, 1500.0, 10.0)
  rng = np.random.default_rng(0)
  x = (np.where(s < 900, 0.0, -1.0)[:, None] + rng.normal(0, 0.15, (len(s), 2)))
  parts = stretches(s, x)
  assert len(parts) == 2 and abs(s[parts[1][0]] - 900) <= 20
  assert sorted(np.concatenate(parts)) == list(range(len(s)))


def test_stretches_ignore_a_parked_car_and_unseen_edges():
  s = np.arange(0.0, 1000.0, 10.0)
  x = np.zeros((len(s), 2))
  x[40:44, 1] = -1.0                       # one edge a lane in for 40 m
  x[60:80] = np.nan
  assert len(stretches(s, x)) == 1
  assert len(stretches(s, np.full((len(s), 2), np.nan))) == 1


def test_a_drifting_track_is_not_a_ramp():
  s = np.arange(0.0, 600.0, 10.0)
  assert parallel_roads(s, 0.015 * s).all()                               # position error: seen on one and the same road
  assert not parallel_roads(s, 0.025 * s).any()
  assert parallel_roads(s, 0.025 * s, rate=STREET_RATE).all() and MAX_LATERAL_RATE < 0.025 < STREET_RATE


def on_road(lines, edges, y, off, west=False, n=1000):
  """A drive along y (m north) of a straight road with lines and edges at these norths, which GPS has `off` m to the car's right. An edge
  of None is not seen."""
  way = -1.0 if west else 1.0
  t = np.arange(n) * DT
  x, psi = V * t, np.full(n, np.pi if west else 0.0)
  tr = Trajectory(t, x[::-1] if west else x, np.full(n, y - way * off), psi, np.full(n, V), V * t, np.zeros(n), 32617, 0.5, 0.0, 0.0, 0.0, 1.0,
                  1.0, np.zeros(n, bool))
  across = sorted(way * (y - line) for line in lines)
  row = ([np.nan] * 2 + [a for a in across if a < 0])[-2:] + ([a for a in across if a > 0] + [np.nan] * 2)[:2]
  sides = [np.nan if e is None else way * (y - e) for e in (edges[::-1] if west else edges)]
  xs = np.array([0.0, 5.0, 10.0, 20.0])
  d = {'mv_t': t, 'mv_x': xs, 'mv_lanes': np.tile(np.array(row)[None, :, None], (n, 1, 4)), 'mv_edges': np.tile(np.array(sides)[None, :, None], (n, 1, 4)),
       'mv_lane_probs': np.tile(np.where(np.isfinite(row), 0.9, 0.0), (n, 1)), 'mv_edge_stds': np.tile(np.where(np.isfinite(sides), 0.3, 9.0), (n, 1)),
       'gps_t': np.zeros(0)}
  return align.Drive('west' if west else 'east', '', observe(d, tr), align.road_profiles(d, tr), np.zeros((0, 2)))


def north_of_truth(drives, y):
  """Where the alignment has each drive, m north of where it was, halfway down the road."""
  state = {}
  for it in range(align.ITERATIONS):
    m, _, pairs, _ = align.measure(drives, None, aligned=it > 0, state=state)
    align.solve(drives, m)
  mid = V * DT * 500
  got = [float(np.interp(mid, d.obs.s, d.obs.car_xy[:, 1]) + d.offset(np.array([mid]))[0, 1] - at) for d, at in zip(drives, y, strict=True)]
  return got, m, [gp for p in pairs for gp in p.groups.values()]


HIGHWAY = [-7.2, -3.6, 0.0, 3.6, 7.2, 10.8]


@pytest.mark.parametrize('off', [1.4, 1.7, -1.6])
def test_a_drive_half_a_lane_off_by_gps_gets_onto_the_lines(off):
  """No edge in sight to say how many lanes apart they are: any whole number is better than none."""
  got, _, groups = north_of_truth([on_road(HIGHWAY, (None, None), 1.8, 0.0), on_road(HIGHWAY, (None, None), 1.8, off)], (1.8, 1.8))
  assert got[1] - got[0] == pytest.approx(0.0, abs=0.1) and [gp.k for gp in groups] == [0]


def test_what_the_edges_say_goes_before_the_nearest_lane():
  got, _, groups = north_of_truth([on_road(HIGHWAY, (12.0, -8.0), 1.8, 0.0), on_road(HIGHWAY, (12.0, -8.0), 1.8, 2.4)], (1.8, 1.8))
  assert got[1] - got[0] == pytest.approx(0.0, abs=0.1) and groups[0].how == 'edges'


@pytest.mark.parametrize('off', [0.0, 0.4, 0.9])
def test_the_center_line_ties_the_two_directions(off):
  lines, edges = [3.6, 0.0, -3.6], (5.0, -5.0)
  got, m, _ = north_of_truth([on_road(lines, edges, -1.8, off), on_road(lines, edges, 1.8, off, west=True)], (-1.8, 1.8))
  assert 'center' in m.kind and got == pytest.approx([0.0, 0.0], abs=0.1)


def test_past_a_median_there_is_no_center_line():
  """Each side's left line is its own there, and the road ends soon after it."""
  a, b = on_road([0.0, -3.6], (0.5, -5.0), -1.8, 0.4), on_road([2.0, 5.6], (6.5, 1.5), 3.8, 0.4, west=True)
  got, m, _ = north_of_truth([a, b], (-1.8, 3.8))
  assert 'center' not in m.kind and got == pytest.approx([-0.4, 0.4], abs=0.05)
