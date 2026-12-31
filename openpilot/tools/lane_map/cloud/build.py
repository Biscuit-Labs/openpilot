#!/usr/bin/env python3
"""Build the shared lane map from device uploads and publish it to the lane-map host. Run it from cron.

  LANE_MAP_HOST=https://lane-map.<account>.workers.dev LANE_MAP_ADMIN_TOKEN=... \
    build.py [--work ~/lane_map_data/cloud] [--joint] [--no-publish] [--no-video]

  1. sync     new uploads/<dongle>/<route>/<segment>.npz from the host into <work>/uploads (already-fetched ones skip)
  2. drives   each route with new segments is joined (extract.concat), written as a drive dir
              <work>/drives/<dongle>_<route>/lane_map_inputs.npz, and given a trajectory (odometry.py)
  .. video    each drive's low-resolution video is fetched from konik and read for turn arrows and what its lane lines look
              like (video.py), a while per run
  3. align    new drives are matched against the last exported map (mapmatch.py, <work>/map/roads_<epsg>.npz); one
              the map hardly covers is aligned onto the already-aligned drives instead (align.py --onto). --joint
              re-solves every drive together, which the README recommends once in a while. Per UTM zone.
  4. export   every aligned drive into tiles (export.py), in <work>/map, with the roads the next run matches against
  5. publish  tiles first, then index.json, then old tiles are deleted, so a device never sees an index naming a tile
              that is not there yet

State lives in <work>: deleting <work>/drives re-derives everything from <work>/uploads.
"""
import argparse
import gzip
import json
import os
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import requests

from openpilot.starpilot.lane_map.extract import concat, moved_m, unpack
from openpilot.tools.lane_map import parallel

MIN_DRIVE_KM = 0.5
MIN_MAP_MEASUREMENTS = 20  # a new drive with fewer against the map is aligned against the drives instead
MIN_MAP_COVERAGE = 0.8     # fraction of moving distance covered within 250 m of a map measurement
OUTLIER_CORR_M = 8.0       # m max |dxy| flagged in QA summary


class Host:
  def __init__(self, base: str, token: str):
    self.base = base.rstrip('/')
    self.s = requests.Session()
    self.s.headers['Authorization'] = f'Bearer {token}'

  def list(self, prefix: str):
    cursor = None
    while True:
      r = self.s.get(f'{self.base}/v1/admin/list', params={'prefix': prefix, **({'cursor': cursor} if cursor else {})}, timeout=60)
      r.raise_for_status()
      body = r.json()
      yield from body['objects']
      cursor = body.get('cursor')
      if not cursor:
        return

  def get(self, key: str) -> bytes:
    r = self.s.get(f'{self.base}/v1/admin/object/{requests.utils.quote(key, safe="")}', timeout=120)
    r.raise_for_status()
    return r.content

  def put(self, key: str, body: bytes):
    r = self.s.put(f'{self.base}/v1/admin/object/{requests.utils.quote(key, safe="")}', data=body, timeout=120)
    r.raise_for_status()

  def delete(self, key: str):
    r = self.s.delete(f'{self.base}/v1/admin/object/{requests.utils.quote(key, safe="")}', timeout=60)
    r.raise_for_status()


def sync(host: Host, work: str) -> set[str]:
  """Download new or changed uploads (checking etag + size) and prune deleted ones. Returns changed route keys."""
  changed = set()
  n = 0
  etags_path = os.path.join(work, '.sync_etags.json')
  try:
    with open(etags_path) as f:
      saved_etags = json.load(f)
  except (OSError, ValueError):
    saved_etags = {}
  seen_keys = set()
  new_etags = {}
  for o in host.list('uploads/'):
    key = o['key']
    parts = key.split('/')
    if len(parts) != 4 or not parts[3].endswith('.npz'):
      continue
    seen_keys.add(key)
    tag = str(o.get('etag', ''))
    dest = os.path.join(work, key)
    if (os.path.exists(dest) and os.path.getsize(dest) == o['size'] and
        (not tag or saved_etags.get(key) == tag)):
      new_etags[key] = tag
      continue
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + '.part'
    with open(tmp, 'wb') as f:
      f.write(host.get(key))
    os.replace(tmp, dest)
    new_etags[key] = tag
    changed.add(f'{parts[1]}/{parts[2]}')
    n += 1
  # Prune local uploads that were deleted on the host
  removed = 0
  uploads_root = os.path.join(work, 'uploads')
  if os.path.isdir(uploads_root):
    for root, _, files in os.walk(uploads_root):
      for name in files:
        if not name.endswith('.npz'):
          continue
        full = os.path.join(root, name)
        rel = os.path.relpath(full, work).replace(os.sep, '/')
        if rel not in seen_keys:
          try:
            os.unlink(full)
            removed += 1
            parts = rel.split('/')
            if len(parts) == 4:
              changed.add(f'{parts[1]}/{parts[2]}')
          except OSError:
            pass
  try:
    tmp_e = etags_path + '.tmp'
    with open(tmp_e, 'w') as f:
      json.dump(new_etags, f)
    os.replace(tmp_e, etags_path)
  except OSError:
    pass
  print(f'sync: {n} new/updated, {removed} removed segment extracts in {len(changed)} routes')
  return changed


def drive_dir(work: str, route_key: str) -> str:
  return os.path.join(work, 'drives', route_key.replace('/', '_'))


def _forget(out: str):
  """Drop a drive's derived files so a parked or broken drive is not used with stale state or waste disk."""
  for name in ('trajectory.npz', 'alignment.npz', 'lane_map_inputs.npz', 'paint.npz', 'paint.json'):
    try:
      os.unlink(os.path.join(out, name))
    except OSError:
      pass


def usable(path: str) -> bool:
  """A drive dir with a trajectory of finite, positive length (an older build saved NaN ones for parked drives)."""
  try:
    with np.load(os.path.join(path, 'trajectory.npz')) as z:
      s_end = float(z['s'][-1])
  except (OSError, KeyError, IndexError, ValueError):
    return False
  return bool(np.isfinite(s_end) and s_end > 0)


def outdated(work: str) -> list[str]:
  """Route keys whose trajectory was built with an older model of the car's motion (odometry.MODEL)."""
  from openpilot.tools.lane_map.odometry import MODEL
  uploads = os.path.join(work, 'uploads')
  out = []
  for dongle in sorted(os.listdir(uploads)) if os.path.isdir(uploads) else []:
    for route in sorted(os.listdir(os.path.join(uploads, dongle))):
      try:
        with np.load(os.path.join(drive_dir(work, f'{dongle}/{route}'), 'trajectory.npz')) as z:
          if ('model' not in z.files) or int(z['model']) != MODEL:
            out.append(f'{dongle}/{route}')
      except (OSError, ValueError):
        continue
  return out


def build_drive(work: str, route_key: str) -> str | None:
  from openpilot.tools.lane_map.odometry import build_trajectory
  seg_dir = os.path.join(work, 'uploads', route_key)
  out = drive_dir(work, route_key)
  if not os.path.isdir(seg_dir):
    _forget(out)
    return None
  parts = []
  for name in sorted(os.listdir(seg_dir)):
    if name.endswith('.npz'):
      with np.load(os.path.join(seg_dir, name)) as z:
        parts.append(unpack(z))
  if not parts:
    _forget(out)
    return None
  try:
    d = concat(parts)
  except ValueError as e:
    print(f'  {route_key}: {e}')
    _forget(out)
    return None
  if len(d['gps_t']) < 30 or len(d['mv_t']) < 100:
    print(f'  {route_key}: too little GPS or model data')
    _forget(out)
    return None
  # a route where the car never moved (ignition on while parked) makes the odometry singular: skip it up front
  moved = moved_m(d)
  if not moved >= MIN_DRIVE_KM * 1000:
    print(f'  {route_key}: moved only {moved:.0f} m (parked)')
    _forget(out)
    return None
  os.makedirs(out, exist_ok=True)
  np.savez_compressed(os.path.join(out, 'lane_map_inputs.npz'), **d)
  try:
    tr = build_trajectory(d)
  except Exception as e:  # one drive must not stop the map
    print(f'  {route_key}: odometry failed: {type(e).__name__}: {e}')
    _forget(out)
    return None
  if not (np.isfinite(tr.s[-1]) and np.isfinite(tr.gps_pos_rms)) or tr.s[-1] < MIN_DRIVE_KM * 1000:
    print(f'  {route_key}: odometry gave {tr.s[-1]:.0f} m, GPS residual {tr.gps_pos_rms:.1f} m: skipped')
    _forget(out)
    return None
  tr.save(os.path.join(out, 'trajectory.npz'))
  # the drive changed: its old alignment no longer fits its distance axis
  try:
    os.unlink(os.path.join(out, 'alignment.npz'))
  except OSError:
    pass
  print(f'  {route_key}: {tr.s[-1] / 1000:.1f} km, GPS residual {tr.gps_pos_rms:.1f} m')
  return out


def _map_coverage(D, m) -> float:
  """Fraction of the drive's 250 m blocks that have at least one mapmatch measurement."""
  s_end = float(D.prof['s'][-1]) if len(D.prof['s']) else 0.0
  if s_end <= 0 or not m.sb:
    return 0.0
  block = 250.0
  n_blocks = max(1, int(np.ceil(s_end / block)))
  hit = np.unique(np.clip(np.floor(np.asarray(m.sb) / block).astype(int), 0, n_blocks - 1))
  return len(hit) / n_blocks


def align_all(paths: list[str], joint: bool, map_dir: str | None = None):
  """Aligns the drives without an alignment.npz (all of them with joint), per UTM zone. New drives are matched against
  the last exported map (map_dir/roads_<epsg>.npz, mapmatch.py) where there is one; a drive the map hardly covers
  (fewer than MIN_MAP_MEASUREMENTS or less than MIN_MAP_COVERAGE of its length), and every drive in a zone without a map,
  is aligned against the aligned drives themselves (align.py --onto), so new drives of a road the map does not have yet
  are still tied to each other."""
  from openpilot.tools.lane_map import align, mapmatch, roadmap
  from openpilot.tools.lane_map.odometry import Trajectory
  zones = defaultdict(list)
  for p in paths:
    zones[int(Trajectory.load(os.path.join(p, 'trajectory.npz')).epsg)].append(p)
  for epsg, group in zones.items():
    fixed = [] if joint else [p for p in group if os.path.exists(os.path.join(p, 'alignment.npz'))]
    free = [p for p in group if p not in fixed]
    if not free:
      continue
    roads_path = os.path.join(map_dir, f'roads_{epsg}.npz') if map_dir else None
    if not joint and roads_path and os.path.exists(roads_path):
      roads, _ = roadmap.load(roads_path)
      mi = mapmatch.MapIndex(roads)
      unmatched = []

      def on_map(p, roads=roads, mi=mi) -> bool:
        D = align.Drive.load(p)
        m, _ = mapmatch.match(D, roads, mi=mi)
        if len(m.value) < MIN_MAP_MEASUREMENTS or _map_coverage(D, m) < MIN_MAP_COVERAGE:
          return False
        D.save()
        return True

      for p, ok in zip(free, parallel.run(on_map, free), strict=True):
        (fixed if ok else unmatched).append(p)
      print(f'align: EPSG {epsg}: {len(free) - len(unmatched)} drives fully matched to the map, {len(unmatched)} partial/off-map')
      free = unmatched
      if not free:
        continue
    print(f'align: EPSG {epsg}: {len(free)} drives onto {len(fixed)}')
    drives = [align.Drive.load(p, fixed=True) for p in fixed] + [align.Drive.load(p) for p in free]
    state = {}
    for it in range(align.ITERATIONS):
      m, _, _, _ = align.measure(drives, None, aligned=it > 0, state=state)
      if not m.kind:
        # no shared road (yet): the drives keep their odometry placement, a zero correction
        print(f'align: EPSG {epsg}: no shared road between these drives')
        break
      align.solve(drives, m)
    for D in drives:
      if not D.fixed:
        D.save()


def publish(host: Host, out: str):
  with open(os.path.join(out, 'index.json'), 'rb') as f:
    index_body = f.read()
  index = json.loads(index_body)
  prev_tiles = {}
  try:
    prev_tiles = json.loads(host.get('map/index.json')).get('tiles', {})
  except (requests.RequestException, ValueError):
    prev_tiles = {}
  uploaded = 0
  skipped = 0
  for key, meta in index['tiles'].items():
    sha = meta.get('sha256')
    prev_sha = prev_tiles.get(key, {}).get('sha256')
    if sha and prev_sha == sha:
      skipped += 1
      continue
    with open(os.path.join(out, 'tiles', key + '.json'), 'rb') as f:
      host.put(f'map/tiles/{key}.json', f.read())
    uploaded += 1
  host.put('map/index.json', index_body)
  deleted = 0
  for o in host.list('map/tiles/'):
    if not o['key'].endswith('.json'):
      continue
    key = o['key'].removeprefix('map/tiles/').removesuffix('.json')
    if key not in index['tiles']:
      host.delete(o['key'])
      deleted += 1
  print(f'publish: version {index["version"]}, {uploaded} uploaded, {skipped} unchanged, {deleted} deleted ({len(index["tiles"])} total)')


def _qa_summary(paths: list[str], out: str, index: dict, elapsed_s: float):
  max_corrs, outliers = [], []
  for p in paths:
    ap = os.path.join(p, 'alignment.npz')
    if not os.path.exists(ap):
      continue
    try:
      with np.load(ap) as z:
        dxy = z['dxy']
        if len(dxy):
          mx = float(np.max(np.hypot(dxy[:, 0], dxy[:, 1])))
          max_corrs.append(mx)
          if mx > OUTLIER_CORR_M:
            outliers.append((round(mx, 2), os.path.basename(p)))
    except (OSError, KeyError, ValueError):
      pass
  t_tot = t_nh = 0
  raw_bytes = gz_bytes = 0
  for key in index.get('tiles', {}):
    tp = os.path.join(out, 'tiles', key + '.json')
    try:
      raw = open(tp, 'rb').read()
      raw_bytes += len(raw)
      gz_bytes += len(gzip.compress(raw, compresslevel=6))
      for f in json.loads(raw).get('features', []):
        if f.get('k') == 'turn':
          t_tot += 1
          if f.get('nh', 0) > 0:
            t_nh += 1
    except (OSError, ValueError):
      pass
  if max_corrs:
    print(f'qa: |dxy| max p50={np.median(max_corrs):.2f} m, p95={np.percentile(max_corrs, 95):.2f} m, max={max(max_corrs):.2f} m, '
          f'outliers(>{OUTLIER_CORR_M:.0f}m)={len(outliers)}')
    if outliers:
      outliers.sort(reverse=True)
      print(f'qa: top outliers: {outliers[:10]}')
  pct = (100.0 * t_nh / t_tot) if t_tot else 0.0
  print(f'qa: map raw={raw_bytes / 1e6:.2f} MB gzip={gz_bytes / 1e6:.2f} MB, turns={t_tot} (driver-steered {t_nh}, {pct:.0f}%), '
        f'elapsed={elapsed_s:.1f}s')


def main():
  t_start = time.monotonic()
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('--work', default=os.path.expanduser('~/lane_map_data/cloud'))
  p.add_argument('--joint', action='store_true', help='re-solve every drive together instead of only the new ones')
  p.add_argument('--no-publish', action='store_true')
  p.add_argument('--no-video', action='store_true', help='do not read turn arrows and line types from the video konik has of the drives')
  args = p.parse_args()
  base, token = os.environ.get('LANE_MAP_HOST'), os.environ.get('LANE_MAP_ADMIN_TOKEN')
  if not base or not token:
    sys.exit('set LANE_MAP_HOST and LANE_MAP_ADMIN_TOKEN')
  host = Host(base, token)
  os.makedirs(args.work, exist_ok=True)

  # set while a build is owed: new uploads were synced but no map from them has been exported yet, so a run that
  # failed after syncing is retried by the next one instead of finding "nothing new"
  pending = os.path.join(args.work, '.pending')
  changed = sync(host, args.work)
  if changed:
    open(pending, 'w').close()
  # drives from before a change to the odometry are rebuilt, and then every drive solved together: the ones still aligned,
  # and the last map, are the old model's. The marker carries that over a run that dies on the way
  joint = os.path.join(args.work, '.joint')
  old = outdated(args.work)
  if old:
    print(f'odometry changed: rebuilding {len(old)} drives')
    open(joint, 'w').close()
  args.joint |= os.path.exists(joint)
  to_build = sorted(changed.union(old))
  if len(to_build) > 2:
    workers = min(max(parallel.workers(), 8), 16, os.cpu_count() or 1)      # each holds a whole drive's odometry
    try:
      with ProcessPoolExecutor(max_workers=workers) as ex:
        list(ex.map(build_drive, [args.work] * len(to_build), to_build))
    except Exception as e:
      print(f'parallel build_drive failed ({type(e).__name__}: {e}); falling back to sequential')
      for route_key in to_build:
        build_drive(args.work, route_key)
  else:
    for route_key in to_build:
      build_drive(args.work, route_key)
  drives_root = os.path.join(args.work, 'drives')
  paths = sorted(os.path.join(drives_root, d) for d in os.listdir(drives_root)) if os.path.isdir(drives_root) else []
  paths = [d for d in paths if usable(d)]
  if not paths:
    print('no drives yet')
    return
  out = os.path.join(args.work, 'map')
  from openpilot.tools.lane_map.cloud import video
  if not args.no_video and video.read_all(paths):
    open(pending, 'w').close()
  if changed or args.joint or os.path.exists(pending) or not os.path.exists(os.path.join(out, 'index.json')):
    align_all(paths, args.joint, out)
  else:
    print('nothing new')
    return

  from openpilot.tools.lane_map.export import export
  index = export(paths, out, time.strftime('%Y%m%d-%H%M%S', time.gmtime()))
  print(f'export: {len(index["tiles"])} tiles from {len(paths)} drives')
  _qa_summary(paths, out, index, time.monotonic() - t_start)
  if not args.no_publish:
    publish(host, out)
  for marker in (pending, joint):
    try:
      os.unlink(marker)
    except OSError:
      pass


if __name__ == '__main__':
  main()
