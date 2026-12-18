"""Install Tailscale's static arm64 build, pinned by version and SHA-256.

The archive becomes executable code, so it is accepted only when its SHA-256 equals the one pinned here (taken from
pkgs.tailscale.com's published .sha256 for this version). Only the two binaries are extracted, each bounded in size,
into a fresh directory that replaces releases/<version> in one rename. Older releases are removed afterwards.

The download resumes: it goes to releases/.partial-<version>.tgz, and a later attempt (the next tick, or the next time
the car is parked) asks only for the rest with a Range request. On a weak in-car Wi-Fi link 38 MB can take most of an
hour, so starting over at every interruption would never finish. The SHA-256 is checked over the whole file at the end;
a partial file that turns out wrong is deleted.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tarfile
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from openpilot.starpilot.tailnet import Layout

VERSION = '1.106.6'
SHA256 = '76acc25127c51ea02241030e996e986144d8b9e1097140bba84bd37853ed0c28'
URL = f'https://pkgs.tailscale.com/stable/tailscale_{VERSION}_arm64.tgz'
BINARIES = ('tailscale', 'tailscaled')
SIZE = 38461748                          # bytes in this version's archive (for progress only)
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


def partial_path(layout: Layout, version: str) -> Path:
  return layout.releases / f'.partial-{version}.tgz'


def _download(dest: Path, url: str, opener: Callable, progress: Callable[[int], None] | None) -> None:
  """Fetch url into dest, continuing from whatever dest already holds."""
  have = dest.stat().st_size if dest.exists() else 0
  if have > MAX_DOWNLOAD_BYTES:
    dest.unlink()
    have = 0
  request = urllib.request.Request(url, headers={'Range': f'bytes={have}-'} if have else {})
  with opener(request, timeout=TIMEOUT) as response:
    final = response.geturl() if hasattr(response, 'geturl') else url
    if not str(final).startswith('https://'):
      raise InstallFailed('the download left https')
    status = getattr(response, 'status', None) or (response.getcode() if hasattr(response, 'getcode') else 200)
    resumed = have and status == 206
    size = have if resumed else 0
    with open(dest, 'ab' if resumed else 'wb') as f:
      if progress is not None:
        progress(size)
      while chunk := response.read(CHUNK):
        size += len(chunk)
        if size > MAX_DOWNLOAD_BYTES:
          raise InstallFailed('the download is larger than expected')
        f.write(chunk)
        f.flush()
        if progress is not None:
          progress(size)


def _sha256(path: Path) -> str:
  digest = hashlib.sha256()
  with open(path, 'rb') as f:
    while chunk := f.read(CHUNK):
      digest.update(chunk)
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
  archive = partial_path(layout, version)
  try:
    _download(archive, url, opener, progress)
  except urllib.error.HTTPError as e:
    if e.code != 416:                # 416: a Range at or past the end; the file is complete, or bad (checked next)
      raise
  got = _sha256(archive)
  if got != sha256:
    archive.unlink(missing_ok=True)
    raise InstallFailed(f'the download does not match the pinned SHA-256 (got {got[:12]}…)')
  work = Path(tempfile.mkdtemp(prefix='.install-', dir=layout.releases))
  try:
    unpacked = work / 'bin'
    unpacked.mkdir()
    _extract(archive, unpacked, version)
    if final.exists():
      shutil.rmtree(final)
    os.replace(unpacked, final)
  finally:
    shutil.rmtree(work, ignore_errors=True)
  archive.unlink(missing_ok=True)
  for old in layout.releases.iterdir():
    if old.name == version:
      continue
    if old.is_dir():
      shutil.rmtree(old, ignore_errors=True)   # older releases and work dirs left by a killed install
    else:
      old.unlink(missing_ok=True)              # partial downloads of other versions
  return final
