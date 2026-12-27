import math
from types import SimpleNamespace

import numpy as np
import pytest

from openpilot.cereal import custom, log
from openpilot.starpilot.lane_map import turn_speed as ts, turns
from openpilot.starpilot.lane_map.localize import VERSION
from openpilot.starpilot.lane_map.turns import AHEAD, TurnState

R = 10.0
NOW = 10_000_000_000


def turn(way=1, start=15.0, **kw) -> TurnState:
  """way 1 is a right turn."""
  on = (AHEAD >= start) & (AHEAD <= start + 15)
  args = {'offset': 0.0, 'sigma': 0.3, 'spread': 0.3, **kw}
  return TurnState(-way * 1.5, args.pop('offset'), 0.0, start, start + 15, args.pop('sigma'), args.pop('spread'), 2, 2,
                   curvature=np.where(on, -way / R, 0.0), **args)


class SM(dict):
  def __init__(self, turns_, right=True, left=False, gas=False, brake=False, v=8.0, age_ns=50_000_000, valid=True, change=log.LaneChangeState.off):
    state = custom.StarPilotLaneMapState.new_message(version=VERSION)
    for b, t in zip(state.init('turns', len(turns_)), turns_, strict=True):
      turns.fill(b, t)
    super().__init__({ts.SERVICE: state, 'modelV2': SimpleNamespace(meta=SimpleNamespace(laneChangeState=change)),
                      'carState': SimpleNamespace(leftBlinker=left, rightBlinker=right, gasPressed=gas, brakePressed=brake, vEgo=v)})
    self.valid, self.logMonoTime = {ts.SERVICE: valid}, {ts.SERVICE: NOW - age_ns}


def ask(sm, owner=None, cruise=20.0):
  owner = owner or ts.TurnSpeed()
  owner.enabled = True
  return owner.ceiling(sm, NOW, cruise)


def test_it_brakes_down_to_what_the_turn_can_be_steered_at():
  slow = math.sqrt(ts.MAX_LAT * R)
  owner = ts.TurnSpeed()
  speeds = [ask(SM([turn(start=s)]), owner) for s in (20.0, 10.0, 0.0)]
  assert speeds[2] == pytest.approx(slow, rel=0.02)
  assert speeds == sorted(speeds, reverse=True)
  assert (speeds[0] ** 2 - speeds[1] ** 2) / 20.0 == pytest.approx(ts.DECEL, rel=0.15)


@pytest.mark.parametrize('kw', [{'right': False}, {'right': False, 'left': True}, {'left': True}, {'gas': True}, {'brake': True}, {'age_ns': 400_000_000},
                                {'age_ns': -1}, {'valid': False}, {'change': log.LaneChangeState.laneChangeStarting}])
def test_when_it_leaves_the_speed_alone(kw):
  assert ask(SM([turn()], **kw)) is None


@pytest.mark.parametrize('kw', [{'spread': 1.5}, {'offset': 2.1}])
def test_a_turn_not_known_well_is_not_slowed_for(kw):
  assert ask(SM([turn(**kw)])) is None


def test_it_never_raises_the_set_speed():
  assert ask(SM([turn()]), cruise=4.0) is None


def test_off_by_default_and_without_the_service():
  assert ts.TurnSpeed().ceiling(SM([turn()]), NOW, 20.0) is None
  assert ask({}) is None


def test_the_pedal_ends_it_for_that_turn_only():
  owner = ts.TurnSpeed()
  assert ask(SM([turn()]), owner) is not None
  assert ask(SM([turn()], gas=True), owner) is None
  assert ask(SM([turn(start=5.0)]), owner) is None      # still that turn
  assert ask(SM([]), owner) is None
  assert ask(SM([turn(start=2.0)]), owner) is None      # lost for a moment, and still that turn
  owner.enabled = True
  assert owner.ceiling(SM([]), NOW + 6_000_000_000, 20.0) is None      # behind it
  assert ask(SM([turn()]), owner) is not None


def test_a_junction_crossed_with_the_blinker_on_is_not_a_turn():
  assert ask(SM([turn(start=-5.0)], v=13.0)) is None     # first seen in the middle of it
  assert ask(SM([turn(start=5.0)], v=14.0)) is None      # and one it could never make


def test_an_approached_turn_survives_the_match_being_lost():
  owner = ts.TurnSpeed()
  assert ask(SM([turn()]), owner) is not None
  assert ask(SM([]), owner) is None
  assert ask(SM([turn(start=-3.0)]), owner) is not None


def test_a_left_turn_goes_by_the_left_blinker():
  assert ask(SM([turn(-1)], right=False, left=True)) is not None


@pytest.mark.parametrize('mapped, route, cap', [(None, None, None), (10.0, None, 10.0), (10.0, 8.0, 8.0), (8.0, 10.0, 8.0)])
def test_the_planner_slows_for_it_as_for_a_navigation_turn(mapped, route, cap):
  from unittest.mock import patch
  from opendbc.car.hyundai.interface import CarInterface
  from opendbc.car.hyundai.values import CAR
  from openpilot.selfdrive.controls.lib import longitudinal_planner as module
  from openpilot.starpilot.longitudinal.tests.test_conditional_handoff import DRIVE, NOW as FRAME_NOW, Frame
  cp = CarInterface.get_non_essential_params(CAR.HYUNDAI_IONIQ_6)
  cp.openpilotLongitudinalControl = True
  planner = module.LongitudinalPlanner(cp, init_v=20.0)
  assert not planner.map_turn_speed.enabled
  for tick in range(30):
    frame, now = Frame(), FRAME_NOW + tick * 50_000_000
    frame['carState'].vEgo, frame['carState'].gearShifter = 20.0, 'drive'
    frame.logMonoTime = dict.fromkeys(frame, now)
    with patch.object(module, 'navigation_ceiling', return_value=route), patch.object(planner.map_turn_speed, 'ceiling', return_value=mapped), \
         patch.object(module, 'get_cruise_accel', wraps=module.get_cruise_accel) as cruise:
      planner.update(frame, now_ns=now, drive_id=DRIVE, traffic_mode=False, global_braking_response='eco')
  assert cruise.call_args.kwargs['base_brake_floor'] == pytest.approx(-0.6 if cap is None else -1.0)
  if cap is not None:
    assert -1.0 - 1e-6 <= planner.a_cruise < -0.5
