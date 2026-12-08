#!/usr/bin/env python3
"""Export aligned drives' lane lines and road edges as map tiles for the device and Galaxy.

  export.py <drive dir> [...] -o <out dir> [--version V]

Each dir needs lane_map_inputs.npz, trajectory.npz and, once aligned, alignment.npz (align.py); without it the drive
is exported as its odometry placed it. Writes <out>/index.json and <out>/tiles/<lat>_<lon>.json, where a tile covers
TILE_DEG degrees and its key is floor(lat / TILE_DEG)_floor(lon / TILE_DEG). The feature format is the device
preview's (starpilot/lane_map/geometry.py), so Galaxy draws both the same way.

For now every drive's lines are exported side by side, corrected by the alignment: on a road driven N times there are
N copies, drawn over each other. Fusing them into one reference line per lane is the README's next step.
"""
import argparse
import json
import os
import time

import numpy as np
from pyproj import Transformer

from openpilot.starpilot.lane_map.geometry import polylines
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
  return polylines(xy, o.psi, o.s, moving, o.lines, o.line_probs, o.edges, o.edge_stds, to_latlon)


def tile_key(lat: float, lon: float) -> str:
  return f'{int(np.floor(lat / TILE_DEG))}_{int(np.floor(lon / TILE_DEG))}'


def split_by_tile(features: list[dict]) -> dict[str, list[dict]]:
  """Each polyline cut where it crosses into another tile; the crossing point is kept in both, so lines join."""
  tiles: dict[str, list[dict]] = {}
  for f in features:
    pts = f['p']
    keys = [tile_key(*p) for p in pts]
    start = 0
    for i in range(1, len(pts) + 1):
      if i == len(pts) or keys[i] != keys[start]:
        piece = pts[start:min(i + 1, len(pts))]
        if len(piece) >= 2:
          tiles.setdefault(keys[start], []).append({**f, 'p': piece})
        start = i
  return tiles


def export(drives: list[str], out: str, version: str | None = None) -> dict:
  tiles: dict[str, list[dict]] = {}
  for path in drives:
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
  index = {'version': version or time.strftime('%Y%m%d-%H%M%S', time.gmtime()), 'tile_deg': TILE_DEG, 'tiles': {}}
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
  args = p.parse_args()
  index = export(args.drives, args.out, args.version)
  total = sum(t['bytes'] for t in index['tiles'].values())
  print(f'{args.out}: version {index["version"]}, {len(index["tiles"])} tiles, {total / 1e6:.1f} MB')


if __name__ == '__main__':
  main()
