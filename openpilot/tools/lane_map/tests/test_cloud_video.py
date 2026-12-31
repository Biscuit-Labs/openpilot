import json
import os

import numpy as np
import pytest

from openpilot.tools.lane_map import paint
from openpilot.tools.lane_map.cloud import video

NAME = '0123456789abcdef_00000012--0123456789'
URL = 'https://api.konik.ai/connectdata/0123456789abcdef/00000012--0123456789'


class Session:
  def __init__(self, segments, status=200, host=URL):
    self.body = {'qlogs': [f'{host}/{n}/qlog.zst?sig=1' for n in range(segments)], 'qcameras': [f'{host}/{n}/qcamera.ts?sig=1' for n in range(segments)]}
    self.status_code, self.asked = status, []

  def get(self, url, **_):
    self.asked.append(url)
    return self

  def json(self):
    return self.body

  def raise_for_status(self):
    pass


@pytest.fixture
def drive(tmp_path, monkeypatch):
  path = tmp_path / NAME
  path.mkdir()
  t = np.arange(0.0, 300.0, 0.1)
  np.savez(path / 'lane_map_inputs.npz', cs_t=t, cs_v=np.full(len(t), 10.0), cs_yaw_rate=np.zeros(len(t)), mv_t=t,
           mv_lanes=np.tile(np.array([-5.4, -1.8, 1.8, 5.4])[None, :, None], (len(t), 1, 3)), mv_lane_probs=np.tile([0.1, 0.9, 0.9, 0.1], (len(t), 1)))
  monkeypatch.setattr(video, '_download', lambda s, url, dest: open(dest, 'w').close())
  inp = paint.Inputs(t, t * 10, t * 10, t * 0, t * 0, {}, {})

  def read_drive(logs, videos, motion, workers, lines, pitch):
    looks = None if lines is None else paint.Looks(lines.t[::4], np.repeat(lines.y[::4, :, None], len(paint.LOOK), 2), np.zeros(len(lines.t[::4])))
    return [paint.Arrow(500.0, -3.0, 'left', 0.9)], inp, looks
  monkeypatch.setattr(paint, 'read_drive', read_drive)
  return str(path)


def test_a_drive_is_read_once(drive):
  assert video.due(drive, 1e9) and video.read(Session(5), drive, 1e9, 1)
  with np.load(os.path.join(drive, 'paint.npz')) as z:
    assert z['t'] == pytest.approx([50.0]) and list(z['kind']) == ['left']
    # what its lane lines look like, where the model saw them
    assert len(z['line_t']) == len(z['line_road']) == 750 and np.isfinite(z['line_look'][:, :, 0]).all(axis=0).tolist() == [False, True, True, False]
  assert not video.due(drive, 2e9)


def test_a_drive_read_before_lines_were_is_read_again(drive):
  video.read(Session(5), drive, 1e9, 1)
  with open(os.path.join(drive, 'paint.json')) as f:
    state = json.load(f)
  with open(os.path.join(drive, 'paint.json'), 'w') as f:
    json.dump({**state, 'version': 1}, f)
  assert video.due(drive, 2e9)


def test_more_of_the_drive_makes_it_due_again(drive):
  video.read(Session(5), drive, 1e9, 1)
  t = np.arange(0.0, 600.0, 0.1)
  np.savez(os.path.join(drive, 'lane_map_inputs.npz'), cs_t=t, cs_v=t, cs_yaw_rate=t)
  assert video.due(drive, 1e9 + 1)


def test_an_unfinished_upload_is_waited_for_and_then_taken_as_it_is(drive):
  assert not video.read(Session(2), drive, 1e9, 1) and not os.path.exists(os.path.join(drive, 'paint.npz'))
  assert not video.due(drive, 1e9 + 60) and video.due(drive, 1e9 + 7 * 3600)
  assert video.read(Session(2), drive, 1e9 + 15 * 86400, 1)


def test_a_private_route_is_given_up_in_the_end(drive):
  assert not video.read(Session(5, status=403), drive, 1e9, 1)
  assert not video.read(Session(5, status=403), drive, 1e9 + 15 * 86400, 1)
  assert not video.due(drive, 2e9)


def test_only_konik_is_downloaded_from():
  assert video.files(Session(3), NAME).keys() == {0, 1, 2}
  assert video.files(Session(3, host='https://konik.ai.example.com/x'), NAME) == {}


def test_a_failure_does_not_stop_the_build(drive, monkeypatch):
  def fail(*_):
    raise RuntimeError
  monkeypatch.setattr(video, 'read', fail)
  assert video.read_all([drive, '/not/a/route']) == 0


def test_what_is_noted_can_be_broken(drive):
  with open(os.path.join(drive, 'paint.json'), 'w') as f:
    f.write(json.dumps([1]))
  assert video.due(drive, 1e9)
