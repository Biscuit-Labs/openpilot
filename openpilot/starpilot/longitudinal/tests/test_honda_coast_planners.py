"""Coast to Set Speed and Coast Behind Far Cars inside both longitudinal planners: whole update() cycles with the real solver.

The rule functions alone are tested in car/honda/tests/test_coast_to_set_speed.py and test_lead_coast.py. These tests exist because the
rules passed there while openpilot's planner never called them, and while the StarPilot planner read mpc.source after mpc.update()
had replaced it, so Coast to Set Speed could not start in either planner.
"""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR
from openpilot.common.params import Params
from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.controls.lib.longcontrol import LongCtrlState
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner as StarPilotPlanner
from openpilot.starpilot.longitudinal.cruise_ceiling import CruiseCeiling
from openpilot.starpilot.longitudinal.tests.test_cruise_ceiling import ACTIVE, messages
from openpilot.starpilot.longitudinal.upstream import plannerd
from openpilot.starpilot.longitudinal.upstream.planner import LongitudinalPlanner as OpenpilotPlanner

PLANNERS = (OpenpilotPlanner, StarPilotPlanner)
COAST = 0.3  # no trusted learner fit in these tests: the fallback coast decel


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
