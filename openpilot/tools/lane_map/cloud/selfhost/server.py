#!/usr/bin/env python3
"""Lane-map host for your own server: the same API as the Cloudflare Worker (../worker/src/index.js), over a directory
instead of an R2 bucket, plus a web map at /. Devices, Galaxy and build.py cannot tell the two apart.

  GET    /                                  the web map: the published map on a street map (web/), drawn by Galaxy's code
  POST   /v1/register                       device registers its public key under its dongle ID (trust on first use)
  PUT    /v1/segments/<dongle>/<segment>    device uploads one packed segment extract, with a JWT signed by its key
  GET    /v1/map/<path>                     anyone reads the published aligned map (map/ in the store)
  GET    /v1/admin/list?prefix=&cursor=     the map builder lists objects          (Authorization: Bearer ADMIN_TOKEN)
  GET    /v1/admin/object/<key>             ... reads one
  PUT    /v1/admin/object/map/<path>        ... publishes map files
  DELETE /v1/admin/object/<key>             ... removes one

Store layout under LANE_MAP_DATA (default /data), the bucket's keys as paths:
  devices/<dongle>.json, uploads/<dongle>/<route>/<segment>.npz, map/index.json, map/tiles/<lat>_<lon>.json
  .meta/<key>.json                          an upload's custom metadata (format, uploaded)
  .meta/tls.pem                             the key and self-signed certificate for https

The port answers http and https alike: browsers like to turn http:// into https://. The certificate is the server's
own, so a browser warns once and then opens the page.

Environment: ADMIN_TOKEN (required for /v1/admin), ALLOW_DONGLES (comma-separated, or * for any device),
MAX_UPLOAD_BYTES (default 8 MiB), LANE_MAP_DATA, PORT (default 8080), GALAXY_JS (Galaxy's web/js, default web/galaxy,
where deploy.sh copies the files the web map uses).
"""
import gzip
import hmac
import json
import os
import re
import signal
import socket
import ssl
import sys
import tempfile
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import jwt
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, load_pem_public_key

DONGLE = re.compile(r'^[0-9a-f]{16}$')
SEGMENT = re.compile(r'^((?:[0-9a-f]{8}--[0-9a-f]{10})|(?:\d{4}-\d{2}-\d{2}--\d{2}-\d{2}-\d{2}))--(\d{1,6})$')
MAP_PATH = re.compile(r'^(?:index\.json|tiles/-?\d{1,4}_-?\d{1,4}\.json)$')
CLOCK_SKEW_S = 300
MAX_TOKEN_LIFE_S = 24 * 3600
MAX_JSON_BYTES = 16 * 1024
MAX_ADMIN_PUT_BYTES = 64 * 1024 * 1024
LIST_PAGE = 1000
SOCKET_TIMEOUT_S = 60
CERT_DAYS = 825  # the longest Apple accepts
CERT_RENEW_DAYS = 30
TLS_HANDSHAKE = b'\x16'  # first byte of a TLS connection, never of an HTTP request
GZIP_MIN_BYTES = 512
GZIP_CACHE_MAX = 128
_GZIP_TYPES = ('application/json', 'text/javascript', 'text/css', 'text/html')
_gzip_cache: OrderedDict[tuple[str, str], bytes] = OrderedDict()
_gzip_lock = threading.Lock()

DATA = os.path.abspath(os.environ.get('LANE_MAP_DATA', '/data'))
META = os.path.join(DATA, '.meta')
ADMIN_TOKEN = os.environ.get('ADMIN_TOKEN', '')
ALLOW = os.environ.get('ALLOW_DONGLES', '*').strip() or '*'
MAX_UPLOAD = int(os.environ.get('MAX_UPLOAD_BYTES', 8 * 1024 * 1024))

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web')
GALAXY_JS = os.environ.get('GALAXY_JS') or os.path.join(WEB, 'galaxy')
JS = 'text/javascript; charset=utf-8'
# Every file of the web map, by URL. Galaxy's two map modules import its Vue UI too, which this page does not use:
# those imports get stubs.
WEB_FILES = {
  '/': (os.path.join(WEB, 'index.html'), 'text/html; charset=utf-8'),
  '/web/map.css': (os.path.join(WEB, 'map.css'), 'text/css; charset=utf-8'),
  '/web/map.js': (os.path.join(WEB, 'map.js'), JS),
  '/galaxy/js/lane-map.js': (os.path.join(GALAXY_JS, 'lane-map.js'), JS),
  '/galaxy/js/navigation-map.js': (os.path.join(GALAXY_JS, 'navigation-map.js'), JS),
  **{url: (os.path.join(WEB, 'galaxy-stubs.js'), JS) for url in (
    '/galaxy/js/notice.js', '/galaxy/js/settings.js', '/galaxy/js/startup.js', '/galaxy/js/state.js',
    '/galaxy/vendor/vue/vue.esm-browser.js')},
}


class HttpError(Exception):
  def __init__(self, status: int, message: str):
    super().__init__(message)
    self.status = status


def now_iso(t: float | None = None) -> str:
  return datetime.fromtimestamp(time.time() if t is None else t, timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def key_path(key: str) -> str:
  """The file for a store key. Raises for anything that could leave the store or reach .meta."""
  if (not key or len(key) > 512 or key.startswith(('/', '.')) or '\\' in key or '\0' in key
      or any(p in ('', '.', '..') for p in key.split('/'))):
    raise HttpError(400, 'bad key')
  path = os.path.abspath(os.path.join(DATA, key))
  if os.path.commonpath([path, DATA]) != DATA:
    raise HttpError(400, 'bad key')
  return path


def write_atomic(path: str, body: bytes, exclusive: bool = False) -> bool:
  """Write body to path whole or not at all. exclusive: only if path does not exist yet (returns False if it did)."""
  os.makedirs(os.path.dirname(path), exist_ok=True)
  fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.tmp-')
  try:
    with os.fdopen(fd, 'wb') as f:
      f.write(body)
      f.flush()
      os.fsync(f.fileno())
    if exclusive:
      try:
        os.link(tmp, path)
      except FileExistsError:
        return False
    else:
      os.replace(tmp, path)
      tmp = None
    return True
  finally:
    if tmp is not None:
      try:
        os.unlink(tmp)
      except OSError:
        pass


def etag(st: os.stat_result) -> str:
  return f'{st.st_size:x}-{st.st_mtime_ns:x}'


def load_key(alg: str, pem: str):
  key = load_pem_public_key(pem.encode())
  if alg == 'RS256' and isinstance(key, rsa.RSAPublicKey):
    return key
  if alg == 'ES256' and isinstance(key, ec.EllipticCurvePublicKey) and isinstance(key.curve, ec.SECP256R1):
    return key
  raise ValueError('key does not match the algorithm')


def verify_token(token: str, alg: str, pem: str, dongle: str):
  payload = jwt.decode(token, load_key(alg, pem), algorithms=[alg], audience='lane-map', leeway=CLOCK_SKEW_S,
                       options={'require': ['exp']})
  if payload.get('identity') != dongle:
    raise ValueError('token is for another device')
  exp, iat = payload.get('exp'), payload.get('iat')
  if isinstance(iat, (int, float)) and exp - iat > MAX_TOKEN_LIFE_S:
    raise ValueError('token lives too long')


def allowed(dongle: str) -> bool:
  return ALLOW == '*' or dongle in {s.strip() for s in ALLOW.split(',')}


def _compress_cached(path: str, tag: str, body: bytes) -> bytes:
  key = (path, tag)
  with _gzip_lock:
    hit = _gzip_cache.get(key)
    if hit is not None:
      _gzip_cache.move_to_end(key)
      return hit
  gz = gzip.compress(body, compresslevel=6)
  with _gzip_lock:
    _gzip_cache[key] = gz
    _gzip_cache.move_to_end(key)
    while len(_gzip_cache) > GZIP_CACHE_MAX:
      _gzip_cache.popitem(last=False)
  return gz


def _prune_empty_dirs(path: str, stop: str):
  cur = os.path.dirname(path)
  stop = os.path.abspath(stop)
  while cur and cur != stop and os.path.commonpath([cur, stop]) == stop:
    try:
      os.rmdir(cur)
    except OSError:
      break
    cur = os.path.dirname(cur)


def list_keys(prefix: str, cursor: str | None):
  """Keys under prefix in sorted order, LIST_PAGE at a time after cursor. Returns (objects, next cursor)."""
  keys = []
  for root, dirs, files in os.walk(DATA):
    rel = os.path.relpath(root, DATA)
    rel = '' if rel == '.' else rel + '/'
    dirs[:] = [d for d in dirs if not d.startswith('.') and ((rel + d + '/').startswith(prefix) or prefix.startswith(rel + d + '/'))]
    for name in files:
      key = rel + name
      if not name.startswith('.') and not name.endswith('.gz') and key.startswith(prefix) and (cursor is None or key > cursor):
        keys.append(key)
  keys.sort()
  page = keys[:LIST_PAGE]
  objects = []
  for key in page:
    try:
      st = os.stat(os.path.join(DATA, key))
    except OSError:
      continue
    meta = None
    try:
      with open(os.path.join(META, key + '.json')) as f:
        meta = json.load(f)
    except (OSError, ValueError):
      pass
    objects.append({'key': key, 'size': st.st_size, 'uploaded': now_iso(st.st_mtime), 'etag': etag(st), 'meta': meta})
  return objects, (page[-1] if len(keys) > LIST_PAGE else None)


class Handler(BaseHTTPRequestHandler):
  server_version = 'lane-map'
  sys_version = ''
  protocol_version = 'HTTP/1.1'
  timeout = SOCKET_TIMEOUT_S

  # --- plumbing ---

  def log_message(self, fmt, *args):
    # Silence repetitive Docker localhost healthcheck 200 logs
    if (self.client_address[0] in ('127.0.0.1', '::1') and len(args) >= 2 and
        str(args[0]).startswith('GET /v1 ') and str(args[1]) == '200'):
      return
    headers = getattr(self, 'headers', None)
    client = headers.get('x-forwarded-for', self.client_address[0]) if headers else self.client_address[0]
    sys.stderr.write(f'{now_iso()} {client} {fmt % args}\n')

  def _wants_gzip(self) -> bool:
    ae = self.headers.get('accept-encoding', '') if getattr(self, 'headers', None) else ''
    return 'gzip' in ae.lower()

  def _compressible(self, content_type: str, size: int) -> bool:
    return size >= GZIP_MIN_BYTES and any(content_type.startswith(t) for t in _GZIP_TYPES)

  def send(self, status: int, body: bytes, content_type: str = 'application/json', headers: dict | None = None,
           gzip_body: bytes | None = None):
    hdrs = dict(headers or {})
    out = body
    if self._compressible(content_type, len(body)) and self._wants_gzip():
      out = gzip_body if gzip_body is not None else gzip.compress(body, compresslevel=6)
      hdrs['Content-Encoding'] = 'gzip'
      hdrs['Vary'] = 'Accept-Encoding'
    self.send_response(status)
    self.send_header('Content-Type', content_type)
    self.send_header('Content-Length', str(len(out)))
    for k, v in hdrs.items():
      self.send_header(k, v)
    self.end_headers()
    if self.command != 'HEAD':
      self.wfile.write(out)

  def send_json(self, status: int, obj, headers: dict | None = None):
    self.send(status, json.dumps(obj).encode(), headers=headers)

  def read_body(self, limit: int) -> bytes:
    if 'chunked' in self.headers.get('transfer-encoding', '').lower():
      raise HttpError(411, 'send a Content-Length')
    try:
      length = int(self.headers.get('content-length', '0'))
    except ValueError:
      raise HttpError(400, 'bad Content-Length') from None
    if length < 0:
      raise HttpError(400, 'bad Content-Length')
    if length > limit:
      self.close_connection = True
      raise HttpError(413, f'larger than {limit} bytes')
    body = self.rfile.read(length)
    if len(body) != length:
      raise HttpError(400, 'body ended early')
    return body

  def dispatch(self):
    url = urlsplit(self.path)
    path = url.path
    try:
      if path in WEB_FILES and self.command in ('GET', 'HEAD'):
        file, content_type = WEB_FILES[path]
        return self.send_file(file, content_type, {'Cache-Control': 'no-cache', 'X-Content-Type-Options': 'nosniff'})
      if path == '/v1' and self.command in ('GET', 'HEAD'):
        return self.send_json(200, {'service': 'lane-map', 'version': 1})
      if path == '/v1/register' and self.command == 'POST':
        return self.register()
      m = re.match(r'^/v1/segments/([^/]+)/([^/]+)$', path)
      if m and self.command == 'PUT':
        return self.upload(m[1], m[2])
      if path.startswith('/v1/map/') and self.command in ('GET', 'HEAD'):
        return self.read_map(path[len('/v1/map/'):])
      if path.startswith('/v1/admin/'):
        return self.admin(path[len('/v1/admin/'):], parse_qs(url.query))
      raise HttpError(404, 'not found')
    except HttpError as e:
      self.send_json(e.status, {'error': str(e)})
    except Exception as e:  # noqa: BLE001  one bad request must not take the server down
      self.log_message('error: %s: %s', type(e).__name__, e)
      self.send_json(500, {'error': 'internal error'})

  do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = dispatch

  # --- routes ---

  def register(self):
    try:
      body = json.loads(self.read_body(MAX_JSON_BYTES))
    except ValueError:
      raise HttpError(400, 'expected JSON') from None
    dongle, alg, pem = (body.get('dongle_id'), body.get('alg'), body.get('public_key')) if isinstance(body, dict) else (None,) * 3
    if (not isinstance(dongle, str) or not DONGLE.match(dongle) or alg not in ('RS256', 'ES256')
        or not isinstance(pem, str) or len(pem) > 4096):
      raise HttpError(400, 'expected dongle_id, alg (RS256 or ES256) and public_key')
    if not allowed(dongle):
      raise HttpError(403, 'this device is not allowed to register')
    try:
      load_key(alg, pem)
    except ValueError as e:
      raise HttpError(400, f'public key: {e}') from None
    path = key_path(f'devices/{dongle}.json')
    record = json.dumps({'alg': alg, 'public_key': pem, 'registered': now_iso()}).encode()
    if write_atomic(path, record, exclusive=True):
      return self.send_json(201, {'registered': True})
    with open(path) as f:
      saved = json.load(f)
    if saved.get('alg') == alg and saved.get('public_key', '').strip() == pem.strip():
      return self.send_json(200, {'registered': True})
    raise HttpError(409, 'this dongle ID is registered with another key; ask the map owner to reset it')

  def upload(self, dongle: str, segment: str):
    m = SEGMENT.match(segment)
    if not DONGLE.match(dongle) or not m:
      raise HttpError(400, 'bad dongle or segment name')
    auth = self.headers.get('authorization', '')
    if not auth.startswith('JWT '):
      raise HttpError(401, 'missing token')
    try:
      with open(key_path(f'devices/{dongle}.json')) as f:
        saved = json.load(f)
    except FileNotFoundError:
      raise HttpError(401, 'device is not registered') from None
    try:
      verify_token(auth[4:].strip(), saved['alg'], saved['public_key'], dongle)
    except (jwt.PyJWTError, ValueError) as e:
      raise HttpError(401, str(e)) from None
    body = self.read_body(MAX_UPLOAD)
    if len(body) < 4 or body[:2] != b'PK':
      raise HttpError(400, 'expected an .npz (zip) body')
    key = f'uploads/{dongle}/{m[1]}/{segment}.npz'
    write_atomic(key_path(key), body)
    meta = {'format': self.headers.get('x-lane-map-format', '')[:8], 'uploaded': now_iso()}
    write_atomic(os.path.join(META, key + '.json'), json.dumps(meta).encode())
    self.send_json(201, {'stored': segment})

  def read_map(self, path: str):
    if not MAP_PATH.match(path):
      raise HttpError(404, 'not found')
    self.send_file(key_path(f'map/{path}'), 'application/json',
                   {'Cache-Control': 'public, max-age=300', 'Access-Control-Allow-Origin': '*'})

  def send_file(self, path: str, content_type: str, headers: dict):
    try:
      with open(path, 'rb') as f:
        st = os.fstat(f.fileno())
        raw_tag = etag(st)
        tag = f'"{raw_tag}"'
        headers = {**headers, 'ETag': tag}
        if self.headers.get('if-none-match') == tag:
          self.send_response(304)
          for k, v in headers.items():
            self.send_header(k, v)
          self.send_header('Content-Length', '0')
          return self.end_headers()
        gz_body = None
        if self._compressible(content_type, st.st_size) and self._wants_gzip():
          sidecar = path + '.gz'
          try:
            with open(sidecar, 'rb') as gf:
              gz_body = gf.read()
          except FileNotFoundError:
            body = f.read()
            gz_body = _compress_cached(path, raw_tag, body)
            return self.send(200, body, content_type, headers, gzip_body=gz_body)
          hdrs = {**headers, 'Content-Encoding': 'gzip', 'Vary': 'Accept-Encoding'}
          self.send_response(200)
          self.send_header('Content-Type', content_type)
          self.send_header('Content-Length', str(len(gz_body)))
          for k, v in hdrs.items():
            self.send_header(k, v)
          self.end_headers()
          if self.command != 'HEAD':
            self.wfile.write(gz_body)
          return
        body = f.read()
    except FileNotFoundError:
      raise HttpError(404, 'not found') from None
    self.send(200, body, content_type, headers)

  def admin(self, rest: str, query: dict):
    auth = self.headers.get('authorization', '')
    if not ADMIN_TOKEN or not auth.startswith('Bearer ') or not hmac.compare_digest(auth[7:].strip().encode(), ADMIN_TOKEN.encode()):
      raise HttpError(401, 'admin token required')
    if rest == 'list' and self.command == 'GET':
      objects, cursor = list_keys(query.get('prefix', [''])[0], query.get('cursor', [None])[0] or None)
      return self.send_json(200, {'objects': objects, 'cursor': cursor})
    if rest.startswith('object/'):
      key = unquote(rest[len('object/'):])
      path = key_path(key)
      if self.command == 'GET':
        try:
          with open(path, 'rb') as f:
            return self.send(200, f.read(), 'application/octet-stream')
        except (FileNotFoundError, IsADirectoryError):
          raise HttpError(404, 'not found') from None
      if self.command == 'PUT':
        if not key.startswith('map/'):
          raise HttpError(403, 'only map/ is writable here')
        body = self.read_body(MAX_ADMIN_PUT_BYTES)
        write_atomic(path, body)
        if path.endswith('.json') and len(body) >= GZIP_MIN_BYTES:
          write_atomic(path + '.gz', gzip.compress(body, compresslevel=6))
        return self.send_json(201, {'stored': key})
      if self.command == 'DELETE':
        for p in (path, path + '.gz', os.path.join(META, key + '.json')):
          try:
            os.unlink(p)
          except (FileNotFoundError, IsADirectoryError):
            pass
        _prune_empty_dirs(path, DATA)
        return self.send_json(200, {'deleted': key})
    raise HttpError(404, 'not found')


def make_cert() -> bytes:
  """A new key and self-signed certificate, as one PEM."""
  key = ec.generate_private_key(ec.SECP256R1())
  name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'lane-map')])
  now = datetime.now(timezone.utc)
  cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(x509.random_serial_number())
          .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=CERT_DAYS - 1))
          .add_extension(x509.SubjectAlternativeName([x509.DNSName('lane-map')]), critical=False)
          .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
          .sign(key, hashes.SHA256()))
  return key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()) + cert.public_bytes(Encoding.PEM)


def tls_context() -> ssl.SSLContext:
  """TLS with the certificate kept in the store, so a browser's exception for it outlives a restart."""
  path = os.path.join(META, 'tls.pem')
  try:
    with open(path, 'rb') as f:
      left = x509.load_pem_x509_certificate(f.read()).not_valid_after_utc - datetime.now(timezone.utc)
    fresh = left > timedelta(days=CERT_RENEW_DAYS)
  except (FileNotFoundError, ValueError):
    fresh = False
  if not fresh:
    write_atomic(path, make_cert())
  ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
  ctx.load_cert_chain(path)
  ctx.set_alpn_protocols(['http/1.1'])
  return ctx


class Server(ThreadingHTTPServer):
  daemon_threads = True
  tls: ssl.SSLContext | None = None

  def finish_request(self, request, client_address):
    # runs in the connection's own thread, so a slow client holds up nobody
    request.settimeout(SOCKET_TIMEOUT_S)
    try:
      first = request.recv(1, socket.MSG_PEEK)
    except OSError:
      return
    if self.tls is None or first != TLS_HANDSHAKE:
      return super().finish_request(request, client_address)
    try:
      with self.tls.wrap_socket(request, server_side=True) as conn:
        super().finish_request(conn, client_address)
    except (ssl.SSLError, ConnectionError, TimeoutError) as e:  # e.g. a browser that does not trust the certificate yet
      print(f'{now_iso()} {client_address[0]} https: {e}', file=sys.stderr, flush=True)


def main():
  os.makedirs(DATA, exist_ok=True)
  if not ADMIN_TOKEN:
    print('warning: ADMIN_TOKEN is not set; /v1/admin is closed and build.py cannot run', file=sys.stderr)
  server = Server(('0.0.0.0', int(os.environ.get('PORT', 8080))), Handler)
  try:
    server.tls = tls_context()
  except (OSError, ValueError) as e:
    print(f'warning: no https, only http: {e}', file=sys.stderr)

  def _stop(signum, _frame):
    print(f'lane-map host stopping on signal {signum}', file=sys.stderr, flush=True)
    threading.Thread(target=server.shutdown, daemon=True).start()

  signal.signal(signal.SIGTERM, _stop)
  signal.signal(signal.SIGINT, _stop)
  print(f'lane-map host on :{server.server_port}, store {DATA}, devices allowed: {ALLOW}', file=sys.stderr, flush=True)
  server.serve_forever()
  server.server_close()


if __name__ == '__main__':
  main()
