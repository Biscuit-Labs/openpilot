import math

import numpy as np

from openpilot.tools.lane_map import turnlanes
from openpilot.tools.lane_map.export import split_by_tile, tile_key
from openpilot.tools.lane_map.turnlanes import Seen, lanes, merged

NORTH = math.pi / 2


def seen(*arrows, psi=NORTH, dx=0.0):
  """Arrows (m north, m east, kind, score) as one drive placed them."""
  return Seen(np.array([(e + dx, n) for n, e, *_ in arrows], dtype=float).reshape(-1, 2), np.full(len(arrows), psi),
              np.array([a[2] for a in arrows], dtype='U8'), np.array([a[3] for a in arrows], dtype=float), np.array([len(a) > 4 for a in arrows], dtype=bool))


def drove(x=3.0):
  return np.c_[np.full(200, x), np.arange(200.0)]


def test_the_same_arrow_in_two_drives_is_one():
  got = merged([seen((50, 0, 'left', 0.8)), seen((50.5, 0, 'left', 0.78), dx=0.5)], [drove(), drove()])
  assert [(a['kind'], a['n']) for a in got] == [('left', 2)]


def test_one_of_many_drives_is_not_believed():
  assert merged([seen((50, 0, 'left', 0.95))] + [seen()] * 3, [drove()] * 4) == []


def test_a_single_drives_faint_arrow_needs_another_in_its_row():
  assert merged([seen((50, 0, 'left', 0.78))], [drove()]) == []
  assert len(merged([seen((50, 0, 'left', 0.78), (75, 0.3, 'left', 0.77))], [drove()])) == 2
  assert merged([seen((50, 0, 'left', 0.78), (75, 3.5, 'left', 0.77))], [drove()]) == []       # in the lane beside
  assert len(merged([seen((50, 0, 'left', 0.9))], [drove()])) == 1


def test_lanes_run_the_way_they_are_driven_whichever_way_the_drive_went():
  a = merged([seen((50, 0, 'left', 0.9), (75, 0, 'left', 0.9), psi=NORTH + math.pi)], [drove()])
  (lane,) = lanes(a)
  assert lane['kind'] == 'left' and lane['arrows'] == 2 and np.all(np.diff(lane['xy'][:, 1]) < 0)


def test_one_arrow_straight_on_makes_the_lane_shared():
  (lane,) = lanes(merged([seen((50, 0, 'right', 0.9, 'through'), (75, 0, 'right', 0.9))], [drove()]))
  assert lane['through']


def test_left_arrows_both_ways_are_a_center_lane():
  way, back = seen((50, 0, 'left', 0.9), (90, 0, 'left', 0.9)), seen((57, 0, 'left', 0.9), (97, 0, 'left', 0.9), psi=-NORTH)
  both = Seen(*(np.concatenate([getattr(way, k), getattr(back, k)]) for k in ('xy', 'psi', 'kind', 'score', 'through')))
  assert [v['kind'] for v in lanes(merged([both], [drove()]))] == ['center']


def test_a_lane_goes_whole_into_one_tile():
  f = {'k': 'turnlane', 'd': 'left', 't': False, 'n': 1, 'a': 2, 'p': [[40.0499, -75.02], [40.05, -75.02], [40.0501, -75.02]]}
  assert split_by_tile([f]) == {tile_key(40.05, -75.02): [f]}


def test_drives_without_video_make_none():
  assert merged([], []) == [] and turnlanes.features([], [], None) == []


def opened(at, *arrows, dx=0.0):
  """As seen(), each arrow with the lane's middle from `at` m north to it, or none."""
  s = seen(*arrows, dx=dx)
  s.opens = np.array([np.full((6, 2), np.nan) if at is None else np.c_[np.full(6, dx), np.linspace(at, a[0], 6)] for a in arrows])
  return s


TWO = ((50, 0, 'left', 0.9), (75, 0, 'left', 0.9))


def test_a_lane_begins_where_most_drives_saw_it_open():
  (lane,) = lanes(merged([opened(20, *TWO), opened(22, *TWO, dx=0.4), opened(45, *TWO), opened(None, *TWO)], [drove()] * 4))
  far, points = lane['entry']
  assert 27 < far < 31 and 19 < points[0][1] < 23 and np.all(np.diff(points[:, 1]) > 0) and points[-1][1] < 50
  assert lane['arrows'] == 2 and len(lane['xy']) == 3                       # its arrows are what they were


def test_a_drive_near_the_line_is_believed_before_those_far_from_it():
  near, far = opened(20, *TWO), [opened(35, *TWO), opened(36, *TWO)]
  near.line = np.full(2, 1.5)
  for s in far:
    s.line = np.full(2, 5.0)
  (lane,) = lanes(merged([near, *far], [drove()] * 3))
  assert lane['entry'][0] == 30.0
  (lane,) = lanes(merged(far, [drove()] * 2))
  assert abs(lane['entry'][0] - 14.5) < 0.6


def test_a_drive_whose_arrows_disagree_is_not_heard():
  s = opened(20, *TWO)
  s.opens[1, :, 1] = np.linspace(60, 75, 6)
  (lane,) = lanes(merged([s], [drove()]))
  assert lane['entry'] is None


def test_no_opening_where_drives_disagree_or_saw_none():
  for a, b in ((20, 40), (None, None)):
    (lane,) = lanes(merged([opened(a, *TWO), opened(b, *TWO)], [drove()] * 2))
    assert lane['entry'] is None


def test_a_shared_lane_does_not_open():
  (lane,) = lanes(merged([opened(20, (50, 0, 'right', 0.9, 'through'))], [drove()]))
  assert lane['through'] and lane['entry'] is None


def test_an_opening_is_exported_with_its_lane(monkeypatch):
  class Drive:
    ok, xy = np.ones(200, dtype=bool), drove()

  monkeypatch.setattr(turnlanes, 'place', lambda path, d: opened(20, *TWO))
  (f,) = turnlanes.features(['x'], [Drive()], lambda x, y: (y, x))
  assert f['o'] == 30.0 and f['a'] == 2 and len(f['p']) == 3 and f['e'][0] == [20.0, 0.0] and f['e'][-1][0] < 50
