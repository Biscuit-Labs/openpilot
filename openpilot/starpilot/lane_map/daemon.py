"""lane_mapd: while parked, plot lane lines from finished drive segments, and upload their extracts.

Runs offroad only (the manager stops it at ignition), at low priority, one segment at a time:
  1. LaneMapEnabled: the newest closed segment with an rlog and no extract yet is read once into a packed extract
     (extract.py) and a GPS-placed preview (preview.py), both in store.root(). With nothing new, previews made by
     an older preview.VERSION are redrawn from their extract, newest first (the rlog may be gone by then).
     A parked segment (the wheels covered under extract.MIN_MOVED_M) is only marked skipped: nothing is kept or sent.
  2. LaneMapUpload: extracts the current lane-map host has not accepted are uploaded, newest first, on unmetered
     networks (or any network with AlwaysAllowUploads), and that host's aligned map is fetched for the area this device
     drove. Uploads are recorded per host, so after a host change the new host is sent every extract still kept, and a
     map downloaded from another host is dropped rather than shown.
Progress goes to the LaneMapStatus param for Galaxy.
"""
import errno
import io
import json
import math
import os
import re
import time
import traceback
import zipfile

import numpy as np

from openpilot.common.hardware.hw import Paths
from openpilot.starpilot.lane_map import store
from openpilot.starpilot.lane_map.extract import extract_events, pack, parked, read_events, unpack
from openpilot.starpilot.lane_map.preview import VERSION, NotPlaceable, preview

RLOG_NAMES = ('rlog.zst', 'rlog', 'rlog.bz2')
SETTLE_S = 30            # a segment directory untouched this long, without a lock, is closed
IDLE_S = 30              # nothing to do: look again this much later
BACKOFF_S = (60, 300, 1800)
MAP_SYNC_S = 6 * 3600
MAX_BACKFILL = 2000      # segments looked at per scan, newest first


class _Log:
  """cloudlog, imported when first used (it needs the messaging stack, which tests on a PC may not have)."""
  def __getattr__(self, name):
    try:
      from openpilot.common.swaglog import cloudlog
    except Exception:
      import logging
      cloudlog = logging.getLogger('lane_mapd')
      cloudlog.event = lambda *a, **k: None
    return getattr(cloudlog, name)


cloudlog = _Log()


def rlog_of(seg_dir: str) -> str | None:
  for name in RLOG_NAMES:
    p = os.path.join(seg_dir, name)
    if os.path.isfile(p):
      return p
  return None


def closed_segments(log_root: str, now: float) -> list[tuple[str, str]]:
  """(name, rlog path) of closed segments, newest first."""
  try:
    entries = os.listdir(log_root)
  except OSError:
    return []
  out = []
  for name in entries:
    if not store.valid_segment(name):
      continue
    d = os.path.join(log_root, name)
    try:
      if any(n.endswith('.lock') for n in os.listdir(d)):
        continue
      rlog = rlog_of(d)
      if rlog is None:
        continue
      # Check the rlog file's own mtime (directory mtime does not update while rlog grows)
      age = now - os.stat(rlog).st_mtime
      if 0.0 <= age < SETTLE_S:
        continue
    except OSError:
      continue
    out.append((name, rlog))
  out.sort(key=lambda e: store.segment_key(e[0]), reverse=True)
  return out[:MAX_BACKFILL]


def process(name: str, rlog: str) -> str:
  """Extract and preview one segment. Returns 'plotted' or the reason it was skipped."""
  data = extract_events(read_events(rlog))
  if parked(data):
    store.mark('skipped', name, 'parked')
    return 'parked'
  buf = io.BytesIO()
  np.savez_compressed(buf, **pack(data))
  try:
    p = preview(data, name)
  except NotPlaceable as e:
    store.mark('skipped', name, str(e))
    if len(data['mv_t']) and len(data['gps_t']):
      store.write_atomic(store.path('extracts', name + '.npz'), buf.getvalue())  # alignment may still use it
    return str(e)
  # Write preview before extract so a crash between them never orphans an extract without a preview
  store.write_atomic(store.path('preview', name + '.json'), json.dumps(p, separators=(',', ':')).encode())
  store.write_atomic(store.path('extracts', name + '.npz'), buf.getvalue())
  return 'plotted'


def preview_version(name: str) -> int:
  """The preview's 'v', read from its first bytes ('v' is the first key written), so a scan stays cheap."""
  try:
    with open(store.path('preview', name + '.json'), 'rb') as f:
      head = f.read(64).decode('ascii', 'replace')
  except OSError:
    return VERSION
  m = re.match(r'\s*\{\s*"v"\s*:\s*(\d+)\s*[,}]', head)
  return int(m.group(1)) if m else 0


def replot(name: str) -> str:
  """Redraw one segment's preview from its stored extract. Returns 'replotted' or the reason it was not."""
  try:
    with np.load(store.path('extracts', name + '.npz')) as z:
      data = unpack(z)
  except (OSError, zipfile.BadZipFile, EOFError, ValueError):
    return 'no extract'
  try:
    p = preview(data, name)
  except NotPlaceable as e:
    store.mark('skipped', name, str(e))
    try:
      os.unlink(store.path('preview', name + '.json'))
    except OSError:
      pass
    return str(e)
  store.write_atomic(store.path('preview', name + '.json'), json.dumps(p, separators=(',', ':')).encode())
  return 'replotted'


def _bbox_head(name: str) -> list[float] | None:
  """Read a preview's bbox without parsing its full polyline JSON."""
  try:
    with open(store.path('preview', name + '.json'), 'rb') as f:
      head = f.read(512).decode('ascii', 'replace')
  except OSError:
    return None
  m = re.search(r'"bbox"\s*:\s*\[([^\]]+)\]', head)
  if not m:
    return None
  try:
    vals = [float(x) for x in m.group(1).split(',')]
  except ValueError:
    return None
  if len(vals) == 4 and all(math.isfinite(v) for v in vals):
    return vals
  return None


def area() -> list[float] | None:
  boxes = []
  for n in store.names('preview', '.json'):
    b = _bbox_head(n)
    if b is not None:
      boxes.append(b)
  if not boxes:
    return None
  a = np.asarray(boxes)
  return [float(a[:, 0].min()), float(a[:, 1].min()), float(a[:, 2].max()), float(a[:, 3].max())]


def tile_keys_for_previews(deg: float = 0.05) -> list[str]:
  """Union of tile keys covered by previews, ordered newest segments first so road trips cannot crowd out commute tiles."""
  seen: dict[str, None] = {}
  for n in sorted(store.names('preview', '.json'), key=store.segment_key, reverse=True):
    b = _bbox_head(n)
    if b is None:
      continue
    lat0, lon0, lat1, lon1 = b
    for i in range(int(math.floor(lat0 / deg)), int(math.floor(lat1 / deg)) + 1):
      for j in range(int(math.floor(lon0 / deg)), int(math.floor(lon1 / deg)) + 1):
        seen.setdefault(f'{i}_{j}', None)
  return list(seen)


class LaneMapd:
  def __init__(self, params=None, sm=None, log_root=None, clock=time.monotonic):
    if params is None:
      from openpilot.common.params import Params
      params = Params()
    self.params = params
    self.sm = sm
    self.log_root = log_root or Paths.log_root()
    self.clock = clock
    self.client = None
    self.client_host = None
    self.seen_host = None
    self.upload_retry_at = 0.0
    self.upload_failures = 0
    self.map_sync_at = 0.0
    self.map_failures = 0
    self.status = {'state': 'starting', 'last_error': None, 'host': None}
    self._last_published = None
    self._budget_dirty = True
    self.stale: list[str] | None = None  # previews to redraw, newest last; found on first use
    store.drop_legacy_upload_markers()

  def _resources_ok(self) -> bool:
    if self.sm is None:
      return True
    self.sm.update(0)
    ds = self.sm['deviceState']
    try:
      from openpilot.cereal import log
      if ds.thermalStatus >= log.DeviceState.ThermalStatus.yellow:
        return False
    except Exception:
      pass
    free = getattr(ds, 'freeSpacePercent', None)
    if free is not None and free < 5:
      return False
    return True

  # ---- conditions
  def network_ok(self) -> bool:
    if self.sm is None:
      return True
    self.sm.update(0)
    ds = self.sm['deviceState']
    from openpilot.cereal import log
    if ds.networkType == log.DeviceState.NetworkType.none:
      return False
    try:
      from openpilot.starpilot.galaxy.companion import phone_uplink_active
      if phone_uplink_active():
        return False
    except Exception:
      pass
    return not ds.networkMetered or self.params.get_bool('AlwaysAllowUploads')

  def get_client(self):
    from openpilot.starpilot.lane_map.cloud import Client, host
    base = host(self.params)
    self.status['host'] = base or None
    if not base:
      return None
    if self.client is None or self.client_host != base:
      dongle = self.params.get('DongleId')
      dongle = dongle.decode() if isinstance(dongle, bytes) else dongle
      if not dongle:
        return None
      self.client, self.client_host = Client(base, dongle), base
    return self.client

  # ---- work
  def plot_one(self) -> bool:
    if not self._resources_ok():
      return False
    done = store.names('extracts', '.npz') | store.names('preview', '.json') | store.names('skipped') | store.evicted()
    now = time.time()  # noqa: TID251  compared with file mtimes
    for name, rlog in closed_segments(self.log_root, now):
      if name in done:
        continue
      self.status['state'] = 'plotting'
      self.status['current'] = name
      self.publish()
      try:
        result = process(name, rlog)
      except MemoryError:
        cloudlog.warning('lane_mapd: out of memory while plotting; will retry later')
        self.status.pop('current', None)
        return False
      except OSError as e:
        if e.errno == errno.ENOSPC:
          cloudlog.warning('lane_mapd: disk full while plotting; will retry later')
          self.status.pop('current', None)
          return False
        store.mark('skipped', name, f'{type(e).__name__}: {e}'[:200])
        cloudlog.exception('lane_mapd: plotting failed')
        result = 'error'
      except Exception as e:  # a corrupt log must not stop the rest
        store.mark('skipped', name, f'{type(e).__name__}: {e}'[:200])
        cloudlog.exception('lane_mapd: plotting failed')
        result = 'error'
      cloudlog.event('lane_mapd_segment', segment=name, result=result)
      self.status.pop('current', None)
      self._budget_dirty = True
      return True
    return False

  def replot_one(self) -> bool:
    if self.stale is None:
      previews = store.names('preview', '.json')
      extracts = store.names('extracts', '.npz')
      skipped = store.names('skipped')
      orphaned = (extracts - previews - skipped) - store.evicted()
      old_ver = {n for n in previews if preview_version(n) < VERSION}
      self.stale = sorted(old_ver | orphaned, key=store.segment_key)
    while self.stale:
      name = self.stale.pop()
      if not os.path.isfile(store.path('extracts', name + '.npz')):
        continue  # extract dropped by the budget: the old preview stays
      self.status['state'] = 'replotting'
      self.status['current'] = name
      self.publish()
      try:
        result = replot(name)
      except Exception as e:
        cloudlog.exception('lane_mapd: replotting failed')
        result = f'error: {type(e).__name__}'
      cloudlog.event('lane_mapd_replot', segment=name, result=result)
      self.status.pop('current', None)
      self._budget_dirty = True
      return True
    return False

  def current_host(self) -> str:
    from openpilot.starpilot.lane_map.cloud import host
    base = host(self.params)
    if base != self.seen_host:
      # a new host (set in Galaxy) is tried right away, not after the old one's backoff, and the old host's map goes
      self.seen_host = base
      self.upload_retry_at, self.upload_failures, self.map_sync_at, self.map_failures = 0.0, 0, 0.0, 0
      if store.map_host() != base:
        store.clear_map()
        self.status.pop('map_tiles', None)
        self.status.pop('map_synced', None)
    return base

  def upload_one(self) -> bool:
    base = self.current_host()
    if self.clock() < self.upload_retry_at:
      return False
    pending = sorted(store.names('extracts', '.npz') - store.uploaded(base), key=store.segment_key, reverse=True)
    if not pending or not self.network_ok():
      return False
    try:
      client = self.get_client()
    except Exception as e:
      self.upload_failures += 1
      self.upload_retry_at = self.clock() + BACKOFF_S[min(self.upload_failures, len(BACKOFF_S)) - 1]
      self.status['last_error'] = f'upload: {e}'[:300]
      return False
    if client is None:
      return False
    name = pending[0]
    if self.drop_if_parked(name):
      return True
    self.status['state'] = 'uploading'
    self.status['current'] = name
    self.publish()
    try:
      client.upload(name, store.path('extracts', name + '.npz'))
    except Exception as e:
      self.upload_failures += 1
      self.upload_retry_at = self.clock() + BACKOFF_S[min(self.upload_failures, len(BACKOFF_S)) - 1]
      self.status['last_error'] = f'upload: {e}'[:300]
      cloudlog.warning(f'lane_mapd: upload failed: {e}')
      return False
    finally:
      self.status.pop('current', None)
    self.upload_failures = 0
    store.mark_uploaded(name, client.base)
    self.status['last_error'] = None
    return True

  def drop_if_parked(self, name: str) -> bool:
    """An extract kept before parked segments were skipped is dropped instead of uploaded."""
    try:
      with np.load(store.path('extracts', name + '.npz')) as z:
        if not parked(unpack(z)):
          return False
    except Exception:  # an unreadable extract is not parked; the host decides
      return False
    store.mark('skipped', name, 'parked')
    for kind, suffix in (('extracts', '.npz'), ('preview', '.json')):
      try:
        os.unlink(store.path(kind, name + suffix))
      except OSError:
        pass
    cloudlog.event('lane_mapd_segment', segment=name, result='parked')
    return True

  def sync_map(self):
    if self.clock() < self.map_sync_at or not self.network_ok():
      return
    try:
      client = self.get_client()
    except Exception as e:
      self.map_failures += 1
      self.map_sync_at = self.clock() + BACKOFF_S[min(self.map_failures, len(BACKOFF_S)) - 1]
      self.status['last_error'] = f'map: {e}'[:300]
      return
    if client is None:
      return
    try:
      self.status['map_tiles'] = client.sync_map(area(), tile_keys=tile_keys_for_previews())
      self.status['map_synced'] = int(time.time())  # noqa: TID251  shown as a date
      self.map_failures = 0
      self.map_sync_at = self.clock() + MAP_SYNC_S
      if str(self.status.get('last_error') or '').startswith('map:'):
        self.status['last_error'] = None
    except Exception as e:
      self.map_failures += 1
      self.map_sync_at = self.clock() + BACKOFF_S[min(self.map_failures, len(BACKOFF_S)) - 1]
      self.status['last_error'] = f'map: {e}'[:300]
      cloudlog.warning(f'lane_mapd: map sync failed: {e}')

  def publish(self):
    previews = store.names('preview', '.json')
    extracts = store.names('extracts', '.npz')
    uploaded = store.uploaded(self.current_host())
    snapshot = {
      **self.status,
      'plotting': self.params.get_bool('LaneMapEnabled'),
      'upload': self.params.get_bool('LaneMapUpload'),
      'plotted': len(previews), 'skipped': len(store.names('skipped')),
      'upload_pending': len(extracts - uploaded), 'uploaded': len(uploaded),
      'replot_pending': len(self.stale or ()),
    }
    self.status.update(snapshot)
    if snapshot == self._last_published:
      return
    self._last_published = dict(snapshot)
    self.status['updated'] = int(time.time())  # noqa: TID251  shown as a date
    try:
      self.params.put('LaneMapStatus', self.status)
    except Exception:
      pass

  def step(self) -> bool:
    """One unit of work; False when idle."""
    worked = False
    if self.params.get_bool('LaneMapEnabled'):
      worked = self.plot_one() or self.replot_one()
    if not worked and self.params.get_bool('LaneMapUpload'):
      worked = self.upload_one()
      if not worked:
        self.sync_map()
    if not worked:
      if self._budget_dirty:
        store.enforce_budgets(store.uploaded(self.current_host()))
        self._budget_dirty = False
      self.status['state'] = 'idle'
    self.publish()
    return worked


def main():
  try:
    os.nice(15)
  except OSError:
    pass
  from openpilot.cereal import messaging
  d = LaneMapd(sm=messaging.SubMaster(['deviceState']))
  while True:
    try:
      busy = d.step()
    except Exception:
      cloudlog.error(f'lane_mapd: {traceback.format_exc()}')
      busy = False
    time.sleep(1.0 if busy else IDLE_S)


if __name__ == '__main__':
  main()
