#!/usr/bin/env python3
"""Pull the lane-map inputs out of a route's rlogs into one .npz.

  extract.py <route dir with rlog_<n>.zst or <n>/rlog.zst> [-o out.npz]

Streams (all times are logMonoTime seconds; modelV2 uses its camera frame's end of exposure):
  cs_*   carState, 100 Hz: vEgoRaw, yawRate (rad/s, left-positive, calibrated VSA on Hondas), steering, blinkers
  gps_*  gpsLocation / gpsLocationExternal fixes with hasFix
  dm_*   deviceMotion, 20 Hz: orientationNED (roll, pitch, yaw) for road grade
  mv_*   modelV2, 20 Hz: lane line and road edge lateral offsets (m, right-positive) at MV_X metres ahead, their
         probabilities / stds
"""
import argparse
import glob
import os
import re

import numpy as np

from openpilot.starpilot.lane_map.extract import MV_X, extract_events, read_events  # noqa: F401  (shared with lane_mapd)


def segment_number(path: str) -> int:
  m = re.search(r'(?:rlog_|/)(\d+)(?:\.zst|\.bz2|/rlog)', path)
  return int(m.group(1)) if m else 0


def rlog_paths(route_dir: str) -> list[str]:
  paths = glob.glob(os.path.join(route_dir, 'rlog_*')) + glob.glob(os.path.join(route_dir, '*', 'rlog*'))
  return sorted(paths, key=segment_number)


def extract(route_dir: str) -> dict[str, np.ndarray]:
  return extract_events(e for path in rlog_paths(route_dir) for e in read_events(path))


def main():
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('route_dir')
  p.add_argument('-o', '--out')
  args = p.parse_args()
  out = args.out or os.path.join(args.route_dir, 'lane_map_inputs.npz')
  data = extract(args.route_dir)
  np.savez_compressed(out, **data)
  dur = data['cs_t'][-1] - data['cs_t'][0]
  print(f'{out}: {dur / 60:.1f} min, {len(data["cs_t"])} carState, {len(data.get("gps_t", []))} GPS fixes, ' +
        f'{len(data["mv_t"])} model frames')


if __name__ == '__main__':
  main()
