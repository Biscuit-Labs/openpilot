"""Turn lanes of the merged map: the arrows each drive's video shows (paint.py), placed by the drives' alignment and merged.

  1. Place. An arrow is y metres across the car's aligned path where the car was over it.
  2. Merge. Arrows of one kind within MERGE of each other, pointing the same way in the world, are one: an arrow for the oncoming
     direction and the same arrow seen by a drive in that direction are the same paint.
  3. Agree. MIN_SHARE of the drives that went by within REACH, either way, saw it (a car ahead hides paint, so not all do). A single
     drive's word (n = 1) counts if it looks enough like an arrow, or, where no other drive went by, if it is one of a row.
  4. Lanes. Arrows in a row are a lane (paint.turn_lanes).

Features: {'k': 'turnlane', 'd': 'left' | 'right' | 'center', 't': it goes straight on too, 'n': most drives behind an arrow, 'a': arrows,
'p': [[lat, lon], ...]} with a point per arrow in the direction of travel, and one LEAD past the last. Shown only: nothing steers by them.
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


@dataclass
class Seen:
  xy: np.ndarray            # (n, 2) m
  psi: np.ndarray           # rad ENU, the way the arrow's lane goes
  kind: np.ndarray          # left, right
  score: np.ndarray
  through: np.ndarray


def place(path: str, drive) -> Seen | None:
  """A drive's arrows (merge.Drive, aligned)."""
  try:
    with np.load(os.path.join(path, 'paint.npz')) as z:
      t, y, kind, score, through = (z[k] for k in ('t', 'y', 'kind', 'score', 'through'))
  except (OSError, KeyError, ValueError):
    return None
  ok = np.flatnonzero(drive.ok)
  if len(ok) < 2:
    return None
  at = drive.d['mv_t'][ok]
  near = np.min(np.abs(np.stack([at[np.clip(np.searchsorted(at, t) + k, 0, len(at) - 1)] - t for k in (-1, 0)])), axis=0) < 1.0
  t, y, kind, score, through = (a[near] for a in (t, y, kind, score, through))
  psi = np.interp(t, at, np.unwrap(drive.psi[ok]))
  xy = np.c_[np.interp(t, at, drive.xy[ok, 0]) + y * np.sin(psi), np.interp(t, at, drive.xy[ok, 1]) - y * np.cos(psi)]
  oncoming = np.char.startswith(kind.astype('U16'), 'oncoming')
  return Seen(xy, psi + np.pi * oncoming, np.array([str(k).split()[-1] for k in kind], dtype='U8'), score, through)


def merged(seen: list[Seen], paths: list[np.ndarray]) -> list[dict]:
  """One dict per painted arrow: xy, psi, kind, through, n. paths: where each of those drives went."""
  if not seen or not sum(len(s.xy) for s in seen):
    return []
  drive = np.concatenate([np.full(len(s.xy), i) for i, s in enumerate(seen)])
  xy, psi, kind, score, through = (np.concatenate([getattr(s, k) for s in seen]) for k in ('xy', 'psi', 'kind', 'score', 'through'))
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
        'through': bool(through[g].any()), 'n': n})
  return out + [a for a in weak if any(b is not a and _in_row(a, b, NEIGHBOR) for b in out + weak)]


def _in_row(a: dict, b: dict, reach: float) -> bool:
  """Whether b is in a's lane, either way round, up to reach along it."""
  d = b['xy'] - a['xy']
  along, side = abs(d @ [math.cos(a['psi']), math.sin(a['psi'])]), abs(d @ [-math.sin(a['psi']), math.cos(a['psi'])])
  # a lane may bend between two arrows: half the turn between them is the chord's
  bend = along * abs(math.sin(b['psi'] - a['psi'])) / 2
  return a['kind'] == b['kind'] and along < reach and side < ROW + bend and abs(math.cos(b['psi'] - a['psi'])) > SAME_WAY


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
      out.append({'kind': v.kind.split()[-1], 'through': v.through, 'n': max(on[s]['n'] for s in mine), 'arrows': len(mine), 'xy': np.array(pts)})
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
  for v in lanes(merged(seen, went)):
    lat, lon = to_latlon(v['xy'][:, 0], v['xy'][:, 1])
    out.append({'k': 'turnlane', 'd': v['kind'], 't': v['through'], 'n': v['n'], 'a': v['arrows'], 'p': np.round(np.c_[lat, lon], DECIMALS).tolist()})
  return out
