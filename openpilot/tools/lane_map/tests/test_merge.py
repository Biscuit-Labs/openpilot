import numpy as np

from openpilot.starpilot.lane_map.extract import MV_X
from openpilot.tools.lane_map.merge import Drive, drawn_once, features, merge, references

LENGTH, SPEED = 1000.0, 20.0
EAST_LINES = (0.0, -3.6, -7.2)       # north offsets of the eastbound carriageway's lines
WEST_LINES = (0.0, 3.6)
EDGES = {'east': (0.5, -7.7), 'west': (-0.5, 4.1)}


def drive(name: str, lane_y: float, west: bool = False, shift: float = 0.0) -> Drive:
  """A straight drive along y = lane_y (+ shift, its alignment error), seeing the carriageway's lines and edges."""
  n = int(LENGTH / SPEED * 20)
  s = np.arange(n) * SPEED / 20
  x = LENGTH - s if west else s
  y = np.full(n, lane_y + shift)
  psi = np.full(n, np.pi if west else 0.0)
  sign = -1.0 if west else 1.0        # right-positive offset of a line at north offset y_l: (y_car - y_l) eastbound
  lines_y = WEST_LINES if west else EAST_LINES
  off = sorted(sign * (lane_y - yl) for yl in lines_y)
  left = [o for o in off if o < 0][-2:]
  right = [o for o in off if o > 0][:2]
  row = [np.nan] * (2 - len(left)) + left + right + [np.nan] * (2 - len(right))
  lines = np.repeat(np.repeat(np.array(row)[None, :, None], n, 0), len(MV_X), 2)
  probs = np.where(np.isfinite(lines[:, :, 0]), 0.9, 0.0)
  e_left, e_right = EDGES['west' if west else 'east']
  edges = np.repeat(np.array([sign * (lane_y - e_left), sign * (lane_y - e_right)])[None, :, None], n, 0)
  edges = np.repeat(edges, len(MV_X), 2)
  d = {'mv_x': np.array(MV_X), 'mv_lanes': lines, 'mv_lane_probs': probs, 'mv_lane_stds': np.full((n, 4), 0.1),
       'mv_edges': edges, 'mv_edge_stds': np.full((n, 2), 0.2)}
  return Drive(name, 32617, np.c_[x, y], psi, s, np.ones(n, bool), d)


def drives():
  return [drive('a', -1.8), drive('b', -5.4), drive('c', -1.8, shift=0.1), drive('w', 1.8, west=True)]


def test_one_reference_per_direction():
  refs = references(drives())
  assert len(refs) == 2
  assert sorted(round(float(np.cos(r.psi[0]))) for r in refs) == [-1, 1]


def test_drives_merge_into_one_line_per_lane_line():
  out = merge(drives())
  lines = [(n, p) for k, _, n, p in out if k == 'line']
  for yl in EAST_LINES:
    east = [(n, p) for n, p in lines if p[-1, 0] > p[0, 0] and abs(np.median(p[:, 1]) - yl) < 0.5]
    assert len(east) == 1, yl                                 # one line, not one per drive
    n, p = east[0]
    assert n == 3                                             # all three eastbound drives saw it
    assert np.ptp(p[:, 0]) > 0.9 * LENGTH
    assert np.abs(p[:, 1] - (yl + 0.1 / 3)).max() < 0.02      # the mean of the drives (c is 0.1 m off)
  # the shared center line is drawn once per direction: directions are not tied laterally
  west = [(n, p) for n, p in lines if p[-1, 0] < p[0, 0]]
  assert sorted(round(float(np.median(p[:, 1])), 1) for _, p in west) == [0.0, 3.6]
  assert all(n == 1 for n, _ in west)
  edges = [p for k, _, n, p in out if k == 'edge' and p[-1, 0] > p[0, 0]]
  assert sorted(round(float(np.median(p[:, 1])), 1) for p in edges) == [-7.7, 0.5]


def test_what_both_directions_see_is_drawn_once():
  """The center line and the edge past it, by the direction with more drives; what only one direction sees stays whole."""
  out = drawn_once(merge(drives()))
  def norths(kind, west):
    return sorted(round(float(np.median(p[:, 1])), 1) for k, _, _, p in out if k == kind and (p[-1, 0] < p[0, 0]) == west)
  assert norths('line', west=False) == [-7.2, -3.6, 0.0] and norths('line', west=True) == [3.6]
  assert norths('edge', west=False) == [-7.7, 0.5] and norths('edge', west=True) == [4.1]
  assert all(np.ptp(p[:, 0]) > 0.9 * LENGTH for k, _, _, p in out)


def test_a_lanes_own_line_goes_before_one_seen_from_the_lane_beside():
  x = np.arange(0.0, 400.0, 4.0)
  far, own = np.c_[x, np.full(len(x), 0.6)], np.c_[x[::-1], np.zeros(len(x))][:60]       # a neighbor's by 5 drives, and an own one by 1
  out = drawn_once([('line', 0, 5, far), ('line', 1, 1, own)])
  assert [(i, len(p)) for _, i, _, p in out if i == 1] == [(1, 60)]
  assert [(float(p[0, 0]), float(p[-1, 0])) for _, i, _, p in out if i == 0] == [(0.0, own[-1, 0] - 4.0)]    # only where nothing better is


def test_lines_of_one_direction_are_never_taken_for_the_same():
  x = np.arange(0.0, 400.0, 4.0)
  two = [('line', 1, 3, np.c_[x, np.zeros(len(x))]), ('line', 2, 1, np.c_[x, np.full(len(x), 0.8)])]
  assert len(drawn_once(two)) == 2


def test_features_carry_what_the_lines_look_like():
  x = np.arange(0.0, 40.0, 4.0)
  line = ('line', 1, 2, np.c_[x, np.zeros(len(x))])
  (a,), (b,) = (features([line], lambda e, n: (n, e), looks) for looks in ([{'t': 'd', 'col': 'w'}], None))
  assert a == {**b, 't': 'd', 'col': 'w'} and b['k'] == 'line' and b['n'] == 2
