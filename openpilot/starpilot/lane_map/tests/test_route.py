import math
from types import SimpleNamespace as NS

import numpy as np
import pytest

from openpilot.cereal import custom
from openpilot.starpilot.lane_map import live, turn_speed as ts, turns
from openpilot.starpilot.lane_map.geometry import enu_to_latlon
from openpilot.starpilot.lane_map.localize import VERSION, Localizer, MapIndex, Result
from openpilot.starpilot.lane_map.route import MapRoute, RouteTurn, guiding
from openpilot.starpilot.lane_map.tests.test_turns import ARC, IN, R, Known, at, right_turn
from openpilot.starpilot.lane_map.turns import TurnIndex, TurnPath, TurnState
from openpilot.starpilot.navigation.intent import approach_speed

REF = (40.0, -80.0)
NOW = 20_000_000_000
CORNER = np.array([0.0, IN + R])      # where the roads' lines cross; the turn's way out is IN + R north


def nav(points, revision='1', **kw):
  lat, lon = enu_to_latlon(*np.array(points, dtype=float).T, *REF)
  return NS(sessionId='s', revision=revision, route=[NS(latitude=a, longitude=b) for a, b in zip(lat, lon, strict=True)], **kw)


def route(points, paths, **kw):
  out = MapRoute()
  out.update(nav(points, **kw), MapIndex([], REF, turns=paths))
  return out


SOUTH, EAST, NORTH, WEST = [0, -300], [300, CORNER[1]], [0, 300], [-300, CORNER[1]]


@pytest.mark.parametrize('points, on', [([SOUTH, CORNER, EAST], True), ([SOUTH, NORTH], False), ([SOUTH, CORNER, WEST], False),
                                        ([EAST, CORNER, SOUTH], False), ([WEST, EAST], False),
                                        ([[5, -300], [5, CORNER[1] + 4], [300, CORNER[1] + 4]], True),       # the line is not the lane
                                        ([[0, -300], [0, CORNER[1] + 40], [300, CORNER[1] + 40]], False)])   # the next street
def test_the_turns_on_the_route(points, on):
  assert route(points, [right_turn()]).paths == ({0} if on else set())


def test_a_route_that_goes_round_and_turns_the_second_time():
  loop = [SOUTH, NORTH, [-300, 300], [-300, -100], [0, -100], CORNER, EAST]
  r = route(loop, [right_turn()])
  assert r.turns[0] == pytest.approx(600 + 300 + 400 + 300 + 100 + IN, abs=3)


def test_the_next_turn_is_seen_from_far_off():
  r = route([SOUTH, CORNER, EAST], [right_turn()])
  for north in (-150.0, -80.0, -10.0):
    turn = r.next(Known((3.0, north), math.pi / 2))
    assert turn.distance == pytest.approx(IN - north, abs=2)
    assert turn.speed == pytest.approx(math.sqrt(ts.MAX_LAT * R), rel=0.02) and turn.turned < 0
  assert r.next(Known((3.0, -250.0), math.pi / 2)) is None            # over 200 m
  assert r.next(Known((40.0, -80.0), math.pi / 2)) is None            # not on the route
  assert r.next(Known((3.0, -80.0), math.pi / 2, sigma=20.0)) is None
  assert r.next(Known((3.0, 100.0), math.pi / 2)) is None             # went straight on


def test_on_the_turn_the_live_match_gives_the_distance():
  path = right_turn()
  r = route([SOUTH, CORNER, EAST], [path])
  live_turns = r.index.turns.near(at(path, IN + 5))
  assert r.ahead(at(path, IN + 5), live_turns).distance == pytest.approx(-5, abs=0.1)


def test_the_route_is_only_read_again_when_it_changes():
  index = MapIndex([], REF, turns=[right_turn()])
  r = MapRoute()
  r.update(nav([SOUTH, CORNER, EAST]), index)
  first = r.turns
  r.update(nav([SOUTH, CORNER, EAST]), index)
  assert r.turns is first
  r.update(nav([SOUTH, CORNER, WEST]), index)
  assert not r.turns
  r.update(nav([SOUTH, CORNER, EAST]), index)
  r.update(None, index)
  assert not r.turns and r.next(at(right_turn(), 0)) is None


def two_exits():
  """One right turn, and another 1.5 m further that leaves 40 m on from it: both fit a car on the way in."""
  near = right_turn()
  far = TurnPath(near.xy + [0.3, 0.0], near.heading, near.curv, near.edges, near.core, near.turned, 9, 2, 0.2)
  return near, far


def test_the_route_decides_between_paths_that_overlap():
  near, far = two_exits()
  index = TurnIndex([near, far])
  place = at(near, IN - 8)
  assert index.near(place)[0].path == 0
  assert TurnIndex([near, far]).near(place, route=frozenset({1}))[0].path == 1
  assert TurnIndex([near, far]).near(place, route=frozenset())[0].path == 0


def test_a_new_route_does_not_change_the_path_in_mid_turn():
  near, far = two_exits()
  index = TurnIndex([near, far])
  assert index.near(at(near, IN - 8), route=frozenset({1}))[0].path == 1
  assert index.near(at(near, IN + 6), route=frozenset({1}))[0].path == 1
  assert index.near(at(near, IN + 8), route=frozenset({0}))[0].path == 1
  assert index.near(at(near, IN + 8), route=frozenset())[0].path == 1


def test_the_route_does_not_put_a_car_on_a_path_it_is_not_on():
  path = right_turn()
  assert TurnIndex([path]).near(at(path, IN, offset=3.0), route=frozenset({0})) == []


@pytest.mark.parametrize('kw', [{'status': 'routing'}, {'controlValid': False}, {'enabled': False},
                                {'frameMonoTime': NOW - 3_000_000_000}, {'version': 1}, {'route': []}])
def test_only_while_guiding(kw):
  good = {'version': 2, 'enabled': True, 'controlValid': True, 'status': 'guiding', 'frameMonoTime': NOW, 'route': [1, 2]}
  class SM(dict):
    seen = valid = {'starpilotNavigation': True}
  assert guiding(SM(starpilotNavigation=NS(navigation=NS(**good))), NOW) is not None
  assert guiding(SM(starpilotNavigation=NS(navigation=NS(**good | kw))), NOW) is None
  SM.seen = {'starpilotNavigation': False}
  assert guiding(SM(starpilotNavigation=NS(navigation=NS(**good))), NOW) is None


def test_the_message_carries_the_route_turn():
  def built(turn):
    return live.build_message(Result(), Localizer(), 1, 1, 'v', True, route_turn=turn).as_reader().starpilotLaneMapState
  assert built(None).routeTurnSpeed == 0.0
  state = built(RouteTurn(80.0, 5.0, -1.5))
  assert (state.routeTurnDistance, state.routeTurnSpeed, state.routeTurnAngle) == (80.0, 5.0, -1.5)


# --- the planner's side

def planner_sm(distance=80.0, speed=4.0, angle=-1.5, maneuver=None, live_turns=(), v=12.0, left=False, right=False, gas=False,
               side='right', kind='turn', controlValid=True, now=NOW):
  state = custom.StarPilotLaneMapState.new_message(version=VERSION, modelMonoTime=now, routeTurnDistance=distance, routeTurnSpeed=speed, routeTurnAngle=angle)
  for b, t in zip(state.init('turns', len(live_turns)), live_turns, strict=True):
    turns.fill(b, t)
  step = NS(maneuverType=kind, maneuverModifier=side, distanceMeters=distance + 12 if maneuver is None else maneuver)
  later = NS(maneuverType='arrive', maneuverModifier='none', distanceMeters=900.0)
  start = 10_000_000_000
  guide = NS(version=2, enabled=True, controlValid=controlValid, status='guiding', sessionId='s', revision='1', frameMonoTime=now, startedMonoTime=start,
             locationMonoTime=now, instruction=step, nextManeuver=later)
  class SM(dict):
    pass
  sm = SM({ts.SERVICE: state, 'starpilotNavigation': NS(navigation=guide), 'deviceState': NS(started=True, startedMonoTime=start), 'carControl': NS(),
           'carState': NS(canValid=True, canTimeout=False, gearShifter='drive', vEgo=v, leftBlinker=left, rightBlinker=right,
                          gasPressed=gas, brakePressed=False),
           'modelV2': NS(meta=NS(laneChangeState=0))})
  sm.valid = sm.alive = sm.seen = dict.fromkeys(sm, True)
  sm.logMonoTime = dict.fromkeys(sm, now)
  return sm


def owner(route=True, enabled=False):
  out = ts.TurnSpeed()
  out.route, out.enabled = route, enabled
  return out


def test_it_slows_for_the_routes_turn_from_far_off_without_the_blinker():
  assert owner().ceiling(planner_sm(), NOW, 20.0) == pytest.approx(approach_speed(4.0, 80.0 - ts.ROUTE_SETTLE))
  assert owner().ceiling(planner_sm(), NOW, 20.0, slowdown_percent=100) < owner().ceiling(planner_sm(), NOW, 20.0)
  assert owner().ceiling(planner_sm(distance=3.0), NOW, 20.0, min_steer_speed=6.0) == pytest.approx(6.0)


@pytest.mark.parametrize('kw', [{'maneuver': 300.0}, {'maneuver': 20.0}, {'side': 'left'}, {'side': 'straight'}, {'kind': 'arrive'}, {'left': True},
                                {'gas': True},
                                {'speed': 0.0}, {'controlValid': False}, {'angle': math.nan}])
def test_what_is_not_slowed_for(kw):
  assert owner().ceiling(planner_sm(**kw), NOW, 20.0) is None


def test_the_setting_decides():
  assert owner(route=False).ceiling(planner_sm(), NOW, 20.0) is None
  assert owner(route=False, enabled=True).ceiling(planner_sm(right=True), NOW, 20.0) is None
  assert owner().ceiling(planner_sm(), NOW, 5.0) is None                  # and never faster than set


def live_turn(start, way=1):
  on = (turns.AHEAD >= start) & (turns.AHEAD <= start + ARC)
  return TurnState(-way * 1.5, 0.0, 0.0, start, start + ARC, 0.3, 0.3, 2, 2, curvature=np.where(on, -way / R, 0.0))


def test_it_goes_on_through_the_turn_after_navigation_has_moved_on():
  o = owner()
  slow = math.sqrt(ts.MAX_LAT * R)
  assert o.ceiling(planner_sm(distance=10.0, live_turns=[live_turn(10.0)], v=7.0), NOW, 20.0) is not None
  past = planner_sm(distance=-8.0, maneuver=400.0, live_turns=[live_turn(-8.0)], v=5.0)
  assert o.ceiling(past, NOW, 20.0) == pytest.approx(slow, rel=0.02)
  assert owner().ceiling(past, NOW, 20.0) is None                         # not one it did not see coming


def test_a_live_turn_off_the_route_still_needs_its_own_setting():
  sm = planner_sm(distance=80.0, live_turns=[live_turn(12.0)], right=True, v=7.0)
  assert owner().ceiling(sm, NOW, 20.0) == pytest.approx(approach_speed(4.0, 75.0))
  assert owner(enabled=True).ceiling(sm, NOW, 20.0) < 8.0


def test_the_pedal_ends_it_also_when_the_match_is_lost_then():
  o = owner()
  o.ceiling(planner_sm(distance=10.0, live_turns=[live_turn(10.0)], v=7.0), NOW, 20.0)
  assert o.ceiling(planner_sm(distance=9.0, live_turns=[live_turn(9.0)], v=7.0, gas=True), NOW, 20.0) is None
  assert o.ceiling(planner_sm(distance=8.0, live_turns=[live_turn(8.0)], v=7.0), NOW, 20.0) is None
  assert o.ceiling(planner_sm(distance=7.0, v=7.0), NOW, 20.0) is None
