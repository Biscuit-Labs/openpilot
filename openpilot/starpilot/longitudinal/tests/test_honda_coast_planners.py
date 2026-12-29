"""Coast to Set Speed and Coast Behind Far Cars inside both longitudinal planners: whole update() cycles with the real solver.

The rule functions alone are tested in car/honda/tests/test_coast_to_set_speed.py and test_lead_coast.py. These tests exist because the
rules passed there while openpilot's planner never called them, and while the StarPilot planner read mpc.source after mpc.update()
had replaced it, so Coast to Set Speed could not start in either planner.
"""
import math
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.controls.lib.longcontrol import LongCtrlState
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner as StarPilotPlanner
from openpilot.starpilot.longitudinal.cruise_ceiling import CruiseCeiling
from openpilot.starpilot.longitudinal.downhill_coast import KEY, SURPLUS_KEY
from openpilot.starpilot.longitudinal.tests.test_cruise_ceiling import ACTIVE, messages
from openpilot.starpilot.longitudinal.tests.test_downhill_coast import DRIVE, LIMIT, NOW, SET_SPEED, Frame
from openpilot.starpilot.longitudinal.upstream import plannerd
from openpilot.starpilot.longitudinal.upstream.planner import LongitudinalPlanner as OpenpilotPlanner

PLANNERS = (OpenpilotPlanner, StarPilotPlanner)
COAST = 0.3  # no trusted learner fit in these tests: the fallback coast decel
FIT = 0.34  # a stored fit the coast learner accepts at every speed, for the hill tests


@pytest.fixture(autouse=True)
def no_stored_fit(tmp_path, monkeypatch):
  monkeypatch.setenv('PARAMS_ROOT', str(tmp_path))
  with patch('openpilot.common.params.Params', side_effect=lambda *a: Params(str(tmp_path))):
    yield


def accord():
  cp = CarInterface.get_params(CAR.HONDA_ACCORD, {0: {}, 1: {}, 2: {}}, [], True, False, False)
  assert cp.openpilotLongitudinalControl and not cp.radarUnavailable
  return cp


def drive(planner_class, *, v_ego=28., set_speed=28., set_after=None, lead=None, model=0.5, frames=120, ceiling=None, cp=None, **coast):
  """The planner in a loop with a car that does what it is asked: (targets, planner). lead: (gap, speed, aLeadK)."""
  planner = planner_class(cp or accord(), init_v=v_ego, **coast)
  sm, _ = messages(e2e=True)
  v, a, targets = v_ego, 0., []
  gap, v_lead, a_lead = lead or (200., 40., 0.)
  for frame in range(frames):
    cs, radar = sm['carState'], sm['radarState']
    cs.vEgo, cs.aEgo, cs.vCruise = v, a, (set_after if set_after is not None and frame >= 5 else set_speed) * 3.6
    sm['controlsState'].longControlState = LongCtrlState.pid if frame else LongCtrlState.off
    sm['modelV2'].action.desiredAcceleration, sm['modelV2'].action.shouldStop = model, False
    for data in (radar.leadOne, radar.leadTwo):
      data.present = False
    radar.leadOne.present, radar.leadOne.modelProb = lead is not None, 0.99 if lead else 0.
    radar.leadOne.dRel, radar.leadOne.vLead, radar.leadOne.vLeadK, radar.leadOne.vRel = gap, v_lead, v_lead, v_lead - v
    radar.leadOne.aLeadK = a_lead
    planner.update(sm, **({} if ceiling is None else {'cruise_ceiling': ceiling}))
    assert planner.mpc.solution_status == 0
    a = float(planner.output_a_target)
    v += a * DT_MDL
    v_lead = max(0., v_lead + a_lead * DT_MDL)
    gap += (v_lead - v) * DT_MDL
    targets.append(a)
  return targets, planner


@pytest.mark.parametrize('planner', PLANNERS)
def test_lowered_set_speed_coasts(planner):
  off, _ = drive(planner, set_after=22.)
  on, _ = drive(planner, set_after=22., coast_to_set_speed=True)
  assert min(off) < -0.45                                     # today's braking to the new set speed
  assert min(on) == pytest.approx(-COAST, abs=0.03)           # the coast decel, and it does get there


@pytest.mark.parametrize('planner', PLANNERS)
def test_other_braking_beats_the_set_speed_coast(planner):
  # the driving model brakes harder than a coast: its candidate wins the minimum, exactly as with the setting off
  off, _ = drive(planner, set_after=22., model=-1.5)
  on, _ = drive(planner, set_after=22., model=-1.5, coast_to_set_speed=True)
  assert min(on) == pytest.approx(min(off), abs=0.05) and min(on) < -1.
  # a slower car inside the gate: the rule stands down (80 frames: before that car pulls away again)
  off, _ = drive(planner, set_after=22., lead=(60., 24., 0.), frames=80)
  assert drive(planner, set_after=22., lead=(60., 24., 0.), frames=80, coast_to_set_speed=True)[0] == off
  # a speed limit ceiling is not the driver's set speed
  limit = CruiseCeiling(20., ACTIVE)
  assert drive(planner, ceiling=limit, coast_to_set_speed=True)[0] == drive(planner, ceiling=limit)[0]


@pytest.mark.parametrize('planner', PLANNERS)
def test_letting_go_of_the_gas_above_the_set_speed_coasts(planner):
  # long control is off while the driver is on the gas; the first engaged frames used to start at full cruise braking
  def let_go(**coast):
    p = planner(accord(), init_v=20., **coast)
    sm, _ = messages(e2e=True)
    targets = []
    for frame in range(60):
      off = frame < 50
      sm['carState'].vEgo, sm['carState'].aEgo, sm['carState'].vCruise = 20., 0.2 if off else -0.2, 17. * 3.6
      sm['controlsState'].longControlState = LongCtrlState.off if off else LongCtrlState.pid
      sm['modelV2'].action.desiredAcceleration, sm['modelV2'].action.shouldStop = 0.3, False
      p.update(sm)
      if not off:
        targets.append(float(p.output_a_target))
    return targets
  assert min(let_go()) < -0.45
  assert min(let_go(coast_to_set_speed=True)) >= -COAST - 0.06   # one jerk step under the coast, on the frame the rule takes over


def test_lead_coast_softens_only_a_far_lead():
  far = (100., 22., 0.)
  off, _ = drive(OpenpilotPlanner, set_speed=30., lead=far)
  on, planner = drive(OpenpilotPlanner, set_speed=30., lead=far, lead_coast=True)
  assert min(off) < -0.4 and min(on) == pytest.approx(-COAST, abs=0.02)
  assert planner.lead_coast and not planner.coast_to_set
  for name, lead in {'close': (30., 24., 0.), 'fast closing': (70., 14., 0.), 'braking': (80., 26., -2.), 'stopped': (90., 0., 0.)}.items():
    off, _ = drive(OpenpilotPlanner, set_speed=30., lead=lead, frames=60)
    assert drive(OpenpilotPlanner, set_speed=30., lead=lead, frames=60, lead_coast=True)[0] == off, name
  assert drive(OpenpilotPlanner, set_speed=30., lead=far, model=-1.)[0] == drive(OpenpilotPlanner, set_speed=30., lead=far, model=-1., lead_coast=True)[0]


def test_lead_coast_keeps_the_planners_own_following_distance():
  _, planner = drive(OpenpilotPlanner, lead_coast=True, frames=3)
  none = SimpleNamespace(present=False, dRel=0., vRel=0., aLeadK=0.)
  def step(gap, **k):  # lead 25 m/s, 3 m/s slower: coasting at 0.3 uses up 15 m
    lead = SimpleNamespace(present=True, dRel=gap, vRel=-3., aLeadK=0.)
    return planner._lead_coast_step(28., SimpleNamespace(leadOne=lead, leadTwo=none), False, standstill=False, stopping=False, source=1, **k)
  assert step(50.) == COAST and step(50., follow_s=1.45) is None      # ends at 35 m; the planner settles at 42 m
  assert step(58., follow_s=1.45) == COAST and step(58., follow_s=1.75) is None


def test_force_stop_ends_both_rules():
  _, planner = drive(OpenpilotPlanner, coast_to_set_speed=True, lead_coast=True, frames=3)
  lead = SimpleNamespace(present=True, dRel=100., vRel=-3., aLeadK=0.)
  none = SimpleNamespace(present=False, dRel=0., vRel=0., aLeadK=0.)
  def both():
    return (planner._coast_to_set_step(28., 22., 22., -.3, SimpleNamespace(leadOne=none, leadTwo=none), False, source=0),
            planner._lead_coast_step(28., SimpleNamespace(leadOne=lead, leadTwo=none), False, standstill=False, stopping=False, source=1))
  assert planner.force_stop_plan is None and both() == (COAST, COAST)
  planner.force_stop_plan = SimpleNamespace(forcing=True)
  assert both() == (None, None)


def test_off_and_other_cars_are_unchanged():
  on = {'coast_to_set_speed': True, 'lead_coast': True}
  stock = OpenpilotPlanner(accord())
  assert not stock.coast_to_set and not stock.lead_coast
  other = CarInterface.get_non_essential_params(CAR.HONDA_CIVIC)   # Nidec: not a Bosch-A car
  assert drive(OpenpilotPlanner, set_after=22., cp=other, **on)[0] == drive(OpenpilotPlanner, set_after=22., cp=other)[0]


@pytest.mark.parametrize('saved', ((False, False), (True, False), (False, True), (True, True)))
def test_openpilots_plannerd_passes_the_saved_settings(tmp_path, saved):
  params = Params(str(tmp_path / 'p'))
  params.put('CarParams', accord().to_bytes(), block=True)
  params.put_bool('ForceStops', False, block=True)
  for key, value in zip(('HondaCoastToSetSpeed', 'HondaLeadCoast'), saved, strict=True):
    params.put_bool(key, value, block=True)

  class EndLoop(Exception):
    pass

  seen = []
  real = plannerd.LongitudinalPlanner
  with patch.object(plannerd, 'Params', return_value=params), patch.object(plannerd, 'config_realtime_process'), \
       patch.object(plannerd, 'LongitudinalPlanner', side_effect=lambda *a, **k: seen.append(real(*a, **k)) or seen[-1]), \
       patch.object(plannerd.messaging, 'PubMaster'), patch.object(plannerd.messaging, 'sub_sock'), \
       patch.object(plannerd.messaging, 'SubMaster') as submaster:
    submaster.return_value.update.side_effect = EndLoop
    with pytest.raises(EndLoop):
      plannerd.main()
  assert (seen[0].coast_to_set, seen[0].lead_coast) == saved


@pytest.mark.parametrize('case', ('clear', 'above allowance', 'lead', 'flat', 'gas', 'below set', 'stale', 'limiter', 'set speed coast'))
def test_downhill_coast_in_openpilots_planner(case):
  frame = Frame(lead=case == 'lead')
  ceiling, rules = None, {'coast_to_set_speed': case == 'set speed coast'}
  if case in ('above allowance', 'set speed coast'):
    frame['carState'].vEgo = LIMIT + 1.
  elif case == 'flat':
    frame['carControl'].orientationNED = [0., 0., 0.]
  elif case == 'gas':
    frame['carState'].gasPressed = True
  elif case == 'below set':
    frame['carState'].vEgo = SET_SPEED - 1.
  elif case == 'stale':
    frame.logMonoTime['deviceMotion'] = NOW - 500_000_000
  elif case == 'limiter':
    ceiling = CruiseCeiling(SET_SPEED + .5, ACTIVE)
  speed = float(frame['carState'].vEgo)
  off, on = (OpenpilotPlanner(accord(), init_v=speed, init_a=.3, **rules) for _ in range(2))
  on.downhill_surplus_mps = 5 * CV.MPH_TO_MS
  for _ in range(30):
    for planner in (off, on):
      planner.update(frame, now_ns=NOW, drive_id=DRIVE, cruise_ceiling=ceiling)
    if case not in ('clear', 'above allowance', 'set speed coast'):
      assert (on.a_cruise, on.output_a_target) == (off.a_cruise, off.output_a_target)
    else:
      assert on.a_cruise <= 0. and on.output_a_target <= 0.
  if case == 'clear':
    assert off.a_cruise < on.a_cruise == pytest.approx(-COAST + 9.81 * math.sin(.015))  # coasting, not held at this speed
  elif case == 'above allowance':
    assert on.a_cruise == off.a_cruise == pytest.approx(-0.5)  # above the allowance it brakes normally
  elif case == 'set speed coast':
    assert on.a_cruise == off.a_cruise == pytest.approx(-COAST)  # never harder than Coast to Set Speed without Coast Downhills


def roll(planner_class, grade, *, speed, allowance=10., fit=FIT, seconds=40., flat_after=None, **rules):
  """The planner and a car that does what it is asked, on a hill: (speeds, targets). grade: downhill > 0. The car's own coast decel is fit."""
  planner = planner_class(accord(), init_v=speed, **rules)
  planner.downhill_surplus_mps = allowance * CV.MPH_TO_MS
  if fit is not None:
    planner.coast_to_set_learner.load(fit, 0., 300)
  frame, v, a, speeds, targets = Frame(), speed, 0., [], []
  for i in range(int(seconds / DT_MDL)):
    pitch = -math.atan(grade if flat_after is None or i * DT_MDL < flat_after else 0.)
    frame['carState'].vEgo, frame['carState'].aEgo, frame['carControl'].orientationNED = v, a, [0., pitch, 0.]
    planner.update(frame, now_ns=NOW, drive_id=DRIVE)
    a = float(planner.output_a_target)
    v += a * DT_MDL
    speeds.append(v)
    targets.append(a)
  return speeds, targets


@pytest.mark.parametrize('planner', PLANNERS)
@pytest.mark.parametrize('coast_to_set', (False, True))
@pytest.mark.parametrize('grade', (.012, .02, .03))
def test_a_gentle_hill_does_not_hold_the_car_above_the_set_speed(planner, coast_to_set, grade):
  # set speed lowered on a 3 % downgrade: the request was 0 m/s^2, so the car stayed at the old speed with gas on
  coasting = -FIT + 9.81 * math.sin(math.atan(grade))
  speeds, targets = roll(planner, grade, speed=SET_SPEED + 4., coast_to_set_speed=coast_to_set)
  assert targets[40] == pytest.approx(coasting, abs=.01)     # what the car does with no pedal: no gas, no brake
  assert min(targets) >= coasting - .01 and max(targets[:40]) <= 0.
  expected = 4. + coasting * 40.
  assert speeds[-1] - SET_SPEED == pytest.approx(max(expected, 0.), abs=.35)
  assert min(speeds) > SET_SPEED - .3                        # it settles there, without hunting
  assert max(abs(x - y) for x, y in zip(targets[-100:], targets[-99:], strict=False)) < .03


@pytest.mark.parametrize('planner', PLANNERS)
def test_a_steep_hill_still_runs_to_the_allowance_without_gas(planner):
  _, targets = roll(planner, .07, speed=SET_SPEED + 2.)
  assert max(targets) <= 0. and min(targets) > -.01          # gravity wins over the coast: nothing asked for, as before
  _, targets = roll(planner, .07, speed=SET_SPEED + 12. * CV.MPH_TO_MS, seconds=2.)
  assert min(targets) < -.4                                  # above the allowance it brakes


@pytest.mark.parametrize('planner', PLANNERS)
def test_the_hill_never_brakes_harder_than_the_set_speed_alone(planner):
  for above in (0., .05, .1, .2, 1., 3., 8.):               # 8: far above the allowance
    for rules in ({}, {'coast_to_set_speed': True}):
      on, off = (roll(planner, .012, speed=SET_SPEED + above, seconds=5., allowance=allowance, **rules)[1] for allowance in (10., 0.))
      assert on[0] >= off[0] - 1e-6 and min(on) >= min(off) - 1e-3, (above, rules)


@pytest.mark.parametrize('planner', PLANNERS)
def test_the_road_levelling_out_goes_on_coasting(planner):
  # not slowing on the hill used to switch Coast to Set Speed off, so the car braked where the road levelled out
  _, targets = roll(planner, .045, speed=SET_SPEED + 4., seconds=20., flat_after=10., coast_to_set_speed=True)
  assert min(targets) == pytest.approx(-FIT, abs=.02)


def test_the_coast_decel_on_a_hill_without_a_trusted_fit():
  _, targets = roll(OpenpilotPlanner, .02, speed=SET_SPEED + 4., fit=None, seconds=3.)
  assert targets[-1] == pytest.approx(-COAST + 9.81 * math.sin(math.atan(.02)))
  _, targets = roll(OpenpilotPlanner, .04, speed=SET_SPEED + 4., fit=None, seconds=3.)
  assert targets[-1] == 0.                                   # a hill that carries the car is not braked against below the allowance


def test_openpilots_plannerd_reads_the_downhill_settings_live(tmp_path):
  params = Params(str(tmp_path / 'p'))
  params.put('CarParams', accord().to_bytes(), block=True)
  params.put_bool('ForceStops', False, block=True)
  steps = iter((((), 0.), (((KEY, True), (SURPLUS_KEY, 5.)), 5.), (((KEY, False),), 0.)))
  clock, planners, seen = [NOW], [], []

  class EndLoop(Exception):
    pass

  class SM(Frame):
    updated, frame = {'modelV2': True}, 0

    def update(self, *a, **k):
      if planners and planners[0].updates:
        seen.append(planners[0].downhill_surplus_mps)
      try:
        changes, _ = next(steps)
      except StopIteration as e:
        raise EndLoop from e
      for key, value in changes:
        params.put(key, value, block=True)
      clock[0] += 1_100_000_000

    def all_checks(self, *a):
      return True

  class Planner:
    def __init__(self, *a, **k):
      self.updates, self.downhill_surplus_mps = 0, 0.
      planners.append(self)

    def update(self, *a, **k):
      self.updates += 1

    def publish(self, *a, **k):
      pass

  sm = SM()
  with patch.object(plannerd, 'Params', return_value=params), patch.object(plannerd, 'config_realtime_process'), \
       patch.object(plannerd, 'LongitudinalPlanner', Planner), patch.object(plannerd.messaging, 'PubMaster'), \
       patch.object(plannerd, 'LaneDepartureWarning', return_value=SimpleNamespace(left=False, right=False, update=lambda *a: None)), \
       patch.object(plannerd.time, 'monotonic_ns', lambda: clock[0]), patch.object(plannerd.messaging, 'sub_sock'), \
       patch.object(plannerd, 'receive_slc_events', return_value=()), patch.object(plannerd, 'slc_transport_capable', return_value=False), \
       patch.object(plannerd.wheel_coast_port, 'create', return_value=None), patch.object(plannerd.lane_change_gap_port, 'create', return_value=None), \
       patch.object(plannerd.messaging, 'SubMaster', return_value=sm) as submaster:
    with pytest.raises(EndLoop):
      plannerd.main()
  assert 'deviceMotion' in submaster.call_args.args[0]
  assert all('deviceMotion' in submaster.call_args.kwargs[key] for key in ('ignore_alive', 'ignore_valid', 'ignore_avg_freq'))
  assert seen == pytest.approx([0., 5 * CV.MPH_TO_MS, 0.])
