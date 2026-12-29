"""Lane-map inputs from rlog events, shared by lane_mapd on the device and tools/lane_map offline.

Streams (all times are logMonoTime seconds; modelV2 uses its camera frame's end of exposure):
  cs_*   carState, 100 Hz: vEgoRaw, yawRate (rad/s, left-positive, calibrated VSA on Hondas), steering, blinkers;
         cs_lat_active (carControl.latActive) and cs_steer_pressed say who was steering, so that turns are learned from
         the driver (tools/lane_map/turnpaths.py); NaN in extracts from before they were kept
  gps_*  gpsLocation / gpsLocationExternal fixes with hasFix
  dm_*   deviceMotion, 20 Hz: orientationNED (roll, pitch, yaw) for road grade
  mv_*   modelV2, 20 Hz: lane line and road edge lateral offsets (m, right-positive) at MV_X metres ahead, their
         probabilities / stds

One segment's arrays and a whole route's have the same keys; concat() joins segments in time order.
"""
import bz2
import os

import numpy as np

MV_X = (0.0, 10.0, 20.0, 40.0)  # metres ahead at which lane lines and edges are sampled
FORMAT = 1                      # bump when keys or meanings change; uploads carry it
LATER_KEYS = ('cs_lat_active', 'cs_steer_pressed')  # not in the first extracts of FORMAT 1; NaN there
MIN_MOVED_M = 50.0              # a segment whose wheels covered less is parked: not plotted, kept or uploaded


def read_events(path: str):
  """Events of one rlog; streams decompression so truncated files recover all whole messages with low peak RAM."""
  from openpilot.cereal import log
  name = f'{os.path.basename(os.path.dirname(path))}/{os.path.basename(path)}'
  chunks = []
  try:
    with open(path, 'rb') as f:
      if path.endswith('.bz2'):
        dec = bz2.BZ2Decompressor()
        while True:
          buf = f.read(1024 * 1024)
          if not buf:
            break
          chunks.append(dec.decompress(buf))
          if dec.eof:
            break
      elif path.endswith('.zst'):
        import zstandard as zstd
        reader = zstd.ZstdDecompressor().stream_reader(f, read_across_frames=True)
        while True:
          buf = reader.read(4 * 1024 * 1024)
          if not buf:
            break
          chunks.append(buf)
      else:
        chunks.append(f.read())
  except Exception as e:  # truncated compressed stream: keep whatever decompressed before the error
    print(f'  {name}: decompression stopped early ({type(e).__name__})')
  raw = b''.join(chunks)
  chunks.clear()
  try:
    yield from log.Event.read_multiple_bytes(raw)
  except Exception as e:  # a truncated last segment ends early; keep what was read
    print(f'  {name}: truncated after the last whole message ({type(e).__name__})')


def sample_line(line, xs=MV_X) -> list[float]:
  lx, ly = np.asarray(line.x), np.asarray(line.y)
  if len(lx) < 2:
    return [np.nan] * len(xs)
  return list(np.interp(xs, lx, ly, left=np.nan, right=np.nan))


def extract_events(events) -> dict[str, np.ndarray]:
  """Arrays from an iterable of log events. Missing streams give empty arrays, not missing keys."""
  cs, gps, dm, mv = [], [], [], []
  lat_active = np.nan
  for e in events:
    w = e.which()
    t = e.logMonoTime * 1e-9
    if w == 'carState':
      c = e.carState
      cs.append((t, c.vEgoRaw, c.vEgo, c.aEgo, c.yawRate, c.steeringAngleDeg, c.leftBlinker, c.rightBlinker, c.standstill,
                 lat_active, c.steeringPressed))
    elif w == 'carControl':
      lat_active = float(e.carControl.latActive)
    elif w in ('gpsLocation', 'gpsLocationExternal'):
      g = getattr(e, w)
      if g.hasFix:
        gps.append((t, g.latitude, g.longitude, g.altitude, g.speed, g.bearingDeg, g.horizontalAccuracy,
                    g.bearingAccuracyDeg, g.unixTimestampMillis * 1e-3, w == 'gpsLocationExternal'))
    elif w == 'deviceMotion':
      d = e.deviceMotion
      o = d.orientationNED
      dm.append((t, o.x, o.y, o.z, o.xStd, o.yStd, d.angularVelocityDevice.z))
    elif w == 'modelV2':
      m = e.modelV2
      if (len(m.laneLines) != 4 or len(m.roadEdges) != 2 or
          len(m.laneLineProbs) != 4 or len(m.laneLineStds) != 4 or len(m.roadEdgeStds) != 2):
        continue
      row = [m.timestampEof * 1e-9, t]
      for line in m.laneLines:
        row += sample_line(line)
      for edge in m.roadEdges:
        row += sample_line(edge)
      row += list(m.laneLineProbs) + list(m.laneLineStds) + list(m.roadEdgeStds)
      mv.append(row)
  return arrays(cs, gps, dm, mv)


def _sort_by_col0(arr: np.ndarray) -> np.ndarray:
  if len(arr) > 1:
    return arr[np.argsort(arr[:, 0], kind='stable')]
  return arr


def arrays(cs, gps, dm, mv) -> dict[str, np.ndarray]:
  nx = len(MV_X)
  cs_a = _sort_by_col0(np.array(cs, dtype=np.float64).reshape(-1, 11))
  gps_a = _sort_by_col0(np.array(gps, dtype=np.float64).reshape(-1, 10))
  dm_a = _sort_by_col0(np.array(dm, dtype=np.float64).reshape(-1, 7))
  mv_a = _sort_by_col0(np.array(mv, dtype=np.float64).reshape(-1, 12 + 6 * nx))
  return {
    'mv_x': np.array(MV_X),
    'cs_t': cs_a[:, 0], 'cs_v': cs_a[:, 1], 'cs_v_filt': cs_a[:, 2], 'cs_a': cs_a[:, 3], 'cs_yaw_rate': cs_a[:, 4],
    'cs_steer_deg': cs_a[:, 5], 'cs_left_blinker': cs_a[:, 6], 'cs_right_blinker': cs_a[:, 7], 'cs_standstill': cs_a[:, 8],
    'cs_lat_active': cs_a[:, 9], 'cs_steer_pressed': cs_a[:, 10],
    'dm_t': dm_a[:, 0], 'dm_roll': dm_a[:, 1], 'dm_pitch': dm_a[:, 2], 'dm_yaw': dm_a[:, 3], 'dm_roll_std': dm_a[:, 4],
    'dm_pitch_std': dm_a[:, 5], 'dm_yaw_rate': dm_a[:, 6],
    'mv_t': mv_a[:, 0], 'mv_log_t': mv_a[:, 1],
    'mv_lanes': mv_a[:, 2:2 + 4 * nx].reshape(-1, 4, nx),
    'mv_edges': mv_a[:, 2 + 4 * nx:2 + 6 * nx].reshape(-1, 2, nx),
    'mv_lane_probs': mv_a[:, 2 + 6 * nx:6 + 6 * nx],
    'mv_lane_stds': mv_a[:, 6 + 6 * nx:10 + 6 * nx],
    'mv_edge_stds': mv_a[:, 10 + 6 * nx:12 + 6 * nx],
    'gps_t': gps_a[:, 0], 'gps_lat': gps_a[:, 1], 'gps_lon': gps_a[:, 2], 'gps_alt': gps_a[:, 3],
    'gps_speed': gps_a[:, 4], 'gps_bearing': gps_a[:, 5], 'gps_hacc': gps_a[:, 6], 'gps_bearing_acc': gps_a[:, 7],
    'gps_unix': gps_a[:, 8], 'gps_external': gps_a[:, 9],
  }


def moved_m(data: dict[str, np.ndarray]) -> float:
  """Metres the wheels covered (carState vEgoRaw over time); 0 for no carState."""
  t, v = np.asarray(data['cs_t'], dtype=np.float64), np.asarray(data['cs_v'], dtype=np.float64)
  if len(t) < 2:
    return 0.0
  dt = np.clip(np.diff(t), 0.0, 1.0)
  return float(np.nansum(np.abs(v[1:]) * dt))


def parked(data: dict[str, np.ndarray]) -> bool:
  return not moved_m(data) >= MIN_MOVED_M


def compact(data: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
  """Upload form: times and coordinates stay float64 (logMonoTime and degrees need it), the rest float32."""
  keep64 = {'cs_t', 'dm_t', 'mv_t', 'mv_log_t', 'gps_t', 'gps_lat', 'gps_lon', 'gps_unix'}
  return {k: (v if k in keep64 else v.astype(np.float32)) for k, v in data.items()}


def concat(parts: list[dict[str, np.ndarray]]) -> dict[str, np.ndarray]:
  """Join segments (any order) into one route. Each stream is sorted by its own time."""
  parts = [p for p in parts if len(p['cs_t'])]
  if not parts:
    raise ValueError('no carState in any segment')
  out = {'mv_x': parts[0]['mv_x']}
  parts = [{**{k: np.full(len(p['cs_t']), np.nan) for k in LATER_KEYS}, **p} for p in parts]
  for prefix in ('cs', 'gps', 'dm', 'mv'):
    keys = [k for k in parts[0] if k.startswith(prefix + '_') and k != 'mv_x']
    t = np.concatenate([p[f'{prefix}_t'] for p in parts])
    order = np.argsort(t, kind='stable')
    for k in keys:
      out[k] = np.concatenate([np.asarray(p[k], dtype=np.float64) for p in parts])[order]
  return out


# Packed (upload) form. Each float stream is quantized to a fixed resolution well below its own noise, and smooth
# streams are delta-coded, so that zlib in savez_compressed sees mostly small repeated integers. unpack() restores
# float64 arrays with the same keys; the round trip error is at most half a step.
#   key or prefix: (step, delta-coded)
PACK_STEPS = {
  '_t': (1e-4, True),               # s; times are regular, so their deltas repeat
  'gps_lat': (1e-8, True), 'gps_lon': (1e-8, True), 'gps_unix': (1e-3, True),
  'cs_v': (1e-3, True), 'cs_v_filt': (1e-3, True), 'cs_a': (1e-3, True), 'cs_yaw_rate': (1e-5, True),
  'cs_steer_deg': (1e-2, True),
  'dm_roll': (1e-5, True), 'dm_pitch': (1e-5, True), 'dm_yaw': (1e-5, True), 'dm_yaw_rate': (1e-5, True),
  'mv_lanes': (1e-2, False), 'mv_edges': (1e-2, False),   # m; NaN where the model has no point that far
  'mv_lane_probs': (1e-2, False), 'mv_lane_stds': (1e-2, False), 'mv_edge_stds': (1e-2, False),
  'dm_roll_std': (1e-4, False), 'dm_pitch_std': (1e-4, False),
}
NAN_CODE = np.iinfo(np.int32).min
NAN_CODE_64 = np.iinfo(np.int64).min
_I32_MIN = np.iinfo(np.int32).min + 1
_I32_MAX = np.iinfo(np.int32).max
_I64_MAX_SAFE = 2 ** 52  # exact integer range inside float64


def _step(key: str):
  if key in PACK_STEPS:
    return PACK_STEPS[key]
  if key.endswith('_t'):
    return PACK_STEPS['_t']
  return None


def pack(data: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
  out = {'format': np.array(FORMAT)}
  for k, v in data.items():
    spec = _step(k)
    v = np.asarray(v, dtype=np.float64) if np.asarray(v).dtype.kind == 'f' else np.asarray(v)
    if spec is None or v.size == 0:
      out[k] = v.astype(np.float32) if v.dtype.kind == 'f' and k != 'mv_x' else v
      continue
    step, delta = spec
    scaled = v / step
    finite = np.isfinite(scaled) & (np.abs(scaled) < _I64_MAX_SAFE)
    q = np.where(finite, np.round(np.where(finite, scaled, 0.0)), 0.0).astype(np.int64)
    if delta and finite.all():
      d = np.r_[q[:1], np.diff(q)]
      use_i64 = bool(np.any((d < _I32_MIN) | (d > _I32_MAX)) or np.any((q < _I32_MIN) | (q > _I32_MAX)))
      out[f'{k}@d'] = d.astype(np.int64 if use_i64 else np.int32)
    else:
      need_i64 = bool(np.any((q[finite] < _I32_MIN) | (q[finite] > _I32_MAX))) if finite.any() else False
      if need_i64:
        out[f'{k}@q'] = np.where(finite, q, NAN_CODE_64).astype(np.int64)
      else:
        out[f'{k}@q'] = np.where(finite, q, NAN_CODE).astype(np.int32)
    out[f'{k}@s'] = np.array(step)
  return out


def unpack(packed) -> dict[str, np.ndarray]:
  out = {}
  for k in packed.keys():
    if k == 'format' or k.endswith('@s'):
      continue
    v = np.asarray(packed[k])
    if k.endswith('@d'):
      name = k[:-2]
      out[name] = np.cumsum(v.astype(np.int64)) * float(packed[f'{name}@s'])
    elif k.endswith('@q'):
      name = k[:-2]
      nan_sentinel = NAN_CODE_64 if v.dtype == np.int64 else NAN_CODE
      out[name] = np.where(v == nan_sentinel, np.nan, v.astype(np.float64) * float(packed[f'{name}@s']))
    else:
      out[k] = v.astype(np.float64) if v.dtype.kind == 'f' else v
  return out
