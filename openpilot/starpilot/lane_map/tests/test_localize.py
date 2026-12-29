import json
import math

import numpy as np
import pytest

from openpilot.starpilot.lane_map.geometry import GPS_POS_LAG, enu_to_latlon, side_step
from openpilot.starpilot.lane_map.localize import (X_IDXS, Fix, Localizer, MapIndex, ModelLines, Pose, ego_lines, join_roads, load_index,
                                                   tile_keys)

REF = (40.0, -75.0)
LINES = [-5.4, -1.8, 1.8, 5.4]       # three lanes about the axis, right-positive
EDGES = [-6.6, 6.6]


def road_feature(e0, n0, heading_deg, length, lines=LINES, edges=EDGES, step=8.0):
  """A straight 'road' feature (roadmap.features' form) starting at ENU (e0, n0), heading degrees clockwise from north."""
  h = math.radians(heading_deg)
  s = np.arange(0.0, length + 1e-6, step)
  e, n = e0 + s * math.sin(h), n0 + s * math.cos(h)
  lat, lon = enu_to_latlon(e, n, *REF)
  k = len(s)
  return {'k': 'road', 'i': 0, 'n': 5, 'p': np.c_[lat, lon].tolist(), 'h': [heading_deg] * k, 'c': [0.0] * k,
          'g': [0.0] * k, 'nl': [len(lines) - 1] * k, 'w': [[3.6] * (len(lines) - 1)] * k, 'y': [list(lines)] * k,
          'e': [list(edges) if edges else [None, None]] * k}


def model_seeing(offset, lines=LINES, edges=EDGES, heading_err=0.0):
  """What a perfect model sees from offset (m right of the axis) on the straight road, heading_err rad left of it."""
  ys = np.asarray(lines)[:, None] - offset + heading_err * X_IDXS[None, :]
  near = np.argsort(np.abs(ys[:, 0]))
  left = sorted([i for i in near if ys[i, 0] < 0], key=lambda i: -ys[i, 0])
  right = sorted([i for i in near if ys[i, 0] >= 0], key=lambda i: ys[i, 0])
  out = np.full((4, len(X_IDXS)), np.nan)
  probs = np.zeros(4)
  for slot, group, j in ((1, left, 0), (0, left, 1), (2, right, 0), (3, right, 1)):
    if len(group) > j:
      out[slot], probs[slot] = ys[group[j]], 0.95
  edge_y = (np.asarray(edges)[:, None] - offset + heading_err * X_IDXS[None, :]) if edges else np.full((2, len(X_IDXS)), np.nan)
  return ModelLines(np.nan_to_num(out), probs, np.full(4, 0.1), np.nan_to_num(edge_y), np.full(2, 0.3 if edges else 5.0))


def drive(loc, index, model, gps_east_error, n=200, v=25.0, start_n=50.0, offset=0.0):
  res = None
  for i in range(n):
    t = i * 0.05
    north = start_n + v * t
    # the GPS fix is GPS_LAG behind; place it where the car was then, plus the error
    lat, lon = enu_to_latlon(offset + gps_east_error, north - v * 0.5, *REF)
    fix = Fix(float(lat), float(lon), 0.0, v, 3.0, t)
    res = loc.update(t, v, 0.0, fix, model, index)
  return res


def straight_index(**kw):
  return MapIndex(join_roads([road_feature(0.0, 0.0, 0.0, 2000.0, **kw)], *REF), REF)


def test_matches_and_removes_gps_error():
  loc = Localizer()
  res = drive(loc, straight_index(), model_seeing(0.0), gps_east_error=2.5)
  assert res.status == 'matched' and res.valid
  assert res.gps_bias == pytest.approx(-2.5, abs=0.1)
  assert res.axis_offset == pytest.approx(0.0, abs=0.1)
  # the map's ego lines come out where the model sees them, all the way out
  assert np.nanmax(np.abs(res.lines[1] - (-1.8))) < 0.15
  assert np.nanmax(np.abs(res.lines[2] - 1.8)) < 0.15
  assert res.coverage > 150
  assert np.all(np.abs(res.disagreement[1:3]) < 0.15)
  n, mean, p90 = loc.shadow_stats()
  assert n > 0 and mean < 0.15


def test_off_center_lane():
  loc = Localizer()
  res = drive(loc, straight_index(), model_seeing(3.6), gps_east_error=-1.5, offset=3.6)
  assert res.status == 'matched'
  assert res.axis_offset == pytest.approx(3.6, abs=0.15)
  assert np.nanmean(res.lines[1]) == pytest.approx(-1.8, abs=0.15)


def test_repeating_lines_without_edges_are_ambiguous():
  lines = [-9.0, -5.4, -1.8, 1.8, 5.4, 9.0]
  loc = Localizer()
  res = drive(loc, straight_index(lines=lines, edges=None), model_seeing(0.0, lines=lines, edges=None), gps_east_error=0.0)
  assert res.status == 'ambiguous' and not res.valid


def test_wrong_direction_and_off_road():
  loc = Localizer()
  index = MapIndex(join_roads([road_feature(0.0, 2000.0, 180.0, 2000.0)], *REF), REF)   # southbound only
  assert drive(loc, index, model_seeing(0.0), 0.0, n=20).status == 'offMap'
  far = MapIndex(join_roads([road_feature(500.0, 0.0, 0.0, 2000.0)], *REF), REF)
  assert drive(Localizer(), far, model_seeing(0.0), 0.0, n=20).status == 'offMap'


def test_no_gps_and_stale_gps():
  loc = Localizer()
  m = model_seeing(0.0)
  assert loc.update(0.0, 20.0, 0.0, None, m, straight_index()).status == 'noGps'
  lat, lon = enu_to_latlon(0.0, 100.0, *REF)
  assert loc.update(10.0, 20.0, 0.0, Fix(float(lat), float(lon), 0.0, 20.0, 3.0, 5.0), m, straight_index()).status == 'noGps'
  assert loc.update(10.0, 20.0, 0.0, Fix(float(lat), float(lon), 0.0, 20.0, 50.0, 10.0), m, straight_index()).status == 'noGps'


def test_heading_refined_from_lines():
  # the GPS bearing is 1 degree off; the model's lines show the road straight ahead
  loc = Localizer()
  index = straight_index()
  m = model_seeing(0.0)
  res = None
  for i in range(400):
    t = i * 0.05
    lat, lon = enu_to_latlon(0.0, 50.0 + 25.0 * t - 12.5, *REF)
    res = loc.update(t, 25.0, 0.0, Fix(float(lat), float(lon), 1.0, 25.0, 3.0, t), m, index)
  assert res.status == 'matched'
  assert abs(res.heading_error) < math.radians(0.2)
  assert np.nanmax(np.abs(res.lines[2] - 1.8)) < 0.3


def test_pieces_cut_at_tiles_are_joined(tmp_path):
  a = road_feature(0.0, 0.0, 0.0, 400.0)
  b = road_feature(0.0, 400.0, 0.0, 400.0)   # starts at a's last point, as export.split_by_tile leaves them
  roads = join_roads([b, a], *REF)
  assert len(roads) == 1 and roads[0].s[-1] == pytest.approx(800.0, abs=0.5)

  deg = 0.05
  (tmp_path / 'tiles').mkdir()
  (tmp_path / 'index.json').write_text(json.dumps({'version': 'v1', 'tile_deg': deg, 'tiles': []}))
  lat, lon = enu_to_latlon(0.0, 100.0, *REF)
  key = sorted(tile_keys(float(lat), float(lon), deg, radius=0))[0]
  (tmp_path / 'tiles' / f'{key}.json').write_text(json.dumps({'features': [a, b, {'k': 'line', 'i': 1, 'p': []}]}))
  index = load_index(str(tmp_path), float(lat), float(lon))
  assert index.version == 'v1' and len(index.roads) == 1
  assert load_index(str(tmp_path / 'missing'), float(lat), float(lon)).roads == []


def simulate(gps_error, *, fix_offset=0.0, gap=(1e9, 1e9), seconds=40.0, v=25.0):
  """A straight drive north with 1 Hz GPS, as the car's: the results per 20 Hz frame."""
  loc, index = Localizer(), straight_index()
  rng = np.random.default_rng(0)
  out, fix = [], None
  for i in range(int(seconds * 20)):
    t = 100.0 + i * 0.05
    if i % 20 == 0 and not gap[0] <= i * 0.05 < gap[1]:
      e, n = gps_error(rng)
      lat, lon = enu_to_latlon(e, 50.0 + v * (i * 0.05 - 0.5) + n, *REF)
      fix = Fix(float(lat), float(lon), 0.0, v, 3.0, t + fix_offset)
    out.append(loc.update(t, v, 0.0, fix, model_seeing(0.0), index))
  return loc, out


def test_gps_steps_do_not_move_the_lines():
  # every fix is off by its own 0.5 m across and 1 m along; the car drives straight in its lane
  _, out = simulate(lambda rng: (rng.normal(0, 0.5), rng.normal(0, 1.0)))
  y = np.array([r.lines[2, [0, 12, 16]] for r in out[200:]])
  assert all(r.valid for r in out[200:])
  assert np.abs(np.diff(y, axis=0)).max() < 0.05
  assert np.abs(y - 1.8).max() < 0.25


def test_a_fix_newer_than_the_frame_is_not_a_dropout():
  _, out = simulate(lambda rng: (0.0, 0.0), fix_offset=0.004)
  assert all(r.status == 'matched' for r in out[60:])


def test_kinematics_carry_the_car_through_a_gps_gap():
  _, out = simulate(lambda rng: (1.0, 0.0), gap=(20.0, 28.0))
  assert all(r.valid for r in out[200:])
  _, out = simulate(lambda rng: (1.0, 0.0), gap=(10.0, 40.0))
  assert out[-1].status == 'noGps' and not out[-1].valid


def test_bearing_lag_in_a_turn_does_not_turn_the_car():
  # 90 degrees left in 6 s, the GPS bearing 1.5 s behind; no lines, so only the gyro and GPS hold the heading
  pose, v, rate = Pose(), 10.0, math.radians(15)
  pose.rebase(REF)
  psi, p, hist, worst = math.pi / 2, np.zeros(2), [], 0.0
  for i in range(600):
    t = i * 0.05
    w = rate if 15.0 <= t < 21.0 else 0.0
    mid = psi + w * 0.025
    p = p + v * 0.05 * np.array([math.cos(mid), math.sin(mid)]) + side_step(v, w * 0.05) * np.array([-math.sin(mid), math.cos(mid)])
    psi += w * 0.05
    hist.append((p, psi))
    pose.predict(t, 0.05, v, w, 0.0)
    if i % 20 == 0:
      q, b = hist[max(i - round(GPS_POS_LAG / 0.05), 0)][0], hist[max(i - 30, 0)][1]
      lat, lon = enu_to_latlon(q[0], q[1], *REF)
      pose.correct(t, v, Fix(float(lat), float(lon), 90.0 - math.degrees(b), v, 3.0, t))
    if t > 15.0:
      worst = max(worst, abs(pose.psi - psi))
  assert worst < math.radians(2.5)
  assert np.hypot(*(pose.p - p)) < 1.5


def test_wrong_pose_starts_over():
  loc, _ = simulate(lambda rng: (0.0, 0.0), seconds=10.0)
  good = loc.pose.p.copy()
  loc.pose.p = good + np.array([60.0, 0.0])
  loc.pose.track = type(loc.pose.track)((t, e + 60.0, n, h) for t, e, n, h in loc.pose.track)
  for i in range(200, 300):
    t = 100.0 + i * 0.05
    lat, lon = enu_to_latlon(0.0, 50.0 + 25.0 * (t - (t % 1.0) - 100.0 - 0.5), *REF)
    loc.update(t, 25.0, 0.0, Fix(float(lat), float(lon), 0.0, 25.0, 3.0, t - (t % 1.0)), model_seeing(0.0), straight_index())
  assert abs(loc.pose.p[0]) < 1.0


def test_changing_tiles_does_not_move_the_car():
  pose = Pose()
  pose.rebase(REF)
  lat, lon = enu_to_latlon(100.0, 200.0, *REF)
  pose.correct(1.0, 20.0, Fix(float(lat), float(lon), 0.0, 20.0, 3.0, 1.0))
  before = enu_to_latlon(*pose.p, *pose.ref)
  pose.rebase((REF[0] + 0.05, REF[1]))
  after = enu_to_latlon(*pose.p, *pose.ref)
  assert np.allclose(before, after, atol=1e-9)


def test_the_correction_turns_with_the_road():
  """GPS 3 m too far along the first road is 3 m to the side of the next, and what the first road's lines said is not about it."""
  loc = Localizer()
  drive(loc, straight_index(), model_seeing(0.0), gps_east_error=0.0)
  assert loc.terms > 50 and loc.bias == pytest.approx(0.0, abs=0.1)
  loc.place.x[:2] = loc.pose.p + np.array([0.0, -3.0])                        # north is along: GPS has the car 3 m ahead
  loc.place.P[:2, :2] = np.eye(2) * 0.1
  terms = loc.terms
  prior = loc._turn(0.0)                                                      # now east
  assert prior == pytest.approx(3.0, abs=0.1) and loc.bias == pytest.approx(3.0, abs=0.2)   # south is right of east
  assert loc.terms < 0.01 * terms
  loc.place.P[:2, :2] = np.eye(2) * 9.0                                       # not known well enough to go by
  assert loc._turn(math.pi / 2) is None


def test_heading_refined_from_edges_on_a_street_without_paint():
  # nothing painted, and the car's yaw rate is off as if in a bend: the edges have to hold the heading
  index = straight_index(lines=[0.0], edges=[-3.7, 3.7])
  err = math.radians(2.0)
  seen = model_seeing(0.5, lines=[], edges=[-3.7, 3.7], heading_err=err)
  res = drive(Localizer(), index, seen, gps_east_error=0.0, v=12.0)
  assert res.status == 'matched'
  assert res.heading_error == pytest.approx(err, abs=math.radians(0.3))
  at = np.searchsorted(X_IDXS, 20.0)
  assert np.all(np.abs(res.edges[:, at] - seen.edges[:, at]) < 0.2)


@pytest.mark.parametrize('spoil', ['unsure', 'bent', 'apart'])
def test_edges_that_do_not_agree_do_not_turn_the_heading(spoil):
  res = Localizer()._ahead(straight_index().roads[0], 0, np.zeros(2), math.pi / 2, model_seeing(0.0))
  seen = model_seeing(0.0, heading_err=0.03)
  assert Localizer._edge_slope(res, seen) == pytest.approx(0.03, abs=0.002)
  if spoil == 'unsure':
    seen.edge_stds[:] = 1.0
  elif spoil == 'bent':                    # both turn off into a side street
    seen.edges += np.maximum(X_IDXS - 12.0, 0.0) * 0.4
  else:
    seen.edges[0] -= 0.1 * X_IDXS
  assert Localizer._edge_slope(res, seen) is None


def seen_at(y, probs):
  """Model lines straight ahead at y (left, right), as sure as probs."""
  lines = np.full((4, len(X_IDXS)), np.nan)
  lines[1], lines[2] = y
  return ModelLines(lines, np.array([0.0, *probs, 0.0]), np.full(4, 0.1), np.zeros((2, len(X_IDXS))), np.full(2, 5.0))


@pytest.mark.parametrize('mapped, probs, expected', [
  ([-3.3, -1.7, 0.0, 1.6], (1.0, 1.0), (-1.7, 1.6)),       # a false line in the lane (route 89 at 1181 s)
  ([-3.3, -1.7, 0.0, 1.6], (1.0, 0.1), (-1.7, 1.6)),       # ... with the right one not seen
  ([-1.4, 7.5], (1.0, 1.0), (-1.4, None)),                 # the right line missing: not the next lane's (1089 s)
  ([-1.4, 7.5], (1.0, 0.1), (-1.4, None)),
  ([-0.6, 2.6], (1.0, 0.1), (None, None)),                 # the map is not where the camera is sure the line is
  ([-1.7, 0.0], (0.1, 0.1), (None, None)),                 # nothing to tell which is false
  ([-1.7, 1.6], (0.1, 0.1), (-1.7, 1.6)),
  ([-1.7], (0.1, 0.1), (-1.7, None)),
])
def test_the_ego_lines_are_the_lanes_own(mapped, probs, expected):
  y = np.array(mapped)
  got = ego_lines(y, seen_at((-1.6, 1.7), probs))
  assert tuple(None if i is None else y[i] for i in got) == expected


def test_a_false_line_in_the_lane_is_not_passed_on():
  road = straight_index(lines=[-5.4, -1.8, 0.1, 1.8, 5.4]).roads[0]
  res = Localizer()._ahead(road, 0, np.zeros(2), math.pi / 2, model_seeing(0.0))
  assert res.lines[:, 0] == pytest.approx([-5.4, -1.8, 1.8, 5.4], abs=0.01)
