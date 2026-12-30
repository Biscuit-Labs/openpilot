import math
from types import SimpleNamespace

import numpy as np
import pytest

from openpilot.cereal import custom, log
from openpilot.starpilot.lane_map import turns
from openpilot.starpilot.lane_map.localize import VERSION, X_IDXS
from openpilot.starpilot.lane_map.turn_hold import COAST, MAX_JERK, RELEASE, TurnHold
from openpilot.starpilot.lane_map.turns import FAR, AHEAD, TurnIndex, TurnState
from openpilot.starpilot.lane_map.tests.test_turns import IN, Known, right_turn

LEFT, NONE = log.Desire.turnLeft, log.Desire.none
NOW = 100.0
CURB = np.full(len(X_IDXS), -2.0)


class SM(dict):
  seen = valid = {'starpilotLaneMapState': True}


def sm(start=45.0, curb=CURB, turned=1.5, status='matched', confidence=0.95, age=0.05, torque=0.0, blinker=True, active=True, rhd=False):
  state = custom.StarPilotLaneMapState.new_message(version=VERSION, status=status, confidence=confidence, modelMonoTime=int((NOW - age) * 1e9))
  edges = state.init('roadEdges', 2)
  edges[0].y = [float(y) for y in curb]
  if start is not None:
    turns.fill(state.init('turns', 1)[0], TurnState(turned, 0.0, 0.0, start, start + 20.0, 0.5, 0.4, 5, 0))
  return SM(starpilotLaneMapState=state, carControl=SimpleNamespace(latActive=active), driverMonitoringState=SimpleNamespace(isRHD=rhd),
            carState=SimpleNamespace(leftBlinker=blinker, rightBlinker=False, steeringPressed=torque != 0.0, steeringTorque=torque))


def ask(hold, msg, desire=LEFT, v=1.0, enabled=True, otherwise=NONE):
  return hold.update(desire, otherwise, msg, now=NOW, v=v, enabled=enabled)


def test_the_turn_waits_beside_the_curb_and_is_asked_for_near_the_junction():
  hold = TurnHold()
  assert ask(hold, sm()) == NONE and hold.active
  assert ask(hold, sm(), otherwise=log.Desire.laneChangeLeft) == log.Desire.laneChangeLeft
  assert ask(hold, sm(start=RELEASE - 0.1)) == LEFT
  assert ask(hold, sm()) == LEFT, 'once let go it is not taken back'
  assert ask(TurnHold(), sm(start=14.0), v=10.0) == LEFT


@pytest.mark.parametrize('kw', [
  {'start': None}, {'turned': -1.5}, {'curb': CURB - 2.0}, {'curb': np.where(X_IDXS > 6.0, np.nan, CURB)}, {'curb': np.where(X_IDXS > 6.0, -9.0, CURB)},
  {'status': 'searching'}, {'confidence': 0.2}, {'confidence': math.nan}, {'age': 0.5}, {'active': False}, {'rhd': True}])
def test_without_both_turn_and_curb_nothing_changes(kw):
  hold = TurnHold()
  assert ask(hold, sm(**kw)) == LEFT and not hold.active
  assert hold.on_top_of(lambda k: 0.0, 1.0)(-0.05) == 0.0


def test_off_with_the_setting_and_other_desires_pass():
  assert ask(TurnHold(), sm(), enabled=False) == LEFT
  assert ask(TurnHold(), sm(), desire=log.Desire.laneChangeLeft) == log.Desire.laneChangeLeft


def test_a_stop_in_the_queue_does_not_end_it_but_driving_on_without_the_map_does():
  hold = TurnHold()
  ask(hold, sm())
  for _ in range(400):      # 20 s standing: no turns are published, and the desire itself is dropped
    assert ask(hold, sm(start=None), desire=NONE, v=0.0) == NONE
  assert ask(hold, sm(start=None), v=0.4) == NONE and hold.active
  for _ in range(int(COAST / 0.05) + 1):
    out = ask(hold, sm(start=None), v=1.0)
  assert out == LEFT


def test_the_driver_steering_left_ends_it_until_the_next_signal():
  hold = TurnHold()
  ask(hold, sm())
  assert ask(hold, sm(torque=-1500.0)) == NONE, 'pulling away from the curb does not'
  assert ask(hold, sm(torque=1500.0)) == LEFT and ask(hold, sm()) == LEFT
  ask(hold, sm(blinker=False))
  assert ask(hold, sm()) == NONE


def capped(hold, k, v=1.0, n=40):
  correct = hold.on_top_of(lambda _: 0.0, v)
  for _ in range(n):
    out = correct(k)
  return k + out


def test_the_request_is_kept_off_the_curb():
  hold = TurnHold()
  ask(hold, sm())
  k = capped(hold, -0.0101)                                     # route 75
  assert -0.005 < k <= 0.0
  assert k * 18.0 ** 2 / 2 >= -(2.0 - 1.25)                     # m to the left, 18 m on
  assert capped(hold, 0.02) == pytest.approx(0.02) and capped(hold, 0.0) == 0.0
  hold.curb = CURB + 1.2                                        # nearer than the body fits: a misplaced curb pushes nothing away
  assert capped(hold, -0.01) == pytest.approx(0.0) and capped(hold, 0.0) == 0.0
  hold.curb = CURB - 0.02 * X_IDXS ** 2 / 2                     # a curb that bends left can be followed
  assert capped(hold, -0.02) == pytest.approx(-0.02, abs=1e-3)


def test_the_cap_comes_and_goes_without_a_step():
  hold, v = TurnHold(), 6.0
  ask(hold, sm(), v=v)
  correct = hold.on_top_of(lambda _: 0.0, v)
  out = [correct(-0.03) for _ in range(40)]
  hold.active = False
  out += [correct(-0.03) for _ in range(40)]
  assert max(out) > 0.02 and out[-1] == 0.0 and np.abs(np.diff([0.0, *out])).max() <= MAX_JERK / v ** 2 * 0.05 + 1e-9


def test_a_turn_is_told_of_before_its_path_begins():
  path = right_turn()
  index = TurnIndex([path])

  def back(m, side=0.0, turned=0.0):
    return Known(path.xy[0] + [side, -m], math.pi / 2 + turned)

  state, = index.coming(back(30.0, 0.5), [])
  assert state.start == pytest.approx(30.0 + IN) and state.offset == pytest.approx(0.5) and not state.curvature.any()
  assert len(state.curvature) == len(AHEAD) and state.turned == path.turned
  for place in (back(FAR + 1), back(30.0, 5.0), back(30.0, turned=0.4), back(-1.0)):
    assert index.coming(place, []) == []
  assert index.coming(back(30.0), [state]) == []


def test_modeld_withholds_it_before_the_model_is_asked():
  from pathlib import Path
  from openpilot.selfdrive import modeld
  source = (Path(list(modeld.__path__)[0]) / 'modeld.py').read_text()
  at = [source.index(s) for s in ('desire = navigation_turn.select(', 'desire = turn_hold.update(desire, DH.desire, sm', 'vec_desire[desire] = 1',
                                  'correction = turn_hold.on_top_of(', 'action = model.get_action_from_model(model_output, prev_action')]
  assert at == sorted(at)
