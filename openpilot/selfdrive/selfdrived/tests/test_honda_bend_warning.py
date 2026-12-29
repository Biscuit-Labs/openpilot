"""Angle-mode Honda: warn when the model's path needs more lateral acceleration than openpilot may steer."""
from types import SimpleNamespace as NS

import pytest

from opendbc.car.honda.values import HondaFlags
from openpilot.cereal import log
from openpilot.selfdrive.selfdrived.events import Events, ET
from openpilot.selfdrive.selfdrived.selfdrived import HONDA_BEND_WARNING_FRAMES as FRAMES, SelfdriveD, bend_beyond_limit

SATURATED = log.OnroadEvent.EventName.steerSaturated
V = 30.
T = [0., .25, .5, .75, 1., 1.25, 1.5]


def model(now=0., plan=0., late=0.):
  return NS(action=NS(desiredCurvature=now / V ** 2), velocity=NS(x=[V] * len(T)),
            orientationRate=NS(t=T, z=[(late if t > 1. else plan) / V for t in T]))


class Messages(dict):
  def __init__(self, roll=0.):
    super().__init__(vehicleParameters=NS(roll=roll))
    self.valid = {'modelV2': True, 'vehicleParameters': True}
    self.alive = {'modelV2': True}


def daemon(monkeypatch, flags=HondaFlags.MEPS_ANGLE_MODE, brand='honda', roll=0.):
  sd = SelfdriveD.__new__(SelfdriveD)
  sd.CP, sd.events, sd.honda_bend_frames = NS(brand=brand, flags=int(flags)), Events(), 0
  monkeypatch.setattr(sd, 'sm', Messages(roll), raising=False)
  return sd


def step(sd, m, steering=True, **state):
  cs = NS(**{'vEgo': V, 'canValid': True, 'canTimeout': False, 'steeringPressed': False, **state})
  sd.events.clear()
  sd._update_honda_bend_warning(cs, m, steering)
  return SATURATED in sd.events.names


@pytest.mark.parametrize('sign', (-1, 1))
@pytest.mark.parametrize('kind', ('now', 'plan'))
def test_warns_after_a_short_confirmation_in_both_directions(sign, kind, monkeypatch):
  sd = daemon(monkeypatch)
  assert [step(sd, model(**{kind: sign * 3.5})) for _ in range(FRAMES + 5)] == [False] * (FRAMES - 1) + [True] * 6
  assert not step(sd, model(**{kind: sign * 3.1}))
  assert not step(sd, model(**{kind: sign * 3.5}))  # confirmed anew
  assert set(sd.events.event_rules[SATURATED]) == {ET.WARNING}


def test_limit_follows_the_bank_of_the_road():
  assert bend_beyond_limit(model(now=3.3), V, 0.)
  assert not bend_beyond_limit(model(now=3.3), V, .03)
  assert bend_beyond_limit(model(now=-3.3), V, .03)
  assert bend_beyond_limit(model(now=3.0), V, -.03)
  assert not bend_beyond_limit(model(now=-3.3), V, -.03)


def test_ignores_what_lies_beyond_the_look_ahead_and_bad_numbers():
  assert not bend_beyond_limit(model(late=5.), V, 0.)
  assert not bend_beyond_limit(model(plan=float('nan')), V, 0.)
  assert not bend_beyond_limit(model(now=5.), V, float('nan'))
  assert not bend_beyond_limit(NS(action=NS(desiredCurvature=0.), velocity=NS(x=[]), orientationRate=NS(t=[], z=[])), V, 0.)


@pytest.mark.parametrize('blocked', ({'steering': False}, {'steeringPressed': True}, {'canValid': False}, {'canTimeout': True}, {'vEgo': 9.}))
def test_silent_without_steering_or_with_a_hand_on_the_wheel(blocked, monkeypatch):
  sd = daemon(monkeypatch)
  assert not any(step(sd, model(now=60.), **blocked) for _ in range(FRAMES * 2))


@pytest.mark.parametrize('table, name', (('valid', 'modelV2'), ('alive', 'modelV2'), ('valid', 'vehicleParameters')))
def test_silent_on_a_stale_or_invalid_input(table, name, monkeypatch):
  sd = daemon(monkeypatch)
  getattr(sd.sm, table)[name] = False
  assert not any(step(sd, model(now=5.)) for _ in range(FRAMES * 2))


@pytest.mark.parametrize('flags, brand', ((0, 'honda'), (HondaFlags.EPS_ANGLE_LOOP_FW, 'honda'), (HondaFlags.MEPS_ANGLE_MODE, 'toyota')))
def test_other_cars_keep_the_ordinary_rule(flags, brand, monkeypatch):
  sd = daemon(monkeypatch, flags, brand)
  assert not any(step(sd, model(now=5.)) for _ in range(FRAMES * 2))


def test_event_is_not_added_twice(monkeypatch):
  sd = daemon(monkeypatch)
  sd.honda_bend_frames = FRAMES
  sd.events.add(SATURATED)
  sd._update_honda_bend_warning(NS(vEgo=V, canValid=True, canTimeout=False, steeringPressed=False), model(now=5.), True)
  assert sd.events.names.count(SATURATED) == 1
