import numpy as np
import pytest

from openpilot.starpilot.lane_map.geometry import MIN_POINTS
from openpilot.tools.lane_map import linetypes
from openpilot.tools.lane_map.export import split_by_tile
from openpilot.tools.lane_map.linetypes import Seen, _pieces, cut, place, words
from openpilot.tools.lane_map.merge import features
from openpilot.tools.lane_map.paint import Inputs, save
from openpilot.tools.lane_map.tests.test_merge import drive

X = np.arange(0.0, 402.0, 4.0)
LINE = ('line', 1, 3, np.c_[X, np.zeros(len(X))])


def says(dashed=None, yellow=None, y=0.1, own=True, west=False, x=(0.0, 400.0)):
  """A drive's readings along y (m north), a value or a function of how far along."""
  at = np.arange(x[0] + 1.0, x[1], 4.0)
  def value(v):
    return np.full(len(at), np.nan) if v is None else np.array([v(a) if callable(v) else v for a in at], dtype=float)
  return Seen(np.c_[at, np.full(len(at), y)], np.tile([-1.0 if west else 1.0, 0.0], (len(at), 1)), np.full(len(at), own), value(dashed), value(yellow))


def looks_of(seen, line=LINE):
  out, looks = cut([line], seen)
  return [(look, float(p[0, 0]), float(p[-1, 0])) for (*_, p), look in zip(out, looks, strict=True)]


def test_a_line_is_cut_where_its_look_changes():
  got = looks_of([says(lambda x: x < 200, 0.0), says(lambda x: x < 200, 0.1), says(lambda x: x < 204, 0.0, west=True)])
  assert [look for look, *_ in got] == [{'t': 'd', 'col': 'w'}, {'t': 's', 'col': 'w'}]
  assert got[0][2] == got[1][1] == pytest.approx(200, abs=8) and (got[0][1], got[1][2]) == (0.0, 400.0)      # the pieces join


def test_a_slip_of_one_drive_does_not_cut_it():
  assert looks_of([says(1.0), says(1.0), says(lambda x: not 100 < x < 160)]) == [({'t': 'd'}, 0.0, 400.0)]
  assert looks_of([says(lambda x: not 100 < x < 108)]) == [({'t': 'd'}, 0.0, 400.0)]


def test_past_the_last_word_a_line_is_not_known():
  (known, _, end), (unknown, *_) = looks_of([says(0.0, 1.0, x=(0.0, 200.0))] * 2)
  assert known == {'t': 's', 'col': 'y'} and end == pytest.approx(200 + linetypes.SILENT + 4, abs=8) and unknown == {}


def test_only_the_line_itself_is_meant():
  assert looks_of([says(1.0, y=3.6)]) == [({}, 0.0, 400.0)]
  crossing = says(1.0)
  crossing.way[:] = [0.0, 1.0]
  assert looks_of([crossing]) == [({}, 0.0, 400.0)]
  assert looks_of([]) == [({}, 0.0, 400.0)]


def test_a_drive_knows_its_own_lanes_lines_better():
  one = [Seen(*(np.concatenate([getattr(a, k), getattr(b, k)]) for k in ('xy', 'way', 'own', 'dashed', 'yellow')))
         for a, b in [(says(0.0), says(1.0, own=False))]]
  assert looks_of(one) == [({'t': 's'}, 0.0, 400.0)]
  assert looks_of([says(1.0, own=False), says(0.0)]) == [({'t': 's'}, 0.0, 400.0)]


def test_a_line_right_of_its_traffic_is_white_unless_drives_agree():
  right = ('line', 2, 3, LINE[3])
  assert looks_of([says(yellow=0.9)], right) == [({'col': 'w'}, 0.0, 400.0)] and looks_of([says(yellow=0.9)]) == [({'col': 'y'}, 0.0, 400.0)]
  assert looks_of([says(yellow=0.9)] * 2, right) == [({'col': 'y'}, 0.0, 400.0)]


def test_edges_and_paths_are_left_alone():
  path, edge = ('path', 0, 0, LINE[3]), ('edge', 1, 2, LINE[3])
  out, looks = cut([path, LINE, edge], [says(lambda x: x < 200)] * 3)
  assert [m[0] for m in out] == ['path', 'line', 'line', 'edge'] and looks[0] == looks[-1] == {}
  assert out[0] is path or out[0][3] is path[3]


def test_no_piece_is_too_short_to_draw():
  rng = np.random.default_rng(0)
  for n in (3, 4, 5, 9, 60):
    for _ in range(50):
      key = rng.integers(-1, 2, n)
      got = _pieces(key)
      assert got[0][0] == 0 and got[-1][1] == n and all(a[1] == b[0] for a, b in zip(got[:-1], got[1:], strict=True))
      assert all(min(b + 1, n) - a >= MIN_POINTS and a <= i < b for a, b, i in got)


def readings(n=100, tint=1.0, yellow_left=True):
  """(t, look, road) of a drive between a solid and a dashed line, all of it tinted by the light."""
  look = np.full((n, 4, 4), np.nan)
  noise = np.random.default_rng(0).normal(0.0, 0.01, (n, 2))
  look[:, 1] = np.c_[np.full((n, 3), (0.5, 0.95, 0.0)), tint * ((1.3 if yellow_left else 1.0) + noise[:, 0])]
  look[:, 2] = np.c_[np.full((n, 3), (0.5, 0.3, 1.2)), tint * (1.0 + noise[:, 1])]
  return np.arange(n) * 0.4, look, np.full(n, 90.0)


@pytest.mark.parametrize('tint', [0.8, 1.0, 1.4])
def test_yellow_is_told_by_the_drives_own_white(tint):
  dashed, yellow = words(*readings(tint=tint))
  assert (dashed[:, 1] == 0.0).all() and (dashed[:, 2] == 1.0).all() and np.isnan(dashed[:, [0, 3]]).all()
  assert (yellow[:, 1] > 0.9).all() and (yellow[:, 2] < 0.2).all()
  assert (words(*readings(tint=tint, yellow_left=False))[1][:, 1] < 0.2).all()


def test_what_is_neither_dashed_nor_solid_says_nothing():
  t, look, road = readings()
  look[:50, 1, :3], look[50:, 1, :3] = (0.5, 0.3, 0.1), (0.05, 0.95, 0.0)          # worn, and hardly to be seen
  dashed, yellow = words(t, look, road)
  assert np.isnan(dashed[:, 1]).all() and np.isfinite(yellow[:50, 1]).all() and np.isnan(yellow[50:, 1]).all()


def test_a_drives_readings_go_where_its_alignment_puts_the_lines(tmp_path):
  d = drive('a', -1.8, shift=0.1)
  t0 = 500.0
  d.d['mv_t'] = t0 + np.arange(len(d.s)) / 20.0
  t, look, road = readings()
  assert place(str(tmp_path), d) is None                                           # its video is not read
  np.savez(tmp_path / 'paint.npz', version=1, t=np.zeros(0))
  assert place(str(tmp_path), d) is None                                           # read before lines were
  save(str(tmp_path / 'paint.npz'), [], Inputs(t, t, t, t, t, {}, {}), 1)
  assert place(str(tmp_path), d) is None                                           # it shows none
  np.savez(tmp_path / 'paint.npz', version=2, line_t=t0 + t, line_look=look, line_road=road)
  seen = place(str(tmp_path), d)
  assert seen is not None
  left = seen.dashed == 0.0
  assert left.sum() == 100 and np.allclose(seen.xy[left], np.c_[20.0 * t, np.full(100, 0.1)], atol=0.6) and seen.own.all()
  assert np.allclose(seen.xy[~left, 1], -3.5) and np.allclose(seen.way, [1.0, 0.0])
  d.ok[:] = False
  assert place(str(tmp_path), d) is None


def test_tiles_keep_the_look_of_each_line():
  fs = features(*(lambda m, looks: (m, lambda e, n: (40.0 + n / 1e5, -75.0 + e / 4e3), looks))(*cut([LINE], [says(lambda x: x < 200, 0.0)] * 3)))
  tiles = split_by_tile(fs)
  assert len(tiles) >= 2 and {(f['t'], f['col']) for part in tiles.values() for f in part} == {('d', 'w'), ('s', 'w')}
