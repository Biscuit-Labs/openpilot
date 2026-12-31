from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from openpilot.starpilot.navigation.owner import NavigationOwner, ValidationError

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\x0dIHDR' + b'\x00\x00\x02\x00' * 2 + b'fixture'


class Provider:
  def __init__(self, mutate=None, chunks=None):
    self.calls = []
    self.mutate = mutate
    self.chunks = chunks or [PNG]

  @contextmanager
  def get(self, url, **kwargs):
    self.calls.append((url, kwargs))
    if self.mutate:
      self.mutate()
    yield SimpleNamespace(status_code=200, headers={'Content-Type': 'image/png'}, iter_content=lambda size: iter(self.chunks))


def tile_owner(tmp_path, provider, token='pk.fixture', disk=False):
  class TileOwner(NavigationOwner):
    def read(self):
      return {'token': token}

  owner = TileOwner(tmp_path, runtime_source=lambda: None, session=provider)
  if not disk:
    owner.tile_cache_root = None  # these tests cover the memory cache alone
  return owner


@pytest.mark.parametrize('coordinates', [(19, 0, 0), (-1, 0, 0), (1, 2, 0), (1, 0, -1), (True, 0, 0)])
def test_invalid_tiles_never_request_provider(tmp_path, coordinates):
  provider = Provider()
  with pytest.raises(ValidationError):
    tile_owner(tmp_path, provider).map_tile(*coordinates)
  assert not provider.calls


def test_missing_key_and_busy_fail_without_network(tmp_path):
  provider = Provider()
  owner = tile_owner(tmp_path, provider, '')
  with pytest.raises(ValidationError):
    owner.map_tile(0, 0, 0)
  owner = tile_owner(tmp_path, provider)
  from openpilot.starpilot.navigation import owner as owner_module
  owner_module.TILE_SLOT_WAIT_S, wait = 0.05, owner_module.TILE_SLOT_WAIT_S
  try:
    for _ in range(owner_module.TILE_SLOTS):
      assert owner._tile_slots.acquire(False)
    with pytest.raises(ValidationError):
      owner.map_tile(0, 0, 0)
  finally:
    owner_module.TILE_SLOT_WAIT_S = wait
  assert not provider.calls
  assert owner.tile_budget.used == 0, "a tile that was never requested does not use up the allowance"


def test_busy_slots_wait_for_a_finishing_tile(tmp_path):
  import threading
  provider = Provider()
  owner = tile_owner(tmp_path, provider)
  from openpilot.starpilot.navigation import owner as owner_module
  for _ in range(owner_module.TILE_SLOTS):
    assert owner._tile_slots.acquire(False)
  threading.Timer(0.1, owner._tile_slots.release).start()
  assert owner.map_tile(2, 3, 1) == PNG, "a request queued behind a panned-away tile is served, not refused"


def test_fixed_provider_and_server_only_key(tmp_path):
  provider = Provider()
  assert tile_owner(tmp_path, provider).map_tile(2, 3, 1) == PNG
  url, arguments = provider.calls[0]
  assert url == 'https://api.mapbox.com/styles/v1/mapbox/light-v11/tiles/512/2/3/1.png'
  assert arguments['params'] == {'access_token': 'pk.fixture'}
  assert arguments['allow_redirects'] is False


def test_key_revoked_during_fetch_discards_bytes(tmp_path):
  provider = Provider()
  owner = tile_owner(tmp_path, provider)
  provider.mutate = lambda: setattr(owner, 'read', lambda: {'token': ''})
  with pytest.raises(ValidationError, match='key changed'):
    owner.map_tile(0, 0, 0)
  assert owner._tile_slots.acquire(False)


def test_oversize_response_releases_slot(tmp_path):
  owner = tile_owner(tmp_path, Provider(chunks=[b'x' * (2 * 1024 * 1024 + 1)]))
  with pytest.raises(ValidationError, match='request limit'):
    owner.map_tile(0, 0, 0)
  assert owner._tile_slots.acquire(False)


def test_cache_reuses_validated_tiles_and_expires(tmp_path, monkeypatch):
  now = [100.0]
  monkeypatch.setattr('openpilot.starpilot.navigation.owner.time.monotonic', lambda: now[0])
  provider = Provider()
  owner = tile_owner(tmp_path, provider)
  assert owner.map_tile(0, 0, 0) == PNG
  assert owner.map_tile(0, 0, 0) == PNG
  assert len(provider.calls) == 1
  from openpilot.starpilot.navigation.owner import TILE_CACHE_TTL
  now[0] += TILE_CACHE_TTL - 1
  assert owner.map_tile(0, 0, 0) == PNG
  assert len(provider.calls) == 1, "panning back within the cache lifetime reuses the tile"
  now[0] += 2
  assert owner.map_tile(0, 0, 0) == PNG
  assert len(provider.calls) == 2


def test_cache_hit_rechecks_key_and_changed_key_invalidates(tmp_path):
  provider = Provider()
  owner = tile_owner(tmp_path, provider)
  owner.map_tile(0, 0, 0)
  reads = iter(['pk.fixture', ''])
  owner.read = lambda: {'token': next(reads)}
  with pytest.raises(ValidationError, match='key changed'):
    owner.map_tile(0, 0, 0)
  owner.read = lambda: {'token': 'pk.new'}
  owner.map_tile(0, 0, 0)
  assert len(provider.calls) == 2
  assert provider.calls[-1][1]['params']['access_token'] == 'pk.new'


def test_cache_bounds_and_failed_responses_are_not_cached(tmp_path, monkeypatch):
  monkeypatch.setattr('openpilot.starpilot.navigation.owner.TILE_CACHE_BYTES', len(PNG) * 2)
  provider = Provider()
  owner = tile_owner(tmp_path, provider)
  for x in range(3):
    owner.map_tile(2, x, 0)
  assert owner._tile_bytes == len(PNG) * 2
  owner.map_tile(2, 0, 0)
  assert len(provider.calls) == 4
  provider.chunks = [b'not png']
  for _ in range(2):
    with pytest.raises(ValidationError, match='Invalid map tile'):
      owner.map_tile(2, 3, 0)
  assert len(provider.calls) == 6
  monkeypatch.setattr('openpilot.starpilot.navigation.owner.TILE_CACHE_ENTRIES', 1)
  provider.chunks = [PNG]
  owner.map_tile(2, 3, 0)
  assert len(owner._tiles) == 1


def test_provider_runs_without_cache_metadata_lock(tmp_path):
  provider = Provider()
  owner = tile_owner(tmp_path, provider)
  def during_request():
    assert owner._tile_lock.acquire(False)
    owner._tile_lock.release()
  provider.mutate = during_request
  owner.map_tile(0, 0, 0)


def test_authorized_key_change_clears_cache_even_when_key_restored(tmp_path):
  provider = Provider()
  owner = NavigationOwner(tmp_path, runtime_source=lambda: None, session=provider)
  owner.tile_cache_root = None  # the memory cache only; stored tiles outlive key changes on purpose
  saved = owner.configure({'token': 'pk.first'}, '0', True)
  owner.map_tile(0, 0, 0)
  saved = owner.configure({'token': 'pk.second'}, saved['revision'], True)
  assert not owner._tiles
  owner.configure({'token': 'pk.first'}, saved['revision'], True)
  owner.map_tile(0, 0, 0)
  assert len(provider.calls) == 2


def test_theme_tiles_have_separate_cache_entries(tmp_path):
  provider = Provider()
  owner = tile_owner(tmp_path, provider)
  for theme in ('light', 'dark', 'light', 'dark'):
    assert owner.map_tile(2, 3, 1, theme) == PNG
  assert len(provider.calls) == 2
  assert '/mapbox/light-v11/' in provider.calls[0][0]
  assert '/mapbox/dark-v11/' in provider.calls[1][0]
  with pytest.raises(ValidationError, match='Invalid map theme'):
    owner.map_tile(2, 3, 1, 'custom/style')
  assert len(provider.calls) == 2


def test_disk_cache_survives_restart_and_key_change(tmp_path):
  provider = Provider()
  assert tile_owner(tmp_path, provider, disk=True).map_tile(2, 3, 1, 'dark') == PNG
  assert (tmp_path / 'tile-cache' / 'dark-2-3-1.png').read_bytes() == PNG
  restarted = tile_owner(tmp_path, provider, token='pk.other', disk=True)
  assert restarted.map_tile(2, 3, 1, 'dark') == PNG
  assert len(provider.calls) == 1, "a restart or new key reuses the stored tile instead of billing another request"
  restarted.map_tile(2, 3, 1, 'light')
  assert len(provider.calls) == 2, "themes are stored separately"


def test_disk_cache_still_needs_a_key(tmp_path):
  provider = Provider()
  tile_owner(tmp_path, provider, disk=True).map_tile(0, 0, 0)
  with pytest.raises(ValidationError, match='Save a Mapbox key'):
    tile_owner(tmp_path, provider, token='', disk=True).map_tile(0, 0, 0)


def test_disk_cache_expires_and_ignores_corrupt_files(tmp_path):
  import os
  from openpilot.starpilot.navigation.owner import DISK_TILE_TTL
  provider = Provider()
  tile_owner(tmp_path, provider, disk=True).map_tile(0, 0, 0)
  path = tmp_path / 'tile-cache' / 'light-0-0-0.png'
  old = path.stat().st_mtime - DISK_TILE_TTL - 1
  os.utime(path, (old, old))
  tile_owner(tmp_path, provider, disk=True).map_tile(0, 0, 0)
  assert len(provider.calls) == 2
  assert path.stat().st_mtime > old, "the refetched tile replaces the expired one"
  path.write_bytes(b'truncated')
  assert tile_owner(tmp_path, provider, disk=True).map_tile(0, 0, 0) == PNG
  assert len(provider.calls) == 3
  assert path.read_bytes() == PNG


def test_disk_cache_prunes_oldest_past_the_cap(tmp_path, monkeypatch):
  import os
  monkeypatch.setattr('openpilot.starpilot.navigation.owner.DISK_TILE_BYTES', len(PNG) * 3)
  provider = Provider()
  owner = tile_owner(tmp_path, provider, disk=True)
  root = tmp_path / 'tile-cache'
  for x in range(3):
    owner.map_tile(2, x, 0)
    os.utime(root / f'light-2-{x}-0.png', (1000 + x, 1000 + x))
  assert len(list(root.glob('*.png'))) == 3
  owner.map_tile(2, 3, 0)
  names = sorted(path.name for path in root.glob('*.png'))
  assert 'light-2-0-0.png' not in names and 'light-2-3-0.png' in names
  assert owner._disk_bytes == sum(path.stat().st_size for path in root.glob('*.png')) <= len(PNG) * 3


def test_disk_cache_keeps_tiles_still_in_use(tmp_path, monkeypatch):
  import os
  import time
  monkeypatch.setattr('openpilot.starpilot.navigation.owner.DISK_TILE_BYTES', len(PNG) * 3)
  provider = Provider()
  owner = tile_owner(tmp_path, provider, disk=True)
  root = tmp_path / 'tile-cache'
  start = int(time.time()) - 1000  # noqa: TID251 - file age
  for x in range(3):
    owner.map_tile(2, x, 0)
    os.utime(root / f'light-2-{x}-0.png', (start + x, start + x))
  tile_owner(tmp_path, provider, disk=True).map_tile(2, 0, 0)
  assert (root / 'light-2-0-0.png').stat().st_mtime == start, "viewing a tile does not extend its lifetime"
  owner.map_tile(2, 3, 0)
  assert {path.name for path in root.glob('*.png')} == {'light-2-0-0.png', 'light-2-3-0.png'}


@pytest.mark.parametrize('chunks', [[PNG], [b'not png']])
def test_simultaneous_requests_share_one_download(tmp_path, chunks):
  import threading
  from concurrent.futures import ThreadPoolExecutor
  started, release = threading.Event(), threading.Event()

  def hold():
    started.set()
    assert release.wait(5)

  provider = Provider(mutate=hold, chunks=chunks)
  owner = tile_owner(tmp_path, provider)
  with ThreadPoolExecutor(4) as pool:
    first = pool.submit(owner.map_tile, 2, 3, 1)
    assert started.wait(5)
    waiting = [pool.submit(owner.map_tile, 2, 3, 1) for _ in range(3)]
    threading.Timer(0.2, release.set).start()
    for request in (first, *waiting):
      if chunks == [PNG]:
        assert request.result(5) == PNG
      else:
        with pytest.raises(ValidationError):
          request.result(5)
  assert len(provider.calls) == owner.tile_budget.used == 1
  assert not owner._tile_fetches


def test_disk_write_failure_still_serves_tile(tmp_path):
  provider = Provider()
  owner = tile_owner(tmp_path, provider, disk=True)
  owner.tile_cache_root = tmp_path / 'blocked'
  (tmp_path / 'blocked').write_text('a file, not a folder')
  assert owner.map_tile(0, 0, 0) == PNG


def test_tiles_stop_at_the_free_allowance_but_stored_tiles_still_serve(tmp_path):
  from openpilot.starpilot.navigation.mapbox_budget import BudgetExhausted
  provider = Provider()
  owner = tile_owner(tmp_path, provider, disk=True)
  owner.map_tile(0, 0, 0)
  owner.tile_budget.used = owner.tile_budget.limit
  with pytest.raises(BudgetExhausted, match='map views'):
    owner.map_tile(1, 0, 0)
  assert len(provider.calls) == 1, "a refused tile never reaches Mapbox"
  assert owner._tile_slots.acquire(False)
  owner._tile_slots.release()
  owner._tiles.clear()
  assert owner.map_tile(0, 0, 0) == PNG, "tiles already on disk cost nothing and keep drawing"
  assert len(provider.calls) == 1


def test_google_map_provider_serves_google_tiles_and_falls_back_to_mapbox(tmp_path, monkeypatch):
  google_png = PNG + b'-google'
  calls = []
  def fake_fetch_tile(api_key, z, x, y, theme='dark', *, http=None, root=None):
    calls.append((api_key, z, x, y, theme))
    if theme == 'dark':
      raise ValueError('quota reached')
    return google_png

  monkeypatch.setattr('openpilot.starpilot.navigation.google_tiles.fetch_tile', fake_fetch_tile)
  provider = Provider()
  owner = tile_owner(tmp_path, provider)
  owner.read = lambda: {'token': 'pk.fixture', 'googleKey': 'AIzaSyTestKey123456', 'mapProvider': 'google'}
  assert owner.map_tile(4, 2, 5, 'light', provider='google') == google_png
  assert calls == [('AIzaSyTestKey123456', 4, 2, 5, 'light')]
  assert not provider.calls
  assert owner.map_tile(4, 2, 5, 'light') == PNG, 'offline maps and unflagged requests always use Mapbox even when Google is selected'
  assert len(provider.calls) == 1
  assert owner.map_tile(4, 2, 5, 'dark', provider='google') == PNG
  assert len(provider.calls) == 2
  assert '/mapbox/dark-v11/tiles/512/4/2/5.png' in provider.calls[1][0]

