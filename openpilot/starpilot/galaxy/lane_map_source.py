"""Read-only view of the device's lane-map store (starpilot/lane_map) for authenticated Galaxy.

  status()          lane_mapd's progress, both toggles, and every plotted segment's summary: bbox, distance, time and
                    a coarse path, so the page can draw where lanes were plotted without loading each segment
  segment(name)     one segment's lane lines and road edges (GPS-placed preview)
  aligned_index()   the shared aligned map's tiles downloaded for this area, if any
  aligned_tile(key) one of those tiles
  aligned_view(key) what the page draws of it, gzipped
  tailscale()       tailnetd's status (starpilot/tailnet), for the Tailscale card
  tailscale_action  turn Tailscale on or off, or log this device out of its tailnet
"""
import gzip
import json
import math
import os
import threading
import time
from collections import OrderedDict

from openpilot.starpilot.lane_map import store
from openpilot.starpilot.lane_map.geometry import coarse_path

SUMMARY_READ_S = 1.5  # spent reading previews per status call; the page asks again at once for the rest
SUMMARIES_FILE = 'summaries.json'  # in the store: read from the previews, which takes the device 9 s for 2000 of them
SUMMARIES_VERSION = 1              # of what a summary holds
DRAWN = ('path', 'line', 'edge')   # kinds the page draws; the rest of a tile, for the car, is a third of it
VIEWS_KEPT = 256
MAX_TILE_BYTES = 8 * 1024 * 1024


class LaneMapUnavailable(Exception):
  pass


class LaneMapSource:
  def __init__(self, params_factory=None):
    self._params_factory = params_factory
    self._params = None
    self._lock = threading.Lock()
    self._summaries: dict[str, tuple[int, dict]] = {}
    self._summaries_read = False       # the ones saved before
    self._summaries_saved = True       # as they are now
    self._views_lock = threading.Lock()
    self._views: OrderedDict[tuple, bytes] = OrderedDict()

  def params(self):
    if self._params is None:
      if self._params_factory is not None:
        self._params = self._params_factory()
      else:
        from openpilot.common.params import Params
        self._params = Params()
    return self._params

  def _load_summaries(self):
    self._summaries_read = True
    try:
      with open(store.path(SUMMARIES_FILE), 'rb') as f:
        saved = json.loads(f.read())
      if saved['version'] == SUMMARIES_VERSION:
        self._summaries = {name: (int(mtime), s) for name, (mtime, s) in saved['summaries'].items()
                           if s['name'] == name and len(s['bbox']) == 4 and isinstance(s['path'], list)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
      pass       # read from the previews again

  def _save_summaries(self):
    self._summaries_saved = True         # once, also if it fails: it only saves time
    try:
      store.write_atomic(store.path(SUMMARIES_FILE),
                         json.dumps({'version': SUMMARIES_VERSION, 'summaries': self._summaries}, separators=(',', ':')).encode())
    except (OSError, ValueError):
      pass

  def _summaries_now(self) -> tuple[list[dict], bool]:
    names = store.names('preview', '.json')
    complete = True
    with self._lock:
      if not self._summaries_read:
        self._load_summaries()
      until = time.monotonic() + SUMMARY_READ_S
      for gone in set(self._summaries) - names:
        del self._summaries[gone]
        self._summaries_saved = False
      for name in sorted(names, key=store.segment_key, reverse=True):
        try:
          mtime = os.stat(store.path('preview', name + '.json')).st_mtime_ns
        except OSError:
          continue
        cached = self._summaries.get(name)
        if cached is not None and cached[0] == mtime:
          continue
        if time.monotonic() > until:
          complete = False
          break
        p = store.read_preview(name)
        bbox = p.get('bbox') if isinstance(p, dict) else None
        if (not isinstance(bbox, list) or len(bbox) != 4 or
            not all(isinstance(v, (int, float)) and math.isfinite(v) for v in bbox)):
          continue
        route, n = store.segment_key(name)[1:]
        self._summaries[name] = (mtime, {
          'name': name, 'route': route, 'segment': n, 'bbox': bbox, 'km': p.get('km', 0),
          'time': p.get('time'), 'gps_rms_m': p.get('gps_rms_m'), 'path': coarse_path(p.get('features', [])),
        })
        self._summaries_saved = False
      if complete and not self._summaries_saved:
        self._save_summaries()
      # Return shallow copies so callers never mutate cached dicts outside self._lock
      out = [dict(s) for _, s in self._summaries.values()]
    out.sort(key=lambda s: (s['time'] or 0, s['route'], s['segment']), reverse=True)
    return out, complete

  def status(self) -> dict:
    params = self.params()
    try:
      daemon = params.get('LaneMapStatus')
      plotting, upload = params.get_bool('LaneMapEnabled'), params.get_bool('LaneMapUpload')
    except Exception as e:
      raise LaneMapUnavailable('Lane map settings are unavailable') from e
    segments, complete = self._summaries_now()
    from openpilot.starpilot.lane_map.cloud import host, normalize_host
    base = host(params) or None
    hosts = store.upload_hosts()
    for s in segments:
      s_hosts = list(hosts.get(s['name'], []))
      s['hosts'] = s_hosts                           # every host that has this segment
      s['uploaded'] = base in s_hosts                # the current host has it
    raw_custom = params.get('LaneMapUploadUrl')
    if isinstance(raw_custom, bytes):
      raw_custom = raw_custom.decode(errors='ignore')
    try:
      custom_host = bool(normalize_host(raw_custom or ''))
    except ValueError:
      custom_host = False
    daemon_dict = dict(daemon) if isinstance(daemon, dict) else None
    if daemon_dict is None and base:
      up = store.uploaded(base)
      ext = store.names('extracts', '.npz')
      daemon_dict = {'uploaded': len(up), 'upload_pending': len(ext - up), 'state': None}
    return {
      'plotting': plotting, 'upload': upload, 'host': base, 'custom_host': custom_host,
      'daemon': daemon_dict,
      'segments': segments, 'complete': complete,
      'km': round(sum(s['km'] or 0 for s in segments), 1),
      'aligned': self.aligned_index(base),
      'tailscale': self.tailscale(),
    }

  def tailscale(self) -> dict:
    from openpilot.starpilot import tailnet
    from openpilot.starpilot.tailnet.install import VERSION
    on = tailnet.enabled()
    st = tailnet.read_status() if on else {}
    keep = ('state', 'message', 'auth_url', 'ips', 'dns_name', 'tailnet', 'key_expiry', 'downloaded', 'total', 'updated')
    try:
      offroad = bool(self.params().get_bool('IsOffroad'))
    except Exception:
      offroad = None
    # offroad lets Galaxy tell "waiting for the car to park" apart from "parked, but tailnetd never reported"
    return {'enabled': on, 'version': VERSION, 'offroad': offroad, **{k: st[k] for k in keep if k in st}}

  def tailscale_action(self, action: str) -> dict:
    from openpilot.starpilot import tailnet
    if action == 'enable':
      tailnet.set_enabled(True)
    elif action == 'disable':
      tailnet.set_enabled(False)
    elif action == 'logout':
      self._tailscale_logout(tailnet.Layout())
    else:
      raise ValueError('Unknown action')
    return self.tailscale()

  def tailscale_logout(self) -> dict:
    """Logout helper suitable for calling outside Galaxy's global effect_lock."""
    from openpilot.starpilot import tailnet
    self._tailscale_logout(tailnet.Layout())
    return self.tailscale()

  def save_host_only(self, value: str) -> tuple[str, str]:
    """Validate and persist LaneMapUploadUrl without blocking on network check."""
    from openpilot.starpilot.lane_map.cloud import DEFAULT_HOST, normalize_host
    if len(value) > 300:
      raise ValueError('Address is too long')
    stored = normalize_host(value)
    params = self.params()
    if stored:
      params.put('LaneMapUploadUrl', stored)
    else:
      params.remove('LaneMapUploadUrl')
    return stored, stored or DEFAULT_HOST

  def check_saved_host(self, stored: str, effective: str) -> dict:
    from openpilot.starpilot.lane_map.cloud import check_host
    problem = check_host(effective) if effective else 'No lane-map host is set'
    return {'host': effective or None, 'custom': bool(stored), 'reachable': problem is None, 'problem': problem}

  @staticmethod
  def _tailscale_logout(layout) -> None:
    """Forget this device's tailnet login: through tailscaled when it runs, else by clearing its saved state."""
    import shutil
    import subprocess
    from openpilot.starpilot.tailnet.install import binary, installed
    if installed(layout) and layout.socket.exists():
      try:
        subprocess.run([str(binary('tailscale', layout)), f'--socket={layout.socket}', 'logout'],
                       capture_output=True, timeout=15, check=True)
        return
      except (OSError, subprocess.SubprocessError):
        pass
    shutil.rmtree(layout.state, ignore_errors=True)

  def set_host(self, value: str) -> dict:
    """Save the lane-map host for this device ('' for the built-in one) and say whether it answers."""
    from openpilot.starpilot.lane_map.cloud import DEFAULT_HOST, check_host, normalize_host
    if len(value) > 300:
      raise ValueError('Address is too long')
    stored = normalize_host(value)
    params = self.params()
    if stored:
      params.put('LaneMapUploadUrl', stored)
    else:
      params.remove('LaneMapUploadUrl')
    effective = stored or DEFAULT_HOST
    problem = check_host(effective) if effective else 'No lane-map host is set'
    return {'host': effective or None, 'custom': bool(stored), 'reachable': problem is None, 'problem': problem}

  def segment(self, name: str) -> dict:
    if not store.valid_segment(name):
      raise ValueError('Invalid segment')
    p = store.read_preview(name)
    if p is None:
      raise FileNotFoundError(name)
    return {'segment': name, 'bbox': p.get('bbox'), 'features': p.get('features', [])}

  def aligned_index(self, base: str | None) -> dict | None:
    """The downloaded map, if it came from the current host (another host's map is never shown)."""
    try:
      with open(store.path('map', 'index.json'), 'rb') as f:
        index = json.loads(f.read(1024 * 1024))
    except (OSError, ValueError):
      return None
    if not isinstance(index, dict) or not base or index.get('host') != base:
      return None
    tiles = [t for t in index.get('tiles', []) if isinstance(t, str) and store.TILE_RE.match(t)]
    deg = index.get('tile_deg')
    if deg is not None and not (isinstance(deg, (int, float)) and math.isfinite(deg) and 0.001 <= float(deg) <= 1.0):
      deg = None
    out = {'host': base, 'version': str(index.get('version', '')), 'tile_deg': deg, 'tiles': tiles}
    shas = index.get('shas')
    if isinstance(shas, dict):       # so that the browser keeps the tiles a new map did not change
      out['shas'] = {t: shas[t] for t in tiles if isinstance(shas.get(t), str)}
    return out

  def aligned_tile(self, key: str) -> bytes:
    if not store.TILE_RE.match(key):
      raise ValueError('Invalid tile')
    with open(os.path.join(store.path('map'), 'tiles', key + '.json'), 'rb') as f:
      data = f.read(MAX_TILE_BYTES + 1)
    if len(data) > MAX_TILE_BYTES:
      raise ValueError('Tile too large')
    return data

  def aligned_view(self, key: str) -> bytes:
    """The features of a tile that the page draws, as gzipped JSON. Kept in memory: one takes the device about 0.2 s."""
    if not store.TILE_RE.match(key):
      raise ValueError('Invalid tile')
    st = os.stat(os.path.join(store.path('map'), 'tiles', key + '.json'))
    at = (key, st.st_mtime_ns, st.st_size)
    with self._views_lock:
      if at in self._views:
        self._views.move_to_end(at)
        return self._views[at]
    tile = json.loads(self.aligned_tile(key))
    if not isinstance(tile, dict) or not isinstance(tile.get('features'), list):
      raise ValueError('Invalid tile')
    drawn = [f for f in tile['features'] if isinstance(f, dict) and f.get('k') in DRAWN]
    body = gzip.compress(json.dumps({'features': drawn}, separators=(',', ':')).encode(), compresslevel=5, mtime=0)
    with self._views_lock:
      for old in [k for k in self._views if k[0] == key]:
        del self._views[old]
      self._views[at] = body
      while len(self._views) > VIEWS_KEPT:
        self._views.popitem(last=False)
    return body
