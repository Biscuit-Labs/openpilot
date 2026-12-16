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
import io
import json
import os
import re
import time
import traceback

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
      if now - os.stat(d).st_mtime < SETTLE_S or any(n.endswith('.lock') for n in os.listdir(d)):
        continue
    except OSError:
      continue
    rlog = rlog_of(d)
    if rlog is not None:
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
  store.write_atomic(store.path('extracts', name + '.npz'), buf.getvalue())
  store.write_atomic(store.path('preview', name + '.json'), json.dumps(p, separators=(',', ':')).encode())
  return 'plotted'


def preview_version(name: str) -> int:
  """The preview's 'v', read from its first bytes ('v' is the first key written), so a scan stays cheap."""
  try:
    with open(store.path('preview', name + '.json'), 'rb') as f:
      head = f.read(32).decode('ascii', 'replace')
  except OSError:
    return VERSION
  m = re.match(r'\{"v":(\d+)[,}]', head)
  return int(m.group(1)) if m else 0


def replot(name: str) -> str:
  """Redraw one segment's preview from its stored extract. Returns 'replotted' or the reason it was not."""
  try:
    with np.load(store.path('extracts', name + '.npz')) as z:
      data = unpack(z)
  except OSError:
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


def area() -> list[float] | None:
  boxes = []
  for n in store.names('preview', '.json'):
    p = store.read_preview(n)
    if p and p.get('bbox'):
      boxes.append(p['bbox'])
  if not boxes:
    return None
  a = np.asarray(boxes)
  return [float(a[:, 0].min()), float(a[:, 1].min()), float(a[:, 2].max()), float(a[:, 3].max())]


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
    self.status = {'state': 'starting', 'last_error': None, 'host': None}
    self.stale: list[str] | None = None  # previews to redraw, newest last; found on first use
    store.drop_legacy_upload_markers()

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
    done = store.names('extracts', '.npz') | store.names('preview', '.json') | store.names('skipped')
    now = time.time()  # noqa: TID251  compared with file mtimes
    for name, rlog in closed_segments(self.log_root, now):
      if name in done:
        continue
      self.status['state'] = 'plotting'
      self.status['current'] = name
      self.publish()
      try:
        result = process(name, rlog)
      except Exception as e:  # a corrupt log must not stop the rest
        store.mark('skipped', name, f'{type(e).__name__}: {e}'[:200])
        cloudlog.exception('lane_mapd: plotting failed')
        result = 'error'
      cloudlog.event('lane_mapd_segment', segment=name, result=result)
      self.status.pop('current', None)
      return True
    return False

  def replot_one(self) -> bool:
    if self.stale is None:
      self.stale = sorted((n for n in store.names('preview', '.json') if preview_version(n) < VERSION), key=store.segment_key)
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
      return True
    return False

  def current_host(self) -> str:
    from openpilot.starpilot.lane_map.cloud import host
    base = host(self.params)
    if base != self.seen_host:
      # a new host (set in Galaxy) is tried right away, not after the old one's backoff, and the old host's map goes
      self.seen_host = base
      self.upload_retry_at, self.upload_failures, self.map_sync_at = 0.0, 0, 0.0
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
    client = self.get_client()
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
    client = self.get_client()
    if client is None:
      return
    self.map_sync_at = self.clock() + MAP_SYNC_S
    try:
      self.status['map_tiles'] = client.sync_map(area())
      self.status['map_synced'] = int(time.time())  # noqa: TID251  shown as a date
    except Exception as e:
      self.status['last_error'] = f'map: {e}'[:300]
      cloudlog.warning(f'lane_mapd: map sync failed: {e}')

  def publish(self):
    previews = store.names('preview', '.json')
    extracts = store.names('extracts', '.npz')
    uploaded = store.uploaded(self.current_host())
    self.status.update({
      'plotting': self.params.get_bool('LaneMapEnabled'),
      'upload': self.params.get_bool('LaneMapUpload'),
      'plotted': len(previews), 'skipped': len(store.names('skipped')),
      'upload_pending': len(extracts - uploaded), 'uploaded': len(uploaded),
      'replot_pending': len(self.stale or ()),
      'updated': int(time.time()),  # noqa: TID251  shown as a date
    })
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
      store.enforce_budgets(store.uploaded(self.current_host()))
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
