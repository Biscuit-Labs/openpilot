"""How many lanes apart two drives are: a miscounted lane change must not carry down the road."""
import numpy as np
import pytest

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
