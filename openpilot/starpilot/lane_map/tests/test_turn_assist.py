import ast
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from openpilot.cereal import custom, messaging
from openpilot.starpilot.lane_map import turn_assist as ta, turns
from openpilot.starpilot.lane_map.localize import VERSION, X_IDXS
from openpilot.starpilot.lane_map.settings import LaneMapSettings
from openpilot.starpilot.lane_map.turn_assist import TurnAssist
from openpilot.starpilot.lane_map.turns import AHEAD, TurnState

DELAY = 0.35
K = 1 / 12.0        # the turn
V = 5.0
FAR_EDGES = np.array([np.full(len(X_IDXS), -20.0), np.full(len(X_IDXS), 20.0)])


def turn(way=1, offset=0.0, heading=0.0, start=-4.0, length=19.0, right=np.nan, left=np.nan, **kw) -> TurnState:
  """way 1 is a right turn. offset and heading are right-positive."""
  at = -start + AHEAD
  args = {'sigma': 0.1, 'spread': 0.2, 'passes': 3, 'human': 3, **kw}
  return TurnState(-way * length * K, offset, -heading, start, start + length, curvature=np.where((at >= 0) & (at <= length), -way * K, 0.0),
                   left=np.full(len(AHEAD), left), right=np.full(len(AHEAD), right), **args)


def plan(k):
  th = np.linspace(0, 20, 60) * k
  return (np.sin(th) / k, (1 - np.cos(th)) / k) if k else (np.linspace(0, 20, 60), np.zeros(60))


def run(model=0.05, turns_=(), n=40, assist=None, planned=K, v=V, driver=0.0, steering=True, strength=1.0, age=0.05, edges=FAR_EDGES, std=1.0):
  a = assist or TurnAssist()
  for i in range(n):
    t = 100 + i * 0.05
    out = a.update(model, list(turns_), now=t, state_t=t - age, delay=DELAY, v=v, plan=plan(planned), edges=edges, edge_stds=np.full(2, std),
                   edge_x=X_IDXS, steering=steering, driver=driver, strength=strength)
    a.sent(t, model + out)
  return out, a


@pytest.mark.parametrize('way', [1, -1])
def test_a_model_that_turns_too_little_is_turned_further_in(way):
  a = TurnAssist()
  out, _ = run(way * 0.04, [turn(way)], planned=way * 0.06, n=2, assist=a)
  assert way * out > 0
  out, _ = run(way * 0.04, [turn(way)], planned=way * 0.06, n=8, assist=a)
  assert way * out > 0.02 and a.state.reason == 'used'


def test_a_model_already_on_the_path_is_left_alone():
  assert abs(run(K, [turn()])[0]) < 1e-3


@pytest.mark.parametrize('planned', [0.0, -K, 0.1 * K])
def test_it_never_starts_a_turn(planned):
  out, a = run(0.0, [turn(start=2.0)], planned=planned)
  assert out == 0.0 and a.state.reason == 'not turning'


@pytest.mark.parametrize('kw', [{'human': 0}, {'sigma': 1.0}, {'spread': 1.3}, {'offset': 2.1}, {'heading': 0.5}, {'start': 11.0}])
def test_a_turn_not_known_well_is_not_steered(kw):
  assert run(0.04, [turn(**kw)])[0] == 0.0


@pytest.mark.parametrize('kw', [{'age': 0.4}, {'age': -0.1}, {'v': 0.5}, {'v': 25.0}, {'steering': False}, {'strength': 0.0}, {'turns_': ()}])
def test_when_it_is_off(kw):
  args = {'turns_': [turn()], **kw}
  assert run(0.04, **args)[0] == 0.0


@pytest.mark.parametrize('v', [2.0, 5.0, 10.0, 15.0])
def test_limits(v):
  a = TurnAssist()
  was, model = 0.0, 0.3 * K
  for _ in range(60):
    out, _ = run(model, [turn(offset=-1.0)], n=1, assist=a, v=v)
    assert abs(out - was) <= min(ta.MAX_JERK / v ** 2, ta.MAX_RATE) * ta.DT + 1e-9
    assert out <= min(ta.MAX_ACCEL / v ** 2, ta.MAX_CURV) + 1e-9 and out <= max(ta.MAX_TOTAL / v ** 2 - model, 0.0) + 1e-9
    was = out


@pytest.mark.parametrize('way', [1, -1])
def test_an_early_turn_in_is_not_straightened(way):
  # the path still runs straight for 3 m, then turns; the car is 0.3 m inside of it and turning in already
  ahead = lambda **kw: turn(way, start=3.0, offset=way * 0.3, **kw)
  assert run(way * 0.03, [ahead()], planned=way * K, n=5)[0] == 0.0
  # with the inside curb close it is
  assert way * run(way * 0.03, [ahead(**{'right' if way > 0 else 'left': way * 1.3})], planned=way * K, n=5)[0] < 0.0


def test_steering_out_never_turns_the_other_way():
  model = 0.05
  out, _ = run(model, [turn(offset=1.0, heading=0.2)])
  assert -ta.OUT_SHARE * model - 1e-9 <= out < 0


@pytest.mark.parametrize('kw', [{'model': math.nan}, {'planned': math.nan}, {'v': math.nan}, {'driver': math.nan}, {'edges': FAR_EDGES * math.nan, 'std': 0.1}])
def test_nothing_that_is_not_a_number_gets_out(kw):
  a = TurnAssist()
  assert math.isfinite(run(**{'model': 0.04, 'turns_': [turn()], **kw}, assist=a)[0])
  assert run(0.04, [turn()], assist=a)[0] > 0.01                   # nor stays in it


def test_the_drivers_hand():
  a = TurnAssist()
  held, _ = run(0.03, [turn()], n=5, assist=a)
  assert held > 0
  assert run(0.03, [turn()], n=10, assist=a, driver=30.0)[0] <= held + 1e-9     # with it: no further
  assert run(0.03, [turn()], n=20, assist=a, driver=-30.0)[0] == 0.0            # against it: gone


def test_it_lets_go_smoothly_when_the_turn_is_lost():
  a = TurnAssist()
  held, _ = run(0.03, [turn()], assist=a)
  one, _ = run(0.03, [], n=1, assist=a)
  assert 0 < one < held
  assert run(0.03, [], n=40, assist=a)[0] == 0.0


def test_the_maps_inside_curb():
  free, _ = run(0.05, [turn(right=3.0)])
  tight, a = run(0.05, [turn(right=1.0, offset=0.3)])        # the body would be within 0.05 m of it
  assert free > 0.02 and tight <= 0 and a.state.curb


def test_a_mapped_curb_on_the_driven_path_does_not_keep_a_wide_car_out():
  wide = turn(right=0.4, offset=-0.8)        # a curb under the car that drove the path: it is misplaced
  assert run(0.05, [wide])[0] > 0.01
  near = FAR_EDGES.copy()
  near[1] = 0.05 * (np.asarray(X_IDXS) + ta.LEVER) ** 2 / 2 + ta.HALF_WIDTH + ta.CLEAR
  out, a = run(0.05, [wide], edges=near, std=0.2)             # one the model is sure of still does
  assert out < 0.005 and a.state.curb


def test_a_gap_in_the_inside_curb_does_not_pump_the_steering():
  """Route 9d: beside a gap the nearest curb, told at whole metres from the car, came and went once a metre."""
  station = np.arange(0.0, 60.0)
  curb = np.interp(station, [0, 10, 14, 22, 26], [2.4, 2.0, 1.05, 1.05, 2.0])
  curb[15:22] = np.nan
  a, out = TurnAssist(), []
  for i in range(60):
    s, t = 6.0 + i * 0.05 * V, 100 + i * 0.05
    u = turn(start=4.0 - s, length=40.0, offset=0.1)
    u.right = np.interp(s + AHEAD, station, curb, right=np.nan)
    out.append(a.update(0.06, [u], now=t, state_t=t - 0.05, delay=DELAY, v=V, plan=plan(K), edges=FAR_EDGES, edge_stds=np.ones(2), edge_x=X_IDXS,
                        steering=True, driver=0.0, strength=1.0))
    a.sent(t, 0.06 + out[-1])
  step = np.diff(out)
  step = step[np.abs(step) > 2e-4]
  assert len(step) and np.sum(np.diff(np.sign(step)) != 0) <= 3


@pytest.mark.parametrize('v', [2.0, 5.0])
def test_it_asks_for_no_more_than_the_wheel_can_follow(v):
  a = TurnAssist()
  out = [run(0.0, [turn()], n=1, assist=a, v=v)[0] for _ in range(20)]
  assert max(out) > 0.01 and np.abs(np.diff(out)).max() <= ta.MAX_RATE * ta.DT + 1e-9


def test_the_inside_curb_the_model_sees():
  x = np.asarray(X_IDXS) + ta.LEVER
  edges = FAR_EDGES.copy()
  edges[1] = 0.05 * x ** 2 / 2 + ta.HALF_WIDTH + ta.CLEAR + 0.02   # leaves room for a curvature of 0.05 and little more
  out, a = run(0.05, [turn()], edges=edges, std=0.2)
  assert out < 0.012 and a.state.curb
  assert run(0.05, [turn()], edges=edges, std=0.8)[0] > 0.02       # one it is not sure of does not count


@pytest.mark.parametrize('share,strength', [(0.5, 0.7), (0.7, 0.7), (0.5, 1.0), (1.5, 0.7)])
def test_a_car_that_steers_wrong_ends_nearer_the_path(share, strength):
  """Closed loop: a car asked for `share` of the turn, with the delay, the state a frame old."""
  def drive(strength):
    a, s, e, h, worst, was = TurnAssist(), -12.0, 0.0, 0.0, 0.0, []
    asked = [0.0] * round(DELAY / 0.05)
    for i in range(140):
      ahead = s + np.array([1.0, 3.0])
      model = share * float(np.mean((ahead >= 0) & (ahead <= 19))) * K
      out = 0.0
      if strength and was:
        out = a.update(model, [turn(offset=was[1], heading=was[2], start=-was[0])], now=i * 0.05, state_t=(i - 1) * 0.05, delay=DELAY, v=V,
                       plan=plan(share * K if s > -8 else 0.0), edges=FAR_EDGES, edge_stds=np.ones(2), edge_x=X_IDXS, steering=True, driver=0.0,
                       strength=strength)
      was = [s, e, h]
      a.sent(i * 0.05, model + out)
      asked.append(model + out)
      k = asked.pop(0)
      path = K if 0 <= s <= 19 else 0.0
      e += V * 0.05 * math.sin(h)
      s += V * 0.05 * math.cos(h)
      h += V * 0.05 * (k - path * math.cos(h))
      if s > 19:
        break
      worst = max(worst, abs(e))
    return worst
  assert drive(strength) < 0.6 * drive(0.0)


def test_on_top_of_blendful_from_the_message():
  state = custom.StarPilotLaneMapState.new_message()
  state.version, state.modelMonoTime = VERSION, int(99.95e9)
  turns.fill(state.init('turns', 1)[0], turn())
  x, y = plan(K)
  out = {'plan': np.zeros((1, len(x), 15)), 'road_edges': np.zeros((1, 2, len(X_IDXS), 2)), 'road_edges_stds': np.ones((1, 2, len(X_IDXS), 2))}
  out['plan'][0, :, 0], out['plan'][0, :, 1] = x, y

  class SM(dict):
    seen, valid = {ta.SERVICE: True}, {ta.SERVICE: True}
  sm = SM({ta.SERVICE: state.as_reader(), 'carState': SimpleNamespace(steeringTorque=0.0, steeringPressed=False),
           'carControl': SimpleNamespace(latActive=True)})
  given = []

  def inner(k):
    given.append(k)
    return 0.001
  kw = {'v': V, 'delay': DELAY, 'now': 100.0, 'strength': 1.0}
  a = TurnAssist()
  assert a.on_top_of(inner, out, sm, lane_changing=False, **kw)(0.04) > 0.001 and given == [0.04]
  assert TurnAssist().on_top_of(inner, out, sm, lane_changing=True, **kw)(0.04) == 0.001
  SM.valid = {ta.SERVICE: False}
  assert TurnAssist().on_top_of(inner, out, sm, lane_changing=False, **kw)(0.04) == 0.001


@pytest.mark.parametrize('way', [1, -1])
def test_each_edge_has_its_own_certainty(way):
  """The model is sure of the inside curb and not of the outside one."""
  state = custom.StarPilotLaneMapState.new_message(version=VERSION, modelMonoTime=int(99.95e9))
  turns.fill(state.init('turns', 1)[0], turn(way))
  inside, (x, y) = int(way > 0), plan(way * K)
  out = {'plan': np.zeros((1, len(x), 15)), 'road_edges': np.zeros((1, 2, len(X_IDXS), 2)), 'road_edges_stds': np.full((1, 2, len(X_IDXS), 2), 2.0)}
  out['plan'][0, :, 0], out['plan'][0, :, 1] = x, y
  out['road_edges'][0, :, :, 0] = FAR_EDGES
  out['road_edges'][0, inside, :, 0] = way * (ta.HALF_WIDTH + ta.CLEAR)

  class SM(dict):
    seen, valid = {ta.SERVICE: True}, {ta.SERVICE: True}
  sm = SM({ta.SERVICE: state.as_reader(), 'carState': SimpleNamespace(steeringTorque=0.0, steeringPressed=False),
           'carControl': SimpleNamespace(latActive=True)})

  def ask():
    return TurnAssist().on_top_of(lambda k: 0.0, out, sm, lane_changing=False, v=V, delay=DELAY, now=100.0, strength=1.0)(way * 0.04)
  assert way * ask() > 0.0
  out['road_edges_stds'][0, inside] = 0.1
  assert way * ask() <= 0.0


def test_what_was_asked_while_the_driver_steered_is_forgotten():
  a = TurnAssist()
  run(0.05, [turn()], n=10, assist=a)
  assert len(a.asked) == 10
  run(0.05, [turn()], n=10, assist=a, steering=False)
  assert len(a.asked) == 1


def test_modeld_steers_by_it_only_behind_its_toggle():
  assert not LaneMapSettings().turn_assist
  tree = ast.parse((Path(__file__).resolve().parents[3] / 'selfdrive/modeld/modeld.py').read_text())
  def calls(nodes):
    return [n for b in nodes for n in ast.walk(b) if isinstance(n, ast.Attribute) and n.attr == 'on_top_of']
  gated = [n for n in ast.walk(tree) if isinstance(n, ast.If) and ast.unparse(n.test) == 'lane_map_opts.turn_assist']
  assert sum(len(calls(n.body)) for n in gated) == 2      # with turn_hold's cap
  guarded = [n for n in ast.walk(tree) if isinstance(n, ast.If) and ast.unparse(n.test) == 'lane_map_opts.line_guard']
  assert not LaneMapSettings().line_guard and sum(len(calls(n.body)) for n in guarded) == 1 and len(calls([tree])) == 3


def test_steering_is_seen_at_modelds_own_rate():
  """modeld reads the 100 Hz services at 20 Hz, which its SubMaster's frequency check takes for too slow: routes 89 and 8a had no assist
  at all. SIMULATION, set for tests, passes that check, so it is off here."""
  sm = messaging.SubMaster(['carState', 'carControl', 'driverMonitoringState'])
  sm.simulation = False
  for i in range(200):
    sm.update_msgs(100.0 + 0.05 * i, [messaging.new_message(s, valid=True) for s in ('carState', 'carControl')])
  assert not sm.all_checks(['carState', 'carControl']) and ta.inputs_live(sm)
  sm.update_msgs(111.0, [])                          # nothing for a second
  assert not ta.inputs_live(sm)
  sm.update_msgs(111.05, [messaging.new_message('carState', valid=False), messaging.new_message('carControl', valid=True)])
  assert not ta.inputs_live(sm)
