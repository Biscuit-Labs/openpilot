#!/usr/bin/env python3
"""Download a route's full rlogs (modelV2 is not in qlogs) from the konik API.

  fetch.py https://stable.konik.ai/<dongle>/<route> [--dir ~/lane_map_data] [--video]

--video adds the low-resolution road video (paint.py).

Only public routes work without a token; set KONIK_TOKEN to a JWT from https://api.konik.ai/v2/user/token otherwise.
"""
import argparse
import os
import re
from concurrent.futures import ThreadPoolExecutor

import requests

API = 'https://api.konik.ai'


def parse(route: str) -> tuple[str, str]:
  m = re.search(r'([0-9a-f]{16})[/|]([0-9a-f]{8}--[0-9a-f]{10})', route)
  if not m:
    raise SystemExit(f'not a route: {route}')
  return m.group(1), m.group(2)


def main():
  p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p.add_argument('routes', nargs='+')
  p.add_argument('--dir', default=os.path.expanduser('~/lane_map_data'))
  p.add_argument('--video', action='store_true')
  args = p.parse_args()
  headers = {'Authorization': 'JWT ' + os.environ['KONIK_TOKEN']} if os.environ.get('KONIK_TOKEN') else {}
  for route in args.routes:
    dongle, name = parse(route)
    r = requests.get(f'{API}/v1/route/{dongle}%7C{name}/files', headers=headers, timeout=30)
    r.raise_for_status()
    files = r.json()
    urls = [u for u in files['logs'] if '/rlog' in u.split('?')[0]]
    videos = files.get('qcameras', []) if args.video else []
    out = os.path.join(args.dir, name)
    os.makedirs(out, exist_ok=True)

    def get(u, out=out):
      seg, kind = re.search(r'/(\d+)/(rlog|qcamera)', u).groups()
      path = os.path.join(out, f'rlog_{seg}.zst' if kind == 'rlog' else f'qcamera_{seg}.ts')
      if not os.path.exists(path):
        with requests.get(u, timeout=300) as resp:
          resp.raise_for_status()
          tmp = path + '.part'
          with open(tmp, 'wb') as f:
            f.write(resp.content)
          os.replace(tmp, path)

    with ThreadPoolExecutor(8) as ex:
      list(ex.map(get, urls + videos))
    print(f'{out}: {len(urls)} segments')


if __name__ == '__main__':
  main()
