from types import SimpleNamespace as NS

import numpy as np
import pytest

from openpilot.selfdrive.ui.mici.onroad import model_renderer as small_model
from openpilot.selfdrive.ui.onroad import model_renderer as large_model
from openpilot.starpilot.lane_map.localize import X_IDXS
from openpilot.starpilot.ui import lane_map_renderer
from openpilot.starpilot.ui.raylib import rl

HEIGHT = 1.22
FOCAL, CX, CY = 900.0, 960.0, 540.0


@pytest.mark.parametrize('module, map_args', [(large_model, (100.0,)), (small_model, ())])
def test_map_lines_lie_on_the_road(monkeypatch, module, map_args):
  """A map line lands where the model's own line at the same place does: the path's z is camera height, not the road."""
  renderer = module.ModelRenderer.__new__(module.ModelRenderer)
  # level pinhole camera; car frame x forward, y right, z down
  renderer._car_space_transform = np.array([[CX, FOCAL, 0], [CY, 0, FOCAL], [1, 0, 0]], dtype=np.float32)
  renderer._clip_region = rl.Rectangle(-500, -500, 2920, 2080)
  renderer._path_offset_z = HEIGHT
  x = X_IDXS.astype(np.float32)
  renderer._path = NS(raw_points=np.c_[x, np.zeros_like(x), np.zeros_like(x)])

  def line(y, valid=True):
    return NS(valid=valid, y=[y if valid else float('nan')] * len(x))
  state = NS(valid=True, confidence=1.0, laneLines=[line(0, False), line(-1.8), line(1.8), line(0, False)],
             roadEdges=[line(0, False), line(5.0)])

  class SM(dict):
    seen = {lane_map_renderer.SERVICE: True}
  monkeypatch.setattr(lane_map_renderer, 'ui_state', NS(sm=SM({lane_map_renderer.SERVICE: state}), params=None))
  monkeypatch.setattr(lane_map_renderer.lane_map_settings, 'read', lambda params: NS(overlay=True))

  overlay = lane_map_renderer.LaneMapRenderer()
  max_idx = int(np.searchsorted(x, 100.0)) - 1
  for _ in range(20):
    overlay.update(renderer, max_idx, *map_args)

  assert len(overlay._lines) == 2 and len(overlay._edges) == 1
  model_line = np.c_[x, np.full_like(x, -1.8), np.full_like(x, HEIGHT)]
  expected = renderer._map_line_to_polygon(model_line, lane_map_renderer.LINE_HALF_WIDTH, 0.0, max_idx, *map_args)
  drawn = overlay._lines[0]
  assert np.ptp(drawn[:, 1]) > 100   # it runs down the road rather than along the horizon
  assert drawn[:, 1].max() == pytest.approx(expected[:, 1].max(), abs=1.0)
