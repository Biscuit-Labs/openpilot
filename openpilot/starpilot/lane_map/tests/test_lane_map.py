import io
import gzip
import json
import math
import os

import numpy as np
import pytest

from openpilot.starpilot.lane_map import store
from openpilot.starpilot.lane_map.extract import MV_X, arrays, concat, pack, unpack
from openpilot.starpilot.lane_map.geometry import GPS_POS_LAG, enu_to_latlon, latlon_to_enu, polylines, smooth, split_runs
from openpilot.starpilot.lane_map.preview import GPS_LAG, NotPlaceable, place, preview

LAT0, LON0 = 41.5, -81.4


def synthetic(heading_deg=30.0, speed=20.0, seconds=60.0, t0=1000.0, gps_noise=2.0, lane_offsets=(-5.4, -1.8, 1.8, 5.4),
              yaw_bias_dps=0.0, gps_lag=0.0):
  """A straight drive at constant speed, with GPS noise and lane lines at fixed offsets from the car. The yaw rate
  reads yaw_bias_dps on the straight road, and each GPS fix is logged gps_lag seconds after the position it gives."""
  rng = np.random.default_rng(0)
  psi = math.radians(heading_deg)
  yaw = math.radians(yaw_bias_dps)
  cs = [(t, speed, speed, 0.0, yaw, 0.0, 0, 0, 0, 1, 0) for t in t0 + np.arange(0, seconds, 0.01)]
  gps = []
  for t in t0 + np.arange(0, seconds, 1.0):
    d = speed * (t - t0 - gps_lag)
    e, n = d * math.cos(psi) + rng.normal(0, gps_noise), d * math.sin(psi) + rng.normal(0, gps_noise)
    lat, lon = enu_to_latlon(e, n, LAT0, LON0)
    lat, lon = float(lat), float(lon)
    gps.append((t, lat, lon, 200.0, speed, (90.0 - heading_deg) % 360, 2.5, 1.0, 1.7e9 + t, 0))
  dm = [(t, 0, 0, 0, 0.01, 0.01, 0) for t in t0 + np.arange(0, seconds, 0.05)]
  mv = []
  for t in t0 + np.arange(0, seconds, 0.05):
    row = [t, t]
    for off in lane_offsets:
      row += [off] * 4
    row += [-7.0] * 4 + [7.0] * 4
    row += [0.9] * 4 + [0.1] * 4 + [0.2] * 2
    mv.append(row)
  return arrays(cs, gps, dm, mv)


def test_pack_round_trip_within_half_a_step():
  d = synthetic()
  d['mv_lanes'][5, 0, 3] = np.nan
  buf = io.BytesIO()
  np.savez_compressed(buf, **pack(d))
  buf.seek(0)
  with np.load(buf) as z:
    u = unpack(z)
  assert set(u) == set(d)
  assert np.isnan(u['mv_lanes'][5, 0, 3])
  for k in d:
    a, b = np.asarray(d[k], float), u[k]
    m = np.isfinite(a)
    assert np.array_equal(m, np.isfinite(b)), k
    assert np.max(np.abs(a[m] - b[m]), initial=0) <= 0.0051, k


def test_concat_orders_segments_by_time():
  a, b = synthetic(t0=1000.0, seconds=5), synthetic(t0=1005.0, seconds=5)
  d = concat([b, a])
  for prefix in ('cs', 'gps', 'dm', 'mv'):
    assert np.all(np.diff(d[f'{prefix}_t']) > 0), prefix
  assert len(d['cs_t']) == len(a['cs_t']) + len(b['cs_t'])
  assert d['mv_lanes'].shape[1:] == (4, 4)


def test_concat_takes_extracts_from_before_the_driver_was_recorded():
  old, new = synthetic(t0=1000.0, seconds=5), synthetic(t0=1005.0, seconds=5)
  for k in ('cs_lat_active', 'cs_steer_pressed'):
    del old[k]
  for parts in ([old, new], [new, old]):
    d = concat(parts)
    assert np.isnan(d['cs_lat_active'][:500]).all() and (d['cs_lat_active'][500:] == 1).all()


def test_preview_places_lines_at_their_offsets_despite_gps_noise():
  p = preview(synthetic(), 'seg')
  kinds = {(f['k'], f['i']) for f in p['features']}
  assert {('path', 0), ('line', 1), ('line', 2), ('edge', 0), ('edge', 1)} <= kinds
  assert p['gps_rms_m'] < 5
  path = np.asarray(next(f['p'] for f in p['features'] if f['k'] == 'path'))
  right = np.asarray(next(f['p'] for f in p['features'] if f['k'] == 'line' and f['i'] == 2))
  pe, pn = latlon_to_enu(path[:, 0], path[:, 1], LAT0, LON0)
  re_, rn = latlon_to_enu(right[:, 0], right[:, 1], LAT0, LON0)
  # the right line is 1.8 m to the right of the path, everywhere along it: measured from the nearest point of the path
  # as placed (the fitted yaw bias may bend it by decimetres), across its local direction
  pts = np.c_[pe, pn]
  q = np.c_[re_, rn]
  i = np.clip(np.argmin(np.hypot(*(q[:, None] - pts[None]).transpose(2, 0, 1)), axis=1), 1, len(pts) - 2)
  u = pts[i + 1] - pts[i - 1]
  u /= np.hypot(*u.T)[:, None]
  side = np.einsum('ij,ij->i', q - pts[i], np.c_[u[:, 1], -u[:, 0]])
  assert np.allclose(side, 1.8, atol=0.12)  # coordinates are rounded to 1e-6 deg (~0.1 m)
  assert abs(np.median(side) - 1.8) < 0.03
  # one continuous line from its lookahead samples, not one piece per gap in the x=0 offsets
  assert sum(f['k'] == 'line' and f['i'] == 2 for f in p['features']) == 1
  assert 1.1 < p['km'] < 1.3


def test_preview_fits_yaw_bias_and_holds_the_gps_lag():
  # a biased yaw rate would bend the path by metres over a minute; a fitted lag would slide it along the road
  d = synthetic(yaw_bias_dps=0.05, gps_lag=GPS_POS_LAG, gps_noise=0.3)
  pose = place(d)
  assert abs(math.degrees(pose['yaw_bias']) - 0.05) <= 0.011
  ref_e, ref_n = latlon_to_enu(*pose['ref'][:1], *pose['ref'][1:], LAT0, LON0)
  xy = pose['xy'] + np.r_[ref_e, ref_n]
  psi = math.radians(30.0)
  along = xy @ np.array([math.cos(psi), math.sin(psi)]) - 20.0 * (d['mv_t'] - 1000.0)
  across = xy @ np.array([math.sin(psi), -math.cos(psi)])
  assert np.abs(across).max() < 0.5
  assert np.abs(along).max() < 0.5


def test_preview_needs_a_moving_gps():
  with pytest.raises(NotPlaceable):
    preview(synthetic(speed=0.5))


def test_lines_keep_their_place_through_a_lane_change():
  # straight road, lines every 3.6 m; the car moves one lane right over 100 m, so the model's line indices shift by
  # one. Fused, each line stays where it is on the road and stays one piece.
  n, v, x = 1200, 20.0, np.array(MV_X)
  t = np.arange(n) * 0.05
  s = v * t
  lat = np.clip((s - 500.0) / 100.0, 0, 1) * 3.6            # car's offset to the right of the first lane's center
  road = np.array([-5.4, -1.8, 1.8, 5.4, 9.0])                # lines, right of the first lane's center
  xy = np.c_[s, -lat]                                          # heading east; right is -y
  psi = np.zeros(n)
  rel = road[None, :] - lat[:, None]                           # offsets from the car, right-positive
  ego = np.argmax(rel > 0, axis=1)                             # index of the first line to the right
  idx = np.clip(ego[:, None] + np.array([-2, -1, 0, 1]), 0, len(road) - 1)
  lines = np.repeat(np.take_along_axis(rel, idx, 1)[:, :, None], len(x), 2)
  probs = np.full((n, 4), 0.9)
  stds = np.full((n, 4), 0.1)
  edges = np.repeat(np.c_[-7.2 - lat, 10.8 - lat][:, :, None], len(x), 2)
  f = polylines(xy, psi, s, np.ones(n, bool), x, lines, probs, stds, edges, np.full((n, 2), 0.2), lambda e, n_: (n_, e))
  lines_out = [np.asarray(p['p']) for p in f if p['k'] == 'line']
  ys = sorted(np.median(-p[:, 0]) for p in lines_out)          # back to "right of the first lane's center"
  for y in (-1.8, 1.8, 5.4):  # seen the whole way
    near = [p for p in lines_out if abs(np.median(-p[:, 0]) - y) < 0.3]
    assert len(near) == 1, (y, ys)
    assert np.abs(-near[0][:, 0] - y).max() < 0.1  # the synthetic car slides sideways without turning
    assert np.ptp(near[0][:, 1]) > 1000


def test_smooth_keeps_short_tracks_in_place():
  # tracks shorter than the kernel (11 bins) must be smoothed where they are, not shifted toward their start
  for n in (4, 7, 10, 30):
    bins = np.arange(n) + 100
    y = np.arange(n, dtype=float) * 0.15
    out = smooth(bins, np.ones(n), y)
    assert np.allclose(out[::-1] - y[::-1].mean(), -(out - y.mean()))  # a ramp stays symmetric about its middle
    assert abs(out.mean() - y.mean()) < 1e-9
  assert np.allclose(smooth(np.array([5, 6, 8, 9]), np.ones(4), np.full(4, 1.7)), 1.7)


def test_split_runs_breaks_at_gaps_and_nans():
  xy = np.c_[np.arange(10.0) * 4, np.zeros(10)]
  xy[4] = np.nan
  xy[7:] += 100
  runs = split_runs(xy)
  assert [len(r) for r in runs] == [4, 3]


def test_store_budgets_drop_uploaded_extracts_first(tmp_path, monkeypatch):
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path))
  monkeypatch.setattr(store, 'EXTRACT_BUDGET', 250)
  for n in range(4):
    store.write_atomic(store.path('extracts', f'0000000a--0123456789--{n}.npz'), b'x' * 100)
  store.mark_uploaded('0000000a--0123456789--2', 'https://a.workers.dev')
  store.mark_uploaded('0000000a--0123456789--0', 'https://b.workers.dev')  # another host's: not preferred
  store.enforce_budgets(store.uploaded('https://a.workers.dev'))
  left = sorted(store.names('extracts', '.npz'))
  assert left == ['0000000a--0123456789--1', '0000000a--0123456789--3']


def test_segment_names_are_validated():
  assert store.valid_segment('0000000a--0123456789--12')
  assert store.valid_segment('2026-12-07--10-00-00--0')
  assert not store.valid_segment('../etc--passwd--1')
  assert not store.valid_segment('0000000a--0123456789')


class FakeParams:
  def __init__(self, **values):
    self.values = values

  def get(self, key):
    return self.values.get(key)

  def get_bool(self, key):
    return bool(self.values.get(key))

  def put(self, key, value):
    self.values[key] = value


def test_daemon_plots_new_segments_then_idles(tmp_path, monkeypatch):
  from openpilot.starpilot.lane_map import daemon
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path / 'lane_map'))
  logs = tmp_path / 'realdata'
  for n in range(2):
    seg = logs / f'0000000a--0123456789--{n}'
    seg.mkdir(parents=True)
    (seg / 'rlog.zst').write_bytes(b'')
    os.utime(seg / 'rlog.zst', (1e9, 1e9))
    os.utime(seg, (1e9, 1e9))
  (logs / '0000000a--0123456789--2').mkdir()  # no rlog: ignored
  data = synthetic()
  monkeypatch.setattr(daemon, 'extract_events', lambda events: data)
  monkeypatch.setattr(daemon, 'read_events', lambda path: [])
  params = FakeParams(LaneMapEnabled=True, LaneMapUpload=False)
  d = daemon.LaneMapd(params=params, log_root=str(logs))
  assert d.step() and d.step()
  assert not d.step()
  assert store.names('preview', '.json') == {'0000000a--0123456789--0', '0000000a--0123456789--1'}
  assert params.values['LaneMapStatus']['plotted'] == 2
  assert params.values['LaneMapStatus']['state'] == 'idle'

  params.values['LaneMapEnabled'] = False
  (logs / '0000000a--0123456789--3').mkdir()
  (logs / '0000000a--0123456789--3' / 'rlog.zst').write_bytes(b'')
  os.utime(logs / '0000000a--0123456789--3' / 'rlog.zst', (1e9, 1e9))
  os.utime(logs / '0000000a--0123456789--3', (1e9, 1e9))
  assert not d.step()  # plotting off: nothing new


def test_daemon_redraws_old_previews_from_their_extracts(tmp_path, monkeypatch):
  from openpilot.starpilot.lane_map import daemon
  from openpilot.starpilot.lane_map.preview import VERSION
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path / 'lane_map'))
  old, gone, current = (f'0000000a--0123456789--{n}' for n in range(3))
  buf = io.BytesIO()
  np.savez_compressed(buf, **pack(synthetic()))
  store.write_atomic(store.path('extracts', old + '.npz'), buf.getvalue())
  store.write_atomic(store.path('preview', old + '.json'), b'{"v":1,"segment":"old","features":[]}')
  store.write_atomic(store.path('preview', gone + '.json'), b'{"v":1,"segment":"gone","features":[]}')  # no extract
  store.write_atomic(store.path('preview', current + '.json'), json.dumps({'v': VERSION, 'features': []}).encode())
  params = FakeParams(LaneMapEnabled=True, LaneMapUpload=False)
  d = daemon.LaneMapd(params=params, log_root=str(tmp_path / 'realdata'))
  assert d.step()
  assert not d.step()
  redrawn = store.read_preview(old)
  assert redrawn['v'] == VERSION and redrawn['features']
  assert store.read_preview(gone)['v'] == 1
  assert store.read_preview(current) == {'v': VERSION, 'features': []}
  assert params.values['LaneMapStatus']['replot_pending'] == 0


def test_daemon_waits_for_a_host_before_uploading(tmp_path, monkeypatch):
  from openpilot.starpilot.lane_map import cloud, daemon
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path))
  monkeypatch.setattr(cloud, 'DEFAULT_HOST', '')
  store.write_atomic(store.path('extracts', '0000000a--0123456789--0.npz'), b'PK..')
  params = FakeParams(LaneMapEnabled=False, LaneMapUpload=True, DongleId='0123456789abcdef')
  d = daemon.LaneMapd(params=params, log_root=str(tmp_path / 'none'))
  assert not d.step()
  assert params.values['LaneMapStatus']['upload_pending'] == 1
  assert params.values['LaneMapStatus']['host'] is None


def test_galaxy_source_summarizes_and_serves_segments(tmp_path, monkeypatch):
  from openpilot.starpilot.galaxy.lane_map_source import LaneMapSource
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path))
  p = preview(synthetic(), '0000000a--0123456789--0')
  store.write_atomic(store.path('preview', '0000000a--0123456789--0.json'), json.dumps(p).encode())
  q = preview(synthetic(), '0000000a--0123456789--1')
  store.write_atomic(store.path('preview', '0000000a--0123456789--1.json'), json.dumps(q).encode())
  here, other = 'http://192.168.2.250:8790', 'https://lane-map.x.workers.dev'
  store.mark_uploaded('0000000a--0123456789--0', here)
  store.mark_uploaded('0000000a--0123456789--0', other)
  store.mark_uploaded('0000000a--0123456789--1', other)
  # a map downloaded from the other host is not shown for this one
  store.write_atomic(store.path('map', 'index.json'), json.dumps({'host': other, 'version': 'v', 'tiles': ['832_-1630']}).encode())
  src = LaneMapSource(params_factory=lambda: FakeParams(LaneMapEnabled=True, LaneMapUpload=True, LaneMapUploadUrl=here))
  status = src.status()
  assert status['plotting'] and status['upload'] and status['aligned'] is None and status['host'] == here
  s, t = sorted(status['segments'], key=lambda e: e['segment'])
  assert s['route'] == '0000000a--0123456789' and s['uploaded'] and s['path'] and len(s['bbox']) == 4
  assert sorted(s['hosts']) == sorted([here, other])
  assert not t['uploaded'] and t['hosts'] == [other]
  store.write_atomic(store.path('map', 'index.json'), json.dumps({'host': here, 'version': 'v', 'tiles': ['832_-1630']}).encode())
  assert src.status()['aligned'] == {'host': here, 'version': 'v', 'tile_deg': None, 'tiles': ['832_-1630']}
  assert src.segment('0000000a--0123456789--0')['features']
  with pytest.raises(ValueError):
    src.segment('../../etc/passwd')
  with pytest.raises(ValueError):
    src.aligned_tile('../x')


def test_host_addresses_are_normalized_or_refused():
  from openpilot.starpilot.lane_map.cloud import normalize_host
  assert normalize_host(' https://lane-map.x.workers.dev/ ') == 'https://lane-map.x.workers.dev'
  assert normalize_host('https://lane-map.x.workers.dev/v1') == 'https://lane-map.x.workers.dev'
  assert normalize_host('') == ''
  assert normalize_host('http://127.0.0.1:8787') == 'http://127.0.0.1:8787'
  for lan in ('http://192.168.2.250:8790', 'http://10.0.0.5', 'http://172.16.4.1:80', 'http://172.31.255.255'):
    assert normalize_host(lan + '/') == lan
  for bad in ('http://lane-map.x.workers.dev', 'https://x.dev/path', 'https://user@x.dev', 'ftp://x', 'https://x.dev?a=1',
              'http://8.8.8.8', 'http://172.32.0.1', 'http://192.168.1.256', 'http://192.168.1.1.evil.com', 'http://10.0.0.1/x'):
    with pytest.raises(ValueError):
      normalize_host(bad)


def test_galaxy_reads_the_plotted_segments_once(tmp_path, monkeypatch):
  from openpilot.starpilot.galaxy import lane_map_source
  from openpilot.starpilot.galaxy.lane_map_source import LaneMapSource
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path))
  names = [f'0000000a--0123456789--{i}' for i in range(4)]
  body = json.dumps(preview(synthetic(), names[0])).encode()
  for n in names:
    store.write_atomic(store.path('preview', n + '.json'), body)
  read, real = [], store.read_preview
  monkeypatch.setattr(store, 'read_preview', lambda n: read.append(n) or real(n))
  monkeypatch.setattr(lane_map_source, 'SUMMARY_READ_S', -1.0)
  assert LaneMapSource()._summaries_now() == ([], False)      # out of time: the page asks again
  assert not (tmp_path / 'summaries.json').exists()
  monkeypatch.setattr(lane_map_source, 'SUMMARY_READ_S', 60.0)
  first, complete = LaneMapSource()._summaries_now()
  assert complete and len(first) == 4 and len(read) == 4
  again, complete = LaneMapSource()._summaries_now()          # after a restart: from the saved ones
  assert complete and again == first and len(read) == 4
  os.unlink(store.path('preview', names[0] + '.json'))        # one gone, one drawn again
  os.utime(store.path('preview', names[1] + '.json'), ns=(1, 1))
  now, _ = LaneMapSource()._summaries_now()
  assert len(now) == 3 and read[4:] == [names[1]]
  (tmp_path / 'summaries.json').write_text('{"version": 1, "summaries": {"x": 3}}')
  assert len(LaneMapSource()._summaries_now()[0]) == 3        # a broken file is not used


def test_galaxy_sends_what_it_draws_of_a_tile(tmp_path, monkeypatch):
  from openpilot.starpilot.galaxy.lane_map_source import LaneMapSource
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path))
  line, road = {'k': 'line', 'i': 1, 'p': [[41.6, -81.4], [41.7, -81.4]]}, {'k': 'road', 'p': [[41.6, -81.4]]}
  tile = store.path('map', 'tiles/832_-1629.json')
  store.write_atomic(tile, json.dumps({'features': [line, road]}).encode())
  src = LaneMapSource()
  got = src.aligned_view('832_-1629')
  assert json.loads(gzip.decompress(got)) == {'features': [line]}
  assert src.aligned_view('832_-1629') is got
  store.write_atomic(tile, json.dumps({'features': [road]}).encode())      # a new map
  assert json.loads(gzip.decompress(src.aligned_view('832_-1629'))) == {'features': []}
  store.write_atomic(tile, b'[]')
  for bad in ('832_-1629', '../x'):
    with pytest.raises(ValueError):
      src.aligned_view(bad)


def test_galaxy_saves_and_checks_the_host(tmp_path, monkeypatch):
  from openpilot.starpilot.lane_map import cloud
  from openpilot.starpilot.galaxy.lane_map_source import LaneMapSource
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path))
  monkeypatch.setattr(cloud, 'DEFAULT_HOST', '')
  checked = []
  monkeypatch.setattr(cloud, 'check_host', lambda base: checked.append(base) or (None if 'good' in base else 'down'))

  class Params(FakeParams):
    def remove(self, key):
      self.values.pop(key, None)

  params = Params()
  src = LaneMapSource(params_factory=lambda: params)
  r = src.set_host('https://good.workers.dev/')
  assert r == {'host': 'https://good.workers.dev', 'custom': True, 'reachable': True, 'problem': None}
  assert params.values['LaneMapUploadUrl'] == 'https://good.workers.dev'
  assert src.status()['custom_host'] and src.status()['host'] == 'https://good.workers.dev'
  assert src.set_host('https://bad.workers.dev')['problem'] == 'down'
  with pytest.raises(ValueError):
    src.set_host('https://good.workers.dev/some/path')
  assert params.values['LaneMapUploadUrl'] == 'https://bad.workers.dev'  # a refused address changes nothing
  r = src.set_host('')
  assert 'LaneMapUploadUrl' not in params.values and r['host'] is None and not r['reachable']
  assert checked == ['https://good.workers.dev', 'https://bad.workers.dev']


def test_daemon_retries_at_once_when_the_host_changes(tmp_path, monkeypatch):
  from openpilot.starpilot.lane_map import daemon
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path))
  params = FakeParams(LaneMapUpload=True, LaneMapUploadUrl='https://a.workers.dev')
  d = daemon.LaneMapd(params=params, log_root=str(tmp_path / 'none'), clock=lambda: 100.0)
  d.seen_host = 'https://a.workers.dev'
  d.upload_retry_at, d.upload_failures = 1000.0, 3
  assert not d.upload_one()   # still backing off from the old failures, nothing pending anyway
  assert d.upload_retry_at == 1000.0
  params.values['LaneMapUploadUrl'] = 'https://b.workers.dev'
  d.upload_one()
  assert (d.upload_retry_at, d.upload_failures, d.seen_host) == (0.0, 0, 'https://b.workers.dev')


def test_daemon_skips_parked_segments(tmp_path, monkeypatch):
  from openpilot.starpilot.lane_map import daemon
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path / 'lane_map'))
  logs = tmp_path / 'realdata'
  seg = logs / '0000000a--0123456789--0'
  seg.mkdir(parents=True)
  (seg / 'rlog.zst').write_bytes(b'')
  os.utime(seg / 'rlog.zst', (1e9, 1e9))
  os.utime(seg, (1e9, 1e9))
  monkeypatch.setattr(daemon, 'extract_events', lambda events: synthetic(speed=0.0))
  monkeypatch.setattr(daemon, 'read_events', lambda path: [])
  params = FakeParams(LaneMapEnabled=True, LaneMapUpload=False)
  d = daemon.LaneMapd(params=params, log_root=str(logs))
  assert d.step()
  assert not d.step()
  assert store.names('extracts', '.npz') == set() and store.names('preview', '.json') == set()
  with open(store.path('skipped', '0000000a--0123456789--0')) as f:
    assert f.read() == 'parked'


class FakeClient:
  def __init__(self, base):
    self.base, self.sent = base, []

  def upload(self, name, filename):
    self.sent.append(name)


def write_extract(name, data):
  buf = io.BytesIO()
  np.savez_compressed(buf, **pack(data))
  store.write_atomic(store.path('extracts', name + '.npz'), buf.getvalue())


def test_uploads_are_recorded_per_host(tmp_path, monkeypatch):
  from openpilot.starpilot.lane_map import daemon
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path))
  a, b = 'http://192.168.2.250:8790', 'https://lane-map.x.workers.dev'
  moving, parked_seg = '0000000a--0123456789--0', '0000000a--0123456789--1'
  write_extract(moving, synthetic())
  write_extract(parked_seg, synthetic(speed=0.0))   # kept before parked segments were skipped
  store.mark('uploaded', moving)                    # a marker from before they were per host
  params = FakeParams(LaneMapUpload=True, LaneMapUploadUrl=a)
  d = daemon.LaneMapd(params=params, log_root=str(tmp_path / 'none'))
  assert not os.path.exists(store.path('uploaded', moving))   # unknown host: offered to the current one again
  clients = {}
  monkeypatch.setattr(d, 'get_client', lambda: clients.setdefault(d.current_host(), FakeClient(d.current_host())))
  while d.upload_one():
    pass
  assert clients[a].sent == [moving]
  assert store.names('extracts', '.npz') == {moving}            # the parked one is dropped, not sent
  assert open(store.path('skipped', parked_seg)).read() == 'parked'
  assert store.uploaded(a) == {moving} and store.upload_hosts() == {moving: [a]}
  d.publish()
  assert params.values['LaneMapStatus']['uploaded'] == 1 and params.values['LaneMapStatus']['upload_pending'] == 0

  params.values['LaneMapUploadUrl'] = b                         # a new host is sent what the old one has
  d.publish()
  assert params.values['LaneMapStatus']['upload_pending'] == 1
  while d.upload_one():
    pass
  assert clients[b].sent == [moving]
  assert sorted(store.upload_hosts()[moving]) == sorted([a, b])


def test_map_belongs_to_its_host(tmp_path, monkeypatch):
  from openpilot.starpilot.lane_map import cloud, daemon
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path))
  a, b = 'http://192.168.2.250:8790', 'https://lane-map.x.workers.dev'

  def fake_client(base, index, tiles):
    c = cloud.Client.__new__(cloud.Client)
    c.base = base

    def get(url, limit):
      if url.endswith('/v1/map/index.json'):
        if index is None:
          raise FileNotFoundError(url)
        return json.dumps(index).encode()
      return tiles[url.rsplit('/', 1)[1][:-5]]
    c._get = get
    return c

  area = [41.55, -81.55, 41.65, -81.45]
  index = {'version': '1', 'tile_deg': 0.05, 'tiles': {'831_-1631': {}}}
  assert fake_client(a, index, {'831_-1631': b'{"features":[]}'}).sync_map(area) == 1
  assert store.map_host() == a and os.listdir(store.path('map', 'tiles')) == ['831_-1631.json']

  # another host with the same version string still replaces the tiles
  assert fake_client(b, index, {'831_-1631': b'{"features":[1]}'}).sync_map(area) == 1
  assert store.map_host() == b
  assert open(os.path.join(store.path('map', 'tiles'), '831_-1631.json')).read() == '{"features":[1]}'

  # a host with no map leaves none
  assert fake_client(b, None, {}).sync_map(area) == 0
  assert store.map_host() is None and not os.path.exists(store.path('map', 'index.json'))
  assert os.listdir(store.path('map', 'tiles')) == []

  # switching hosts in Galaxy drops the old host's map at once
  fake_client(a, index, {'831_-1631': b'{"features":[]}'}).sync_map(area)
  params = FakeParams(LaneMapUpload=True, LaneMapUploadUrl=a)
  d = daemon.LaneMapd(params=params, log_root=str(tmp_path / 'none'))
  d.current_host()
  assert store.map_host() == a
  params.values['LaneMapUploadUrl'] = b
  d.current_host()
  assert store.map_host() is None and os.listdir(store.path('map', 'tiles')) == []


def test_pack_preserves_int64_gps_with_nan():
  d = synthetic(seconds=5.0)
  d['gps_lat'][1] = np.nan
  d['gps_unix'][2] = np.nan
  buf = io.BytesIO()
  np.savez_compressed(buf, **pack(d))
  buf.seek(0)
  with np.load(buf) as z:
    assert z['gps_lat@q'].dtype == np.int64
    u = unpack(z)
  assert np.isnan(u['gps_lat'][1]) and np.isnan(u['gps_unix'][2])
  assert abs(u['gps_lat'][0] - d['gps_lat'][0]) < 1e-7
  assert abs(u['gps_unix'][0] - d['gps_unix'][0]) < 0.01


def test_evicted_segments_are_not_replotted(tmp_path, monkeypatch):
  from openpilot.starpilot.lane_map import daemon
  monkeypatch.setenv('LANE_MAP_ROOT', str(tmp_path / 'lane_map'))
  monkeypatch.setattr(store, 'PREVIEW_BUDGET', 10)
  logs = tmp_path / 'realdata'
  seg = logs / '0000000a--0123456789--0'
  seg.mkdir(parents=True)
  (seg / 'rlog.zst').write_bytes(b'')
  os.utime(seg / 'rlog.zst', (1e9, 1e9))
  monkeypatch.setattr(daemon, 'extract_events', lambda events: synthetic())
  monkeypatch.setattr(daemon, 'read_events', lambda path: [])
  d = daemon.LaneMapd(params=FakeParams(LaneMapEnabled=True, LaneMapUpload=False), log_root=str(logs))
  assert d.step()
  assert not d.step()
  assert '0000000a--0123456789--0' in store.evicted()
  assert not d.step()  # must NOT re-plot the evicted segment
