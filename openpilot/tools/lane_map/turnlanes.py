"""Turn lanes of the merged map: the arrows each drive's video shows (paint.py), placed by the drives' alignment and merged.

  1. Place. An arrow is y metres across the car's aligned path where the car was over it.
  2. Merge. Arrows of one kind within MERGE of each other, pointing the same way in the world, are one: an arrow for the oncoming
     direction and the same arrow seen by a drive in that direction are the same paint.
  3. Agree. MIN_SHARE of the drives that went by within REACH, either way, saw it (a car ahead hides paint, so not all do). A single
     drive's word (n = 1) counts if it looks enough like an arrow, or, where no other drive went by, if it is one of a row.
  4. Lanes. Arrows in a row are a lane (paint.turn_lanes).
  5. Openings. Where a turn-only lane is full width, from the white line beside it (paint.opening): the middle of what the drives
     that saw it say, if most of them agree. Far from the car a line blurs and seems to end early: drives near it go first.

Features: {'k': 'turnlane', 'd': 'left' | 'right' | 'center', 't': it goes straight on too, 'n': most drives behind an arrow, 'a': arrows,
'p': [[lat, lon], ...]} with a point per arrow in the direction of travel, and one LEAD past the last. Where its opening is known, 'o': metres from there to
the first arrow, and 'e': [[lat, lon], ...] from there up to that arrow, without it. Shown only: nothing steers by them.
"""
import math
import os
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from openpilot.starpilot.lane_map.geometry import DECIMALS
from openpilot.tools.lane_map.paint import LANE_GAP, Arrow, turn_lanes

MERGE = 2.5                 # m, half the way to the arrow beside it
REACH = 7.0                 # m from a drive's path at which its video shows an arrow well
MIN_SHARE = 0.34            # of the drives that went by
ALONE_SCORE = 0.85          # one drive's word
NEIGHBOR = 45.0             # m along the lane to another arrow that backs it
SAME_WAY = math.cos(math.radians(30))
ROW = 1.5                   # m sideways from one arrow of a lane to the next
LEAD = 4.0                  # m drawn past the last arrow
OPEN_AGREE = 6.0            # m the drives' openings of a lane may differ by
OPEN_NEAR = 4.0             # m from a drive's path to that line at which it is seen well
LANE_HALF = 1.7             # m from a lane's middle to its line
OPEN_AFTER = 6.0            # m past the first arrow the line may begin: it is worn there, or the arrow stands before it


@dataclass
class Seen:
  xy: np.ndarray            # (n, 2) m
  psi: np.ndarray           # rad ENU, the way the arrow's lane goes
  kind: np.ndarray          # left, right
  score: np.ndarray
  through: np.ndarray
  opens: np.ndarray | None = None      # (n, points, 2) m, the lane's middle from its opening to the arrow; nan: not seen
  line: np.ndarray | None = None       # (n,) m from the drive's path to the line the opening is read from


def place(path: str, drive) -> Seen | None:
  """A drive's arrows (merge.Drive, aligned)."""
  try:
    with np.load(os.path.join(path, 'paint.npz')) as z:
      t, y, kind, score, through = (z[k] for k in ('t', 'y', 'kind', 'score', 'through'))
      opens = z['opens'] if 'opens' in z else np.full((len(t), 1, 2), np.nan)
  except (OSError, KeyError, ValueError):
    return None
  ok = np.flatnonzero(drive.ok)
  if len(ok) < 2:
    return None
  at = drive.d['mv_t'][ok]
  yaw = np.unwrap(drive.psi[ok])

  def near(t: np.ndarray) -> np.ndarray:
    return np.min(np.abs(np.stack([at[np.clip(np.searchsorted(at, t) + k, 0, len(at) - 1)] - t for k in (-1, 0)])), axis=0) < 1.0

  def on_map(t: np.ndarray, y: np.ndarray) -> np.ndarray:
    psi = np.interp(t, at, yaw)
    return np.stack([np.interp(t, at, drive.xy[ok, 0]) + y * np.sin(psi), np.interp(t, at, drive.xy[ok, 1]) - y * np.cos(psi)], axis=-1)

  some = near(t)
  t, y, kind, score, through, opens = (a[some] for a in (t, y, kind, score, through, opens))
  psi, xy = np.interp(t, at, yaw), on_map(t, y)
  known = near(np.nan_to_num(opens[..., 0])).all(axis=1) & np.isfinite(opens).all(axis=(1, 2))
  opens = np.where(known[:, None, None], on_map(opens[..., 0], opens[..., 1]), np.nan)
  oncoming = np.char.startswith(kind.astype('U16'), 'oncoming')
  side = np.where(np.char.endswith(kind.astype('U16'), 'left') != oncoming, LANE_HALF, -LANE_HALF)
  return Seen(xy, psi + np.pi * oncoming, np.array([str(k).split()[-1] for k in kind], dtype='U8'), score, through, opens, np.abs(y + side))


def merged(seen: list[Seen], paths: list[np.ndarray]) -> list[dict]:
  """One dict per painted arrow: xy, psi, kind, through, n, opens [(drive, m to the line, (points, 2) m)]. paths: where each of those drives went."""
  if not seen or not sum(len(s.xy) for s in seen):
    return []
  drive = np.concatenate([np.full(len(s.xy), i) for i, s in enumerate(seen)])
  xy, psi, kind, score, through = (np.concatenate([getattr(s, k) for s in seen]) for k in ('xy', 'psi', 'kind', 'score', 'through'))
  opens = [o if o is not None and np.isfinite(o).all() else None for s in seen for o in (s.opens if s.opens is not None else [None] * len(s.xy))]
  line = np.concatenate([s.line if s.line is not None else np.zeros(len(s.xy)) for s in seen])
  tree, left = cKDTree(xy), np.ones(len(xy), dtype=bool)
  trees = [cKDTree(p) if len(p) else None for p in paths]
  out, weak = [], []
  for i in np.argsort(-score):
    if not left[i]:
      continue
    g = np.array([j for j in tree.query_ball_point(xy[i], MERGE) if left[j] and kind[j] == kind[i] and math.cos(psi[j] - psi[i]) > SAME_WAY])
    left[g] = False
    mid = np.median(xy[g], axis=0)
    n = len(set(drive[g]))
    by = sum(t is not None and t.query(mid)[0] < REACH for t in trees)
    if n >= MIN_SHARE * by and (n >= 2 or score[i] >= ALONE_SCORE or by <= 1):
      # any drive's straight head counts: taking a shared lane for a turn-only one is the worse mistake
      (out if n >= 2 or score[i] >= ALONE_SCORE else weak).append({
        'xy': mid, 'psi': math.atan2(np.sin(psi[g]).mean(), np.cos(psi[g]).mean()), 'kind': str(kind[i]),
        'through': bool(through[g].any()), 'n': n, 'opens': [(int(drive[j]), float(line[j]), opens[j]) for j in g if opens[j] is not None]})
  return out + [a for a in weak if any(b is not a and _in_row(a, b, NEIGHBOR) for b in out + weak)]


def _in_row(a: dict, b: dict, reach: float) -> bool:
  """Whether b is in a's lane, either way round, up to reach along it."""
  d = b['xy'] - a['xy']
  along, side = abs(d @ [math.cos(a['psi']), math.sin(a['psi'])]), abs(d @ [-math.sin(a['psi']), math.cos(a['psi'])])
  # a lane may bend between two arrows: half the turn between them is the chord's
  bend = along * abs(math.sin(b['psi'] - a['psi'])) / 2
  return a['kind'] == b['kind'] and along < reach and side < ROW + bend and abs(math.cos(b['psi'] - a['psi'])) > SAME_WAY


def _most(words: list[tuple[float, np.ndarray]]) -> list[tuple[float, np.ndarray]]:
  """Those within OPEN_AGREE of the middle one, if they are more than half."""
  mid = np.median([d for d, _ in words])
  same = [w for w in words if abs(w[0] - mid) <= OPEN_AGREE / 2]
  return same if 2 * len(same) > len(words) else []


def opening(row: list[dict]) -> tuple[float, np.ndarray] | None:
  """(m from where a lane opens to its first arrow, the points from there up to that arrow) of a lane's arrows in the order driven."""
  along = np.r_[0.0, np.cumsum([math.dist(a['xy'], b['xy']) for a, b in zip(row, row[1:], strict=False)])]
  words = [(drive, line, float(np.hypot(*np.diff(p, axis=0).T).sum() - d), p + a['xy'] - p[-1])      # moved to where the drives together put the arrow
           for a, d in zip(row, along, strict=True) for drive, line, p in a.get('opens', ())]
  near = [w for w in words if w[1] < OPEN_NEAR] or words
  # one word per drive, whose arrows must agree themselves
  each = [min(same, key=lambda w: abs(w[0] - np.median([d for d, _ in same])))
          for same in (_most([w[2:] for w in near if w[0] == drive]) for drive in sorted({w[0] for w in near})) if same]
  same = _most(each) if each else []
  if not same:
    return None
  length = float(np.median([d for d, _ in same]))
  if length < -OPEN_AFTER:
    return None
  far, p = min(same, key=lambda r: abs(r[0] - length))
  gone = np.r_[0.0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
  return max(length, 0.0), p[gone < far - 1.0]


def lanes(arrows: list[dict]) -> list[dict]:
  """Rows of arrows, each handed to paint.turn_lanes along its own direction."""
  left = set(range(len(arrows)))
  out = []
  while left:
    row, todo = [], [left.pop()]
    while todo:
      i = todo.pop()
      row.append(i)
      for j in [j for j in left if _in_row(arrows[i], arrows[j], LANE_GAP)]:
        left.discard(j)
        todo.append(j)
    ref = arrows[row[0]]
    way = np.array([math.cos(ref['psi']), math.sin(ref['psi'])])
    on = {}
    marks = []
    for i in row:
      a = arrows[i]
      s = float((a['xy'] - ref['xy']) @ way)
      marks.append(Arrow(s, 0.0, ('' if math.cos(a['psi'] - ref['psi']) > 0 else 'oncoming ') + a['kind'], 1.0, a['through']))
      on[s] = a
    for v in turn_lanes(marks):
      mine = sorted((s for s in on if v.s0 <= s <= v.s1), reverse=v.kind.startswith('oncoming'))
      pts = [on[s]['xy'] for s in mine]
      end = on[mine[-1]]
      head = end['psi'] if v.kind != 'center' else ref['psi']
      pts.append(pts[-1] + LEAD * np.array([math.cos(head), math.sin(head)]))
      entry = opening([on[s] for s in mine]) if v.kind != 'center' and not v.through else None      # a shared lane does not open
      out.append({'entry': entry, 'kind': v.kind.split()[-1], 'through': v.through, 'n': max(on[s]['n'] for s in mine),
                  'arrows': len(mine), 'xy': np.array(pts)})
  return out


def features(paths: list[str], drives: list, to_latlon) -> list[dict]:
  """'turnlane' features of one UTM zone's drives (merge.Drive) and their directories."""
  seen, went = [], []
  for path, d in zip(paths, drives, strict=True):
    s = place(path, d)
    if s is not None:
      seen.append(s)
      went.append(d.xy[d.ok][::5])
  out = []

  def line(xy: np.ndarray) -> list:
    return np.round(np.c_[to_latlon(xy[:, 0], xy[:, 1])], DECIMALS).tolist()

  for v in lanes(merged(seen, went)):
    entry = {} if v['entry'] is None else {'o': round(v['entry'][0], 1), 'e': line(v['entry'][1])}
    out.append({'k': 'turnlane', 'd': v['kind'], 't': v['through'], 'n': v['n'], 'a': v['arrows'], 'p': line(v['xy']), **entry})
  return out
