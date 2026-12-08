"""The device's lane-map files, shared by lane_mapd (writer) and Galaxy (reader).

  <root>/extracts/<segment>.npz     packed lane-map inputs of one segment (extract.pack), the upload unit
  <root>/preview/<segment>.json     the segment's GPS-placed lane lines (preview.py)
  <root>/skipped/<segment>          a segment that cannot be plotted, and why (one line)
  <root>/uploaded/<segment>         the extract was accepted by the lane-map host
  <root>/map/index.json, tiles/     the shared, aligned map downloaded from the host, for the area this device drove

Every file is written to a temporary name and renamed, so readers never see a partial file. Segment names are
loggerd's: <route>--<n>.
"""
import json
import os
import re
import tempfile

from openpilot.common.hardware import PC
from openpilot.common.hardware.hw import Paths

SEGMENT_RE = re.compile(r'^(?:[0-9a-f]{8}--[0-9a-f]{10}|\d{4}-\d{2}-\d{2}--\d{2}-\d{2}-\d{2})--\d{1,6}$')
TILE_RE = re.compile(r'^-?\d{1,4}_-?\d{1,4}$')
EXTRACT_BUDGET = 512 * 1024 * 1024   # bytes of extracts kept; the oldest uploaded go first
PREVIEW_BUDGET = 256 * 1024 * 1024
MAX_PREVIEW_BYTES = 2 * 1024 * 1024  # one segment's preview; more is not a minute of driving


def root() -> str:
  if os.environ.get('LANE_MAP_ROOT'):
    return os.environ['LANE_MAP_ROOT']
  return os.path.join(Paths.comma_home(), 'lane_map') if PC else '/data/lane_map'


def path(kind: str, name: str = '') -> str:
  return os.path.join(root(), kind, name) if name else os.path.join(root(), kind)


def valid_segment(name: str) -> bool:
  return bool(SEGMENT_RE.match(name))


def segment_key(name: str) -> tuple[str, int]:
  route, _, n = name.rpartition('--')
  return route, int(n)


def write_atomic(dest: str, data: bytes):
  os.makedirs(os.path.dirname(dest), exist_ok=True)
  fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dest), prefix='.tmp-')
  try:
    with os.fdopen(fd, 'wb') as f:
      f.write(data)
    os.replace(tmp, dest)
  except BaseException:
    try:
      os.unlink(tmp)
    except OSError:
      pass
    raise


def names(kind: str, suffix: str = '') -> set[str]:
  try:
    entries = os.listdir(path(kind))
  except OSError:
    return set()
  out = set()
  for e in entries:
    if e.startswith('.') or not e.endswith(suffix):
      continue
    n = e[:len(e) - len(suffix)] if suffix else e
    if valid_segment(n):
      out.add(n)
  return out


def mark(kind: str, name: str, text: str = ''):
  write_atomic(path(kind, name), text.encode())


def read_preview(name: str) -> dict | None:
  if not valid_segment(name):
    return None
  try:
    with open(path('preview', name + '.json'), 'rb') as f:
      data = f.read(MAX_PREVIEW_BYTES + 1)
    if len(data) > MAX_PREVIEW_BYTES:
      return None
    return json.loads(data)
  except (OSError, ValueError):
    return None


def _usage(kind: str, suffix: str) -> list[tuple[str, int]]:
  out = []
  for n in names(kind, suffix):
    try:
      out.append((n, os.path.getsize(path(kind, n + suffix))))
    except OSError:
      pass
  return sorted(out, key=lambda e: segment_key(e[0]))


def enforce_budgets():
  """Drop the oldest files over budget: extracts already uploaded first, then any; previews oldest first."""
  uploaded = names('uploaded')
  extracts = _usage('extracts', '.npz')
  total = sum(sz for _, sz in extracts)
  for prefer_uploaded in (True, False):
    for n, sz in extracts:
      if total <= EXTRACT_BUDGET:
        break
      if prefer_uploaded and n not in uploaded:
        continue
      try:
        os.unlink(path('extracts', n + '.npz'))
        total -= sz
      except OSError:
        pass
  previews = _usage('preview', '.json')
  total = sum(sz for _, sz in previews)
  for n, sz in previews:
    if total <= PREVIEW_BUDGET:
      break
    try:
      os.unlink(path('preview', n + '.json'))
      total -= sz
    except OSError:
      pass
