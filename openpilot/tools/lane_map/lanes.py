"""Per-frame lane observations from modelV2, placed in the world with a drive's trajectory.

modelV2 lateral offsets are right-positive in the calibrated car frame; laneLines are ordered
[left-left, left, right, right-right], roadEdges [left, right].

Lane changes: while the car crosses a line the model's line probabilities collapse for a few seconds, so frame-to-
frame tracking cannot see the crossing. Instead the drive is split into runs of confidently tracked ego lane, and
consecutive runs are related in the world: the odometry is accurate to centimetres over the few seconds of a gap, so
the ego lane center's sideways shift across the gap (relative to the road direction, curvature removed) in lane
widths is the number of lanes changed. That gets worse with the gap: on 20 drives the shift missed a whole lane by 0.01
(median) under 20 m and 0.12 at 50-100 m, and past 200 m by no less than chance would. Runs whose relation is unclear
start a new lane group. The lines can also jump a lane without collapsing (the model taking up another pair of lines),
so a run ends there too.
"""
from dataclasses import dataclass

import numpy as np

from openpilot.tools.lane_map.odometry import Trajectory

MIN_LINE_PROB = 0.5
LANE_WIDTH_RANGE = (2.4, 4.6)  # m
MIN_SPEED = 3.0                # m/s
MAX_GAP_DIST = 200.0           # m, longer untracked gaps are not bridged
MAX_FRAME_GAP = 1.0            # s, frame time gap that cuts a lane run
MAX_BRIDGE_HEADING = 1.5       # rad, heading change above which a gap is not bridged (S-curves/loops)
MIN_RUN_FRAMES = 10            # runs shorter than this (0.5 s) are ignored when bridging
LANE_ROUND_TOL = ((50.0, 200.0), (0.3, 0.15))  # lane widths: a shift must be this close to a whole number of lanes to be
                               # trusted, by the gap (m)
MAX_STEP = 0.5                 # lane widths the lane center can move sideways in one frame and be the same lane
HEADING_X = 10.0               # m ahead, used with x=0 for the lane's direction relative to the car


@dataclass
class LaneObservations:
  t: np.ndarray            # s, camera frame time
  valid: np.ndarray        # both ego lines seen with a plausible width
  center: np.ndarray       # m, ego lane center relative to the car, right-positive
  width: np.ndarray        # m
  lines: np.ndarray        # (n, 4) m, line offsets at x=0
  line_probs: np.ndarray   # (n, 4)
  edges: np.ndarray        # (n, 2) m, road edge offsets at x=0
  edge_stds: np.ndarray    # (n, 2)
  lane_psi: np.ndarray     # rad, ENU direction of the ego lane
  lane_rel: np.ndarray     # int, ego lane relative to the first lane of its group, + to the right; -999 unknown
  group: np.ndarray        # int, frames in the same group share a lane numbering; -1 unknown
  car_xy: np.ndarray       # (n, 2)
  psi: np.ndarray          # rad, car heading
  center_xy: np.ndarray    # (n, 2) ego lane center
  s: np.ndarray            # m, distance travelled along the drive
  moving: np.ndarray       # over MIN_SPEED

  @property
  def rvec(self):
    return np.c_[np.sin(self.lane_psi), -np.cos(self.lane_psi)]


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
  """[start, end) index pairs of True runs."""
  d = np.diff(np.r_[0, mask.astype(np.int8), 0])
  return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1), strict=True))


def observe(d, traj: Trajectory) -> LaneObservations:
  t = d['mv_t']
  lines_x, edges, probs = d['mv_lanes'], d['mv_edges'][:, :, 0], d['mv_lane_probs']
  xi = int(np.argmin(np.abs(d['mv_x'] - HEADING_X)))
  lines = lines_x[:, :, 0]
  left, right = lines[:, 1], lines[:, 2]
  width = right - left
  center = 0.5 * (left + right)
  # lane direction relative to the car from the ego lines' slope at x=0 (quadratic over 0, 10, 20 m when available)
  x_arr = np.asarray(d['mv_x'], dtype=np.float64)
  slope = 0.5 * ((lines_x[:, 1, xi] - left) + (lines_x[:, 2, xi] - right)) / x_arr[xi]
  x2i = int(np.argmin(np.abs(x_arr - 2.0 * HEADING_X)))
  if x_arr[xi] > 1.0 and x_arr[x2i] > x_arr[xi] + 1.0:
    x0, x1, x2 = x_arr[0], x_arr[xi], x_arr[x2i]
    # Lagrange derivative weights at x = 0 for points (x0, x1, x2)
    w0 = -(x1 + x2 - 2 * x0) / ((x1 - x0) * (x2 - x0)) if (x1 - x0) * (x2 - x0) != 0 else 0.0
    w1 = (x2 - x0) / ((x1 - x0) * (x2 - x1)) if (x1 - x0) * (x2 - x1) != 0 else 0.0
    w2 = -(x1 - x0) / ((x2 - x0) * (x2 - x1)) if (x2 - x0) * (x2 - x1) != 0 else 0.0
    y0 = 0.5 * (lines_x[:, 1, 0] + lines_x[:, 2, 0])
    y1 = 0.5 * (lines_x[:, 1, xi] + lines_x[:, 2, xi])
    y2 = 0.5 * (lines_x[:, 1, x2i] + lines_x[:, 2, x2i])
    q_slope = w0 * y0 + w1 * y1 + w2 * y2
    slope = np.where(np.isfinite(q_slope), q_slope, slope)
  rel_psi = -np.arctan(np.nan_to_num(slope))

  x, y = np.interp(t, traj.t, traj.x), np.interp(t, traj.t, traj.y)
  psi = np.interp(t, traj.t, traj.psi)
  s = np.interp(t, traj.t, traj.s)
  in_bounds = (t >= traj.t[0]) & (t <= traj.t[-1])
  in_gap = np.interp(t, traj.t, traj.gap.astype(float)) > 0.0
  valid = ((probs[:, 1] > MIN_LINE_PROB) & (probs[:, 2] > MIN_LINE_PROB) &
           (width > LANE_WIDTH_RANGE[0]) & (width < LANE_WIDTH_RANGE[1]) & np.isfinite(center) & np.isfinite(slope) &
           in_bounds & ~in_gap)
  moving = (np.interp(t, traj.t, traj.v) > MIN_SPEED) & in_bounds & ~in_gap
  valid &= moving
  lane_psi = psi + np.where(valid, rel_psi, 0.0)
  rvec_car = np.c_[np.sin(psi), -np.cos(psi)]
  car_xy = np.c_[x, y]
  center_xy = car_xy + np.nan_to_num(center)[:, None] * rvec_car

  lane_rel = np.full(len(t), -999, dtype=np.int32)
  group = np.full(len(t), -1, dtype=np.int32)
  step = np.abs((np.diff(center_xy, axis=0) * np.c_[np.sin(lane_psi[:-1]), -np.cos(lane_psi[:-1])]).sum(1))
  time_gap = np.diff(t) > MAX_FRAME_GAP
  jump = np.flatnonzero(valid[:-1] & valid[1:] & ((step > MAX_STEP * width[:-1]) | time_gap)) + 1
  rs = []
  for a, b in runs(valid):
    cuts = np.r_[a, jump[(jump > a) & (jump < b)], b]
    rs += [(int(i), int(j)) for i, j in zip(cuts[:-1], cuts[1:], strict=True) if j - i >= MIN_RUN_FRAMES]
  g, cur = -1, 0
  prev = None
  for a, b in rs:
    joined = False
    if prev is not None:
      pa, pb = prev
      i0, i1 = pb - 1, a
      gap = s[i1] - s[i0]
      if 0.0 <= gap <= MAX_GAP_DIST and not in_gap[i0:i1 + 1].any():
        # end of previous run and start of this one, averaged over a few frames to beat per-frame noise
        k0 = slice(max(pa, pb - 5), pb)
        k1 = slice(a, min(b, a + 5))
        p0, p1 = center_xy[k0].mean(0), center_xy[k1].mean(0)
        h0, h1 = np.angle(np.exp(1j * lane_psi[k0]).mean()), np.angle(np.exp(1j * lane_psi[k1]).mean())
        dh = np.angle(np.exp(1j * (h1 - h0)))
        gap_psi = np.unwrap(psi[i0:i1 + 1])
        total_turn = float(np.ptp(gap_psi)) if len(gap_psi) > 1 else 0.0
        # reject S-curves / loop ramps where a constant-curvature chord misleads
        if abs(dh) <= MAX_BRIDGE_HEADING and total_turn <= MAX_BRIDGE_HEADING and (
            abs(dh) > 0.25 or total_turn < 0.6):
          # along a constant-curvature road from p0 heading h0, the same lane passes p0 + chord at heading h0 + dh / 2
          mid = h0 + 0.5 * dh
          r_mid = np.array([np.sin(mid), -np.cos(mid)])
          w = 0.5 * (np.median(width[k0]) + np.median(width[k1]))
          shift = float((p1 - p0) @ r_mid) / w
          n = round(shift)
          if abs(shift - n) <= np.interp(gap, *LANE_ROUND_TOL) and abs(n) <= 3:
            cur += n
            joined = True
    if not joined:
      g += 1
      cur = 0
    lane_rel[a:b] = cur
    group[a:b] = g
    prev = (a, b)

  return LaneObservations(t, valid, center, width, lines, probs, edges, d['mv_edge_stds'], lane_psi, lane_rel, group,
                          car_xy, psi, center_xy, s, moving)


def lane_changes(o: LaneObservations) -> list[tuple[float, int]]:
  """(distance, lanes moved, + right) at each change within a group."""
  out = []
  idx = np.flatnonzero(o.group >= 0)
  for i, j in zip(idx[:-1], idx[1:], strict=True):
    if o.group[i] == o.group[j] and o.lane_rel[i] != o.lane_rel[j]:
      out.append((float(o.s[j]), int(o.lane_rel[j] - o.lane_rel[i])))
  return out
