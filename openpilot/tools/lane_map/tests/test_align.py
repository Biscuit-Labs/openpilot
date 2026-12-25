import numpy as np

from openpilot.tools.lane_map.align import thin


def test_thin_keeps_the_first_index_of_each_step():
  s = np.array([0.0, 1.0, 2.0, 3.0, 4.5])
  assert thin(s, np.array([0, 1, 3, 4]), 2.0).tolist() == [0, 3, 4]


def test_thin_of_nothing_is_nothing():
  """One drive without a usable left road edge used to stop every map build."""
  out = thin(np.arange(5.0), np.array([], dtype=int), 2.0)
  assert out.tolist() == [] and out.dtype.kind == 'i'
