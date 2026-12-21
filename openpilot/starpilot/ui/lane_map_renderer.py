"""Onroad drawing of the lane map (Lane Map page: Show Map Lanes).

Draws starpilotLaneMapState's lane lines (amber) and road edges (orange), so they read apart from the model's white
lines, red edges, green path and cyan Blendful lines, only while lane_map_live calls the match valid. A line's height
comes from the model's path, as the map has none; the path runs at camera height, so it is lowered onto the road by
_path_offset_z, as the path's own ribbon is.
"""
import time

import numpy as np

from openpilot.common.filter_simple import FirstOrderFilter
from openpilot.common.realtime import DT_MDL
from openpilot.starpilot.lane_map import settings as lane_map_settings
from openpilot.starpilot.lane_map.localize import X_IDXS
from openpilot.starpilot.ui.raylib import rl
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.shader_polygon import draw_polygon

SERVICE = 'starpilotLaneMapState'
LINE_COLOR = (255, 196, 0)    # amber: bright on grey asphalt, day and night
EDGE_COLOR = (255, 110, 0)    # orange
LINE_HALF_WIDTH = 0.08   # m
EDGE_HALF_WIDTH = 0.12
SETTINGS_S = 1.0


class LaneMapRenderer:
  def __init__(self, rect_relative: bool = False):
    self._rect_relative = rect_relative
    self._lines: list[np.ndarray] = []
    self._edges: list[np.ndarray] = []
    self._alpha = FirstOrderFilter(0.0, 0.3, DT_MDL)
    self._enabled = False
    self._checked = 0.0

  def _overlay_on(self) -> bool:
    now = time.monotonic()
    if now - self._checked > SETTINGS_S:
      self._checked = now
      self._enabled = lane_map_settings.read(ui_state.params).overlay
    return self._enabled

  def update(self, renderer, max_idx: int, *map_args) -> None:
    self._lines, self._edges = [], []
    if not self._overlay_on() or not ui_state.sm.seen.get(SERVICE, False):
      self._alpha.x = 0.0
      return
    state = ui_state.sm[SERVICE]
    self._alpha.update(float(state.valid) * min(1.0, 0.4 + state.confidence))
    if self._alpha.x < 0.02 or len(state.laneLines) != 4:
      return
    path = renderer._path.raw_points
    if len(path) < 2:
      return
    z = np.interp(X_IDXS, path[:, 0], path[:, 2])
    # draw as far as the model's own lines: max_distance (big UI) or the path's x at max_idx (mici)
    reach = float(map_args[0]) if map_args else float(path[min(max_idx, len(path) - 1), 0])
    for group, out, half in ((state.laneLines, self._lines, LINE_HALF_WIDTH), (state.roadEdges, self._edges, EDGE_HALF_WIDTH)):
      for line in group:
        y = np.asarray(line.y, dtype=np.float32)
        if len(y) != len(X_IDXS):
          continue
        n = int(np.argmin(np.isfinite(y))) if not np.all(np.isfinite(y)) else len(y)   # the valid prefix
        if n < 2:
          continue
        pts = np.c_[X_IDXS[:n], y[:n], z[:n]].astype(np.float32)
        idx = min(int(np.searchsorted(X_IDXS[:n], reach)), n - 1)
        poly = renderer._map_line_to_polygon(pts, half, renderer._path_offset_z, idx, *map_args)
        if poly.size:
          out.append(poly)

  def draw(self, rect: rl.Rectangle) -> None:
    if self._alpha.x < 0.02:
      return
    offset = (rect.x, rect.y) if self._rect_relative else (0.0, 0.0)
    for polys, rgb, a in ((self._edges, EDGE_COLOR, 0.85), (self._lines, LINE_COLOR, 1.0)):
      color = rl.Color(*rgb, int(255 * a * self._alpha.x))
      for poly in polys:
        draw_polygon(rect, poly + offset if self._rect_relative else poly, color)
