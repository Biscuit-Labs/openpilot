"""tailnetd: keep the device on the user's tailnet while parked (Galaxy: Lane Map > Settings > Tailscale).

Runs offroad only while /data/starpilot/tailscale/enabled exists (the manager stops it at ignition, like lane_mapd).
  1. Installs the pinned Tailscale build once (install.py), on unmetered networks or with AlwaysAllowUploads.
  2. Runs tailscaled in userspace-networking mode with its own state, socket and a local HTTP proxy on
     127.0.0.1:1055. Nothing else on the device is routed through the tailnet.
  3. Until the device is logged in, keeps a `tailscale up` waiting, whose login link Galaxy shows; once the user opens
     it and approves the device, the node key in state/ keeps it logged in across reboots.
Status goes to run/status.json for Galaxy.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
import traceback

from openpilot.starpilot.tailnet import PROXY, PROXY_PORT, Layout, enabled
from openpilot.starpilot.tailnet import install as installer

TICK_S = 2.0
STATUS_S = 5.0
PROGRESS_S = 5.0
INSTALL_BACKOFF_S = (60, 600, 3600)
RESTART_BACKOFF_S = (5, 30, 120, 600)
MAX_LOG_BYTES = 2 * 1024 * 1024
CLI_TIMEOUT = 10


def _write_json(path, data: dict) -> None:
  tmp = f'{path}.tmp'
  with open(tmp, 'w') as f:
    json.dump(data, f)
  os.replace(tmp, path)


def _kill_group(proc: subprocess.Popen | None, wait: float = 5.0) -> None:
  if proc is None or proc.poll() is not None:
    return
  try:
    os.killpg(proc.pid, signal.SIGTERM)
    proc.wait(wait)
  except (ProcessLookupError, PermissionError):
    pass
  except subprocess.TimeoutExpired:
    try:
      os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
      pass


def parse_status(raw: str) -> dict:
  """The parts of `tailscale status --json` Galaxy shows."""
  s = json.loads(raw)
  me = s.get('Self') or {}
  return {
    'backend': s.get('BackendState') or '',
    'auth_url': s.get('AuthURL') or None,
    'ips': [ip for ip in (s.get('TailscaleIPs') or me.get('TailscaleIPs') or []) if isinstance(ip, str)],
    'dns_name': (me.get('DNSName') or '').rstrip('.') or None,
    'tailnet': ((s.get('CurrentTailnet') or {}).get('Name')) or None,
    'key_expiry': me.get('KeyExpiry') or None,
    'online': bool(me.get('Online')),
  }


class Tailnetd:
  def __init__(self, layout: Layout | None = None, params=None, sm=None, *, clock=time.monotonic,
               popen=subprocess.Popen, run=subprocess.run, install=installer.install):
    self.layout = layout or Layout()
    self.params = params
    self.sm = sm
    self.clock, self.popen, self.run, self.install = clock, popen, run, install
    self.daemon: subprocess.Popen | None = None
    self.up: subprocess.Popen | None = None
    self.install_failures = 0
    self.install_at = 0.0
    self.restarts = 0
    self.restart_at = 0.0
    self.status_at = 0.0
    self.status: dict = {'state': 'starting', 'version': installer.VERSION, 'proxy': PROXY}
    for d in (self.layout.run, self.layout.state):
      d.mkdir(parents=True, exist_ok=True)
      os.chmod(d, 0o700)

  # ---- helpers
  def network_ok(self) -> bool:
    if self.sm is None:
      return True
    self.sm.update(0)
    ds = self.sm['deviceState']
    from openpilot.cereal import log
    if ds.networkType == log.DeviceState.NetworkType.none:
      return False
    return not ds.networkMetered or bool(self.params and self.params.get_bool('AlwaysAllowUploads'))

  def hostname(self) -> str:
    dongle = self.params.get('DongleId') if self.params is not None else None
    dongle = dongle.decode() if isinstance(dongle, bytes) else dongle
    return f'comma-{dongle}' if dongle else 'comma'

  def cli(self, *args: str) -> list[str]:
    return [str(installer.binary('tailscale', self.layout)), f'--socket={self.layout.socket}', *args]

  def publish(self, **changes) -> None:
    self.status.update(changes, updated=int(time.time()))  # noqa: TID251  shown as a date
    try:
      _write_json(self.layout.status_file, self.status)
    except OSError:
      pass

  def reap_orphan(self) -> None:
    """A tailscaled left by a tailnetd that was killed: stop it before starting ours on the same socket."""
    pidfile = self.layout.run / 'tailscaled.pid'
    try:
      pid = int(pidfile.read_text())
      with open(f'/proc/{pid}/cmdline', 'rb') as f:
        cmdline = f.read()
    except (OSError, ValueError):
      return
    if str(self.layout.socket).encode() in cmdline:
      try:
        os.killpg(pid, signal.SIGTERM)
      except (ProcessLookupError, PermissionError):
        pass

  # ---- steps
  def ensure_installed(self) -> bool:
    if installer.installed(self.layout):
      return True
    now = self.clock()
    if now < self.install_at:
      return False
    if not self.network_ok():
      self.publish(state='waiting_network', message='Waiting for Wi-Fi to download Tailscale (38 MB)')
      return False
    partial = installer.partial_path(self.layout, installer.VERSION)
    start = partial.stat().st_size if partial.exists() else 0
    self.publish(state='installing', message=f'Downloading Tailscale {installer.VERSION}', downloaded=start,
                 total=installer.SIZE)
    shown = [self.clock()]

    def progress(n: int) -> None:
      self.status['downloaded'] = n
      if self.clock() - shown[0] >= PROGRESS_S:   # Galaxy reads status.json: keep it current on a slow link
        shown[0] = self.clock()
        self.publish()

    try:
      self.install(self.layout, progress=progress)
    except Exception as e:
      # a failure that still moved the download forward retries soon: the next attempt resumes where this one stopped
      if self.status.get('downloaded', 0) > start:
        self.install_failures = 0
      self.status['downloaded'] = partial.stat().st_size if partial.exists() else 0   # what the next try resumes from
      delay = INSTALL_BACKOFF_S[min(self.install_failures, len(INSTALL_BACKOFF_S) - 1)]
      self.install_failures += 1
      self.install_at = self.clock() + delay   # from the failure: an attempt on slow Wi-Fi can run for many minutes
      self.publish(state='error', message=f'Tailscale could not be installed: {e}')
      return False
    self.install_failures = 0
    self.status.pop('downloaded', None)
    self.status.pop('total', None)
    return True

  def ensure_daemon(self) -> bool:
    if self.daemon is not None and self.daemon.poll() is None:
      return True
    now = self.clock()
    if self.daemon is not None:
      code = self.daemon.returncode
      self.daemon = None
      self.restart_at = now + RESTART_BACKOFF_S[min(self.restarts, len(RESTART_BACKOFF_S) - 1)]
      self.restarts += 1
      self.publish(state='error', message=f'tailscaled exited ({code}); restarting')
    if now < self.restart_at:
      return False
    self.reap_orphan()
    try:
      if self.layout.log.stat().st_size > MAX_LOG_BYTES:
        self.layout.log.unlink()
    except OSError:
      pass
    self.layout.socket.unlink(missing_ok=True)
    log = open(self.layout.log, 'ab')
    try:
      self.daemon = self.popen([str(installer.binary('tailscaled', self.layout)), '--tun=userspace-networking',
                                f'--statedir={self.layout.state}', f'--socket={self.layout.socket}', '--port=0',
                                f'--outbound-http-proxy-listen=127.0.0.1:{PROXY_PORT}'],
                               stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    finally:
      log.close()
    (self.layout.run / 'tailscaled.pid').write_text(str(self.daemon.pid))
    self.status_at = now + 1.0
    self.publish(state='starting', message='Starting Tailscale')
    return True

  def ensure_up(self) -> None:
    """Keep one `tailscale up` waiting for the login; its link appears in `status --json` as AuthURL."""
    if self.up is not None and self.up.poll() is None:
      return
    self.up = self.popen(self.cli('up', f'--hostname={self.hostname()}', '--accept-dns=false', '--accept-routes=false'),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)

  def poll_status(self) -> None:
    now = self.clock()
    if now < self.status_at:
      return
    self.status_at = now + STATUS_S
    try:
      out = self.run(self.cli('status', '--json'), capture_output=True, text=True, timeout=CLI_TIMEOUT)
      st = parse_status(out.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError):
      self.publish(state='starting', message='Waiting for tailscaled')
      return
    backend = st['backend']
    if backend == 'Running':
      self.restarts = 0
      self.publish(state='connected', message='On the tailnet', **st)
    elif backend in ('NeedsLogin', 'Stopped', 'NoState'):
      self.ensure_up()
      if st['auth_url']:
        self.publish(state='needs_login', message='Open the login link to add this device to your tailnet', **st)
      else:
        self.publish(state='starting', message='Asking Tailscale for a login link', **st)
    elif backend == 'NeedsMachineAuth':
      self.publish(state='needs_approval', message='Approve this device in the Tailscale admin console', **st)
    else:
      self.publish(state='starting', message=f'Tailscale is {backend or "starting"}', **st)

  def step(self) -> None:
    if not self.ensure_installed():
      return
    if not self.ensure_daemon():
      return
    self.poll_status()

  def stop(self) -> None:
    _kill_group(self.up, 2.0)
    _kill_group(self.daemon)
    self.up = self.daemon = None
    for k in ('auth_url', 'ips', 'online'):
      self.status.pop(k, None)
    self.publish(state='stopped', message='Tailscale runs while the car is parked' if enabled(self.layout) else 'Off')


def main():
  try:
    os.nice(10)
  except OSError:
    pass
  from openpilot.cereal import messaging
  from openpilot.common.params import Params
  from openpilot.common.swaglog import cloudlog
  d = Tailnetd(params=Params(), sm=messaging.SubMaster(['deviceState']))
  running = [True]

  def _stop(*_):
    running[0] = False
  signal.signal(signal.SIGTERM, _stop)
  signal.signal(signal.SIGINT, _stop)
  try:
    while running[0] and enabled(d.layout):
      try:
        d.step()
      except Exception:
        cloudlog.error(f'tailnetd: {traceback.format_exc()}')
      time.sleep(TICK_S)
  finally:
    d.stop()


if __name__ == '__main__':
  main()
