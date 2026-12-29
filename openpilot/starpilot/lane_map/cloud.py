"""Client for the lane-map host (tools/lane_map/cloud/worker): register, upload extracts, download the aligned map.

The host is a Cloudflare Worker over an R2 bucket. A device authenticates with the key pair it already has for its
cloud provider (/persist/comma/id_rsa or the konik pair): on first contact it registers its public key under its
dongle ID (trust on first use), and every upload carries a short JWT signed with the private key, which the Worker
checks against the registered key. No shared secret is stored on the device or in the repository.

  POST {host}/v1/register                      {"dongle_id", "alg", "public_key" (SPKI PEM)}
  PUT  {host}/v1/segments/{dongle}/{segment}   packed extract (.npz), Authorization: JWT <token>
  GET  {host}/v1/map/index.json                {"version", "tile_deg", "tiles": {"<lat>_<lon>": {"bytes"}}}
  GET  {host}/v1/map/tiles/{key}.json          {"features": [...]} (geometry.py format)

A host on the user's tailnet (http://100.x.y.z:port or a *.ts.net name) is reached through tailnetd's local proxy
(starpilot/tailnet); every other host goes the normal way.
"""
import hashlib
import json
import os
import re
import time
from urllib.parse import urlsplit

import requests

from openpilot.starpilot.lane_map import store
from openpilot.starpilot.lane_map.extract import FORMAT
from openpilot.starpilot.tailnet import proxies_for

# Set this to the deployed Worker's URL (wrangler deploy prints it). LaneMapUploadUrl overrides it per device.
DEFAULT_HOST = ''
TIMEOUT = 30
MAX_TILES = 256
MAX_TILE_BYTES = 8 * 1024 * 1024
MAX_INDEX_BYTES = 4 * 1024 * 1024


class HostError(Exception):
  pass


# https anywhere; plain http only to loopback, a private LAN address (a self-hosted host at home, selfhost/), or a
# tailnet host (100.64.0.0/10 or *.ts.net: WireGuard already encrypts that traffic end to end)
_OCTET = r'(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)'
_PRIVATE_IP = rf'(?:127\.0\.0\.1|10(?:\.{_OCTET}){{3}}|172\.(?:1[6-9]|2\d|3[01])(?:\.{_OCTET}){{2}}|192\.168(?:\.{_OCTET}){{2}})'
_TAILNET_IP = rf'100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])(?:\.{_OCTET}){{2}}'
_TS_NET = r'(?:[A-Za-z0-9-]{1,63}\.){1,8}ts\.net'
HOST_RE = re.compile(rf'^https://[A-Za-z0-9.-]{{1,253}}(?::\d{{1,5}})?$|^http://(?:{_PRIVATE_IP}|{_TAILNET_IP}|{_TS_NET})(?::\d{{1,5}})?$')


def normalize_host(value: str) -> str:
  """The host as stored: scheme and authority only (lowercased), no trailing slash. '' means the built-in default.
  Raises ValueError for anything else."""
  value = value.strip().rstrip('/')
  if value.endswith('/v1'):
    value = value[:-3].rstrip('/')
  if not value:
    return ''
  if not HOST_RE.match(value):
    raise ValueError('Enter an https:// address with no path, like https://lane-map.example.workers.dev, '
                     'or http:// with a local network or Tailscale IP, like http://192.168.1.10:8790 or http://100.101.102.103:8790')
  parts = urlsplit(value)
  port = parts.port
  if port is not None and not (1 <= port <= 65535):
    raise ValueError('Port must be between 1 and 65535')
  host_l = (parts.hostname or '').lower()
  if not host_l or '..' in host_l:
    raise ValueError('Invalid hostname')
  return f'{parts.scheme.lower()}://{host_l}' + (f':{port}' if port is not None else '')


def host(params) -> str:
  value = (params.get('LaneMapUploadUrl') or '')
  if isinstance(value, bytes):
    value = value.decode(errors='ignore')
  try:
    return normalize_host(value) or DEFAULT_HOST
  except ValueError:
    return DEFAULT_HOST


def session_for(base: str) -> requests.Session:
  """A session for this host: through tailnetd's proxy for a tailnet host (and never the environment's proxies)."""
  s = requests.Session()
  proxies = proxies_for(base)
  if proxies:
    s.trust_env = False
    s.proxies.update(proxies)
  return s


def check_host(base: str, session=None) -> str | None:
  """None when base answers as a lane-map host, else why not."""
  try:
    if session is not None:
      r = session.get(f'{base}/v1', timeout=8, headers={'User-Agent': 'lane_mapd'})
    else:
      with session_for(base) as s:
        r = s.get(f'{base}/v1', timeout=8, headers={'User-Agent': 'lane_mapd'})
    if r.status_code == 200 and r.json().get('service') == 'lane-map':
      return None
    return f'{base} answered HTTP {r.status_code}, not as a lane-map host'
  except (requests.RequestException, ValueError, AttributeError) as e:
    return f'{base} could not be reached ({type(e).__name__})'


def _public_key_pem(private_pem: str) -> str:
  from cryptography.hazmat.primitives import serialization
  key = serialization.load_pem_private_key(private_pem.encode(), password=None)
  return key.public_key().public_bytes(serialization.Encoding.PEM,
                                       serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def key_pair() -> tuple[str, str]:
  """(JWT algorithm, private key PEM): the active cloud provider's pair, else the device's own key in /persist/comma,
  so that lane-map uploads work with the cloud provider set to offline."""
  from openpilot.common.api import KEYS, get_key_pair
  from openpilot.common.hardware.hw import Paths
  try:
    alg, private, _ = get_key_pair()
  except Exception:
    alg, private = None, None
  if private is not None:
    return alg, private
  for name, alg in KEYS.items():
    p = os.path.join(Paths.persist_root(), 'comma', name)
    if os.path.isfile(p):
      with open(p) as f:
        return alg, f.read()
  raise HostError('this device has no key pair')


class Client:
  def __init__(self, base: str, dongle_id: str, session=None):
    self.base = base
    self.dongle_id = dongle_id
    self.alg, self.private = key_pair()
    self.public_pem = _public_key_pem(self.private)
    self.session = session or session_for(base)
    self.session.headers['User-Agent'] = 'lane_mapd'

  def _registered_marker(self) -> str:
    return store.path('host', 'registered')

  def ensure_registered(self):
    marker = self._registered_marker()
    try:
      with open(marker) as f:
        if f.read() == self.base:
          return
    except OSError:
      pass
    r = self.session.post(f'{self.base}/v1/register', timeout=TIMEOUT,
                          json={'dongle_id': self.dongle_id, 'alg': self.alg, 'public_key': self.public_pem})
    if r.status_code not in (200, 201):
      raise HostError(f'register: HTTP {r.status_code} {r.text[:200]}')
    store.write_atomic(marker, self.base.encode())

  def token(self) -> str:
    import jwt
    now = int(time.time())  # noqa: TID251  JWT times are wall-clock seconds
    if now < 1_700_000_000:
      raise HostError('device clock is not synced yet')
    return jwt.encode({'identity': self.dongle_id, 'aud': 'lane-map', 'iat': now, 'nbf': now, 'exp': now + 3600},
                      self.private, algorithm=self.alg)

  def upload(self, segment: str, filename: str) -> None:
    self.ensure_registered()
    with open(filename, 'rb') as f:
      body = f.read()
    token = self.token()
    r = self.session.put(f'{self.base}/v1/segments/{self.dongle_id}/{segment}', data=body, timeout=TIMEOUT,
                         headers={'Authorization': 'JWT ' + token, 'Content-Type': 'application/octet-stream',
                                  'X-Lane-Map-Format': str(FORMAT)})
    if r.status_code == 401:
      # the host lost or replaced our key: register again next time
      try:
        os.unlink(self._registered_marker())
      except OSError:
        pass
    if r.status_code not in (200, 201, 204):
      raise HostError(f'upload {segment}: HTTP {r.status_code} {r.text[:200]}')

  def _get(self, url: str, limit: int) -> bytes:
    with self.session.get(url, timeout=TIMEOUT, stream=True) as r:
      if r.status_code == 404:
        raise FileNotFoundError(url)
      if r.status_code != 200:
        raise HostError(f'GET {url}: HTTP {r.status_code}')
      buf = bytearray()
      for chunk in r.iter_content(65536):
        if not chunk:
          continue
        buf.extend(chunk)
        if len(buf) > limit:
          raise HostError(f'GET {url}: larger than {limit} bytes')
      return bytes(buf)

  def sync_map(self, area: list[float] | None, tile_keys: list[str] | None = None) -> int:
    """Download the aligned map's tiles that touch `area` [lat0, lon0, lat1, lon1] or are in priority-ordered
    `tile_keys`. Validates tile JSON, skips unchanged tiles by sha256, and swaps index.json only after all tiles
    succeed. Returns the tile count kept."""
    try:
      raw = self._get(f'{self.base}/v1/map/index.json', MAX_INDEX_BYTES)
    except FileNotFoundError:
      store.clear_map()
      return 0
    index = json.loads(raw)
    deg = float(index.get('tile_deg', 0.05))
    version = str(index.get('version', ''))
    tiles = index.get('tiles', {})
    local = store.path('map')
    try:
      with open(os.path.join(local, 'index.json')) as f:
        have = json.load(f)
    except (OSError, ValueError):
      have = {}
    same_host = isinstance(have, dict) and have.get('host') == self.base
    if (area is None and not tile_keys) or not (0.001 <= deg <= 1.0):
      if not same_host:
        store.clear_map()
      return 0
    if tile_keys:
      want = [k for k in tile_keys if k in tiles and store.TILE_RE.match(k)]
    else:
      want = []
      for key in tiles:
        if not store.TILE_RE.match(key):
          continue
        i, j = (int(v) for v in key.split('_'))
        lat0, lon0 = i * deg, j * deg
        if lat0 <= area[2] and lat0 + deg >= area[0] and lon0 <= area[3] and lon0 + deg >= area[1]:
          want.append(key)
    want = want[:MAX_TILES]
    if not same_host:
      store.clear_map()
    have_version = have.get('version') if same_host else None
    have_shas = have.get('shas', {}) if same_host and isinstance(have.get('shas'), dict) else {}
    tiles_dir = os.path.join(local, 'tiles')
    os.makedirs(tiles_dir, exist_ok=True)
    # Download & validate all updated tiles before replacing existing ones so interrupted syncs never mix versions
    staged: list[tuple[str, bytes, str]] = []
    shas: dict[str, str] = {}
    for key in want:
      dest = os.path.join(tiles_dir, key + '.json')
      remote_sha = str(tiles.get(key, {}).get('sha256', '')) if isinstance(tiles.get(key), dict) else ''
      if os.path.exists(dest) and ((have_version == version) or (remote_sha and have_shas.get(key) == remote_sha)):
        shas[key] = remote_sha or have_shas.get(key, '')
        continue
      body = self._get(f'{self.base}/v1/map/tiles/{key}.json', MAX_TILE_BYTES)
      parsed = json.loads(body)
      if not isinstance(parsed, dict) or not isinstance(parsed.get('features'), list):
        raise HostError(f'tile {key}: invalid JSON format')
      sha = remote_sha or hashlib.sha256(body).hexdigest()[:16]
      staged.append((dest, body, sha))
      shas[key] = sha
    for dest, body, _ in staged:
      store.write_atomic(dest, body)
    for name in os.listdir(tiles_dir):
      if name.endswith('.json') and name[:-5] not in want:
        try:
          os.unlink(os.path.join(tiles_dir, name))
        except OSError:
          pass
    store.write_atomic(os.path.join(local, 'index.json'),
                       json.dumps({'host': self.base, 'version': version, 'tile_deg': deg, 'tiles': sorted(want), 'shas': shas}).encode())
    return len(want)
