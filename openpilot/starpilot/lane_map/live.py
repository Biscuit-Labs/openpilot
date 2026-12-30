#!/usr/bin/env python3
"""lane_map_live: while driving, match the drive to the downloaded lane map and publish starpilotLaneMapState.

Runs while any Lane Map option is on (settings.py). On every modelV2 it updates localize.Localizer from the latest
GPS fix, the yaw rate and the model's lines, and publishes the map's lines ahead in the model's frame with a
validity the consumers must check. The tiles around the car (lane_mapd keeps them in store.path('map')) are loaded
on a background thread, so the loop never waits on a tile.

With Shadow on it also keeps this drive's map-against-model statistics in store.path('shadow', <boot>.json).
"""
import json
import math
import threading
import time

import numpy as np

from openpilot.cereal import messaging
from openpilot.common.params import Params
from openpilot.common.swaglog import cloudlog
from openpilot.starpilot.lane_map import settings, store, turns
from openpilot.starpilot.lane_map.route import MapRoute, RouteTurn, guiding
from openpilot.starpilot.lane_map.localize import VERSION, Fix, Localizer, MapIndex, ModelLines, Result, X_IDXS, load_index, tile_keys

SERVICE = 'starpilotLaneMapState'
SETTINGS_S = 1.0
INDEX_CHECK_S = 30.0       # how often the downloaded map's version is checked for a re-sync by lane_mapd
SHADOW_SAVE_S = 60.0
FALLBACK_TILE_DEG = 0.05


class TileLoader:
  """The MapIndex for the tiles around the car, (re)loaded off the loop when the car's tile or the map changes."""

  def __init__(self, map_dir: str | None = None):
    self.map_dir = map_dir or store.path('map')
    self.index: MapIndex | None = None
    self.deg = FALLBACK_TILE_DEG
    self.version = ''
    self.checked = -math.inf
    self.thread: threading.Thread | None = None
    self.meta_thread: threading.Thread | None = None
    self.lock = threading.Lock()

  def _read_meta(self):
    try:
      with open(f'{self.map_dir}/index.json') as f:
        meta = json.load(f)
      deg = float(meta.get('tile_deg', FALLBACK_TILE_DEG))
      version = str(meta.get('version', ''))
      if not (math.isfinite(deg) and 0.001 <= deg <= 1.0):
        deg = FALLBACK_TILE_DEG
    except (OSError, ValueError, TypeError, AttributeError):
      deg, version = FALLBACK_TILE_DEG, ''
    with self.lock:
      self.deg = deg
      self.version = version

  def get(self, lat: float, lon: float, now: float) -> MapIndex | None:
    if now - self.checked > INDEX_CHECK_S and (self.meta_thread is None or not self.meta_thread.is_alive()):
      self.checked = now
      self.meta_thread = threading.Thread(target=self._read_meta, daemon=True)
      self.meta_thread.start()
    with self.lock:
      index, deg, version = self.index, self.deg, self.version
    stale = index is None or index.keys != tile_keys(lat, lon, deg) or index.version != version
    if stale and (self.thread is None or not self.thread.is_alive()):
      self.thread = threading.Thread(target=self._load, args=(lat, lon, deg, version), daemon=True)
      self.thread.start()
    return index

  def _load(self, lat: float, lon: float, deg: float, version: str):
    try:
      index = load_index(self.map_dir, lat, lon)
    except Exception:
      cloudlog.exception('lane_map_live: tile load failed')
      index = MapIndex([], (lat, lon), version, tile_keys(lat, lon, deg))
    if not index.keys:   # no index.json: remember where we looked so it is not retried every frame
      index.keys, index.version = tile_keys(lat, lon, deg), version
    with self.lock:
      self.index = index
      # sync version with what was actually loaded so a mid-poll disk update does not cause a 20 Hz reload storm
      if index.version:
        self.version = index.version


def model_lines(m) -> ModelLines | None:
  if (len(m.laneLines) != 4 or len(m.roadEdges) != 2 or len(m.laneLineProbs) != 4 or
      len(m.laneLineStds) != 4 or len(m.roadEdgeStds) != 2):
    return None
  lines = np.array([np.interp(X_IDXS, line.x, line.y) if len(line.x) > 1 else np.full(len(X_IDXS), np.nan) for line in m.laneLines])
  edges = np.array([np.interp(X_IDXS, e.x, e.y) if len(e.x) > 1 else np.full(len(X_IDXS), np.nan) for e in m.roadEdges])
  return ModelLines(lines, np.array(m.laneLineProbs), np.array(m.laneLineStds), edges, np.array(m.roadEdgeStds))


def latest_fix(sm) -> Fix | None:
  best = None
  for name in ('gpsLocationExternal', 'gpsLocation'):
    if not sm.seen[name]:
      continue
    g = sm[name]
    if not g.hasFix:
      continue
    lat, lon, bear, spd, hacc = float(g.latitude), float(g.longitude), float(g.bearingDeg), float(g.speed), float(g.horizontalAccuracy)
    if not (math.isfinite(lat) and math.isfinite(lon) and math.isfinite(bear) and math.isfinite(spd) and
            math.isfinite(hacc) and hacc > 0.0 and -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
      continue
    t = sm.logMonoTime[name] * 1e-9
    if best is None or t > best.t:
      best = Fix(lat, lon, bear, spd, hacc, t)
  return best


_has_cs_yaw = False


def yaw_rate(sm) -> float:
  """carState's (calibrated VSA on Hondas) when the car reports one, else livePose/deviceMotion's (z is down)."""
  global _has_cs_yaw
  cs = float(sm['carState'].yawRate)
  if not math.isfinite(cs):
    cs = 0.0
  if cs != 0.0:
    _has_cs_yaw = True
  if _has_cs_yaw:
    return cs
  if sm.seen.get('deviceMotion', False) if isinstance(sm.seen, dict) else bool(sm.seen['deviceMotion']):
    dm = float(-sm['deviceMotion'].angularVelocityDevice.z)
    if math.isfinite(dm):
      return dm
  return cs


def _line(builder, y: np.ndarray):
  builder.valid = bool(np.isfinite(y[0]))
  builder.y = [float(v) for v in y]


def build_message(res: Result, loc: Localizer, model_mono: int, gps_mono: int, version: str, valid_inputs: bool,
                  route_turn: RouteTurn | None = None):
  msg = messaging.new_message(SERVICE, valid=valid_inputs)
  s = msg.starpilotLaneMapState
  s.version = VERSION
  s.status = res.status
  s.valid = bool(res.valid)
  s.confidence = float(res.confidence)
  s.gpsBias = float(res.gps_bias)
  s.axisOffset = float(res.axis_offset)
  s.headingError = float(res.heading_error)
  s.matchedDistance = float(res.matched_distance)
  s.coverage = float(res.coverage)
  for builder, y in zip(s.init('laneLines', 4), res.lines, strict=True):
    _line(builder, y)
  for builder, y in zip(s.init('roadEdges', 2), res.edges, strict=True):
    _line(builder, y)
  s.lanes = max(0, min(255, int(res.lanes)))
  s.curvature = float(res.curvature)
  s.modelDisagreement = [float(v) for v in res.disagreement]
  n, mean, p90 = loc.shadow_stats()
  s.shadowSamples, s.shadowMeanAbs, s.shadowP90 = n, mean, p90
  s.modelMonoTime = model_mono
  s.gpsMonoTime = gps_mono
  s.mapVersion = version
  s.placeSigma = float(res.place_sigma)
  for builder, turn in zip(s.init('turns', len(res.turns)), res.turns, strict=True):
    turns.fill(builder, turn)
  if route_turn is not None:
    s.routeTurnDistance, s.routeTurnSpeed, s.routeTurnAngle = route_turn.distance, route_turn.speed, route_turn.turned
  return msg


def save_shadow(loc: Localizer, name: str, status_counts: dict, version: str):
  n, mean, p90 = loc.shadow_stats()
  body = {'samples': n, 'mean_abs': None if not n else round(mean, 3), 'p90': None if not n else round(p90, 3),
          'status': status_counts, 'map_version': version, 'updated': int(time.time())}  # noqa: TID251  shown as a date
  store.write_atomic(store.path('shadow', name + '.json'), json.dumps(body).encode())


def main():
  params = Params()
  optional = ['gpsLocation', 'gpsLocationExternal', 'deviceMotion', 'starpilotNavigation']
  sm = messaging.SubMaster(['modelV2', 'carState', 'gpsLocationExternal', 'gpsLocation', 'deviceMotion', 'starpilotNavigation'], poll='modelV2',
                           ignore_alive=optional, ignore_avg_freq=optional, ignore_valid=optional)
  pm = messaging.PubMaster([SERVICE])
  loader = TileLoader()
  loc = Localizer()
  route = MapRoute()
  opts = settings.read(params)
  opts_at = time.monotonic()
  shadow_name = time.strftime('%Y-%m-%d--%H-%M-%S') if time.time() >= 1.7e9 else f'unsynced-{int(time.monotonic_ns())}'
  shadow_at = time.monotonic()
  shadow_thread: threading.Thread | None = None
  counts: dict[str, int] = {}

  def _save_shadow_bg(snapshot_stats: tuple, name: str, snap_counts: dict, version: str):
    try:
      n, mean, p90 = snapshot_stats
      body = {'samples': n, 'mean_abs': None if not n else round(mean, 3), 'p90': None if not n else round(p90, 3),
              'status': snap_counts, 'map_version': version, 'updated': int(time.time())}  # noqa: TID251  shown as a date
      store.write_atomic(store.path('shadow', name + '.json'), json.dumps(body).encode())
    except OSError as e:
      cloudlog.warning(f'lane_map_live: shadow save failed: {e}')

  while True:
    sm.update()
    now = time.monotonic()
    if now - opts_at > SETTINGS_S:
      opts, opts_at = settings.read(params), now
    if not sm.updated['modelV2']:
      continue
    lines = model_lines(sm['modelV2'])
    fix = latest_fix(sm)
    t = sm.logMonoTime['modelV2'] * 1e-9
    index = loader.get(fix.lat, fix.lon, now) if fix is not None else None
    v_ego = float(sm['carState'].vEgo)
    route.update(guiding(sm, time.monotonic_ns()) if opts.route else None, index)
    route_turn = None
    if lines is None or not math.isfinite(v_ego):
      res = Result('searching')
    else:
      res = loc.update(t, max(v_ego, 0.0), yaw_rate(sm), fix, lines, index, route.paths)
      route_turn = route.ahead(loc.place, res.turns) if route.turns else None
    counts[res.status] = counts.get(res.status, 0) + 1
    gps_mono = 0 if fix is None else int(fix.t * 1e9)
    pm.send(SERVICE, build_message(res, loc, sm.logMonoTime['modelV2'], gps_mono, loader.version,
                                   valid_inputs=sm.all_checks(['modelV2', 'carState']), route_turn=route_turn))
    if opts.shadow and now - shadow_at > SHADOW_SAVE_S and (shadow_thread is None or not shadow_thread.is_alive()):
      shadow_at = now
      shadow_thread = threading.Thread(
        target=_save_shadow_bg,
        args=(loc.shadow_stats(), shadow_name, dict(counts), loader.version),
        daemon=True,
      )
      shadow_thread.start()


if __name__ == '__main__':
  main()
