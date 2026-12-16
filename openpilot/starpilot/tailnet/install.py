"""Install Tailscale's static arm64 build, pinned by version and SHA-256.

The archive becomes executable code, so it is accepted only when its SHA-256 equals the one pinned here (taken from
pkgs.tailscale.com's published .sha256 for this version). Only the two binaries are extracted, each bounded in size,
into a fresh directory that replaces releases/<version> in one rename. Older releases are removed afterwards.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tarfile
import tempfile
import urllib.request
from collections.abc import Callable
from pathlib import Path

from openpilot.starpilot.tailnet import Layout

VERSION = '1.106.6'
SHA256 = '76acc25127c51ea02241030e996e986144d8b9e1097140bba84bd37853ed0c28'
URL = f'https://pkgs.tailscale.com/stable/tailscale_{VERSION}_arm64.tgz'
BINARIES = ('tailscale', 'tailscaled')
MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024    # 38 MB for 1.106.6
MAX_BINARY_BYTES = 96 * 1024 * 1024      # 32 and 42 MB
CHUNK = 1024 * 1024
TIMEOUT = 60


class InstallFailed(RuntimeError):
  pass


def binary(name: str, layout: Layout | None = None) -> Path:
  return (layout or Layout()).release(VERSION) / name


def installed(layout: Layout | None = None) -> bool:
  return all(os.access(binary(n, layout), os.X_OK) for n in BINARIES)


def _download(dest: Path, url: str, opener: Callable, progress: Callable[[int], None] | None) -> str:
  digest = hashlib.sha256()
  size = 0
  with opener(url, timeout=TIMEOUT) as response, open(dest, 'wb') as f:
    final = response.geturl() if hasattr(response, 'geturl') else url
    if not str(final).startswith('https://'):
      raise InstallFailed('the download left https')
    while chunk := response.read(CHUNK):
      size += len(chunk)
      if size > MAX_DOWNLOAD_BYTES:
        raise InstallFailed('the download is larger than expected')
      digest.update(chunk)
      f.write(chunk)
      if progress is not None:
        progress(size)
  return digest.hexdigest()


def _extract(archive: Path, out: Path, version: str) -> None:
  with tarfile.open(archive, 'r:gz') as tar:
    for name in BINARIES:
      try:
        member = tar.getmember(f'tailscale_{version}_arm64/{name}')
      except KeyError:
        raise InstallFailed(f'{name} is missing from the archive') from None
      if not member.isreg() or member.size > MAX_BINARY_BYTES:
        raise InstallFailed(f'{name} in the archive is not a plain file of a sane size')
      src = tar.extractfile(member)
      if src is None:
        raise InstallFailed(f'{name} could not be read')
      with src, open(out / name, 'wb') as f:
        copied = 0
        while chunk := src.read(CHUNK):
          copied += len(chunk)
          if copied > MAX_BINARY_BYTES:
            raise InstallFailed(f'{name} is larger than it said')
          f.write(chunk)
      os.chmod(out / name, 0o755)


def install(layout: Layout | None = None, *, opener: Callable = urllib.request.urlopen, url: str = URL,
            sha256: str = SHA256, version: str = VERSION, progress: Callable[[int], None] | None = None) -> Path:
  """Download, check and unpack this version; returns its directory. Does nothing when it is already installed."""
  layout = layout or Layout()
  final = layout.release(version)
  if all(os.access(final / n, os.X_OK) for n in BINARIES):
    return final
  layout.releases.mkdir(parents=True, exist_ok=True)
  work = Path(tempfile.mkdtemp(prefix='.install-', dir=layout.releases))
  try:
    archive = work / 'tailscale.tgz'
    got = _download(archive, url, opener, progress)
    if got != sha256:
      raise InstallFailed(f'the download does not match the pinned SHA-256 (got {got[:12]}…)')
    unpacked = work / 'bin'
    unpacked.mkdir()
    _extract(archive, unpacked, version)
    archive.unlink()
    if final.exists():
      shutil.rmtree(final)
    os.replace(unpacked, final)
  finally:
    shutil.rmtree(work, ignore_errors=True)
  for old in layout.releases.iterdir():
    if old.name != version and not old.name.startswith('.'):
      shutil.rmtree(old, ignore_errors=True)
  return final
