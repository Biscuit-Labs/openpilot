#!/usr/bin/env python3
"""Build the shared lane map from device uploads and publish it to the lane-map host. Run it from cron.

  LANE_MAP_HOST=https://lane-map.<account>.workers.dev LANE_MAP_ADMIN_TOKEN=... \
    build.py [--work ~/lane_map_data/cloud] [--joint] [--no-publish]

  1. sync     new uploads/<dongle>/<route>/<segment>.npz from the host into <work>/uploads (already-fetched ones skip)
  2. drives   each route with new segments is joined (extract.concat), written as a drive dir
              <work>/drives/<dongle>_<route>/lane_map_inputs.npz, and given a trajectory (odometry.py)
  3. align    new drives are matched against the last exported map (mapmatch.py, <work>/map/roads_<epsg>.npz); one
              the map hardly covers is aligned onto the already-aligned drives instead (align.py --onto). --joint
              re-solves every drive together, which the README recommends once in a while. Per UTM zone.
  4. export   every aligned drive into tiles (export.py), in <work>/map, with the roads the next run matches against
  5. publish  tiles first, then index.json, then old tiles are deleted, so a device never sees an index naming a tile
              that is not there yet

State lives in <work>: deleting <work>/drives re-derives everything from <work>/uploads.
"""
import argparse
import json
import os
import sys
import time
from collections import defaultdict

import numpy as np
import requests

from openpilot.starpilot.lane_map.extract import concat, moved_m, unpack

MIN_DRIVE_KM = 0.5
MIN_MAP_MEASUREMENTS = 20  # a new drive with fewer against the map is aligned against the drives instead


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
  """Download new uploads. Returns the route keys (<dongle>/<route>) that gained segments."""
  changed = set()
  n = 0
  for o in host.list('uploads/'):
    key = o['key']
    parts = key.split('/')
    if len(parts) != 4 or not parts[3].endswith('.npz'):
      continue
    dest = os.path.join(work, key)
    if os.path.exists(dest) and os.path.getsize(dest) == o['size']:
      continue
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + '.part'
    with open(tmp, 'wb') as f:
      f.write(host.get(key))
    os.replace(tmp, dest)
    changed.add(f'{parts[1]}/{parts[2]}')
    n += 1
  print(f'sync: {n} new segment extracts in {len(changed)} routes')
  return changed


def drive_dir(work: str, route_key: str) -> str:
  return os.path.join(work, 'drives', route_key.replace('/', '_'))


def _forget(out: str):
  """Drop a drive's trajectory and alignment, so a drive that no longer builds is not used with stale ones."""
  for name in ('trajectory.npz', 'alignment.npz'):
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
  parts = []
  for name in sorted(os.listdir(seg_dir)):
    if name.endswith('.npz'):
      with np.load(os.path.join(seg_dir, name)) as z:
        parts.append(unpack(z))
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


def align_all(paths: list[str], joint: bool, map_dir: str | None = None):
  """Aligns the drives without an alignment.npz (all of them with joint), per UTM zone. New drives are matched against
  the last exported map (map_dir/roads_<epsg>.npz, mapmatch.py) where there is one; a drive the map hardly covers
  (fewer than MIN_MAP_MEASUREMENTS), and every drive in a zone without a map, is aligned against the aligned drives
  themselves (align.py --onto), so new drives of a road the map does not have yet are still tied to each other."""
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
      for p in free:
        D = align.Drive.load(p)
        m, _ = mapmatch.match(D, roads, mi=mi)
        if len(m.value) >= MIN_MAP_MEASUREMENTS:
          D.save()
          fixed.append(p)
        else:
          unmatched.append(p)
      print(f'align: EPSG {epsg}: {len(free) - len(unmatched)} drives matched to the map, {len(unmatched)} not on it')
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
  for key in index['tiles']:
    with open(os.path.join(out, 'tiles', key + '.json'), 'rb') as f:
      host.put(f'map/tiles/{key}.json', f.read())
  host.put('map/index.json', index_body)
  for o in host.list('map/tiles/'):
    key = o['key'].removeprefix('map/tiles/').removesuffix('.json')
    if key not in index['tiles']:
      host.delete(o['key'])
  print(f'publish: version {index["version"]}, {len(index["tiles"])} tiles')


def main():
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('--work', default=os.path.expanduser('~/lane_map_data/cloud'))
  p.add_argument('--joint', action='store_true', help='re-solve every drive together instead of only the new ones')
  p.add_argument('--no-publish', action='store_true')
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
  for route_key in sorted(changed.union(old)):
    build_drive(args.work, route_key)
  drives_root = os.path.join(args.work, 'drives')
  paths = sorted(os.path.join(drives_root, d) for d in os.listdir(drives_root)) if os.path.isdir(drives_root) else []
  paths = [d for d in paths if usable(d)]
  if not paths:
    print('no drives yet')
    return
  out = os.path.join(args.work, 'map')
  if changed or args.joint or os.path.exists(pending) or not os.path.exists(os.path.join(out, 'index.json')):
    align_all(paths, args.joint, out)
  else:
    print('nothing new')
    return

  from openpilot.tools.lane_map.export import export
  index = export(paths, out, time.strftime('%Y%m%d-%H%M%S', time.gmtime()))
  print(f'export: {len(index["tiles"])} tiles from {len(paths)} drives')
  if not args.no_publish:
    publish(host, out)
  for marker in (pending, joint):
    try:
      os.unlink(marker)
    except OSError:
      pass


if __name__ == '__main__':
  main()
