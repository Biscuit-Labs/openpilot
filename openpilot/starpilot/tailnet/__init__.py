"""Tailscale on the device, so it can reach hosts on the user's tailnet (a lane-map host at home, from anywhere).

tailnetd (daemon.py) runs Tailscale's own static arm64 build (install.py: pinned version, SHA-256 checked) in
userspace-networking mode: no root, no TUN device, no change to the device's routes. Nothing on the device reaches
the tailnet except through tailscaled's local HTTP proxy, and only the lane-map client uses it, for hosts that are on
the tailnet (is_tailnet_host). The device joins by a login link shown in Galaxy; no auth key is stored.

  /data/starpilot/tailscale/enabled           present: tailnetd runs while parked (Galaxy's Lane Map page sets it)
  /data/starpilot/tailscale/releases/<ver>/   tailscale, tailscaled
  /data/starpilot/tailscale/state/            tailscaled's node key and login
  /data/starpilot/tailscale/run/              tailscaled.sock, status.json, tailscaled.log
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_ROOT = Path(os.environ.get('STARPILOT_TAILNET_ROOT', '/data/starpilot/tailscale'))
PROXY_PORT = 1055
PROXY = f'http://127.0.0.1:{PROXY_PORT}'
CGNAT = ipaddress.ip_network('100.64.0.0/10')       # Tailscale's IPv4 addresses
TS_NET = re.compile(r'^[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63})*\.ts\.net$')  # MagicDNS names


@dataclass(frozen=True)
class Layout:
  root: Path = DEFAULT_ROOT

  @property
  def enabled_flag(self) -> Path: return self.root / 'enabled'
  @property
  def releases(self) -> Path: return self.root / 'releases'
  @property
  def state(self) -> Path: return self.root / 'state'
  @property
  def run(self) -> Path: return self.root / 'run'
  @property
  def socket(self) -> Path: return self.run / 'tailscaled.sock'
  @property
  def status_file(self) -> Path: return self.run / 'status.json'
  @property
  def log(self) -> Path: return self.run / 'tailscaled.log'

  def release(self, version: str) -> Path:
    return self.releases / version


def enabled(layout: Layout | None = None) -> bool:
  return (layout or Layout()).enabled_flag.is_file()


def set_enabled(on: bool, layout: Layout | None = None) -> None:
  layout = layout or Layout()
  if on:
    layout.root.mkdir(parents=True, exist_ok=True)
    layout.enabled_flag.touch()
  else:
    layout.enabled_flag.unlink(missing_ok=True)


def read_status(layout: Layout | None = None) -> dict:
  """tailnetd's last status ({} when it never ran)."""
  try:
    with open((layout or Layout()).status_file) as f:
      status = json.load(f)
    return status if isinstance(status, dict) else {}
  except (OSError, ValueError):
    return {}


def is_tailnet_host(base: str) -> bool:
  """Whether a lane-map host address points into a tailnet: a 100.64.0.0/10 address or a *.ts.net name."""
  try:
    name = urlsplit(base).hostname or ''
  except ValueError:
    return False
  try:
    return ipaddress.ip_address(name) in CGNAT
  except ValueError:
    return bool(TS_NET.match(name.lower()))


def proxies_for(base: str) -> dict[str, str] | None:
  """requests proxies for a host: tailscaled's proxy for tailnet hosts, else None (the normal route)."""
  return {'http': PROXY, 'https': PROXY} if is_tailnet_host(base) else None
