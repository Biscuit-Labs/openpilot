import numpy as np

from openpilot.tools.lane_map.cloud import build
from openpilot.tools.lane_map.odometry import MODEL, Trajectory


def test_trajectories_of_an_older_odometry_are_found(tmp_path):
  work = str(tmp_path)
  a = np.arange(3.0)
  now = Trajectory(a, a, a, a, a, a, a, 32617, 0.5, 0.0, 0.0, 0.0, 1.0, 0.3, a > 5)
  for route in ('new', 'older', 'oldest', 'never built'):
    (tmp_path / 'uploads' / 'dongle' / route).mkdir(parents=True)
    out = tmp_path / 'drives' / f'dongle_{route}'
    out.mkdir(parents=True)
    path = out / 'trajectory.npz'
    if route == 'new':
      now.save(str(path))
      assert Trajectory.load(str(path)).epsg == 32617
    elif route == 'older':
      np.savez(path, s=a, model=MODEL - 1)
    elif route == 'oldest':
      np.savez(path, s=a)                    # from before the model was saved
  assert build.outdated(work) == ['dongle/older', 'dongle/oldest']


def test_no_uploads_yet(tmp_path):
  assert build.outdated(str(tmp_path)) == []
