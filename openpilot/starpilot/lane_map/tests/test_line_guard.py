import math
from types import SimpleNamespace

import numpy as np
import pytest

from openpilot.starpilot.lane_map import line_guard as lg
from openpilot.starpilot.lane_map.line_guard import LineGuard
from openpilot.starpilot.lane_map.localize import X_IDXS

V = 5.0
FAR = np.full(len(X_IDXS), 20.0)


def step(g, turned=0.0, left=-0.7, right=2.9, slope=0.0, planned=0.0, prob=0.9, std=0.1, edge=20.0, edge_std=1.0, **kw):
  lines = np.array([-FAR, left + slope * X_IDXS, right + 0 * X_IDXS, FAR])
  args = {'v': V, 'steering': True, 'driver': False, 'model': 0.0, **kw}
  return g.update(args.pop('model'), turned=turned, plan=(X_IDXS, np.full(len(X_IDXS), planned)), lines=lines, probs=np.array([0, prob, 0.9, 0]),
                  stds=np.array([1, std, 0.1, 1]), edges=np.array([-FAR, np.full(len(X_IDXS), edge)]), edge_stds=np.array([1, edge_std]), x=X_IDXS, **args)


def after_turn(way=1, **kw):
  """way 1 is a left turn of 90 degrees at R = 10 m, driven with no line in view."""
  g = LineGuard()
  for _ in range(int(math.pi / 2 * 10 / (V * lg.DT))):
    assert step(g, turned=way * V * lg.DT / 10, prob=0.0) == 0.0
  for _ in range(20):
    out = step(g, **kw)
  return out, g


@pytest.mark.parametrize('way', [1, -1])
def test_a_turn_ending_over_the_line_is_steered_right(way):
  out, _ = after_turn(way=way)
  assert 0.0 < out * V ** 2 <= lg.MAX_ACCEL


@pytest.mark.parametrize('kw', [{'left': -1.7}, {'prob': 0.3}, {'std': 0.5}, {'slope': 0.3}, {'left': 0.3}, {'driver': True}, {'steering': False},
                                {'v': 16.0}, {'model': math.nan}])
def test_when_it_does_nothing(kw):
  assert after_turn(**kw)[0] == 0.0


def test_only_after_a_turn():
  g = LineGuard()
  assert all(step(g) == 0.0 for _ in range(100))
  _, g = after_turn()
  for _ in range(int(lg.AFTER / (V * lg.DT)) + 130):
    out = step(g)
  assert out == 0.0


def test_the_right_side_limits_it():
  assert after_turn(right=lg.HALF_WIDTH + lg.RIGHT_CLEAR)[0] == pytest.approx(0.0, abs=1e-9)
  assert after_turn(edge=lg.HALF_WIDTH + lg.RIGHT_CLEAR, edge_std=0.1)[0] == pytest.approx(0.0, abs=1e-9)
  assert 0.0 < after_turn(right=lg.HALF_WIDTH + lg.RIGHT_CLEAR + 0.1)[0] < after_turn()[0]


def test_nothing_past_the_total():
  assert after_turn(model=lg.MAX_TOTAL / V ** 2)[0] == 0.0


def test_it_comes_and_goes_gradually():
  _, g = after_turn(left=-0.7)
  rate = lg.MAX_JERK / V ** 2 * lg.DT
  before = g.curvature
  step(g, prob=0.0)
  assert g.curvature == pytest.approx(max(before - 2 * rate, 0.0))
  g = after_turn(prob=0.0)[1]
  outs = [step(g) for _ in range(10)]
  assert outs[0] == outs[1] == 0.0 and max(np.diff([0.0, *outs])) <= rate + 1e-9


def test_each_line_has_its_own_certainty():
  """From the model's outputs: a sure left line counts though the outer lines, as mostly, are not sure."""
  n = len(X_IDXS)
  out = {'plan': np.zeros((1, n, 15)), 'lane_lines': np.zeros((1, 4, n, 2)), 'lane_lines_stds': np.full((1, 4, n, 2), 2.0),
         'lane_lines_prob': np.zeros((1, 8)), 'road_edges': np.zeros((1, 2, n, 2)), 'road_edges_stds': np.full((1, 2, n, 2), 2.0)}
  out['plan'][0, :, 0] = X_IDXS
  out['lane_lines'][0, :, :, 0] = np.array([-20.0, -0.7, 2.9, 20.0])[:, None]
  out['road_edges'][0, :, :, 0] = np.array([-20.0, 20.0])[:, None]
  out['lane_lines_prob'][0, 3] = 0.9
  sm = {'carState': SimpleNamespace(steeringPressed=False, yawRate=0.0), 'carControl': SimpleNamespace(latActive=True)}

  def drive():
    _, g = after_turn(prob=0.0)
    for _ in range(10):
      k = g.on_top_of(lambda k: 0.0, out, sm, lane_changing=False, v=V, previous=0.0)(0.0)
    return k
  assert drive() == 0.0
  out['lane_lines_stds'][0, 1] = 0.1
  assert drive() > 0.0
