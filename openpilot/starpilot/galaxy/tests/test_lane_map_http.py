"""The shared lane map's tiles over HTTP: gzipped where the browser takes it, and kept by it once named by version."""
import gzip
import http.client
import json

from openpilot.starpilot.galaxy.tests.test_navigation_http import NavigationHttpTest as _Fixture
from openpilot.starpilot.lane_map import store

LINE = {'k': 'line', 'i': 1, 'p': [[41.6, -81.4], [41.7, -81.4]]}


class LaneMapTileHttpTest(_Fixture):
  __test__ = True

  def get(self, path, encoding=None):
    connection = http.client.HTTPConnection('127.0.0.1', self.local.server_port, timeout=2)
    try:
      connection.request('GET', path, headers={'Cookie': self.local_cookie, **({'Accept-Encoding': encoding} if encoding else {})})
      response = connection.getresponse()
      return response.status, response.read(), dict(response.getheaders())
    finally:
      connection.close()

  def test_tile(self):
    import os
    import tempfile
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, LANE_MAP_ROOT=root):
      store.write_atomic(store.path('map', 'tiles/832_-1629.json'), json.dumps({'features': [LINE, {'k': 'road', 'p': []}]}).encode())
      url = '/api/lane-map/aligned/832_-1629.json'
      status, packed, headers = self.get(url + '?v=abc', 'gzip, br')
      self.assertEqual((status, headers['Content-Encoding'], headers['Vary']), (200, 'gzip', 'Accept-Encoding'))
      self.assertIn('immutable', headers['Cache-Control'])
      self.assertEqual(json.loads(gzip.decompress(packed)), {'features': [LINE]})
      status, plain, headers = self.get(url)
      self.assertEqual((status, json.loads(plain)), (200, {'features': [LINE]}))
      self.assertNotIn('Content-Encoding', headers)
      self.assertNotIn('immutable', headers['Cache-Control'])
      self.assertEqual(self.get('/api/lane-map/aligned/1_1.json?v=abc')[0], 404)


# only this file's own test: the fixture's are run by its own file
for _name in [n for n in dir(_Fixture) if n.startswith('test')]:
  setattr(LaneMapTileHttpTest, _name, None)
del _Fixture
