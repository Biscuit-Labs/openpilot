from types import SimpleNamespace

import numpy as np

from openpilot.starpilot.lane_map.assist import GATE_HOLD, MAP_STD, MapAssist
from openpilot.starpilot.lane_map.localize import VERSION, X_IDXS
from openpilot.starpilot.lane_map.settings import LaneMapSettings

N = len(X_IDXS)
NOW = 10_000_000_000
FILL = LaneMapSettings(fill_gaps=True)
BLEND = LaneMapSettings(blend=True, blend_strength=0.5)


def model(left=-1.8, right=1.8, probs=(0.9, 0.9, 0.9, 0.9), std=0.1):
  lines = np.zeros((1, 4, N, 2), dtype=np.float32)
  for i, y in enumerate((-5.4, left, right, 5.4)):
    lines[0, i, :, 0] = y
  p = np.zeros((1, 8), dtype=np.float32)
  p[0, 1::2] = probs
  p[0, 0::2] = 1 - np.asarray(probs)
  stds = np.full((1, 4, N, 2), std, dtype=np.float32)
  return {'lane_lines': lines, 'lane_lines_stds': stds, 'lane_lines_prob': p, 'plan': np.zeros((1, 33, 15))}


def lane_map(left=-1.8, right=1.8, valid=True, confidence=0.8, version=VERSION, reach=N):
  def line(y):
    ys = np.full(N, np.nan)
    ys[:reach] = y
    return SimpleNamespace(y=list(ys), valid=True)
  return SimpleNamespace(version=version, valid=valid, status='matched' if valid else 'ambiguous', confidence=confidence,
                         laneLines=[line(-5.4), line(left), line(right), line(5.4)])


def test_off_returns_the_model_untouched():
  out = model()
  assert MapAssist().lines(out, lane_map(), NOW, NOW, LaneMapSettings(shadow=True, overlay=True)) is out


def test_fills_a_missing_line_from_the_map():
  m = model(right=0.0, probs=(0.9, 0.9, 0.1, 0.1))
  a = MapAssist()
  out = a.lines(m, lane_map(right=1.75), NOW - 50_000_000, NOW, FILL)
  assert a.state.used and a.state.filled == (False, True)
  assert np.allclose(out['lane_lines'][0, 2, :, 0], 1.75)
  assert np.allclose(out['lane_lines_stds'][0, 2, :, 0], MAP_STD)
  assert out['lane_lines_prob'][0, 5] == np.float32(0.8)
  # the model's own outputs are not touched
  assert np.all(m['lane_lines'][0, 2, :, 0] == 0.0) and m['lane_lines_prob'][0, 5] == np.float32(0.1)
  assert np.allclose(out['lane_lines'][0, 1, :, 0], -1.8)   # the seen line is kept with Fill alone


def test_fill_keeps_the_model_beyond_the_maps_reach():
  m = model(right=2.0, probs=(0.9, 0.9, 0.1, 0.1))
  out = MapAssist().lines(m, lane_map(right=1.75, reach=20), NOW, NOW, FILL)
  assert np.allclose(out['lane_lines'][0, 2, :20, 0], 1.75)
  assert np.allclose(out['lane_lines'][0, 2, 20:, 0], 2.0)


def test_blends_seen_lines():
  a = MapAssist()
  out = a.lines(model(left=-1.8, right=1.8), lane_map(left=-1.6, right=2.0), NOW, NOW, BLEND)
  w = 0.5 * 0.8
  assert a.state.used and a.state.blend_weight == w
  assert np.allclose(out['lane_lines'][0, 1, :, 0], (1 - w) * -1.8 + w * -1.6, atol=1e-5)
  assert np.allclose(out['lane_lines'][0, 2, :, 0], (1 - w) * 1.8 + w * 2.0, atol=1e-5)


def test_blend_alone_does_not_fill():
  a = MapAssist()
  out = a.lines(model(right=0.0, probs=(0.9, 0.9, 0.1, 0.1)), lane_map(), NOW, NOW, BLEND)
  assert np.all(out['lane_lines'][0, 2, :, 0] == 0.0) and a.state.filled == (False, False)


def test_refuses_stale_invalid_unconfident_or_other_version():
  m = model(right=0.0, probs=(0.9, 0.9, 0.1, 0.1))
  for kwargs, mono, reason in (({}, NOW - 400_000_000, 'stale'), ({'valid': False}, NOW, 'ambiguous'),
                               ({'confidence': 0.1}, NOW, 'low confidence'), ({'version': VERSION + 1}, NOW, 'version'),
                               ({}, 0, 'no map state')):
    a = MapAssist()
    assert a.lines(m, lane_map(**kwargs), mono, NOW, FILL) is m
    assert not a.state.used and a.state.reason == reason
  a = MapAssist()
  assert a.lines(m, None, 0, NOW, FILL) is m and a.state.reason == 'no map state'


def test_disagreeing_with_a_clear_line_drops_the_map_for_a_while():
  a = MapAssist()
  m = model(right=0.0, probs=(0.9, 0.9, 0.1, 0.1))
  # the model clearly sees its left line 0.8 m from where the map has it
  assert a.lines(m, lane_map(left=-2.6, right=1.8), NOW, NOW, FILL) is m and a.state.reason == 'disagrees'
  later = NOW + int(1e9)
  assert a.lines(m, lane_map(), later, later, FILL) is m and a.state.reason == 'disagrees'
  after = NOW + int((GATE_HOLD + 0.1) * 1e9)
  out = a.lines(m, lane_map(), after, after, FILL)
  assert a.state.used and np.allclose(out['lane_lines'][0, 2, :, 0], 1.8)
