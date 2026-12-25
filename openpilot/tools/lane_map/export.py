#!/usr/bin/env python3
"""Export aligned drives' lane lines and road edges as map tiles for the device and Galaxy.

  export.py <drive dir> [...] -o <out dir> [--version V] [--per-drive]

Each dir needs lane_map_inputs.npz, trajectory.npz and, once aligned, alignment.npz (align.py); without it the drive
is exported as its odometry placed it. Writes <out>/index.json and <out>/tiles/<lat>_<lon>.json, where a tile covers
TILE_DEG degrees and its key is floor(lat / TILE_DEG)_floor(lon / TILE_DEG). The feature format is the device
preview's (starpilot/lane_map/geometry.py), so Galaxy draws both the same way.

Drives are merged (merge.py): one line per lane line and road edge per road and direction, from every drive's samples,
each carrying 'n', the number of drives behind it. Each road and direction also gets a 'road' feature: its axis
with heading, curvature, grade, lane count, lane widths, lines and edges per point (roadmap.py). The roads are also
saved in metres as <out>/roads_<epsg>.npz, which mapmatch.py aligns new drives against (not published). Turns get a
'turn' feature each: the path driven through them, every metre, with its curvature and curbs (turnpaths.py).

With --per-drive, every drive's own lines are exported side by side instead, each carrying 'd', its drive: on a road
driven N times there are N copies.
"""
import argparse
import json
import os
import time

import numpy as np
from pyproj import Transformer

from openpilot.starpilot.lane_map.geometry import polylines
from openpilot.tools.lane_map.roadmap import PER_POINT
from openpilot.tools.lane_map.lanes import observe
from openpilot.tools.lane_map.odometry import Trajectory

TILE_DEG = 0.05


def drive_features(path: str) -> list[dict]:
  d = np.load(os.path.join(path, 'lane_map_inputs.npz'))
  tr = Trajectory.load(os.path.join(path, 'trajectory.npz'))
  o = observe(d, tr)
  xy = o.car_xy.copy()
  apath = os.path.join(path, 'alignment.npz')
  if os.path.exists(apath):
    a = np.load(apath)
    xy += np.c_[np.interp(o.s, a['knots'], a['dxy'][:, 0]), np.interp(o.s, a['knots'], a['dxy'][:, 1])]
  inv = Transformer.from_crs(f'EPSG:{tr.epsg}', 'EPSG:4326', always_xy=True)

  def to_latlon(e, n):
    lon, lat = inv.transform(e, n)
    return lat, lon

  moving = np.interp(o.t, tr.t, tr.v) > 3.0
  return polylines(xy, o.psi, o.s, moving, d['mv_x'], d['mv_lanes'], d['mv_lane_probs'], d['mv_lane_stds'],
                   d['mv_edges'], d['mv_edge_stds'], to_latlon)


def merged_features(drives: list[str], roads_dir: str | None = None) -> list[dict]:
  """Merged lines, edges and 'road' features of the drives. With roads_dir, each UTM zone's roads are also saved
  there as roads_<epsg>.npz, for mapmatch.py."""
  from openpilot.tools.lane_map import merge, roadmap, turnpaths
  loaded = []
  for path in drives:
    try:
      loaded.append(merge.load(path))
    except Exception as e:  # one bad drive must not stop the map
      print(f'  {os.path.basename(os.path.normpath(path))}: not merged ({type(e).__name__}: {e})')
  out = []
  for epsg in sorted({d.epsg for d in loaded}):  # drives in other UTM zones are merged among themselves
    inv = Transformer.from_crs(f'EPSG:{epsg}', 'EPSG:4326', always_xy=True)

    def to_latlon(e, n, inv=inv):
      lon, lat = inv.transform(e, n)
      return lat, lon

    zone = [d for d in loaded if d.epsg == epsg]
    fused = merge.fuse(zone)
    out += merge.merged_features(zone, to_latlon, fused)
    rs = [roadmap.build(f) for f in fused]
    out += roadmap.features(rs, to_latlon)
    out += turnpaths.features(turnpaths.build(zone), to_latlon)
    if roads_dir is not None:
      roadmap.save(os.path.join(roads_dir, f'roads_{epsg}.npz'), rs, epsg)
  return out


def tile_key(lat: float, lon: float) -> str:
  return f'{int(np.floor(lat / TILE_DEG))}_{int(np.floor(lon / TILE_DEG))}'


def split_by_tile(features: list[dict]) -> dict[str, list[dict]]:
  """Each polyline cut where it crosses into another tile; the crossing point is kept in both, so lines join. A road's
  per-point attributes are cut with its points. A turn is one manoeuvre: it goes whole into the tile of its middle, and
  the device loads the tiles around the car's too."""
  tiles: dict[str, list[dict]] = {}
  for f in features:
    pts = f['p']
    if f['k'] == 'turn':
      tiles.setdefault(tile_key(*pts[len(pts) // 2]), []).append(f)
      continue
    keys = [tile_key(*p) for p in pts]
    start = 0
    for i in range(1, len(pts) + 1):
      if i == len(pts) or keys[i] != keys[start]:
        cut = slice(start, min(i + 1, len(pts)))
        if cut.stop - cut.start >= 2:
          tiles.setdefault(keys[start], []).append({**f, **{k: f[k][cut] for k in PER_POINT if k in f}, 'p': pts[cut]})
        start = i
  return tiles


def export(drives: list[str], out: str, version: str | None = None, per_drive: bool = False) -> dict:
  tiles: dict[str, list[dict]] = {}
  os.makedirs(out, exist_ok=True)
  if not per_drive:
    for key, fs in split_by_tile(merged_features(drives, out)).items():
      tiles.setdefault(key, []).extend(fs)
  for path in drives if per_drive else []:
    name = os.path.basename(os.path.normpath(path))
    try:
      feats = drive_features(path)
    except Exception as e:  # one bad drive must not stop the map
      print(f'  {name}: not exported ({type(e).__name__}: {e})')
      continue
    for key, fs in split_by_tile(feats).items():
      tiles.setdefault(key, []).extend({**f, 'd': name} for f in fs)
  os.makedirs(os.path.join(out, 'tiles'), exist_ok=True)
  for old in os.listdir(os.path.join(out, 'tiles')):
    if old.endswith('.json') and old[:-5] not in tiles:
      os.unlink(os.path.join(out, 'tiles', old))
  index = {'version': version or time.strftime('%Y%m%d-%H%M%S', time.gmtime()), 'tile_deg': TILE_DEG,
           'merged': not per_drive, 'tiles': {}}
  for key, fs in tiles.items():
    body = json.dumps({'features': fs}, separators=(',', ':')).encode()
    with open(os.path.join(out, 'tiles', key + '.json'), 'wb') as f:
      f.write(body)
    index['tiles'][key] = {'bytes': len(body), 'features': len(fs)}
  with open(os.path.join(out, 'index.json'), 'w') as f:
    json.dump(index, f, separators=(',', ':'))
  return index


def main():
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('drives', nargs='+')
  p.add_argument('-o', '--out', required=True)
  p.add_argument('--version')
  p.add_argument('--per-drive', action='store_true', help="every drive's own lines, not merged")
  args = p.parse_args()
  index = export(args.drives, args.out, args.version, args.per_drive)
  total = sum(t['bytes'] for t in index['tiles'].values())
  print(f'{args.out}: version {index["version"]}, {len(index["tiles"])} tiles, {total / 1e6:.1f} MB')


if __name__ == '__main__':
  main()
