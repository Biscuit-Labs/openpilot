"""The road video of uploaded drives, from the konik API, read for turn arrows and the look of the lane lines (paint.py) on the map
server.

A device uploads its lines and motion, not video. konik has the low-resolution video and qlog of each public route, about 3 MB a
minute; both are downloaded to a temporary directory, read, and deleted. What is read stays in the drive's directory as paint.npz.

konik gets a drive when the device has uploaded it, often after this host did, and a segment at a time: a drive it does not have
whole yet is tried again after RETRY_H, for GIVE_UP_DAYS from the first try, then read with what there is.
"""
import json
import os
import re
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import requests

from openpilot.tools.lane_map import parallel

API = 'https://api.konik.ai'
RETRY_H = 6.0
GIVE_UP_DAYS = 14.0
BUDGET_S = 2400.0            # s per build: the rest is read by the next one, so that a first run does not hold up the map
ROUTE = re.compile(r'^([0-9a-f]{16})_([0-9a-f]{8}--[0-9a-f]{10})$')
HOSTS = re.compile(r'^https://([a-z0-9-]+\.)*konik\.ai/', re.I)
MAX_BYTES = 32 * 1024 * 1024


def _state(path: str) -> dict:
  try:
    with open(os.path.join(path, 'paint.json')) as f:
      s = json.load(f)
    return s if isinstance(s, dict) else {}
  except (OSError, ValueError):
    return {}


def _note(path: str, state: dict):
  tmp = os.path.join(path, '.paint.json.tmp')
  with open(tmp, 'w') as f:
    json.dump(state, f)
  os.replace(tmp, os.path.join(path, 'paint.json'))


def _size(path: str) -> int:
  try:
    return os.path.getsize(os.path.join(path, 'lane_map_inputs.npz'))
  except OSError:
    return -1


def due(path: str, now: float) -> bool:
  from openpilot.tools.lane_map.paint import VERSION
  if not ROUTE.match(os.path.basename(os.path.normpath(path))):
    return False
  s = _state(path)
  if s.get('version') != VERSION or (s.get('done') and s.get('size') != _size(path)):     # more of the drive has come since
    return True
  return not s.get('done') and now - s.get('tried', 0.0) > RETRY_H * 3600


def files(session, name: str) -> dict[int, tuple[str, str]]:
  """By segment, the URLs of its qlog and video, of those that have both. Empty where konik has no such public route."""
  dongle, route = ROUTE.match(name).groups()
  r = session.get(f'{API}/v1/route/{dongle}%7C{route}/files', timeout=30)
  if r.status_code in (401, 403, 404):
    return {}
  r.raise_for_status()
  body = r.json()
  found: list[dict[int, str]] = []
  for key, kind in (('qlogs', 'qlog'), ('qcameras', 'qcamera')):
    urls = {}
    for u in body.get(key) or []:
      m = re.search(rf'/(\d+)/{kind}\.', u)
      if m and HOSTS.match(u):
        urls[int(m.group(1))] = u
    found.append(urls)
  return {n: (found[0][n], found[1][n]) for n in sorted(found[0].keys() & found[1].keys())}


def _download(session, url: str, dest: str):
  with session.get(url, timeout=120, stream=True) as r:
    r.raise_for_status()
    size = 0
    with open(dest, 'wb') as f:
      for block in r.iter_content(1 << 20):
        size += len(block)
        if size > MAX_BYTES:
          raise ValueError('file too large')
        f.write(block)


def read(session, path: str, now: float, workers: int) -> bool:
  """Read one drive's video if konik has it. True when what it shows is new."""
  from openpilot.tools.lane_map import paint
  name = os.path.basename(os.path.normpath(path))
  s = _state(path)
  if s.get('version') != paint.VERSION or s.get('done'):
    s = {'version': paint.VERSION, 'first': now, 'segments': 0}
  s.update(tried=now, size=_size(path))
  _note(path, s)                       # a drive that kills the process is not the first one tried by the next run too
  got = files(session, name)
  with np.load(os.path.join(path, 'lane_map_inputs.npz')) as z:
    motion, lines = np.c_[z['cs_t'], z['cs_v'], z['cs_yaw_rate']], paint.model_lines(z)
    pitch = np.c_[z['dm_t'], z['dm_pitch']] if 'dm_t' in z and 'dm_pitch' in z else None
  whole = len(got) >= (motion[-1, 0] - motion[0, 0]) / 60.0 - 1.0
  late = now - s['first'] > GIVE_UP_DAYS * 86400
  if not got or not (whole or late):
    s['done'] = late
    _note(path, s)
    return False
  with tempfile.TemporaryDirectory(prefix='paint-') as tmp:
    jobs = []
    for n, (log, video) in got.items():
      jobs += [(log, os.path.join(tmp, f'qlog_{n}.{"zst" if ".zst" in log else "bz2"}')), (video, os.path.join(tmp, f'qcamera_{n}.ts'))]
    with ThreadPoolExecutor(6) as ex:
      list(ex.map(lambda j: _download(session, *j), jobs))
    logs, videos = ([d for _, d in jobs if os.path.basename(d).startswith(k)] for k in ('qlog', 'qcamera'))
    arrows, inp, looks = paint.read_drive(logs, videos, motion, workers, lines, pitch)
  paint.save(os.path.join(path, 'paint.npz'), arrows, inp, len(got), looks)
  s.update(done=True, segments=len(got))
  _note(path, s)
  print(f'  {name}: video read, {len(got)} segments, {len(arrows)} arrows')
  return True


def read_all(paths: list[str], budget_s: float = BUDGET_S) -> int:
  """The drives whose video is due, newest first. Returns how many were read; never stops the build."""
  now, start = time.time(), time.monotonic()  # noqa: TID251  kept across restarts
  todo = [p for p in sorted(paths, key=lambda p: os.path.basename(p), reverse=True) if due(p, now)]
  if not todo:
    return 0
  session = requests.Session()
  session.headers['User-Agent'] = 'lane-map'
  workers, new = max(min((os.cpu_count() or 2) // 2, 6), min(parallel.workers(), 16)), 0
  for i, p in enumerate(todo):
    if time.monotonic() - start > budget_s:
      print(f'video: {len(todo) - i} drives left for the next run')
      break
    try:
      new += read(session, p, now, workers)
    except (requests.RequestException, OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError, RuntimeError) as e:
      print(f'  {os.path.basename(p)}: video not read ({type(e).__name__})')
  return new
