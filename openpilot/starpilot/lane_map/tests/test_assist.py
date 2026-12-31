from types import SimpleNamespace

import numpy as np

from openpilot.starpilot.lane_map.assist import FADE_IN, FADE_OUT, GATE_HOLD, MAP_STD, MapAssist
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


def frames(a, m, state, opts, seconds, start=NOW):
  """The outputs of `seconds` of the same frame at 20 Hz, the last one at start."""
  n = round(seconds * 20)
  return [a.lines(m, state, start - q * 50_000_000, start - q * 50_000_000, opts) for q in range(n, -1, -1)]


def settled(a, m, state, opts, start=NOW):
  return frames(a, m, state, opts, FADE_IN + 0.1, start)[-1]


def test_off_returns_the_model_untouched():
  out = model()
  assert MapAssist().lines(out, lane_map(), NOW, NOW, LaneMapSettings(shadow=True, overlay=True)) is out


def test_fills_a_missing_line_from_the_map():
  m = model(right=0.0, probs=(0.9, 0.9, 0.1, 0.1))
  a = MapAssist()
  out = settled(a, m, lane_map(right=1.75), FILL)
  assert a.state.used and a.state.filled == (False, True)
  assert np.allclose(out['lane_lines'][0, 2, :, 0], 1.75)
  assert np.allclose(out['lane_lines_stds'][0, 2, :, 0], MAP_STD)
  assert out['lane_lines_prob'][0, 5] == np.float32(0.8)
  # the model's own outputs are not touched
  assert np.all(m['lane_lines'][0, 2, :, 0] == 0.0) and m['lane_lines_prob'][0, 5] == np.float32(0.1)
  assert np.allclose(out['lane_lines'][0, 1, :, 0], -1.8)   # the seen line is kept with Fill alone


def test_fill_keeps_the_model_beyond_the_maps_reach():
  m = model(right=2.0, probs=(0.9, 0.9, 0.1, 0.1))
  out = settled(MapAssist(), m, lane_map(right=1.75, reach=20), FILL)
  assert np.allclose(out['lane_lines'][0, 2, :20, 0], 1.75)
  assert np.allclose(out['lane_lines'][0, 2, 20:, 0], 2.0)


def test_blends_seen_lines():
  a = MapAssist()
  out = settled(a, model(left=-1.8, right=1.8), lane_map(left=-1.6, right=2.0), BLEND)
  w = 0.5 * 0.8
  assert a.state.used and abs(a.state.blend_weight - w) < 1e-6
  assert np.allclose(out['lane_lines'][0, 1, :, 0], (1 - w) * -1.8 + w * -1.6, atol=1e-5)
  assert np.allclose(out['lane_lines'][0, 2, :, 0], (1 - w) * 1.8 + w * 2.0, atol=1e-5)


def test_blend_alone_does_not_fill():
  a = MapAssist()
  out = settled(a, model(right=0.0, probs=(0.9, 0.9, 0.1, 0.1)), lane_map(), BLEND)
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
  out = settled(a, m, lane_map(), FILL, after + int((FADE_IN + 0.2) * 1e9))
  assert a.state.used and np.allclose(out['lane_lines'][0, 2, :, 0], 1.8)


FULL = LaneMapSettings(fill_gaps=True, blend=True, blend_strength=1.0)


def left_at(out):
  return float(out['lane_lines'][0, 1, 5, 0])


def test_the_share_falls_as_the_map_leaves_the_camera():
  added = []
  for off in (0.1, 0.2, 0.3, 0.4, 0.49):
    a = MapAssist()
    added.append((left_at(settled(a, model(), lane_map(left=-1.8 + off, right=1.8 + off, confidence=1.0), FULL)) + 1.8, a.state.blend_weight))
  move, share = np.array(added).T
  assert np.allclose(share, [1.0, 1.0, 2 / 3, 1 / 3, 1 / 30], atol=0.01)
  assert move.max() < 0.21 and move[-1] < 0.03           # at the gate there is nothing left to let go of


def test_a_line_never_jumps_when_the_map_comes_or_goes():
  near, m = lane_map(left=-1.6, right=2.0, confidence=1.0), model()
  for gone in (lane_map(left=-0.8, right=2.8, confidence=1.0), lane_map(valid=False), lane_map(confidence=0.1), None):
    a = MapAssist()
    ys = [-1.8] + [left_at(o) for o in frames(a, m, near, FULL, 1.5)]
    assert abs(ys[-1] + 1.6) < 1e-5
    ys += [left_at(o) for o in frames(a, m, gone, FULL, 0.95, NOW + 1_000_000_000)]
    assert abs(ys[-1] + 1.8) < 1e-5 and not a.state.used
    assert np.abs(np.diff(ys)).max() < 0.2 * 0.05 / FADE_OUT + 1e-5


def test_a_filled_line_loses_its_certainty_gradually():
  m, a = model(right=0.0, probs=(0.9, 0.9, 0.1, 0.1)), MapAssist()
  frames(a, m, lane_map(), FULL, 1.5)
  p = [float(o['lane_lines_prob'][0, 5]) for o in frames(a, m, None, FULL, 0.95, NOW + 1_000_000_000)]
  assert np.abs(np.diff([0.8] + p)).max() < 0.08 and abs(p[-1] - 0.1) < 1e-6


def test_a_gap_in_time_or_the_option_going_off_starts_over():
  m, a = model(), MapAssist()
  near = lane_map(left=-1.6, right=2.0, confidence=1.0)
  frames(a, m, near, FULL, 1.5)
  assert a.lines(m, near, NOW + int(2e9), NOW + int(2e9), FULL) is m
  frames(a, m, near, FULL, 1.5, NOW + int(5e9))
  assert a.lines(m, near, NOW + int(5.05e9), NOW + int(5.05e9), LaneMapSettings()) is m and not a.share.any()
