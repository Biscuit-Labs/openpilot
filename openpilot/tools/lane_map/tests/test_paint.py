import numpy as np
import pytest

from openpilot.tools.lane_map import paint
from openpilot.tools.lane_map.paint import Arrow, KINDS, RES, find_arrows, rotation, templates, turn_lanes


def road(marks, rows=1500):
  """Dark, slightly uneven road with a line on each side, and arrows (row, column, kind) painted on it."""
  img = np.random.default_rng(0).normal(60.0, 2.0, (rows, int(2 * paint.HALF / RES)))
  img[:, [90, 134]] = 160.0
  shapes = templates(np.load(paint.ARROW_FILE).astype(float))
  for i, j, kind in marks:
    t = shapes[kind]
    img[i - 22:i + 23, j - 13:j + 14] += 80.0 * t / t.max()
  return np.repeat(img[..., None], 3, axis=2)


@pytest.mark.parametrize('kind', KINDS)
def test_an_arrow_is_found_where_it_is_and_which_way_it_points(kind):
  got = find_arrows(road([(700, 112, kind)]))
  assert [a.kind for a in got] == [kind]
  assert got[0].s == pytest.approx(700.5 * RES, abs=0.2) and got[0].y == pytest.approx(112.5 * RES - paint.HALF, abs=0.2)


def test_lines_alone_are_not_arrows():
  assert find_arrows(road([])) == []


def test_the_road_in_pieces_is_the_whole_road(monkeypatch):
  whole = road([(400, 112, 'left'), (1000, 150, 'right'), (1390, 112, 'left')], rows=3000).astype(np.float32)
  half = np.full(whole.shape[:2], 0.5, np.float32)
  far = int(paint.FAR / RES)
  parts = {0: (0, 1000 + far), 1: (1000, 1000 + far), 2: (2000, 1000)}           # each seen FAR past where the next begins
  monkeypatch.setattr(paint, 'segment_strip', lambda job: (parts[job[2]][0], whole[slice(parts[job[2]][0], sum(parts[job[2]]))] * 0.5,
                                                          half[:len(whole[slice(parts[job[2]][0], sum(parts[job[2]]))])]))

  class Pool:
    map = staticmethod(map)
  got = [a for s, e, first, color in paint.strips([f'qcamera_{n}.ts' for n in (2, 0, 1)], None, Pool) for a in find_arrows(color, first, (s, e))]
  assert [(a.kind, round(a.s / RES)) for a in got] == [(a.kind, round(a.s / RES)) for a in find_arrows(whole)] and len(got) == 3


@pytest.mark.parametrize('kind', KINDS)
def test_an_arrow_that_points_straight_on_too_is_told_apart(kind):
  img = road([])
  t = np.load(paint.THROUGH_FILE).astype(float)
  t = t[:, ::-1] if kind.endswith('right') else t
  if kind.startswith('oncoming'):
    img[700 - 52:700 + 23, 112 - 13:112 + 14] += (80.0 * t[::-1, ::-1] / t.max())[..., None]
  else:
    img[700 - 22:700 + 53, 112 - 13:112 + 14] += (80.0 * t / t.max())[..., None]
  assert [(a.kind, a.through) for a in find_arrows(img)] == [(kind, True)]
  assert not find_arrows(road([(700, 112, kind)]))[0].through


def lane(*marks, y=-3.2):
  return turn_lanes([Arrow(s, y, kind, 0.9) for s, kind in marks])


def test_arrows_in_a_row_are_one_lane():
  got = lane((10, 'left'), (30, 'left'), (55, 'left'))
  assert [(v.kind, v.s0, v.s1, v.arrows) for v in got] == [('left', 10, 55, 3)]
  assert len(lane((10, 'left'), (200, 'left'))) == 2


def test_left_arrows_both_ways_are_a_center_lane_and_two_pockets_are_not():
  assert [v.kind for v in lane((10, 'left'), (16, 'oncoming left'), (70, 'left'), (76, 'oncoming left'))] == ['center']
  assert [v.kind for v in lane((10, 'left'), (30, 'left'), (75, 'oncoming left'), (95, 'oncoming left'))] == ['left', 'oncoming left']


def test_lanes_side_by_side_stay_apart():
  got = turn_lanes([Arrow(10, -3.2, 'left', 0.9), Arrow(12, 3.2, 'right', 0.9), Arrow(11, -6.5, 'left', 0.9)])
  assert sorted((v.kind, v.y) for v in got) == [('left', -6.5), ('left', -3.2), ('right', 3.2)]


def test_a_camera_pitched_down_sees_the_horizon_higher():
  ahead = rotation(np.array([0.0, 0.05, 0.0])) @ np.array([1.0, 0.0, 0.0])
  assert ahead[2] < 0.0 and rotation(np.zeros(3)) == pytest.approx(np.eye(3))
