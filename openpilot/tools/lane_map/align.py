#!/usr/bin/env python3
"""Align drives of the same roads to each other by what they saw, not by where GPS put them.

  align.py <drive dir> [...] [--onto <aligned drive dir> ...] [--holdout] [--plot align.png]

Each dir needs lane_map_inputs.npz (extract.py) and trajectory.npz (odometry.py); the result is written to
alignment.npz in each. With --onto, the drives given there keep the corrections in their alignment.npz and only the
other drives are solved, against them: a new drive costs one pass over the map's drives instead of every pair again.

Every drive gets a smooth 2D correction field d(s): east and north offsets at knots every KNOT metres of its own
distance, linearly interpolated. Wherever two drives (or one drive twice) cover the same road, measurements say how
their corrections must differ, each as u . (d_B(s_B) - d_A(s_A)) [+ c] = value in raw (uncorrected) coordinates:

  same direction
  lane      u = A's lane normal. B's ego lane center lies a whole number of lanes from A's: the drives' own lane
            changes are known within a lane group (lanes.py); the remaining integer for each pair of groups comes
            from the road edges, else through a third drive whose integers to both are known, else, once aligned,
            from the alignment itself (held from then on, and dropped if the alignment later disagrees). One missed
            lane change would put the rest of a group, kilometres of it, a lane off, so where the edges say that the
            integer changes along the way the pair is split there and each stretch decided on its own. What is still
            open then gets the likeliest whole number (nearest()): between two of them it is wrong for sure.
  edge      u = A's lane normal. The same road edge seen by both: no lane ambiguity, but noisier.
  street    the same where either drive sees no lane lines: unmarked streets, which nothing else ties sideways. Both
            edges must move together (a parked car moves one).
  along     u = A's direction. The along-road shift that best matches B's road grade and curvature, together, to
            A's over a window; only sharp matches count, and a window whose grade and curvature both lock but
            disagree is dropped.
  opposite direction
  center    u = A's lane normal. On an undivided road the line left of both cars is the same paint: it is compared where
            each drive sees road beyond it, once each direction is aligned in itself.
  opp_along as along, with B's profiles reversed and negated.
  opp_edge  checked, not solved for. Both drives' left road edges face the same median; their separation c is
            unknown but steady, one per stretch of up to NUIS_CHUNK. On the first drives it varied by a metre
            within a stretch and, at any weight, made held-out lanes worse: the lanes and the along-road
            measurements already predict it to ~0.6 m. It is reported as a cross-check between directions.

A second-difference prior keeps each field smooth, and a weak prior pulls it to zero, so that the drives' mean
correction is zero: the map sits at the average of the drives' GPS. The problem is linear; it is solved by robust
(Huber) least squares, then the drives are re-matched with the new corrections and it is solved again. From the
second pass on, a measurement far from the current alignment (GATE_*) is dropped: a ramp, a bad frame, a false lock.
"""
import argparse
import math
import os
from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp
from scipy.ndimage import uniform_filter1d
from scipy.sparse.linalg import cg, spsolve
from scipy.spatial import cKDTree

from openpilot.starpilot.lane_map.geometry import GPS_POS_LAG, LEVER
from openpilot.tools.lane_map import parallel
from openpilot.tools.lane_map.lanes import MIN_LINE_PROB as LINE_PROB, observe, LaneObservations
from openpilot.tools.lane_map.odometry import Trajectory

KNOT = 50.0            # m between correction knots
SIG_LANE = 0.3         # m, one lane-center measurement (they are correlated frame to frame, hence thinned and loose)
SIG_EDGE = 1.0         # m
SIG_STREET = 0.6       # m, both edges of an unmarked street, each drive seeing the same width
STREET_WIDTH_TOL = 1.0  # m, how closely the two drives must agree on that width
STREET_MATCH_DIST = 12.0  # m
SIG_ALONG = 2.0        # m
SIG_OPP_ALONG = 10.0   # m, between opposite directions: the same few metres wrong for every pair of drives past a place, not
                       # noise that averages out. At 2 m they outvoted the wheels and stretched roads by 3 m in 700
CURV_LAG = 0.09        # s: how late the car has the road's curvature, past LEVER ...
GRADE_BEHIND, GRADE_LAG = 1.45, 0.03  # m, s ... and its grade; from opposite drives over 20 routes, by their speed
SIG_SLOPE = 0.25       # m, first difference between consecutive knots: GPS error between drives drifts ~5 m/km at
                       # most, while a ramp converging on a road closes ~20 m/km; the field must not absorb that
SIG_SMOOTH = 0.5       # m, second difference of the correction between consecutive knots
GATE_LANE = 1.0        # m, once aligned a lane match missing by more is a different roadway (ramp) or a bad frame
GATE_EDGE = 3.0        # m
GATE_ALONG = 8.0       # m, a grade/curvature lock further off is a false one (they sit near the +-ALONG_MAX edge)
MAX_EDGE_OFFSET = 12.0  # m: raw road-edge disagreement above this means parallel carriageways, not GPS error
MAX_LANE_OFFSET = 12.0  # m: pass-1 lane measurement above this is rejected as a separate carriageway/ramp
MAX_LATERAL_RATE = 0.020  # m/m: raw lateral offset between drives changing faster than this over SLOPE_SPAN means
                          # the roads converge or diverge (a ramp), which no position error between drives explains. On
                          # 20 drives one road's reached 0.015-0.020 (0.4% of stretches) and none lay at 0.020-0.030
STREET_RATE = 0.035       # m/m, the same on unmarked streets: drives start and end there, their heading still 1-2 deg
                          # out, and the edges being equally far apart already tells a street from its side street
SLOPE_SPAN = 300.0     # m
SIG_PRIOR = 5.0        # m, each knot's pull to zero (GPS). Odometry now follows GPS to ~1 m; at 15 m a drive tied to no other
                       # drive sideways (route 10 on a ramp) drifted 9 m; 5 m held-out scored best, 3 m hurt lanes
HUBER_K = 2.0
MATCH_DIST = 30.0      # m, how far apart (after the current correction) two drives can be and still be matched
OPP_MATCH_DIST = 50.0  # m, the same for opposite directions: a divided highway's carriageways are 15-35 m apart
HEADING_R = 50.0       # m per unit heading vector in the matching tree: points travelling another way are far
SELF_SEP = 500.0       # m of own distance between the two passes of a drive over the same road
SAMPLE = 10.0          # m between lateral measurements
EDGE_MAX_STD = 1.0     # m, model road-edge std above which an edge is not used
LANE_TOL = 0.3         # lanes: how close to a whole number a group pair's offset must be to fix its integer
LANE_TOL_ALIGNED = 0.2  # lanes, the same when the alignment alone decides it
EDGE_CORR = 100.0      # m over which a drive's edge errors are correlated: one independent sample per this
LANE_MARGIN = 3.0      # standard errors between the edges' lanes apart and the nearest half lane
NEAR_SIGMA = 1.5       # m, two drives' difference by GPS, where nothing settles how many lanes apart they are ...
NEAR_EDGES, NEAR_EDGES_CAP = 0.3, 4.0  # lanes, sigmas squared: ... and what the edges say of it, too little to settle it
NEAR_STEP = 6.0        # sigmas squared against another number than the stretch before or after has, of the same lane groups
NEAR_MARGIN = (1.0, 0.3, 0.0)  # how much better than the next number, by aligned pass: the clear ones first, they move the others
NEAR_LANES = 2         # lanes apart at most: past that the two share no line
GATE_NEAR = 2.5        # m, as GATE_LANE for these: half a lane and some, as they start up to half a lane off
STRETCH_SIGMA = 0.2    # lanes, one edge reading of the lanes apart ...
STRETCH_CAP = 3.0      # ... which counts no more than this many sigmas against a number of lanes
STRETCH_CORR = 50.0    # m of road that are worth one reading of each edge
STRETCH_COST = 6.0     # log odds against the number of lanes changing between two samples
NUIS_CHUNK = 1000.0    # m of B's distance sharing one opposite-direction edge separation
CENTER_WINDOW = 100.0  # m of B's distance judged together: is the line left of both cars one and the same?
CENTER_ROAD = 2.0      # m of road each drive has to see beyond it: a median or a barrier ends the road there
CENTER_SPREAD = 0.25   # m, median deviation within a window
CENTER_CROSS = 0.8     # m between what the two lines say, seen crosswise: the road's crown makes the far one look nearer
CENTER_MATCH_DIST = 16.0  # m
CENTER_FIRST = (-0.9, 2.5)  # m, how far left of A's line B's may be by GPS, when they are first tied. GPS puts a car right of where
                       # it is, by 0.4 m (median of 26 drives) on two-way roads; a center turn lane is 3 m and more
ALONG_WINDOW = 300     # m
ALONG_STEP = 100       # m
ALONG_MAX = 40         # m, shift search range
ALONG_SHARP = 0.35     # best / median window error for a match to count
ALONG_AGREE = 5.0      # m, grade and curvature both locked further apart than this: the window is dropped
ALONG_INFORM = 0.6     # best / median error for a cue to take part in a window's joint cost at all: a flat one
                       # (grade on a level road, curvature on a straight) would only blur the other's minimum
SLOPE_SPLIT = 1001     # m: grade on shorter scales from the device pitch, longer from GPS altitude. On route 11 the two
                       # agree at 1 km (r 0.96; pitch = 1.05 x altitude slope - 0.043 rad of mount offset)
ITERATIONS = 4
HOLDOUT_BLOCK = 1000.0  # m
KINDS = ('lane', 'edge', 'street', 'along', 'opp_edge', 'opp_along', 'center')


def road_profiles(d, tr: Trajectory) -> dict:
  """Position, heading, grade and curvature at 1 m spacing along the drive. 'grade' is high-passed (for matching
  drives to each other), 'slope' is the absolute grade (rad, uphill positive; NaN without GPS altitude)."""
  s = np.arange(0, tr.s[-1], 1.0)
  t = np.interp(s, tr.s, tr.t)
  pitch = np.interp(t, d['dm_t'], d['dm_pitch']) if 'dm_t' in d and len(d['dm_t']) else np.zeros(len(s))
  a = np.interp(t, d['cs_t'], d['cs_a']) if 'cs_t' in d and len(d['cs_t']) else np.zeros(len(s))
  # High-pass acceleration and pitch so road hills do not confound the squat/dive regression
  ok_ap = np.isfinite(a) & np.isfinite(pitch)
  if ok_ap.sum() >= 20:
    a0 = np.where(ok_ap, a, 0.0)
    p0 = np.where(ok_ap, pitch, 0.0)
    a_hp = a0 - uniform_filter1d(a0, 31)
    p_hp = p0 - uniform_filter1d(p0, 31)
    if np.std(a_hp[ok_ap]) > 0.05:
      squat = float(np.clip(np.polyfit(a_hp[ok_ap], p_hp[ok_ap], 1)[0], -0.2, 0.2))
      pitch = np.where(ok_ap, pitch - squat * a, np.nan)
  # The car takes the road's heading where its rear axle is, LEVER behind the device these positions are of, and its grade
  # between the axles; both are then measured a little late. That cancels between drives in one direction and doubles
  # between opposite ones: their locks were 2.0 m (curvature) and 3.3 m (grade) off what the drives of one direction
  # agree on, and stretched the map along the road by up to 2 m to make up for it
  late = np.interp(t, tr.t, tr.v)
  pitch = np.interp(s + GRADE_BEHIND + GRADE_LAG * late, s, pitch)
  slope = np.full(len(s), np.nan)
  if len(d['gps_t']) >= 2 and 'gps_alt' in d:
    # absolute grade: pitch below SLOPE_SPLIT (its mount offset, a constant, is a long-scale term), GPS altitude above
    alt_raw = np.interp(t - GPS_POS_LAG, d['gps_t'], d['gps_alt'])
    # mask altitude jumps across stops (where t jumps sharply while s moves 1 m)
    alt_ok = np.isfinite(alt_raw) & np.r_[True, np.diff(t) < 2.0]
    if alt_ok.sum() > 20:
      alt_grad = np.gradient(uniform_filter1d(np.interp(s, s[alt_ok], alt_raw[alt_ok]), 201))
      pitch_f = np.nan_to_num(pitch, nan=0.0)
      slope = pitch_f - uniform_filter1d(pitch_f, SLOPE_SPLIT) + uniform_filter1d(alt_grad, SLOPE_SPLIT)
  psi = np.unwrap(np.interp(s, tr.s, tr.psi))
  road_psi = np.unwrap(np.interp(s + LEVER + CURV_LAG * late, tr.s, tr.psi))
  # across a data gap the profiles are interpolated, not measured; keep a margin for the filters
  in_gap = np.interp(s, tr.s, tr.gap.astype(float)) > 0
  bad = uniform_filter1d(in_gap.astype(float), 31) > 0
  return {
    's': s, 'xy': np.c_[np.interp(s, tr.s, tr.x), np.interp(s, tr.s, tr.y)], 'psi': psi,
    'grade': np.where(bad, np.nan, uniform_filter1d(pitch, 9) - uniform_filter1d(pitch, 1001)),
    'curv': np.where(bad, np.nan, uniform_filter1d(np.gradient(road_psi), 15)),
    'slope': np.where(bad, np.nan, slope),
  }


@dataclass
class Drive:
  name: str
  path: str
  obs: LaneObservations
  prof: dict
  gaps: np.ndarray  # (n, 2) m, distance spans of data gaps: odometry does not connect across them
  fixed: bool = False  # part of the map: its correction is loaded and held
  knots: np.ndarray = field(init=False)
  dxy: np.ndarray = field(init=False)  # (n_knots, 2)

  def __post_init__(self):
    self.knots = np.arange(0.0, self.prof['s'][-1] + KNOT, KNOT)
    self.dxy = np.zeros((len(self.knots), 2))
    if self.fixed:
      a = np.load(os.path.join(self.path, 'alignment.npz'))
      if not np.allclose(a['knots'], self.knots):
        raise SystemExit(f'{self.name}: alignment.npz does not match this drive; align it again')
      self.dxy = a['dxy']

  @classmethod
  def load(cls, path: str, fixed: bool = False) -> 'Drive':
    d = np.load(os.path.join(path, 'lane_map_inputs.npz'))
    tr = Trajectory.load(os.path.join(path, 'trajectory.npz'))
    edges = np.diff(np.r_[0, tr.gap.astype(np.int8), 0])
    a, b = np.flatnonzero(edges == 1), np.minimum(np.flatnonzero(edges == -1), len(tr.s) - 1)
    return cls(os.path.basename(os.path.normpath(path)), path, observe(d, tr), road_profiles(d, tr), np.c_[tr.s[a], tr.s[b]],
               fixed)

  def broken(self, s0: float, s1: float) -> bool:
    """Whether a data gap lies within [s0, s1]."""
    return bool(np.any((self.gaps[:, 1] >= s0) & (self.gaps[:, 0] <= s1)))

  def offset(self, s: np.ndarray) -> np.ndarray:
    return np.c_[np.interp(s, self.knots, self.dxy[:, 0]), np.interp(s, self.knots, self.dxy[:, 1])]

  def save(self):
    np.savez_compressed(os.path.join(self.path, 'alignment.npz'), knots=self.knots, dxy=self.dxy)


@dataclass
class Measurements:
  kind: list = field(default_factory=list)   # one of KINDS
  a: list = field(default_factory=list)      # drive index
  sa: list = field(default_factory=list)
  b: list = field(default_factory=list)
  sb: list = field(default_factory=list)
  u: list = field(default_factory=list)      # (2,)
  value: list = field(default_factory=list)
  sigma: list = field(default_factory=list)
  nuis: list = field(default_factory=list)   # index of an unknown added to the measurement, -1 none
  n_nuis: int = 0

  def add(self, kind, a, sa, b, sb, u, value, sigma, nuis=None):
    n = len(value)
    self.kind += [kind] * n
    self.a += [a] * n
    self.b += [b] * n
    self.sa += list(sa)
    self.sb += list(sb)
    self.u += list(u)
    self.value += list(value)
    self.sigma += list(np.broadcast_to(sigma, (n,)))
    self.nuis += [-1] * n if nuis is None else list(nuis)

  def new_nuisances(self, n: int) -> int:
    first = self.n_nuis
    self.n_nuis += n
    return first

  def arrays(self):
    return (np.array(self.kind), np.array(self.a, dtype=int), np.array(self.sa), np.array(self.b, dtype=int),
            np.array(self.sb), np.array(self.u).reshape(-1, 2), np.array(self.value), np.array(self.sigma),
            np.array(self.nuis, dtype=int))


def thin(s: np.ndarray, idx: np.ndarray, step: float) -> np.ndarray:
  """The first of idx in each step of distance."""
  if len(idx) == 0:  # e.g. a drive that never saw a usable left road edge
    return idx
  b = np.floor(s[idx] / step)
  return idx[np.r_[True, b[1:] != b[:-1]]]


def edge_xy(o: LaneObservations, i, k):
  rv = np.c_[np.sin(o.psi[i]), -np.cos(o.psi[i])]
  return o.car_xy[i] + o.edges[i, k][:, None] * rv


def match(xa, psia, xb, psib, opposite: bool, max_dist: float, min_cos: float, sa=None, sb=None,
          tree: cKDTree | None = None):
  """For each B point, the nearest A point travelling the same (or the opposite) way; -1 for none.

  Heading is part of the search, so a drive that covered the road both ways is matched to the right pass. With sa and
  sb (A and B are the same drive) the two points must be SELF_SEP apart along it and A's the earlier."""
  sg = -1.0 if opposite else 1.0
  if tree is None:
    tree = cKDTree(np.c_[xa, HEADING_R * np.cos(psia), HEADING_R * np.sin(psia)])
  q = np.c_[xb, sg * HEADING_R * np.cos(psib), sg * HEADING_R * np.sin(psib)]
  # nothing further than this passes the tests below, and bounding the search is most of its speed
  reach = 1.0 + np.hypot(max_dist, HEADING_R * np.sqrt(2.0 * (1.0 - min_cos)))
  if sa is None:
    _, j = tree.query(q, distance_upper_bound=reach)
    j = np.where(j < len(xa), j, -1)
  else:
    _, jj = tree.query(q, k=8, distance_upper_bound=reach)
    found = jj < len(xa)
    jj = np.minimum(jj, len(xa) - 1)
    okk = found & (sa[jj] < sb[:, None] - SELF_SEP)
    j = np.where(okk.any(1), jj[np.arange(len(q)), np.argmax(okk, 1)], 0)
    j[~okk.any(1)] = -1
  ok = j >= 0
  jc = np.maximum(j, 0)
  ok &= np.hypot(*(xa[jc] - xb).T) < max_dist
  ok &= sg * np.cos(psib - psia[jc]) > min_cos
  return np.where(ok, j, -1)


def parallel_roads(s: np.ndarray, *values: np.ndarray, rate: float | None = None) -> np.ndarray:
  """Per sample: whether the raw lateral offsets around it change slowly enough to be the same road.

  Uses the first of values with an estimate there; samples with no estimate are kept."""
  order = np.argsort(s)
  ss = s[order]
  out = np.ones(len(s), dtype=bool)
  undecided = np.ones(len(s), dtype=bool)
  lo, hi = np.searchsorted(ss, ss - SLOPE_SPAN / 2), np.searchsorted(ss, ss + SLOPE_SPAN / 2)
  x = ss - (ss[len(ss) // 2] if len(ss) else 0.0)
  for v in values:
    y = v[order]
    ok = np.isfinite(y)
    if not ok.any():
      continue
    # least-squares slope over each window from running sums
    yy = np.where(ok, y - np.median(y[ok]), 0.0)
    n, sx, sy, sxx, sxy = (np.r_[0.0, np.cumsum(c)][hi] - np.r_[0.0, np.cumsum(c)][lo]
                           for c in (ok.astype(float), x * ok, yy, x * x * ok, x * yy))
    at = np.flatnonzero(ok)
    first, last = np.searchsorted(at, lo), np.searchsorted(at, hi) - 1
    span = np.where(last >= first, ss[at[np.minimum(last, len(at) - 1)]] - ss[at[np.minimum(first, len(at) - 1)]], 0.0)
    use = undecided & (n >= 8) & (span > SLOPE_SPAN / 3)
    slope = (n[use] * sxy[use] - sx[use] * sy[use]) / (n[use] * sxx[use] - sx[use] ** 2)
    out[order[use]] = np.abs(slope) <= (MAX_LATERAL_RATE if rate is None else rate)
    undecided &= ~use
  return out


def bbox_overlap(A: 'Drive', B: 'Drive', margin: float = OPP_MATCH_DIST) -> bool:
  xa, xb = A.prof['xy'] + A.offset(A.prof['s']), B.prof['xy'] + B.offset(B.prof['s'])
  return bool(np.all(xa.min(0) - margin <= xb.max(0)) and np.all(xb.min(0) - margin <= xa.max(0)))


# --- lanes: same direction ---

@dataclass
class GroupPair:
  """One lane group of A against one of B, and what decides how many lanes apart they are."""
  sel: np.ndarray           # mask into the pair's matched samples
  bins: dict                # drive index -> set of EDGE_CORR bins of own distance it covers
  x_edges: float = np.nan   # lanes apart by the edges
  margin: float = 0.0       # standard errors from x_edges to the nearest half lane
  x_aligned: float = np.nan  # lanes apart left by the current alignment
  k: int | None = None
  how: str = 'unresolved'
  width: float = 3.5        # m, of its lanes
  rel: int = 0              # lanes apart where they are, less k: what each drive's own lane changes make it


@dataclass
class LateralPair:
  ai: int
  bi: int
  ja: np.ndarray
  jb: np.ndarray
  n: np.ndarray
  lat_raw: np.ndarray
  cur: np.ndarray
  w: np.ndarray
  rel: np.ndarray
  L: np.ndarray              # lanes apart, plus position error, in raw coordinates
  edges: list                # [(e_raw, ok)] left and right
  parallel: np.ndarray       # by the edges alone, for deciding integers
  groups: dict               # (ga, gb, stretch) -> GroupPair


def _is_separate_carriageway(lat_raw, edges, sel, oa_edges, ob_edges) -> bool:
  """Detect parallel carriageways (e.g. express/collector or frontage roads) where raw road edges disagree by more
  than MAX_EDGE_OFFSET, or where the two drives' carriageways do not overlap within MAX_EDGE_OFFSET."""
  meds = []
  for e_raw, ok in edges:
    m = sel & ok & np.isfinite(e_raw)
    if m.sum() >= 3:
      meds.append(abs(float(np.median(e_raw[m]))))
  if meds and min(meds) > MAX_EDGE_OFFSET:
    return True
  # Check interval overlap when both drives see both edges
  if oa_edges is not None and ob_edges is not None:
    both = sel & np.isfinite(oa_edges).all(1) & np.isfinite(ob_edges).all(1) & edges[0][1] & edges[1][1]
    if both.sum() >= 3:
      a_lo, a_hi = oa_edges[both, 0], oa_edges[both, 1]
      b_lo, b_hi = lat_raw[both] + ob_edges[both, 0], lat_raw[both] + ob_edges[both, 1]
      gap = np.maximum(b_lo - a_hi, a_lo - b_hi)
      if float(np.median(gap)) > MAX_EDGE_OFFSET:
        return True
  return False


def lateral_match(A: Drive, B: Drive, ai: int, bi: int, cache: dict | None = None) -> LateralPair | None:
  oa, ob = A.obs, B.obs
  if cache is not None and ('lat_ia', ai) in cache:
    ia, ca, tree = cache[('lat_ia', ai)]
  else:
    ia = np.flatnonzero(oa.group >= 0)
    if len(ia) == 0:
      return None
    ca = oa.center_xy[ia] + A.offset(oa.s[ia])
    tree = cKDTree(np.c_[ca, HEADING_R * np.cos(oa.lane_psi[ia]), HEADING_R * np.sin(oa.lane_psi[ia])])
    if cache is not None:
      cache[('lat_ia', ai)] = (ia, ca, tree)
  ib = thin(ob.s, np.flatnonzero(ob.group >= 0), SAMPLE)
  if len(ia) == 0 or len(ib) == 0:
    return None
  cb = ob.center_xy[ib] + B.offset(ob.s[ib])
  j = match(ca, oa.lane_psi[ia], cb, ob.lane_psi[ib], False, MATCH_DIST, 0.95, tree=tree)
  ja, jb = ia[j[j >= 0]], ib[j >= 0]
  if len(ja) == 0:
    return None
  n = oa.rvec[ja]
  lat_raw = ((ob.center_xy[jb] - oa.center_xy[ja]) * n).sum(1)
  cur = ((B.offset(ob.s[jb]) - A.offset(oa.s[ja])) * n).sum(1)  # what the current correction adds
  w = 0.5 * (oa.width[ja] + ob.width[jb])
  rel = ob.lane_rel[jb] - oa.lane_rel[ja]
  edges = []
  for k in (0, 1):
    e_raw = ((edge_xy(ob, jb, k) - edge_xy(oa, ja, k)) * n).sum(1)
    ok = (oa.edge_stds[ja, k] < EDGE_MAX_STD) & (ob.edge_stds[jb, k] < EDGE_MAX_STD)
    edges.append((e_raw, ok))
  parallel = parallel_roads(ob.s[jb], *(np.where(ok, -e_raw, np.nan) for e_raw, ok in edges))
  L = lat_raw - w * rel
  groups = {}
  for ga, gb in set(zip(oa.group[ja], ob.group[jb], strict=True)):
    both = np.flatnonzero((oa.group[ja] == ga) & (ob.group[jb] == gb))
    wg = np.median(w[both])
    x = np.array([np.where(ok & parallel, (L - e) / wg, np.nan)[both] for e, ok in edges]).T
    for q, part in enumerate(stretches(ob.s[jb[both]], x)):
      g = np.zeros(len(ja), dtype=bool)
      g[both[part]] = True
      gp = GroupPair(g, {ai: set(np.floor(oa.s[ja][g] / EDGE_CORR).astype(int)),
                         bi: set(np.floor(ob.s[jb][g] / EDGE_CORR).astype(int))})
      if _is_separate_carriageway(lat_raw, edges, g & parallel, oa.edges[ja], ob.edges[jb]):
        gp.how = 'separate carriageway'
      else:
        gp.x_edges, gp.margin = edges_lanes_apart(L, edges, g & parallel, wg, ob.s[jb])
        gp.x_aligned = np.median((L + cur)[g & parallel]) / wg if (g & parallel).any() else np.nan
        gp.width, gp.rel = float(wg), int(np.median(rel[g]))
      groups[(int(ga), int(gb), q)] = gp
  return LateralPair(ai, bi, ja, jb, n, lat_raw, cur, w, rel, L, edges, parallel, groups)


def stretches(s: np.ndarray, x: np.ndarray) -> list[np.ndarray]:
  """Sample indices of each stretch of road over which the lanes apart x (n, 2: by the left and the right edge, nan
  unseen) stay the same whole number: the likeliest sequence of them (Viterbi), where a change costs STRETCH_COST."""
  order = np.argsort(s, kind='stable')
  seen = x[np.isfinite(x)]
  if not len(seen):
    return [order]
  ks = np.arange(math.floor(np.percentile(seen, 1)), math.ceil(np.percentile(seen, 99)) + 1)
  miss = np.minimum(np.abs(x[order][:, :, None] - ks) / STRETCH_SIGMA, STRETCH_CAP) ** 2
  cost = 0.5 * np.nansum(miss, axis=1) * SAMPLE / STRETCH_CORR
  best, came = cost[0], np.zeros(cost.shape, dtype=int)
  for i in range(1, len(order)):
    low = int(np.argmin(best))
    came[i] = np.where(best <= best[low] + STRETCH_COST, np.arange(len(ks)), low)
    best = np.minimum(best, best[low] + STRETCH_COST) + cost[i]
  k = np.zeros(len(order), dtype=int)
  k[-1] = int(np.argmin(best))
  for i in range(len(order) - 1, 0, -1):
    k[i - 1] = came[i, k[i]]
  return np.split(order, np.flatnonzero(np.diff(k)) + 1)


def edges_lanes_apart(L, edges, g, wg, sb) -> tuple[float, float]:
  """Lanes apart by the road edges, and how many standard errors that is from the nearest half lane.

  Edge errors are correlated along the road, so the standard error counts one sample per EDGE_CORR covered. The left
  and right edges must agree on the whole number where both are seen."""
  per_edge, xs, bins = [], [], set()
  for e, ok in edges:
    sel = g & ok
    if sel.sum() >= 3:
      x = (L - e)[sel] / wg
      per_edge.append(round(float(np.median(x))))
      xs.append(x)
      bins |= set(np.floor(sb[sel] / EDGE_CORR).astype(int))
  if not xs or len(set(per_edge)) > 1:
    return np.nan, 0.0
  x = np.concatenate(xs)
  med = float(np.median(x))
  spread = max(1.4826 * float(np.median(np.abs(x - med))), 0.05)
  se = 1.25 * spread / np.sqrt(len(bins))
  return med, (0.5 - abs(med - round(med))) / se


def resolve(pairs: list[LateralPair], drives: list[Drive], aligned: bool, state: dict):
  """Decides each group pair's lanes apart: edges, then a third drive, then the alignment (held across iterations).

  Alignment-held decisions in `state` are keyed by (a, ga, b, gb) -> list of (bins_b, value) so that a Viterbi stretch
  splitting or merging between iterations does not collide on an unstable positional index q.
  """
  gps = {(p.ai, ga, p.bi, gb, q): gp for p in pairs for (ga, gb, q), gp in p.groups.items()}
  known = {}                 # (drive, group) -> [(drive, group, lanes to it, pair)], as the edges say
  for (a, ga, b, gb, _), gp in gps.items():
    if gp.how == 'separate carriageway':
      continue
    if np.isfinite(gp.x_edges) and abs(gp.x_edges - round(gp.x_edges)) <= LANE_TOL and gp.margin >= LANE_MARGIN:
      gp.k, gp.how = round(gp.x_edges), 'edges'
      known.setdefault((a, ga), []).append((b, gb, gp.k, gp))
      known.setdefault((b, gb), []).append((a, ga, -gp.k, gp))

  # a third drive's group C:gc seen together with both: A -> C -> B
  for (a, ga, b, gb, _), gp in gps.items():
    if gp.k is not None or gp.how == 'separate carriageway':
      continue
    found = {}               # lanes apart -> the drives that say so
    for c, gc, k_ac, p_ac in known.get((a, ga), ()):
      for c2, gc2, k_bc, p_bc in known.get((b, gb), ()):
        if (c, gc) == (c2, gc2) and c not in (a, b) and \
           gp.bins[a] & p_ac.bins[a] and gp.bins[b] & p_bc.bins[b] and p_ac.bins[c] & p_bc.bins[c]:
          found.setdefault(k_ac - k_bc, []).append(drives[c].name[:8])
    if len(found) == 1:
      k, names = next(iter(found.items()))
      gp.k, gp.how = k, 'via ' + ', '.join(dict.fromkeys(names))
    elif found:
      gp.how = 'conflict (third drives disagree)'

  # the alignment, once there is one; the first decision is held, and a later disagreement drops the pair
  for (a, ga, b, gb, _), gp in gps.items():
    if gp.k is not None or gp.how.startswith('conflict') or gp.how == 'separate carriageway':
      continue
    if not aligned or not np.isfinite(gp.x_aligned):
      continue
    k = round(gp.x_aligned)
    fits = abs(gp.x_aligned - k) <= LANE_TOL_ALIGNED
    skey = (a, ga, b, gb)
    entries = state.setdefault(skey, [])
    bins_b = gp.bins[b]
    # match the previous entry for this (a, ga, b, gb) with the largest station-bin overlap
    match_idx, best_ov = None, 0
    for idx, (eb, _) in enumerate(entries):
      ov = len(eb & bins_b)
      if ov > best_ov:
        match_idx, best_ov = idx, ov
    prev = entries[match_idx][1] if match_idx is not None else None
    if prev == 'conflict' or (prev is not None and (not fits or k != prev)):
      entries[match_idx] = (entries[match_idx][0] | bins_b, 'conflict')
      gp.how = 'conflict (alignment moved)'
    elif fits:
      if match_idx is not None:
        entries[match_idx] = (entries[match_idx][0] | bins_b, k)
      else:
        entries.append((set(bins_b), k))
      gp.k, gp.how = k, 'aligned'
  if aligned:
    nearest(gps, state)


def nearest(gps: dict, state: dict):
  """The likeliest whole number of lanes for the pairs nothing else settled, though both drives see the lines.

  Without it their lines count for nothing: a drive stays where GPS put it, up to half a lane off, for as long as the
  road's edges are far or hidden, and the map gets a second set of lines between the others'. Two drives of a five-lane
  road did so for 1.6 km, their edges 0.30 lanes from a whole number. On the lines but in the wrong lane is the lesser
  fault: only an outer line is then extra. One pair decides at a time, the clearest first, and what others then imply
  through a third drive is taken from them."""
  left = {}
  for key, gp in gps.items():
    beside = [gps[n].k for n in (key[:4] + (key[4] - 1,), key[:4] + (key[4] + 1,)) if n in gps and gps[n].k is not None]
    if gp.k is None and gp.how != 'separate carriageway' and np.isfinite(gp.x_aligned) and gp.sel.sum() >= 5:
      ks = [k for k in range(math.floor(gp.x_aligned) - 1, math.ceil(gp.x_aligned) + 2) if abs(k + gp.rel) <= NEAR_LANES]
      cost = {k: ((gp.x_aligned - k) * gp.width / NEAR_SIGMA) ** 2 + NEAR_STEP * sum(k != n for n in beside) +
              (min(((gp.x_edges - k) / NEAR_EDGES) ** 2, NEAR_EDGES_CAP) if np.isfinite(gp.x_edges) else 0.0) for k in ks}
      best = sorted(cost, key=lambda k: cost[k])[:2]
      if best and abs(best[0] - gp.x_aligned) * gp.width <= GATE_NEAR:
        left[key] = (cost[best[1]] - cost[best[0]] if len(best) > 1 else 9.0, best[0], gp)
  if not left:
    return
  done: dict = {}
  for (a, ga, b, gb, _), gp in gps.items():
    if gp.k is not None:
      done.setdefault((a, ga), []).append((b, gb, gp.k, gp))
      done.setdefault((b, gb), []).append((a, ga, -gp.k, gp))
  passes = state['near passes'] = state.get('near passes', 0) + 1
  margin = NEAR_MARGIN[min(passes, len(NEAR_MARGIN)) - 1]
  held = state.setdefault('near', {})
  for key, (sure, k, gp) in sorted(left.items(), key=lambda q: -q[1][0]):
    a, ga, b, gb, _ = key
    votes: dict[int, int] = {}
    for c, gc, k_ac, p_ac in done.get((a, ga), ()):
      for c2, gc2, k_bc, p_bc in done.get((b, gb), ()):
        if (c, gc) == (c2, gc2) and c not in (a, b) and \
           gp.bins[a] & p_ac.bins[a] and gp.bins[b] & p_bc.bins[b] and p_ac.bins[c] & p_bc.bins[c]:
          votes[k_ac - k_bc] = votes.get(k_ac - k_bc, 0) + 1
    before = [kk for bins, kk in held.get((a, ga, b, gb), ()) if bins & gp.bins[b]]
    if votes:
      k, how = max(votes, key=lambda v: (votes[v], -abs(v - gp.x_aligned))), 'nearest, via others'
      if abs(k - gp.x_aligned) * gp.width > GATE_NEAR:
        continue
    elif before:
      k, how = before[0], 'nearest'
    elif sure >= margin:
      how = 'nearest'
    else:
      continue
    gp.k, gp.how = k, how
    held.setdefault((a, ga, b, gb), []).append((set(gp.bins[b]), k))
    done.setdefault((a, ga), []).append((b, gb, k, gp))
    done.setdefault((b, gb), []).append((a, ga, -k, gp))


def lateral_add(p: LateralPair, drives: list[Drive], m: Measurements, holdout, aligned: bool, gate: bool):
  A, B = drives[p.ai], drives[p.bi]
  keep_lane = np.zeros(len(p.ja), dtype=bool)
  separate = np.zeros(len(p.ja), dtype=bool)
  K0 = np.zeros(len(p.ja))
  reach = np.full(len(p.ja), GATE_LANE)
  for gp in p.groups.values():
    if gp.how == 'separate carriageway':
      separate |= gp.sel
    elif gp.k is not None:
      keep_lane |= gp.sel
      K0[gp.sel] = gp.k
      if gp.how.startswith('nearest'):
        reach[gp.sel] = GATE_NEAR
  hold = np.zeros(len(p.jb), dtype=bool) if holdout is None else holdout[p.bi](B.obs.s[p.jb])
  lane_value = p.w * (p.rel + K0) - p.lat_raw
  parallel = parallel_roads(B.obs.s[p.jb], np.where(keep_lane, lane_value, np.nan),
                            *(np.where(ok, -e_raw, np.nan) for e_raw, ok in p.edges))
  keep_lane &= parallel & ~separate
  gate_lane = (np.abs(p.cur - lane_value) <= reach) if aligned and gate else (np.abs(lane_value) <= MAX_LANE_OFFSET)
  sel = keep_lane & ~hold & gate_lane
  sa, sb = A.obs.s[p.ja], B.obs.s[p.jb]
  if sel.any():
    sig_lane = np.hypot(SIG_LANE, 0.15 * np.maximum(np.abs(K0[sel]) - 1.0, 0.0))
    m.add('lane', p.ai, sa[sel], p.bi, sb[sel], p.n[sel], lane_value[sel], sig_lane)
  for e_raw, ok in p.edges:
    raw_ok = np.abs(e_raw) <= MAX_EDGE_OFFSET
    gate_edge = (np.abs(p.cur + e_raw) <= GATE_EDGE) if aligned and gate else True
    sel = ok & raw_ok & ~separate & ~hold & gate_edge & parallel
    if sel.any():
      m.add('edge', p.ai, sa[sel], p.bi, sb[sel], p.n[sel], -e_raw[sel], SIG_EDGE)


def street(A: Drive, B: Drive, ai: int, bi: int, m: Measurements, holdout, aligned: bool, gate: bool):
  """Road edges where not both drives have a lane to compare (lateral_match needs one on each side)."""
  oa, ob = A.obs, B.obs
  ia = thin(oa.s, np.flatnonzero((oa.edge_stds < EDGE_MAX_STD).all(1) & np.isfinite(oa.edges).all(1) & (oa.moving)), 1.0)
  ib = thin(ob.s, np.flatnonzero((ob.edge_stds < EDGE_MAX_STD).all(1) & np.isfinite(ob.edges).all(1) & (ob.moving)), SAMPLE)
  if len(ia) == 0 or len(ib) == 0:
    return
  j = match(oa.car_xy[ia] + A.offset(oa.s[ia]), oa.psi[ia], ob.car_xy[ib] + B.offset(ob.s[ib]), ob.psi[ib], False, STREET_MATCH_DIST, 0.95)
  ja, jb = ia[j[j >= 0]], ib[j >= 0]
  new = (oa.group[ja] < 0) | (ob.group[jb] < 0)
  ja, jb = ja[new], jb[new]
  if len(ja) == 0:
    return
  n = np.c_[np.sin(oa.psi[ja]), -np.cos(oa.psi[ja])]
  left, right = (((edge_xy(ob, jb, k) - edge_xy(oa, ja, k)) * n).sum(1) for k in (0, 1))
  value = -0.5 * (left + right)
  sb = ob.s[jb]
  cur = ((B.offset(sb) - A.offset(oa.s[ja])) * n).sum(1)
  sel = (np.abs(left - right) < STREET_WIDTH_TOL) & parallel_roads(sb, value, rate=STREET_RATE)
  if holdout is not None:
    sel &= ~holdout[bi](sb)
  if aligned and gate:
    sel &= np.abs(cur - value) <= GATE_EDGE
  m.add('street', ai, oa.s[ja][sel], bi, sb[sel], n[sel], value[sel], SIG_STREET)


# --- road edges: opposite direction ---

def opposite_lateral(A: Drive, B: Drive, ai: int, bi: int, m: Measurements, holdout, aligned: bool, gate: bool):
  oa, ob = A.obs, B.obs
  ia = np.flatnonzero(oa.valid & (oa.edge_stds[:, 0] < EDGE_MAX_STD))
  ib = thin(ob.s, np.flatnonzero(ob.valid & (ob.edge_stds[:, 0] < EDGE_MAX_STD)), SAMPLE)
  if len(ia) == 0 or len(ib) == 0:
    return
  xa = oa.car_xy[ia] + A.offset(oa.s[ia])
  xb = ob.car_xy[ib] + B.offset(ob.s[ib])
  self_pair = ai == bi
  j = match(xa, oa.lane_psi[ia], xb, ob.lane_psi[ib], True, OPP_MATCH_DIST, 0.95,
            *((oa.s[ia], ob.s[ib]) if self_pair else ()))
  ja, jb = ia[j[j >= 0]], ib[j >= 0]
  if len(ja) < 8:
    return
  n = oa.rvec[ja]
  value = ((edge_xy(oa, ja, 0) - edge_xy(ob, jb, 0)) * n).sum(1)
  cur = ((B.offset(ob.s[jb]) - A.offset(oa.s[ja])) * n).sum(1)
  sb = ob.s[jb]
  keep = parallel_roads(sb, value)
  hold = np.zeros(len(jb), dtype=bool) if holdout is None else holdout[bi](sb)
  # stretches sharing one separation: contiguous along B, at most NUIS_CHUNK long
  brk = np.r_[True, np.diff(sb) > 2 * SAMPLE * 10]
  chunk = np.cumsum(brk) - 1
  start = sb[brk][chunk]
  chunk = chunk * 1000 + np.floor((sb - start) / NUIS_CHUNK).astype(int)
  sel = keep & ~hold
  if aligned and gate:
    for c in np.unique(chunk[sel]):
      cs = sel & (chunk == c)
      sep = np.median(value[cs] - cur[cs])
      sel[cs] &= np.abs(cur[cs] + sep - value[cs]) <= GATE_EDGE
  ids = np.unique(chunk[sel])
  ok_ids = [c for c in ids if (sel & (chunk == c)).sum() >= 8]  # a separation needs several samples to say anything
  sel &= np.isin(chunk, ok_ids)
  if not sel.any():
    return
  first = m.new_nuisances(len(ok_ids))
  nuis = first + np.searchsorted(ok_ids, chunk[sel])
  m.add('opp_edge', ai, oa.s[ja][sel], bi, sb[sel], n[sel], value[sel], SIG_EDGE, nuis)


# --- the center line: opposite directions ---

def center_line(A: Drive, B: Drive, ai: int, bi: int, m: Measurements, holdout, aligned: bool, gate: bool, tied: bool):
  """The line left of both cars on an undivided road is the same paint, seen from either side.

  Every drive of one direction shares GPS's error to the car's side, so without this the two directions of a road stay
  as far apart as that error makes them, however many drives there are. Lines past the center line are not compared: the
  road's crown makes them look up to 0.6 m nearer."""
  oa, ob = A.obs, B.obs
  seen_a, seen_b = ((o.line_probs[:, :2] > LINE_PROB) & np.isfinite(o.lines[:, :2]) for o in (oa, ob))
  ia = np.flatnonzero(oa.moving & seen_a[:, 1])
  ib = thin(ob.s, np.flatnonzero(ob.moving & seen_b[:, 1]), SAMPLE)
  if len(ia) < 10 or len(ib) < 5:
    return
  xa, xb = oa.car_xy[ia] + A.offset(oa.s[ia]), ob.car_xy[ib] + B.offset(ob.s[ib])
  j = match(xa, oa.psi[ia], xb, ob.psi[ib], True, CENTER_MATCH_DIST, 0.985, *((oa.s[ia], ob.s[ib]) if ai == bi else ()))
  ok = j >= 0
  ja, jb = ia[j[ok]], ib[ok]
  if len(ja) < 5:
    return
  n = np.c_[np.sin(oa.psi[ja]), -np.cos(oa.psi[ja])]
  lat = ((xb[ok] - xa[j[ok]]) * n).sum(1)
  LA = np.where(seen_a[ja], oa.lines[ja, :2], np.nan)                  # [the line past the left one, the left one] of A ...
  LB = lat[:, None] - np.where(seen_b[jb], ob.lines[jb, :2], np.nan)   # ... and of B, whose left is A's right
  edge_a = np.where(oa.edge_stds[ja, 0] < EDGE_MAX_STD, oa.edges[ja, 0], np.nan)
  edge_b = lat - np.where(ob.edge_stds[jb, 0] < EDGE_MAX_STD, ob.edges[jb, 0], np.nan)
  sb = ob.s[jb]
  cur = ((B.offset(sb) - A.offset(oa.s[ja])) * n).sum(1)
  hold = np.zeros(len(jb), dtype=bool) if holdout is None else holdout[bi](sb)
  # how far B has to move to A's right: both next to the center line, or two lines the other way around (a center turn lane, or
  # one of the drives a lane further out)
  same = LA[:, 1] - LB[:, 1]
  cross = np.c_[LA[:, 1] - LB[:, 0], LA[:, 0] - LB[:, 1]]
  lo, hi = (-GATE_LANE, GATE_LANE) if tied else CENTER_FIRST
  apart = np.full(len(jb), np.nan)
  block = np.floor(sb / CENTER_WINDOW)

  def beyond(w, col) -> bool:
    """Whether each drive sees CENTER_ROAD of road past its line col: past a median or a barrier it sees none."""
    room = LA[w, col] - edge_a[w], edge_b[w] - LB[w, col]
    return all(np.isfinite(r).sum() >= 3 and np.nanmedian(r) >= CENTER_ROAD for r in room)

  def fits(d) -> bool:
    med = np.nanmedian(d)
    return bool(np.nanmedian(np.abs(d - med)) <= CENTER_SPREAD and (lo <= med <= hi if gate else abs(med) <= 3.0))

  for k in np.unique(block):
    w = np.flatnonzero((block == k) & ~hold)
    if len(w) < 5:
      continue
    if fits(same[w]) and beyond(w, 1):
      apart[w] = same[w]
    else:
      both = w[np.isfinite(cross[w]).all(1)]
      if len(both) >= 5 and fits(cross[both].mean(1)) and abs(np.median(cross[both, 0] - cross[both, 1])) < CENTER_CROSS and beyond(both, 0):
        apart[both] = cross[both].mean(1)
    med = np.nanmedian(apart[w]) if np.isfinite(apart[w]).any() else np.nan
    apart[w[~(np.abs(apart[w] - med) < 0.5)]] = np.nan
  sel = np.isfinite(apart)
  if sel.any():
    m.add('center', ai, oa.s[ja][sel], bi, sb[sel], n[sel], (cur + apart)[sel], SIG_LANE)


# --- along the road ---

def along(A: Drive, B: Drive, ai: int, bi: int, m: Measurements, holdout, opposite: bool, stats: dict,
          aligned: bool = False, gate: bool = True, cache: dict | None = None):
  pa, pb = A.prof, B.prof
  sub = 5  # A's tree at 5 m: the shift search below refines it
  if cache is not None and ('along_ia', ai) in cache:
    xa, psia, sa_sub, tree = cache[('along_ia', ai)]
  else:
    xa = pa['xy'] + A.offset(pa['s'])
    psia = pa['psi'][::sub]
    sa_sub = pa['s'][::sub]
    tree = cKDTree(np.c_[xa[::sub], HEADING_R * np.cos(psia), HEADING_R * np.sin(psia)])
    if cache is not None:
      cache[('along_ia', ai)] = (xa, psia, sa_sub, tree)
  xb = pb['xy'] + B.offset(pb['s'])
  self_pair = ai == bi
  j = match(xa[::sub], psia, xb, pb['psi'], opposite, OPP_MATCH_DIST if opposite else MATCH_DIST, 0.9,
            *((sa_sub, pb['s']) if self_pair else ()), tree=tree)
  same = j >= 0
  j = j * sub
  sg = -1 if opposite else 1
  half = ALONG_WINDOW // 2
  shifts = np.arange(-ALONG_MAX, ALONG_MAX + 1)
  for c in range(0, len(pb['s']) - ALONG_WINDOW, ALONG_STEP):
    w = np.arange(c, c + ALONG_WINDOW)
    cb = c + half
    if same[w].mean() < 0.95 or not same[cb]:
      continue
    if holdout is not None and holdout[bi](pb['s'][cb:cb + 1])[0]:
      continue
    ac = j[cb]
    ia = ac + sg * (w - cb)[None, :] + shifts[:, None]  # (shift, window)
    inside = (ia.min(1) >= 0) & (ia.max(1) < len(pa['s']))
    iac = np.clip(ia, 0, len(pa['s']) - 1)
    cost, weight, locks = np.zeros(len(shifts)), 0.0, {}
    for kind in ('grade', 'curv'):
      bv = sg * pb[kind][w]  # driven the other way, grade and curvature change sign
      if np.isnan(bv).any():
        continue
      errs = np.where(inside, np.mean((bv[None, :] - pa[kind][iac]) ** 2, axis=1), np.inf)
      errs[~np.isfinite(errs)] = np.inf
      fin = np.isfinite(errs)
      if fin.sum() < ALONG_MAX:
        continue
      med = float(np.median(errs[fin]))
      if med <= 1e-12:
        continue
      norm = errs / med
      k = int(np.argmin(norm))
      if norm[k] <= ALONG_SHARP and 0 < k < len(shifts) - 1:
        locks[kind] = shifts[k]
      if norm[k] > ALONG_INFORM:
        continue
      contrast = 1.0 - norm[k]  # the sharper cue counts for more
      cost = cost + contrast * norm
      weight += contrast
    if weight == 0:
      continue
    if len(locks) == 2 and abs(locks['grade'] - locks['curv']) > ALONG_AGREE:
      stats['disagree'] = stats.get('disagree', 0) + 1
      continue
    cost = cost / weight
    fin = np.isfinite(cost)
    if fin.sum() < ALONG_MAX:
      continue
    k = int(np.argmin(cost))
    if not 0 < k < len(cost) - 1 or cost[k] / np.median(cost[fin]) > ALONG_SHARP:
      continue
    e0, e1, e2 = cost[k - 1:k + 2]
    if not (np.isfinite(e0) and np.isfinite(e2)):
      # the best shift is next to one that runs off A's end (or onto its gaps): like a lock at the edge of the
      # search, the minimum may lie beyond it, so the window is dropped
      stats['at_end'] = stats.get('at_end', 0) + 1
      continue
    frac = 0.5 * (e0 - e2) / (e0 - 2 * e1 + e2) if e0 - 2 * e1 + e2 > 0 else 0.0
    sa = pa['s'][ac] + shifts[k] + frac  # B's window center is here on A
    if not 0 <= sa <= pa['s'][-1]:
      continue
    psi = np.interp(sa, pa['s'], pa['psi'])
    t = np.array([np.cos(psi), np.sin(psi)])
    raw_a = np.array([np.interp(sa, pa['s'], pa['xy'][:, 0]), np.interp(sa, pa['s'], pa['xy'][:, 1])])
    value = float(t @ (raw_a - pb['xy'][cb]))
    if aligned and gate and abs(t @ (B.offset(pb['s'][cb:cb + 1])[0] - A.offset(np.array([sa]))[0]) - value) > GATE_ALONG:
      stats['gated'] = stats.get('gated', 0) + 1
      continue
    m.add('opp_along' if opposite else 'along', ai, [sa], bi, [pb['s'][cb]], [t], [value], SIG_OPP_ALONG if opposite else SIG_ALONG)


class Calls:
  """Stands in for Measurements in a worker process: keeps what is added, for the parent to add in its own order."""

  def __init__(self):
    self.calls: list[tuple] = []
    self.n_nuis = 0

  def add(self, kind, a, sa, b, sb, u, value, sigma, nuis=None):
    self.calls.append((kind, a, sa, b, sb, u, value, sigma, nuis))

  def new_nuisances(self, n: int) -> int:
    first = self.n_nuis
    self.n_nuis += n
    return first

  def into(self, m: Measurements):
    first = m.new_nuisances(self.n_nuis)
    for *rest, nuis in self.calls:
      m.add(*rest, None if nuis is None else nuis + first)


def measure(drives: list[Drive], holdout, aligned: bool, gate: bool = True, state: dict | None = None):
  """All measurements between drives that share road: every pair, except two map drives; a drive with itself only
  the other way. Returns the measurements, the cross-checks (not solved for), the lane group pairs and a few counts."""
  m, checks = Measurements(), Measurements()
  pairs, stats = [], {}
  state = {} if state is None else state
  cache: dict = {}      # of one drive A, whose pairs come one after the other

  def pair(ab):
    ai, bi = ab
    A, B = drives[ai], drives[bi]
    if (A.fixed and B.fixed) or not bbox_overlap(A, B):
      return None
    if cache.get('of') != ai:
      cache.clear()
      cache['of'] = ai
    p, found, check, count = None, Calls(), Calls(), {'pairs': 1}
    if ai != bi:
      p = lateral_match(A, B, ai, bi, cache=cache)
      street(A, B, ai, bi, found, holdout, aligned, gate)
      along(A, B, ai, bi, found, holdout, False, count, aligned, gate, cache=cache)
    opposite_lateral(A, B, ai, bi, check, holdout, aligned, gate)
    if aligned:      # not before each direction is aligned in itself: all its drives are then the same bit off
      center_line(A, B, ai, bi, found, holdout, aligned, gate, state.get('tied', False))
    along(A, B, ai, bi, found, holdout, True, count, aligned, gate, cache=cache)
    return p, found, check, count

  for r in parallel.run(pair, [(ai, bi) for ai in range(len(drives)) for bi in range(ai, len(drives))], chunk=8):
    if r is None:
      continue
    p, found, check, count = r
    if p is not None:
      pairs.append(p)
    found.into(m)
    check.into(checks)
    for k, n in count.items():
      stats[k] = stats.get(k, 0) + n
  resolve(pairs, drives, aligned, state)
  if aligned:
    state['tied'] = True
  for p in pairs:
    lateral_add(p, drives, m, holdout, aligned, gate)
  return m, checks, pairs, stats


def interp_cols(knots, s):
  i = np.clip(np.searchsorted(knots, s) - 1, 0, len(knots) - 2)
  f = np.clip((s - knots[i]) / (knots[i + 1] - knots[i]), 0.0, 1.0)
  return i, f


def solve(drives: list[Drive], m: Measurements, iters: int = 4):
  """Sets every free drive's dxy; map drives (fixed) only contribute their known corrections."""
  free = [di for di, D in enumerate(drives) if not D.fixed]
  start = dict(zip(free, np.cumsum([0] + [2 * len(drives[di].knots) for di in free]), strict=False))
  nd = int(sum(2 * len(drives[di].knots) for di in free))
  kind, a, sa, b, sb, u, value, sigma, nuis = m.arrays()
  assert (nuis < 0).all(), 'nuisance unknowns are only for cross-checks'
  nv = nd
  n = len(value)
  rhs = value.copy()
  rows, cols, vals = [], [], []
  r = np.arange(n)
  for drv, s, sign in ((b, sb, 1.0), (a, sa, -1.0)):
    for di, D in enumerate(drives):
      sel = drv == di
      if not sel.any():
        continue
      if D.fixed:
        rhs[sel] -= sign * (D.offset(s[sel]) * u[sel]).sum(1)
        continue
      i, f = interp_cols(D.knots, s[sel])
      for comp in (0, 1):
        for idx, wt in ((i, 1 - f), (i + 1, f)):
          rows.append(r[sel])
          cols.append(start[di] + 2 * idx + comp)
          vals.append(sign * wt * u[sel, comp])
  if not vals:
    for di in free:
      drives[di].dxy = np.zeros((len(drives[di].knots), 2))
    return
  M = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, nv))

  # priors: first difference, second difference and zero, per drive and component (vectorized)
  pr_list, pc_list, pv_list, pw_list = [], [], [], []
  k = 0
  for di in free:
    D = drives[di]
    nk = len(D.knots)
    # precompute broken masks for pairs and triples
    brk1 = np.zeros(max(nk - 1, 0), dtype=bool)
    brk2 = np.zeros(max(nk - 2, 0), dtype=bool)
    if len(D.gaps):
      g0, g1 = D.gaps[:, 0][None, :], D.gaps[:, 1][None, :]
      if nk >= 2:
        s0, s1 = (D.knots[:-1] - KNOT)[:, None], (D.knots[1:] + KNOT)[:, None]
        brk1 = ((g1 >= s0) & (g0 <= s1)).any(1)
      if nk >= 3:
        s0, s1 = (D.knots[:-2] - KNOT)[:, None], (D.knots[2:] + KNOT)[:, None]
        brk2 = ((g1 >= s0) & (g0 <= s1)).any(1)
    ok1 = np.flatnonzero(~brk1)
    ok2 = np.flatnonzero(~brk2) + 1
    for comp in (0, 1):
      col = start[di] + 2 * np.arange(nk) + comp
      if len(ok1):
        rr = k + np.arange(len(ok1))
        pr_list.extend([rr, rr])
        pc_list.extend([col[ok1], col[ok1 + 1]])
        pv_list.extend([np.ones(len(ok1)), -np.ones(len(ok1))])
        pw_list.append(np.full(len(ok1), 1.0 / SIG_SLOPE))
        k += len(ok1)
      if len(ok2):
        rr = k + np.arange(len(ok2))
        pr_list.extend([rr, rr, rr])
        pc_list.extend([col[ok2 - 1], col[ok2], col[ok2 + 1]])
        pv_list.extend([np.ones(len(ok2)), -2.0 * np.ones(len(ok2)), np.ones(len(ok2))])
        pw_list.append(np.full(len(ok2), 1.0 / SIG_SMOOTH))
        k += len(ok2)
      rr = k + np.arange(nk)
      pr_list.append(rr)
      pc_list.append(col)
      pv_list.append(np.ones(nk))
      pw_list.append(np.full(nk, 1.0 / SIG_PRIOR))
      k += nk
  P = sp.csr_matrix((np.concatenate(pv_list), (np.concatenate(pr_list), np.concatenate(pc_list))), shape=(k, nv))
  Pw = sp.diags(np.concatenate(pw_list)) @ P
  PtP = (Pw.T @ Pw).tocsc()

  w = 1.0 / sigma
  x = np.zeros(nv)
  for _ in range(iters):
    Mw = sp.diags(w) @ M
    H = (Mw.T @ Mw).tocsc() + PtP
    b_rhs = Mw.T @ (w * rhs)
    if nv > 40_000:
      diag = np.maximum(H.diagonal(), 1e-12)
      M_inv = sp.diags(1.0 / diag)
      x_cg, info = cg(H, b_rhs, x0=x, rtol=1e-6, maxiter=2000, M=M_inv)
      x = x_cg if info == 0 else spsolve(H, b_rhs)
    else:
      x = spsolve(H, b_rhs)
    res = M @ x - rhs
    w = np.where(np.abs(res) <= HUBER_K * sigma, 1.0 / sigma,
                 np.sqrt(HUBER_K / (sigma * np.maximum(np.abs(res), 1e-9))))
  for di in free:
    drives[di].dxy = x[start[di]:start[di] + 2 * len(drives[di].knots)].reshape(-1, 2)


def residuals(drives, m: Measurements):
  """Measurement residuals under the drives' current corrections; each nuisance at its best (median) value."""
  kind, a, sa, b, sb, u, value, sigma, nuis = m.arrays()
  pred = np.zeros(len(value))
  for di, D in enumerate(drives):
    pred[b == di] += (D.offset(sb[b == di]) * u[b == di]).sum(1)
    pred[a == di] -= (D.offset(sa[a == di]) * u[a == di]).sum(1)
  res = pred - value
  for c in np.unique(nuis[nuis >= 0]):
    res[nuis == c] -= np.median(res[nuis == c])
  return kind, a, b, res


def summarize(title, drives, m: Measurements, checks: Measurements):
  kind, a, b, res = (np.r_[x, y] for x, y in zip(residuals(drives, m), residuals(drives, checks), strict=True))
  print(title + ' (opp_edge: cross-check only)')
  for k in KINDS:
    for ai, bi in sorted(set(zip(a[kind == k], b[kind == k], strict=True))):
      r = res[(kind == k) & (a == ai) & (b == bi)]
      print(f'  {k:9s} {drives[ai].name} / {drives[bi].name}: {len(r):5d}  |res| median {np.median(np.abs(r)):5.2f} m, ' +
            f'p90 {np.percentile(np.abs(r), 90):5.2f} m')


def main():
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('drives', nargs='+')
  p.add_argument('--onto', nargs='+', default=[], help='aligned drives to hold fixed and align the others against')
  p.add_argument('--holdout', action='store_true',
                 help=f'solve without every other {HOLDOUT_BLOCK:.0f} m block of each later drive, then score those blocks')
  p.add_argument('--plot')
  args = p.parse_args()
  drives = [Drive.load(path, fixed=True) for path in args.onto] + [Drive.load(path) for path in args.drives]

  holdout = None
  if args.holdout:
    holdout = [lambda s: (np.floor(np.asarray(s) / HOLDOUT_BLOCK) % 2) == 1 for _ in drives]

  m0, c0, _, _ = measure(drives, holdout, aligned=False)
  summarize('before (GPS only; map drives as aligned):', drives, m0, c0)
  before = residuals(drives, m0)
  state = {}
  for it in range(ITERATIONS):
    m, checks, pairs, stats = measure(drives, holdout, aligned=it > 0, state=state)
    if not m.kind:
      break
    solve(drives, m)
  summarize('after:', drives, m, checks)
  print(f'  {stats.get("pairs", 0)} drive pairs measured; along-road windows dropped: {stats.get("disagree", 0)} where ' +
        f'grade and curvature disagreed, {stats.get("gated", 0)} too far from the alignment')
  for pr in pairs:
    for (ga, gb, _), gp in sorted(pr.groups.items()):
      if gp.sel.sum() >= 20:
        x = f'edges say {gp.x_edges:+.2f} lanes ({gp.margin:.1f} se)' if np.isfinite(gp.x_edges) else 'no edges'
        print(f'  lane groups {drives[pr.ai].name}:{ga} / {drives[pr.bi].name}:{gb}: {gp.sel.sum()} samples, ' +
              f'{f"B is {gp.k:+d} lanes from A" if gp.k is not None else "lanes apart unknown"} ({gp.how}; {x})')
  for D in drives:
    if not D.fixed:
      print(f'  {D.name}: correction |d| median {np.median(np.hypot(*D.dxy.T)):.2f} m, max {np.hypot(*D.dxy.T).max():.2f} m')

  if args.holdout:
    full = [lambda s: np.zeros(np.shape(s), dtype=bool) for _ in drives]
    mh, ch, _, _ = measure(drives, full, aligned=True, gate=False, state=dict(state))  # score held-out blocks ungated
    kind, a, b, res = (np.r_[x, y] for x, y in zip(residuals(drives, mh), residuals(drives, ch), strict=True))
    sb = np.r_[mh.sb, ch.sb]
    held = (np.floor(sb / HOLDOUT_BLOCK) % 2) == 1
    print('held-out blocks (not used in the solve) vs used blocks; along-road locks beyond the gate counted apart:')
    for k in KINDS:
      for name, sel in (('held', held), ('used', ~held)):
        r = np.abs(res[(kind == k) & sel])
        false = r > GATE_ALONG if k in ('along', 'opp_along') else np.zeros(len(r), dtype=bool)
        if (~false).any():
          print(f'  {k:9s} {name}: {(~false).sum():5d}  |res| median {np.median(r[~false]):5.2f} m, ' +
                f'p90 {np.percentile(r[~false], 90):5.2f} m' + (f', {false.sum()} false locks' if false.any() else ''))
  else:
    for D in drives:
      if not D.fixed:
        D.save()

  if args.plot:
    plot(drives, before, residuals(drives, m), m0, m, args.plot)


def plot(drives, before, after, m0, m, out):
  import matplotlib
  matplotlib.use('Agg')
  import matplotlib.pyplot as plt
  fig, ax = plt.subplots(3, 1, figsize=(16, 13))
  for row, (title, (kind, _, _, res), mm) in enumerate((('before', before, m0), ('after', after, m))):
    sb = np.array(mm.sb)
    for k, mk in zip(KINDS, ('.', 'x', 'o', '+', 's', '^', 'v'), strict=True):
      sel = kind == k
      ax[row].plot(sb[sel] / 1000, res[sel], mk, ms=2 if k in ('lane', 'edge', 'opp_edge') else 4, label=k)
    ax[row].set_title(f'{title}: measurement residual against drive B distance (km)')
    ax[row].set_ylim(-20, 20)
    ax[row].grid()
    ax[row].legend(markerscale=3)
  for D in drives:
    if not D.fixed:
      ax[2].plot(D.knots / 1000, D.dxy[:, 0], label=f'{D.name} east')
      ax[2].plot(D.knots / 1000, D.dxy[:, 1], '--', label=f'{D.name} north')
  ax[2].set_title('corrections (m) against own distance (km)')
  ax[2].grid()
  ax[2].legend()
  plt.tight_layout()
  plt.savefig(out, dpi=70)
  print(out)


if __name__ == '__main__':
  main()
