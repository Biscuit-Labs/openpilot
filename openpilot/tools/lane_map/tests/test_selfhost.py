"""The self-hosted lane-map server's web map (cloud/selfhost)."""
import importlib.util
import json
import re
import ssl
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urljoin

import pytest

pytest.importorskip('jwt')

OPENPILOT = Path(__file__).resolve().parents[3]
SELFHOST = OPENPILOT / 'tools/lane_map/cloud/selfhost'
IMPORT = re.compile(r'^import \{([^}]*)\} from "([^"]+)"', re.M)


@pytest.fixture
def base(tmp_path, monkeypatch):
  monkeypatch.setenv('LANE_MAP_DATA', str(tmp_path))
  monkeypatch.setenv('GALAXY_JS', str(OPENPILOT / 'starpilot/galaxy/web/js'))
  spec = importlib.util.spec_from_file_location('selfhost_server', SELFHOST / 'server.py')
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  server = module.Server(('127.0.0.1', 0), module.Handler)
  server.tls = module.tls_context()
  threading.Thread(target=server.serve_forever, daemon=True).start()
  yield f'http://127.0.0.1:{server.server_port}'
  server.shutdown()
  server.server_close()


def get(url, **headers):
  with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=5) as r:
    return r.read().decode(), r.headers


def status(url, **headers):
  with pytest.raises(urllib.error.HTTPError) as e:
    get(url, **headers)
  return e.value.code


def test_page_and_every_module_it_imports_are_served(base):
  page, headers = get(base + '/')
  assert headers['Content-Type'].startswith('text/html')
  get(base + '/web/map.css')
  # Galaxy's modules are served unchanged, so an import added there must be answered here too, with that name
  todo, seen = [base + '/web/map.js'], set()
  assert './web/map.js' in page
  while todo:
    url = todo.pop()
    if url in seen:
      continue
    seen.add(url)
    source, headers = get(url)
    assert headers['Content-Type'].startswith('text/javascript')
    for names, target in IMPORT.findall(source):
      target = urljoin(url, target)
      imported, _ = get(target)
      for name in names.split(','):
        assert re.search(rf'export (?:const|class|function) {name.strip()}\b', imported), (target, name)
      todo.append(target)
  assert base + '/galaxy/js/navigation-map.js' in seen


def test_the_same_port_answers_https(base, tmp_path):
  trust = ssl.create_default_context(cafile=str(tmp_path / '.meta/tls.pem'))
  trust.check_hostname = False
  url = base.replace('http://', 'https://') + '/v1'
  with urllib.request.urlopen(url, timeout=5, context=trust) as r:
    assert json.load(r)['service'] == 'lane-map'
  # a browser that refuses the certificate leaves the server running, for http too
  with pytest.raises(urllib.error.URLError):
    urllib.request.urlopen(url, timeout=5)
  assert json.loads(get(base + '/v1')[0])['service'] == 'lane-map'


def test_deploy_ships_the_galaxy_modules():
  deploy = (SELFHOST / 'deploy.sh').read_text()
  for name in ('lane-map.js', 'navigation-map.js'):
    assert f'starpilot/galaxy/web/js/{name}' in deploy


def test_api_is_unchanged(base, tmp_path):
  assert json.loads(get(base + '/v1')[0]) == {'service': 'lane-map', 'version': 1}
  assert status(base + '/v1/map/index.json') == 404
  (tmp_path / 'map').mkdir()
  (tmp_path / 'map/index.json').write_text('{"version": "a"}')
  body, headers = get(base + '/v1/map/index.json')
  assert body == '{"version": "a"}' and headers['Content-Type'] == 'application/json'
  assert headers['Access-Control-Allow-Origin'] == '*'
  assert status(base + '/v1/map/index.json', **{'If-None-Match': headers['ETag']}) == 304


def test_nothing_else_is_served(base):
  for path in ('/web/', '/web/../server.py', '/web/index.html', '/galaxy/js/app.js', '/v1/admin/list'):
    assert status(base + path) in (401, 404)


def test_gzip_map_tile(base, tmp_path):
  import gzip
  (tmp_path / 'map' / 'tiles').mkdir(parents=True)
  payload = json.dumps({'features': [{'k': 'line', 'p': [[41.0, -81.0]] * 100}]}).encode()
  (tmp_path / 'map' / 'tiles' / '820_-1620.json').write_bytes(payload)
  req = urllib.request.Request(base + '/v1/map/tiles/820_-1620.json', headers={'Accept-Encoding': 'gzip'})
  with urllib.request.urlopen(req, timeout=5) as r:
    assert r.headers.get('Content-Encoding') == 'gzip'
    raw = gzip.decompress(r.read())
    assert raw == payload
    assert len(payload) > 1000


def test_put_creates_gzip_sidecar_hidden_from_list(tmp_path, monkeypatch):
  import gzip
  monkeypatch.setenv('LANE_MAP_DATA', str(tmp_path))
  monkeypatch.setenv('ADMIN_TOKEN', 'secret-token')
  monkeypatch.setenv('GALAXY_JS', str(OPENPILOT / 'starpilot/galaxy/web/js'))
  spec = importlib.util.spec_from_file_location('selfhost_server_gz', SELFHOST / 'server.py')
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  server = ThreadingHTTPServer(('127.0.0.1', 0), module.Handler)
  threading.Thread(target=server.serve_forever, daemon=True).start()
  try:
    url_base = f'http://127.0.0.1:{server.server_port}'
    payload = json.dumps({'features': [{'k': 'line', 'p': [[41.0, -81.0]] * 100}]}).encode()
    auth = {'Authorization': 'Bearer secret-token'}
    put_req = urllib.request.Request(url_base + '/v1/admin/object/map%2Ftiles%2F820_-1620.json',
                                     data=payload, headers=auth, method='PUT')
    with urllib.request.urlopen(put_req, timeout=5) as r:
      assert r.status == 201
    assert (tmp_path / 'map' / 'tiles' / '820_-1620.json.gz').exists()
    listed = json.loads(get(url_base + '/v1/admin/list?prefix=map%2Ftiles%2F', **auth)[0])
    assert [o['key'] for o in listed['objects']] == ['map/tiles/820_-1620.json']
    tile_req = urllib.request.Request(url_base + '/v1/map/tiles/820_-1620.json', headers={'Accept-Encoding': 'gzip'})
    with urllib.request.urlopen(tile_req, timeout=5) as r:
      assert r.headers.get('Content-Encoding') == 'gzip'
      assert gzip.decompress(r.read()) == payload
  finally:
    server.shutdown()
    server.server_close()
