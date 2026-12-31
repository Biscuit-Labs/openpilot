import numpy as np
import pytest

from openpilot.tools.lane_map import paint
from openpilot.tools.lane_map.paint import Arrow, KINDS, RES, find_arrows, rotation, templates, turn_lanes


def road(marks, rows=1500):
  """Dark, slightly uneven road with a line on each side, and arrows (row, column, kind) painted on it."""
  img = np.random.default_rng(0).normal(60.0, 2.0, (rows, int(2 * paint.HALF / RES)))
  img[:, [90, 134]] = 160.0
  shapes = templates(np.load(paint.ARROW_FILE).astype(float))
  for i, j, kind in marks:
    t = shapes[kind]
    img[i - 22:i + 23, j - 13:j + 14] += 80.0 * t / t.max()
  return np.repeat(img[..., None], 3, axis=2)


@pytest.mark.parametrize('kind', KINDS)
def test_an_arrow_is_found_where_it_is_and_which_way_it_points(kind):
  got = find_arrows(road([(700, 112, kind)]))
  assert [a.kind for a in got] == [kind]
  assert got[0].s == pytest.approx(700.5 * RES, abs=0.2) and got[0].y == pytest.approx(112.5 * RES - paint.HALF, abs=0.2)


def test_lines_alone_are_not_arrows():
  assert find_arrows(road([])) == []


def test_the_road_in_pieces_is_the_whole_road(monkeypatch):
  whole = road([(400, 112, 'left'), (1000, 150, 'right'), (1390, 112, 'left')], rows=3000).astype(np.float32)
  half = np.full(whole.shape[:2], 0.5, np.float32)
  far = int(paint.FAR / RES)
  parts = {0: (0, 1000 + far), 1: (1000, 1000 + far), 2: (2000, 1000)}           # each seen FAR past where the next begins
  monkeypatch.setattr(paint, 'segment_strip', lambda job: (parts[job[2]][0], whole[slice(parts[job[2]][0], sum(parts[job[2]]))] * 0.5,
                                                          half[:len(whole[slice(parts[job[2]][0], sum(parts[job[2]]))])]))

  class Pool:
    map = staticmethod(map)
  got = [a for s, e, first, color in paint.strips([f'qcamera_{n}.ts' for n in (2, 0, 1)], None, Pool) for a in find_arrows(color, first, (s, e))]
  assert [(a.kind, round(a.s / RES)) for a in got] == [(a.kind, round(a.s / RES)) for a in find_arrows(whole)] and len(got) == 3


@pytest.mark.parametrize('kind', KINDS)
def test_an_arrow_that_points_straight_on_too_is_told_apart(kind):
  img = road([])
  t = np.load(paint.THROUGH_FILE).astype(float)
  t = t[:, ::-1] if kind.endswith('right') else t
  if kind.startswith('oncoming'):
    img[700 - 52:700 + 23, 112 - 13:112 + 14] += (80.0 * t[::-1, ::-1] / t.max())[..., None]
  else:
    img[700 - 22:700 + 53, 112 - 13:112 + 14] += (80.0 * t / t.max())[..., None]
  assert [(a.kind, a.through) for a in find_arrows(img)] == [(kind, True)]
  assert not find_arrows(road([(700, 112, kind)]))[0].through


def lane(*marks, y=-3.2):
  return turn_lanes([Arrow(s, y, kind, 0.9) for s, kind in marks])


def test_arrows_in_a_row_are_one_lane():
  got = lane((10, 'left'), (30, 'left'), (55, 'left'))
  assert [(v.kind, v.s0, v.s1, v.arrows) for v in got] == [('left', 10, 55, 3)]
  assert len(lane((10, 'left'), (200, 'left'))) == 2


def test_left_arrows_both_ways_are_a_center_lane_and_two_pockets_are_not():
  assert [v.kind for v in lane((10, 'left'), (16, 'oncoming left'), (70, 'left'), (76, 'oncoming left'))] == ['center']
  assert [v.kind for v in lane((10, 'left'), (30, 'left'), (75, 'oncoming left'), (95, 'oncoming left'))] == ['left', 'oncoming left']


def test_lanes_side_by_side_stay_apart():
  got = turn_lanes([Arrow(10, -3.2, 'left', 0.9), Arrow(12, 3.2, 'right', 0.9), Arrow(11, -6.5, 'left', 0.9)])
  assert sorted((v.kind, v.y) for v in got) == [('left', -6.5), ('left', -3.2), ('right', 3.2)]


def lined_road(rows=3000):
  """Two lines the car drifts between: solid yellow left, dashed white right. (the road, where the model has its four lines by row)."""
  img = np.random.default_rng(0).normal(60.0, 2.0, (rows, int(2 * paint.HALF / RES), 3))
  s = np.arange(rows) * RES
  y = np.stack([np.full(rows, np.nan), -1.8 + 0.3 * np.sin(s / 25), 1.8 + 0.3 * np.sin(s / 25), np.full(rows, np.nan)], axis=1)
  for j, color, on in ((1, (170, 140, 60), np.ones(rows, bool)), (2, (160, 160, 160), s % paint.DASH < 3.05)):
    col = ((y[:, j] + paint.HALF) / RES).astype(int)
    for k in (0, 1):
      img[np.flatnonzero(on), col[on] + k] = np.array(color) * np.random.default_rng(k).normal(1.0, 0.08, (on.sum(), 1))        # worn a little
  return img, y


def test_a_lines_paint_is_read_along_it():
  img, y = lined_road()
  look = paint.line_looks(img, y, np.arange(300, 2700, 50))
  assert np.isnan(look[:, [0, 3]]).all()                             # lines the model does not see
  contrast, share, rhythm, color = np.moveaxis(look[:, 1], -1, 0)
  assert (contrast > 1.0).all() and (share > 0.95).all() and (np.abs(rhythm) < 0.3).all() and (color > 2.0).all()
  contrast, share, rhythm, color = np.moveaxis(look[:, 2], -1, 0)
  assert (contrast > 1.0).all() and (np.abs(share - 0.25) < 0.05).all() and (rhythm > 1.0).all() and (np.abs(color - 1.0) < 0.1).all()


def test_where_the_model_has_no_line_nothing_is_read(monkeypatch):
  img, y = lined_road()
  t = np.arange(len(img)) * RES / 10.0                               # 10 m/s
  monkeypatch.setattr(paint, 'inputs', lambda *_: paint.Inputs(t, t * 10, t * 10, t * 0, t * 0, {}, {}))
  monkeypatch.setattr(paint, 'strips', lambda *_: iter([(0, 1500, 0, img[:1620]), (1500, 3000, 1380, img[1380:])]))
  frames = np.flatnonzero((t < 9.0) | (t > 15.0))[::6]               # it had no frames for a while
  _, _, looks = paint.read_drive([], [], workers=1, lines=paint.Lines(t[frames], y[frames]))
  assert looks is not None
  assert np.diff(looks.t) == pytest.approx(paint.LOOK_STEP / 10.0) and len(looks.t) == 60 and np.median(looks.road) == pytest.approx(60.0, abs=2.0)
  read = np.isfinite(looks.look[:, 1, 0])
  assert not read[(looks.t > 8.5) & (looks.t < 15.5)].any()
  assert read[(looks.t > 2.0) & (looks.t < 7.5)].all() and read[(looks.t > 16.5) & (looks.t < 22.0)].all()
  assert paint.read_drive([], [], workers=1)[2] is None


def test_a_camera_pitched_down_sees_the_horizon_higher():
  ahead = rotation(np.array([0.0, 0.05, 0.0])) @ np.array([1.0, 0.0, 0.0])
  assert ahead[2] < 0.0 and rotation(np.zeros(3)) == pytest.approx(np.eye(3))


def pocket(opens=100.0, arrow=130.0, length=200.0, color=(200, 200, 200), before=True):
  """Road with a left-turn lane's arrow 3 m left of the car and the line on its right: dashed up to where it opens if before, then solid."""
  img = np.random.default_rng(1).normal(60, 2, (round(length / RES), 2 * round(paint.HALF / RES), 3)).astype(np.float32)
  s = (np.arange(len(img)) + 0.5) * RES
  on = (s > opens) | (before & ((s + 4) % 12 < 3))
  c = round((-1.3 + paint.HALF) / RES)
  img[on, c - 1:c + 1] = color
  t = np.load(paint.ARROW_FILE)
  i, j = round(arrow / RES) - t.shape[0] // 2, round((-3.0 + paint.HALF) / RES) - t.shape[1] // 2
  img[i:i + t.shape[0], j:j + t.shape[1]][t > 0.5 * t.max()] = 200
  return img


@pytest.mark.parametrize('kind', KINDS)
def test_a_turn_lane_opens_where_its_solid_line_begins(kind):
  img, i, j = pocket(), round(130 / RES), round((-3.0 + paint.HALF) / RES)
  if kind.endswith('right'):
    img, j = img[:, ::-1], img.shape[1] - 1 - j
  if kind.startswith('oncoming'):
    img, i, j = img[::-1, ::-1], len(img) - 1 - i, img.shape[1] - 1 - j
  got = paint.opening(img, i, j, kind)
  assert got is not None and abs(np.ptp(got[:, 0]) * RES - 30.0) < 1.5
  assert np.abs(got[:, 1] - j).max() * RES < 0.3 and abs(got[-1, 0] - i) < 2


def test_no_opening_without_a_white_line_that_begins():
  i, j = round(130 / RES), round((-3.0 + paint.HALF) / RES)
  assert paint.opening(pocket(color=(220, 180, 60)), i, j, 'left') is None           # a center lane's
  assert paint.opening(pocket(opens=500.0), i, j, 'left') is None                    # dashed all along
  assert paint.opening(pocket(opens=0.0), i, j, 'left') is None                      # out of reach
  assert paint.opening(pocket(opens=500.0, before=False), i, j, 'left') is None      # none


@pytest.mark.parametrize('cut', [1000, 1400, 1700])
def test_an_opening_is_found_across_pieces_of_road_and_saved(monkeypatch, tmp_path, cut):
  img = pocket()
  t = np.arange(len(img)) * RES / 10.0
  monkeypatch.setattr(paint, 'inputs', lambda *_: paint.Inputs(t, t * 10, t * 10, t * 0, t * 0, {}, {}))
  monkeypatch.setattr(paint, 'strips', lambda *_: iter([(0, cut, 0, img[:cut + 120]), (cut, len(img), cut - 120, img[cut - 120:])]))
  arrows, inp, _ = paint.read_drive([], [], workers=1)
  (a,) = [a for a in arrows if a.opens is not None]
  assert abs(a.opens[0, 0] - 100.0) < 1.5 and abs(a.opens[-1, 0] - a.s) < 0.2 and abs(a.opens[-1, 1] - a.y) < 0.3
  paint.save(str(tmp_path / 'paint.npz'), arrows, inp, 1)
  with np.load(tmp_path / 'paint.npz') as z:
    assert z['opens'].shape == (len(arrows), paint.OPEN_POINTS, 2) and np.nanmin(z['opens'][..., 0]) == pytest.approx(10.0, abs=0.15)


def test_only_the_quick_part_of_the_pitch_is_used():
  t = np.arange(0.0, 60.0, 0.05)
  hill, bump = 0.04 * np.sin(2 * np.pi * t / 40.0) - 0.1, 0.01 * np.sin(2 * np.pi * 1.5 * t)
  got = paint.bump_pitch(np.c_[t, hill + bump], t)
  inside = (t > 1.0) & (t < 59.0)
  assert got[inside] == pytest.approx(bump[inside], abs=0.0015)
  assert not got[t < 0.7].any()                                                    # its average is of one side only
  assert not paint.bump_pitch(None, t).any() and not paint.bump_pitch(np.zeros((0, 2)), t).any()
  assert not paint.bump_pitch(np.c_[t, hill + bump][::5], t).any()                 # a qlog's: too few to see a bump
  spike = np.where(np.abs(t - 30.0) < 0.06, 1.0, 0.0)
  assert np.abs(paint.bump_pitch(np.c_[t, spike], t)).max() <= paint.PITCH_MAX


def test_no_pitch_is_used_in_a_gap():
  t = np.arange(0.0, 60.0, 0.05)
  p = np.c_[t, 0.01 * np.sin(2 * np.pi * 1.5 * t)]
  p[600:640, 1] = np.nan
  got = paint.bump_pitch(p, t)
  assert np.abs(got[300:500]).max() > 0.008 and not got[603:637].any()


def test_a_bumpy_road_comes_out_sharp(monkeypatch):
  """A road with a line across it every 6 m, filmed by a camera that nods: laid down with its pitch the lines are where they are."""
  w, h, height, cal_pitch = 526, 330, 1.3, 0.03
  t = np.arange(0.0, 8.0, 0.01)
  eof = np.arange(0.0, 8.0, 0.05)
  nod = 0.012 * np.sin(2 * np.pi * 1.3 * eof)
  focal = paint.FOCAL * w
  frames = []
  for i, at in enumerate(eof):
    # the calibration's pitch is how far down the camera looks. Nose up, the road is seen further down in the image
    below = np.arctan((np.arange(h) + 0.5 - h / 2) / focal) + cal_pitch - nod[i]
    ahead = np.where(below > 0.01, height / np.tan(np.maximum(below, 0.01)), 1e6)
    row = np.where((at * 10.0 + ahead) % 6.0 < 0.5, 200, 60).astype(np.uint8)
    frames.append(np.repeat(np.repeat(row[:, None], w, axis=1)[..., None], 3, axis=2).tobytes())

  class Video:
    def __init__(self, *_, **__):
      self.stdout, self.left = self, iter(frames)

    def read(self, _):
      return next(self.left, b'')

    def kill(self):
      pass
  monkeypatch.setattr(paint, '_size', lambda _: (w, h))
  monkeypatch.setattr(paint.subprocess, 'Popen', Video)

  def error(pitch):
    inp = paint.Inputs(t, t * 10, t * 10, t * 0, t * 0, {0: eof}, {0: (np.array([0.0, cal_pitch, 0.0]), height)}, pitch)
    first, total, weight = paint.segment_strip(('', inp, 0))
    s = (np.arange(len(total)) + first + 0.5) * RES
    mid = paint._mean(total, weight)[:, total.shape[1] // 2, 0]
    use = (s > 25.0) & (s < 60.0)
    return np.abs(mid - np.where(s % 6.0 < 0.5, 200.0, 60.0))[use].mean()
  level, tilted, wrong = error(None), error(np.c_[eof, nod]), error(np.c_[eof, -nod])
  assert tilted < 0.5 * level < level < wrong
