"""What the merged map's lane lines look like, dashed or solid and white or yellow, from the drives' video (paint.py).

  1. Word. A reading says dashed where little of the way is painted, in a dash's rhythm, solid where much is and without it, and
     nothing in between. Yellow is judged against the drive's own white, which the line right of the car shows: the light and
     the camera's white balance change both alike.
  2. Place. A reading is of the merged line within REACH of where the drive's alignment puts the model's line.
  3. Vote. A drive has one vote at each point of a line, from what it says within ALONG of it. Of a line that was not next to
     it, only of a neighbor lane, it counts BESIDE.
  4. Settle. The likeliest sequence along the line, where every change has to be worth SWITCH votes. Unknown further than SILENT
     from any word.

A line is cut where its look changes, and its feature gets 't': 'd' (dashed) or 's' (solid), and 'col': 'y' (yellow) or 'w' (white),
each only where known. Shown only: nothing steers by them.
"""
import math
import os
from dataclasses import dataclass

import numpy as np
from scipy.spatial import KDTree

from openpilot.starpilot.lane_map.geometry import FUSE_SPACING, MIN_POINTS
from openpilot.tools.lane_map.lanes import MIN_LINE_PROB

MIN_CONTRAST = 0.12         # of the paint to the road (paint.LOOK): less says nothing
# share of the way that is painted, and the dashes' rhythm. Against the stock camera's word on 29 drives, 98 % right for the lines
# next to the car and 94 % for those of the lanes beside it. On the map 95 %; by the share alone it was 91 %
DASHED_SHARE, DASHED_RHYTHM = 0.5, 0.5    # at most, at least
SOLID_SHARE, SOLID_RHYTHM = 0.45, 0.4     # at least, at most
RIGHT = 2                   # of the model's lines: never yellow, so it shows the drive's white
WHITE_CONTRAST = 0.15
WHITE_STEP, WHITE_SPAN = 20.0, 60.0       # s between values of that white, and how far either side it is taken from
YELLOW = (0.055, 0.2)       # share more red and green than white from which on it is yellow: three times what the drive's white varies by,
YELLOW_ELSE = 0.13          # ... within these; and where too little white is seen to say
NIGHT, NIGHT_SURE = 40.0, 0.6             # brightness of the road (paint.Looks), and how much color counts below it
MAX_AGE = 0.35              # s from a reading to a frame of the drive
REACH = 0.7                 # m sideways from a drive's line to the merged one
PARALLEL = 0.94             # |cos|
ALONG = 8.0                 # m
BESIDE = 0.5
CAP = 3.0                   # drives' worth of votes one point can have
SWITCH = 5.0                # so a stretch has to be 8 m at least, with three drives or more
SILENT = 20.0               # m
WHITE_RIGHT = 1.0           # votes for white that a line right of its traffic starts with


@dataclass
class Seen:
  """One drive's readings, on the map."""
  xy: np.ndarray            # (n, 2) m, on the line
  way: np.ndarray           # (n, 2) the car's heading there
  own: np.ndarray           # a line of the lane it drove in, not one further
  dashed: np.ndarray        # 1 yes, 0 no, nan: says nothing
  yellow: np.ndarray        # 0..1, nan


def white(t: np.ndarray, look: np.ndarray) -> np.ndarray:
  """The color (paint.LOOK) of white paint at each reading of a drive; nan where the drive shows too little of it."""
  q = look[:, RIGHT]
  ok = (q[:, 0] > WHITE_CONTRAST) & np.isfinite(q[:, 3])
  at, color = t[ok], q[ok, 3]
  out = np.full(len(t), np.median(color) if len(color) > 20 else np.nan)
  part = np.floor(t / WHITE_STEP)
  for k in np.unique(part):
    mid = (k + 0.5) * WHITE_STEP
    a, b = np.searchsorted(at, (mid - WHITE_SPAN, mid + WHITE_SPAN))
    if b - a > 25:
      out[part == k] = np.median(color[a:b])
  return out


def words(t: np.ndarray, look: np.ndarray, road: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
  """(dashed, yellow) of each reading and line, as in Seen, from a drive's paint.Looks."""
  contrast, share, rhythm, color = np.moveaxis(look, -1, 0)
  clear = contrast > MIN_CONTRAST
  dashed = np.full(contrast.shape, np.nan)
  dashed[clear & (share < DASHED_SHARE) & (rhythm > DASHED_RHYTHM)] = 1.0
  dashed[clear & (share > SOLID_SHARE) & (rhythm < SOLID_RHYTHM)] = 0.0
  more = color / white(t, look)[:, None] - 1.0
  its = more[(contrast[:, RIGHT] > WHITE_CONTRAST) & (share[:, RIGHT] > 0.2) & np.isfinite(more[:, RIGHT]), RIGHT]
  edge = float(np.clip(3 * 1.48 * np.median(np.abs(its)), *YELLOW)) if len(its) > 50 else YELLOW_ELSE
  sure = np.clip(contrast / 0.3, 0.0, 1.0) * (1.0 if np.median(road) > NIGHT else NIGHT_SURE)
  yellow = np.where(clear, 0.5 + 0.5 * np.tanh((more - edge) / (0.4 * edge)) * sure, np.nan)
  return dashed, yellow


def place(path: str, drive) -> Seen | None:
  """What a drive (merge.Drive, aligned) says of the lines beside it. None: its video is not read, or by an older version."""
  try:
    with np.load(os.path.join(path, 'paint.npz')) as z:
      t, look, road = (z[k].astype(float) for k in ('line_t', 'line_look', 'line_road'))
  except (OSError, KeyError, ValueError):
    return None
  ok = np.flatnonzero(drive.ok)
  if len(ok) < 2 or not len(t):
    return None
  at = drive.d['mv_t'][ok]
  i = np.clip(np.searchsorted(at, t), 1, len(at) - 1)
  i -= np.abs(at[i - 1] - t) < np.abs(at[i] - t)
  frame = ok[i]
  dashed, yellow = words(t, look, road)
  off = drive.d['mv_lanes'][frame, :, 0]
  seen = (drive.d['mv_lane_probs'][frame] > MIN_LINE_PROB) & np.isfinite(off) & (np.isfinite(dashed) | np.isfinite(yellow))
  k, j = np.nonzero(seen & (np.abs(at[i] - t) < MAX_AGE)[:, None])
  psi = drive.psi[frame[k]]
  xy = drive.xy[frame[k]] + off[k, j, None] * np.c_[np.sin(psi), -np.cos(psi)]
  return Seen(xy, np.c_[np.cos(psi), np.sin(psi)], np.isin(j, (1, 2)), dashed[k, j], yellow[k, j])


def votes(lines: list[np.ndarray], seen: list[Seen]) -> tuple[np.ndarray, np.ndarray]:
  """((2, n) votes, (2, n) whether there was any word) at the points of the lines, one line after the other: for dashed (+) or
  solid (-), and for yellow (+) or white (-)."""
  P = np.concatenate(lines)
  T = np.concatenate([np.gradient(p, axis=0) for p in lines])
  T /= np.maximum(np.hypot(*T.T), 1e-9)[:, None]
  start = np.r_[0, np.cumsum([len(p) for p in lines])]
  line = np.repeat(np.arange(len(lines)), np.diff(start))
  half = round(ALONG / FUSE_SPACING)
  lo, hi = np.maximum(np.arange(len(P)) - half, start[line]), np.minimum(np.arange(len(P)) + half + 1, start[line + 1])
  tree, step = KDTree(P), 0.55 * FUSE_SPACING
  total, heard = np.zeros((2, len(P))), np.zeros((2, len(P)), dtype=bool)
  for s in seen:
    if not len(s.xy):
      continue
    dist, j = tree.query(s.xy, k=6, distance_upper_bound=math.hypot(REACH, step))
    ok = np.isfinite(dist)
    j = np.where(ok, j, 0)
    d = P[j] - s.xy[:, None]
    side = np.abs(d[..., 0] * s.way[:, None, 1] - d[..., 1] * s.way[:, None, 0])
    ok &= (side <= REACH) & (np.abs(np.einsum('ikj,ij->ik', d, s.way)) <= step) & (np.abs(np.einsum('ikj,ij->ik', T[j], s.way)) > PARALLEL)
    best = np.where(ok, side, np.inf).argmin(axis=1)
    j, ok = (a[np.arange(len(a)), best] for a in (j, ok))
    for w, word in enumerate((s.dashed, s.yellow)):
      says = np.full(len(P), np.nan)
      for own, weight in ((False, BESIDE), (True, 1.0)):       # where it says both, its own lane's line counts
        m = ok & (s.own == own) & np.isfinite(word)
        count, yes = (np.r_[0.0, np.cumsum(np.bincount(j[m], a[m], len(P)))] for a in (np.ones(len(m)), np.nan_to_num(word)))
        n = count[hi] - count[lo]
        here = n >= 2
        says[here] = weight * (2 * (yes[hi] - yes[lo])[here] / n[here] - 1)
      total[w] += np.nan_to_num(says)
      heard[w] |= np.isfinite(says)
  return np.clip(total, -CAP, CAP), heard


def settle(vote: np.ndarray, heard: np.ndarray) -> np.ndarray:
  """1 yes, -1 no, 0 not known, at each point of a line."""
  idx, k = np.arange(len(vote)), np.flatnonzero(heard)
  if not len(k):
    return np.zeros(len(vote), dtype=int)
  no, yes, back = 0.0, 0.0, []             # the best sequence that ends in each, and what the point before it is then
  for v in vote.tolist():
    back.append((int(yes - SWITCH > no), int(yes >= no - SWITCH)))
    no, yes = max(no, yes - SWITCH) - v, max(yes, no - SWITCH) + v
  out, state = np.zeros(len(vote), dtype=int), int(yes > no)
  for i in idx[::-1]:
    out[i] = 2 * state - 1
    state = back[i][state]
  i = np.searchsorted(k, idx)
  far = np.minimum(np.abs(k[np.minimum(i, len(k) - 1)] - idx), np.abs(k[np.maximum(i - 1, 0)] - idx)) * FUSE_SPACING > SILENT
  out[far] = 0
  return out


def _pieces(key: np.ndarray) -> list[tuple[int, int, int]]:
  """[start, end) of each stretch of one look, and a point of it that has that look. A stretch too short to be drawn goes with the next."""
  at = [0]
  for i in np.flatnonzero(np.diff(key)) + 1:
    if i - at[-1] >= MIN_POINTS - 1:       # it is drawn to the next one's first point
      at.append(int(i))
  if len(at) > 1 and len(key) - at[-1] < MIN_POINTS:
    at.pop()
  out = []
  for a, b in zip(at, at[1:] + [len(key)], strict=True):
    looks, count = np.unique(key[a:b], return_counts=True)
    out.append((a, b, a + int(np.argmax(key[a:b] == looks[count.argmax()]))))
  return out


def cut(merged: list[tuple[str, int, int, np.ndarray]], seen: list[Seen]) -> tuple[list[tuple[str, int, int, np.ndarray]], list[dict]]:
  """merge.merge()'s pieces with the lines cut where their look changes, and what each one's feature gets of it."""
  lines = [m[3] for m in merged if m[0] == 'line']
  if not lines or not seen:
    return merged, [{} for _ in merged]
  vote, heard = votes(lines, seen)
  out, looks, at = [], [], 0
  for kind, index, n, pts in merged:
    if kind != 'line':
      out.append((kind, index, n, pts))
      looks.append({})
      continue
    here = slice(at, at + len(pts))
    at = here.stop
    dashed = settle(vote[0, here], heard[0, here])
    yellow = settle(vote[1, here] - WHITE_RIGHT * (index >= RIGHT), heard[1, here])
    for a, b, i in _pieces(3 * dashed + yellow):
      out.append((kind, index, n, pts[a:b + 1]))
      looks.append(({'t': 'd' if dashed[i] > 0 else 's'} if dashed[i] else {}) | ({'col': 'y' if yellow[i] > 0 else 'w'} if yellow[i] else {}))
  return out, looks
