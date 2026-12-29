"""The device's lane-map files, shared by lane_mapd (writer) and Galaxy (reader).

  <root>/extracts/<segment>.npz     packed lane-map inputs of one segment (extract.pack), the upload unit
  <root>/preview/<segment>.json     the segment's GPS-placed lane lines (preview.py)
  <root>/skipped/<segment>          a segment that cannot be plotted, and why (one line)
  <root>/uploaded/<host>/<segment>  the extract was accepted by that lane-map host (<host> is host_key(); its .host
                                    file holds the address). A segment can be on several hosts; pending uploads,
                                    budgets and Galaxy count only the current one.
  <root>/map/index.json, tiles/     the shared, aligned map downloaded from the host, for the area this device drove;
                                    index.json's "host" says which host it came from

Every file is written to a temporary name and renamed, so readers never see a partial file. Segment names are
loggerd's: <route>--<n>.
"""
import json
import os
import re
import tempfile
import time

from openpilot.common.hardware import PC
from openpilot.common.hardware.hw import Paths

SEGMENT_RE = re.compile(r'^(?:[0-9a-f]{8}--[0-9a-f]{10}|\d{4}-\d{2}-\d{2}--\d{2}-\d{2}-\d{2})--\d{1,6}$')
TILE_RE = re.compile(r'^-?\d{1,4}_-?\d{1,4}$')
EXTRACT_BUDGET = 512 * 1024 * 1024   # bytes of extracts kept; the oldest uploaded go first
PREVIEW_BUDGET = 256 * 1024 * 1024
MAP_BUDGET = 256 * 1024 * 1024       # bytes of downloaded aligned map tiles kept
MAX_PREVIEW_BYTES = 2 * 1024 * 1024  # one segment's preview; more is not a minute of driving
TMP_STALE_S = 3600.0                 # prune orphaned .tmp-* files older than 1 h


def root() -> str:
  if os.environ.get('LANE_MAP_ROOT'):
    return os.environ['LANE_MAP_ROOT']
  return os.path.join(Paths.comma_home(), 'lane_map') if PC else '/data/lane_map'


def path(kind: str, name: str = '') -> str:
  return os.path.join(root(), kind, name) if name else os.path.join(root(), kind)


def valid_segment(name: str) -> bool:
  return bool(SEGMENT_RE.match(name))


def segment_key(name: str) -> tuple[int, str, int]:
  """Sort key ordering monotonic hex routes (1) after legacy YYYY-MM-DD--... routes (0)."""
  route, _, n = name.rpartition('--')
  is_mono = 1 if len(route) >= 9 and route[8:10] == '--' else 0
  return is_mono, route, int(n)


def write_atomic(dest: str, data: bytes):
  os.makedirs(os.path.dirname(dest), exist_ok=True)
  fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dest), prefix='.tmp-')
  try:
    with os.fdopen(fd, 'wb') as f:
      f.write(data)
      f.flush()
      os.fsync(f.fileno())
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


def host_key(host: str) -> str:
  """A host address as a directory name: http://192.168.2.250:8790 -> http_192.168.2.250_8790."""
  return re.sub(r'[^A-Za-z0-9.-]+', '_', host).strip('_')[:200] or '_'


def mark_uploaded(name: str, host: str):
  key = host_key(host)
  if not os.path.isfile(path('uploaded', os.path.join(key, '.host'))):
    write_atomic(path('uploaded', os.path.join(key, '.host')), host.encode())
  write_atomic(path('uploaded', os.path.join(key, name)), b'')


def uploaded(host: str | None) -> set[str]:
  """Segments the given host has accepted (none without a host)."""
  return names(os.path.join('uploaded', host_key(host))) if host else set()


def upload_hosts() -> dict[str, list[str]]:
  """Every segment that some host accepted, with the addresses of the hosts that have it."""
  out: dict[str, list[str]] = {}
  try:
    keys = sorted(os.listdir(path('uploaded')))
  except OSError:
    return out
  for key in keys:
    if not os.path.isdir(path('uploaded', key)):
      continue  # a marker from before markers were per host: which host took it is unknown
    try:
      with open(path('uploaded', os.path.join(key, '.host'))) as f:
        host = f.read().strip() or key
    except OSError:
      host = key
    for n in names(os.path.join('uploaded', key)):
      out.setdefault(n, []).append(host)
  return out


def drop_legacy_upload_markers() -> int:
  """Remove uploaded/<segment> markers written before they were per host: they do not say which host has the
  segment, so the current host is offered every extract still kept, and the ones it has are stored again as is."""
  n = 0
  try:
    entries = os.listdir(path('uploaded'))
  except OSError:
    return 0
  for e in entries:
    p = path('uploaded', e)
    if valid_segment(e) and os.path.isfile(p):
      try:
        os.unlink(p)
        n += 1
      except OSError:
        pass
  return n


def map_host() -> str | None:
  """The host the downloaded map came from; None when there is no map or it predates the "host" field."""
  try:
    with open(path('map', 'index.json'), 'rb') as f:
      index = json.loads(f.read(1024 * 1024))
  except (OSError, ValueError):
    return None
  h = index.get('host') if isinstance(index, dict) else None
  return h if isinstance(h, str) else None


def clear_map():
  """Forget the downloaded map (another host's, or one its host no longer has)."""
  try:
    os.unlink(path('map', 'index.json'))
  except OSError:
    pass
  tiles = path('map', 'tiles')
  for name in os.listdir(tiles) if os.path.isdir(tiles) else []:
    try:
      os.unlink(os.path.join(tiles, name))
    except OSError:
      pass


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


def evicted() -> set[str]:
  """Segments evicted by enforce_budgets so daemon.py does not re-plot them in an infinite loop."""
  try:
    with open(path('evicted.json')) as f:
      items = json.load(f)
    return {s for s in items if isinstance(s, str)} if isinstance(items, list) else set()
  except (OSError, ValueError):
    return set()


def _record_evicted(names_added: set[str]):
  if not names_added:
    return
  cur = evicted() | names_added
  write_atomic(path('evicted.json'), json.dumps(sorted(cur)[-10000:]).encode())


def _prune_tmp_files():
  now = time.time()  # noqa: TID251  compared with file mtimes
  base = root()
  if not os.path.isdir(base):
    return
  for dirpath, _, files in os.walk(base):
    for fn in files:
      if not fn.startswith('.tmp-'):
        continue
      fp = os.path.join(dirpath, fn)
      try:
        if now - os.stat(fp).st_mtime > TMP_STALE_S:
          os.unlink(fp)
      except OSError:
        pass


def enforce_budgets(done: set[str] | None = None):
  """Drop the oldest files over budget: extracts in done (those the current host has) first, then any; previews
  oldest first. Records evicted segments so lane_mapd never re-plots them."""
  _prune_tmp_files()
  uploaded = set(upload_hosts()) if done is None else done
  dropped: set[str] = set()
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
        dropped.add(n)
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
      dropped.add(n)
    except OSError:
      pass
  _record_evicted(dropped)
  # Also bound downloaded map tile cache by oldest mtime
  tiles_dir = path('map', 'tiles')
  if os.path.isdir(tiles_dir):
    tiles = []
    for fn in os.listdir(tiles_dir):
      if fn.endswith('.json'):
        fp = os.path.join(tiles_dir, fn)
        try:
          st = os.stat(fp)
          tiles.append((st.st_mtime, st.st_size, fp))
        except OSError:
          pass
    mtotal = sum(sz for _, sz, _ in tiles)
    if mtotal > MAP_BUDGET:
      tiles.sort()
      for _, sz, fp in tiles:
        if mtotal <= MAP_BUDGET:
          break
        try:
          os.unlink(fp)
          mtotal -= sz
        except OSError:
          pass
