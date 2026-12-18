import hashlib
import io
import json
import os
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openpilot.starpilot import tailnet
from openpilot.starpilot.tailnet import Layout, install as installer
from openpilot.starpilot.tailnet.daemon import Tailnetd, parse_status


def tarball(version='9.9.9', files=None) -> bytes:
  files = files if files is not None else {'tailscale': b'cli', 'tailscaled': b'daemon', 'systemd/x.service': b'unit'}
  buf = io.BytesIO()
  with tarfile.open(fileobj=buf, mode='w:gz') as tar:
    for name, data in files.items():
      info = tarfile.TarInfo(f'tailscale_{version}_arm64/{name}')
      info.size = len(data)
      tar.addfile(info, io.BytesIO(data))
  return buf.getvalue()


class Response(io.BytesIO):
  def __init__(self, data, url='https://pkgs.tailscale.com/x.tgz'):
    super().__init__(data)
    self.url = url

  def geturl(self):
    return self.url


class TestHosts(unittest.TestCase):
  def test_tailnet_hosts(self):
    for host in ('http://100.64.0.1:8790', 'http://100.127.255.254', 'http://unraid.tail1234.ts.net:8790',
                 'https://unraid.tail1234.ts.net'):
      self.assertTrue(tailnet.is_tailnet_host(host), host)
    for host in ('http://100.128.0.1:8790', 'http://100.63.0.1', 'http://192.168.2.250:8790', 'https://example.com',
                 'https://ts.net.example.com', 'http://evil-ts.net'):
      self.assertFalse(tailnet.is_tailnet_host(host), host)

  def test_normalize_accepts_tailnet_http_only_for_tailnet(self):
    from openpilot.starpilot.lane_map.cloud import normalize_host
    self.assertEqual(normalize_host('http://100.101.102.103:8790/'), 'http://100.101.102.103:8790')
    self.assertEqual(normalize_host('http://unraid.tail1234.ts.net:8790'), 'http://unraid.tail1234.ts.net:8790')
    self.assertEqual(normalize_host('http://192.168.2.250:8790'), 'http://192.168.2.250:8790')
    for bad in ('http://100.128.0.1:8790', 'http://8.8.8.8', 'http://example.com', 'http://ts.net'):
      with self.assertRaises(ValueError, msg=bad):
        normalize_host(bad)

  def test_only_tailnet_hosts_use_the_proxy(self):
    from openpilot.starpilot.lane_map.cloud import session_for
    s = session_for('http://100.101.102.103:8790')
    self.assertEqual(s.proxies, {'http': tailnet.PROXY, 'https': tailnet.PROXY})
    self.assertFalse(s.trust_env)
    s = session_for('http://192.168.2.250:8790')
    self.assertEqual(dict(s.proxies), {})
    self.assertTrue(s.trust_env)


class TestInstall(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.layout = Layout(Path(tmp.name))

  def run_install(self, data, sha=None, url='https://pkgs.tailscale.com/x.tgz'):
    return installer.install(self.layout, opener=lambda u, timeout: Response(data, url), version='9.9.9',
                             sha256=sha or hashlib.sha256(data).hexdigest())

  def test_installs_only_the_binaries(self):
    out = self.run_install(tarball())
    self.assertEqual(sorted(p.name for p in out.iterdir()), ['tailscale', 'tailscaled'])
    self.assertEqual((out / 'tailscaled').read_bytes(), b'daemon')
    self.assertTrue(os.access(out / 'tailscale', os.X_OK))
    self.assertEqual([p.name for p in self.layout.releases.iterdir()], ['9.9.9'])   # no leftover work dir

  def test_rejects_a_wrong_checksum(self):
    with self.assertRaises(installer.InstallFailed):
      self.run_install(tarball(), sha='0' * 64)
    self.assertFalse((self.layout.releases / '9.9.9').exists())

  def test_rejects_a_missing_binary_and_a_non_https_redirect(self):
    with self.assertRaises(installer.InstallFailed):
      self.run_install(tarball(files={'tailscale': b'cli'}))
    with self.assertRaises(installer.InstallFailed):
      self.run_install(tarball(), url='http://pkgs.tailscale.com/x.tgz')

  def ranged_opener(self, data, honor_range=True, seen=None):
    def opener(request, timeout):
      rng = request.get_header('Range') if hasattr(request, 'get_header') else None
      if seen is not None:
        seen.append(rng)
      if rng and honor_range:
        r = Response(data[int(rng.removeprefix('bytes=').rstrip('-')):])
        r.status = 206
        return r
      return Response(data)
    return opener

  def test_resumes_a_partial_download(self):
    data = tarball()
    partial = installer.partial_path(self.layout, '9.9.9')
    partial.parent.mkdir(parents=True)
    partial.write_bytes(data[:100])
    seen, sizes = [], []
    out = installer.install(self.layout, opener=self.ranged_opener(data, seen=seen), version='9.9.9',
                            sha256=hashlib.sha256(data).hexdigest(), progress=sizes.append)
    self.assertEqual(seen, ['bytes=100-'])
    self.assertEqual(sizes[0], 100)
    self.assertEqual(sizes[-1], len(data))
    self.assertEqual((out / 'tailscaled').read_bytes(), b'daemon')
    self.assertFalse(partial.exists())

  def test_starts_over_when_the_server_ignores_range(self):
    data = tarball()
    partial = installer.partial_path(self.layout, '9.9.9')
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b'junk' * 10)
    out = installer.install(self.layout, opener=self.ranged_opener(data, honor_range=False), version='9.9.9',
                            sha256=hashlib.sha256(data).hexdigest())
    self.assertEqual((out / 'tailscale').read_bytes(), b'cli')

  def test_keeps_the_partial_file_when_interrupted_and_drops_a_bad_one(self):
    data = tarball()

    class Cut(Response):
      def read(self, n=-1):
        if self.tell() >= 50:
          raise TimeoutError('slow wifi')
        return super().read(min(n, 50 - self.tell()))
    with self.assertRaises(TimeoutError):
      installer.install(self.layout, opener=lambda u, timeout: Cut(data), version='9.9.9',
                        sha256=hashlib.sha256(data).hexdigest())
    partial = installer.partial_path(self.layout, '9.9.9')
    self.assertEqual(partial.read_bytes(), data[:50])
    with self.assertRaises(installer.InstallFailed):
      installer.install(self.layout, opener=self.ranged_opener(data), version='9.9.9', sha256='0' * 64)
    self.assertFalse(partial.exists())

  def test_removes_older_releases(self):
    (self.layout.releases / '1.0.0').mkdir(parents=True)
    self.run_install(tarball())
    self.assertEqual([p.name for p in self.layout.releases.iterdir()], ['9.9.9'])


RUNNING = {'BackendState': 'Running', 'TailscaleIPs': ['100.101.102.103', 'fd7a::1'],
           'Self': {'DNSName': 'comma-abc.tail1234.ts.net.', 'Online': True, 'KeyExpiry': '2027-06-14T00:00:00Z'},
           'CurrentTailnet': {'Name': 'me@example.com'}}


class Proc:
  pid = 4321

  def __init__(self, *a, **k):
    self.args = a[0] if a else None
    self.returncode = None

  def poll(self):
    return self.returncode


class TestDaemon(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.layout = Layout(Path(tmp.name))
    rel = self.layout.release(installer.VERSION)
    rel.mkdir(parents=True)
    for n in installer.BINARIES:
      (rel / n).write_text('')
      os.chmod(rel / n, 0o755)
    self.started = []
    self.status_json = {'BackendState': 'NeedsLogin', 'AuthURL': 'https://login.tailscale.com/a/abc'}

    def popen(args, **k):
      self.started.append(args)
      return Proc(args)

    def run(args, **k):
      return mock.Mock(stdout=json.dumps(self.status_json))

    self.now = [100.0]
    self.d = Tailnetd(self.layout, params=None, clock=lambda: self.now[0], popen=popen, run=run)

  def tick(self):
    self.now[0] += 10
    self.d.step()
    return tailnet.read_status(self.layout)

  def test_parse_status(self):
    st = parse_status(json.dumps(RUNNING))
    self.assertEqual(st['ips'][0], '100.101.102.103')
    self.assertEqual(st['dns_name'], 'comma-abc.tail1234.ts.net')
    self.assertEqual(st['tailnet'], 'me@example.com')

  def test_login_then_connected(self):
    self.tick()                      # starts tailscaled
    self.assertIn('--tun=userspace-networking', self.started[0])
    self.assertIn(f'--outbound-http-proxy-listen=127.0.0.1:{tailnet.PROXY_PORT}', self.started[0])
    st = self.tick()                 # needs login: one `tailscale up` waits, the link is published
    self.assertEqual(st['state'], 'needs_login')
    self.assertEqual(st['auth_url'], 'https://login.tailscale.com/a/abc')
    self.assertEqual(sum('up' in a for a in self.started), 1)
    self.tick()
    self.assertEqual(sum('up' in a for a in self.started), 1)   # still the same one
    self.status_json = RUNNING
    st = self.tick()
    self.assertEqual(st['state'], 'connected')
    self.assertEqual(st['ips'][0], '100.101.102.103')

  def test_restarts_a_dead_tailscaled_with_backoff(self):
    self.tick()
    self.d.daemon.returncode = 1
    st = self.tick()
    self.assertEqual(st['state'], 'error')
    self.assertEqual(len([a for a in self.started if 'tailscaled' in a[0]]), 1)   # within the backoff
    self.now[0] += 10
    self.tick()
    self.assertEqual(len([a for a in self.started if 'tailscaled' in a[0]]), 2)

  def test_download_progress_reaches_galaxy_and_a_partial_failure_retries_soon(self):
    for n in installer.BINARIES:
      (self.layout.release(installer.VERSION) / n).unlink()
    seen = []

    def slow_install(layout, progress):
      for mb in range(1, 4):
        self.now[0] += 6
        progress(mb << 20)
        seen.append(tailnet.read_status(self.layout).get('downloaded'))
      installer.partial_path(layout, installer.VERSION).write_bytes(b'x' * 10)
      raise TimeoutError('slow wifi')
    self.d.install = slow_install
    st = self.tick()
    self.assertEqual(seen, [1 << 20, 2 << 20, 3 << 20])   # written to status.json while downloading
    self.assertEqual(st['state'], 'error')
    self.assertEqual(st['downloaded'], 10)                 # what is kept on disk for the next try
    self.assertEqual(st['total'], installer.SIZE)
    self.assertEqual(self.d.install_at - self.now[0], 60)   # moved forward: shortest backoff

  def test_waits_for_unmetered_network_to_install(self):
    import shutil
    shutil.rmtree(self.layout.releases)
    self.d.network_ok = lambda: False
    calls = []
    self.d.install = lambda *a, **k: calls.append(1)
    self.assertEqual(self.tick()['state'], 'waiting_network')
    self.assertEqual(calls, [])


class TestGalaxy(unittest.TestCase):
  def test_enable_disable(self):
    from openpilot.starpilot.galaxy.lane_map_source import LaneMapSource
    with tempfile.TemporaryDirectory() as tmp, mock.patch.object(tailnet, 'Layout', lambda: Layout(Path(tmp))):
      src = LaneMapSource(params_factory=lambda: None)
      self.assertFalse(src.tailscale()['enabled'])
      self.assertTrue(src.tailscale_action('enable')['enabled'])
      self.assertTrue((Path(tmp) / 'enabled').is_file())
      self.assertFalse(src.tailscale_action('disable')['enabled'])
      with self.assertRaises(ValueError):
        src.tailscale_action('reboot')


if __name__ == '__main__':
  unittest.main()
