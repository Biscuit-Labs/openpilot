"""Finish Stalled Lane Changes: when it helps, how much, and every condition that stops it."""
from dataclasses import replace
import json
from types import SimpleNamespace as NS

import numpy as np
import pytest

from opendbc.car import gen_empty_fingerprint, structs
from opendbc.car.honda import bosch_gas_alpha
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, HondaFlags
from openpilot.cereal import log, messaging
from openpilot.common.params import Params
from openpilot.common.prefix import OpenpilotPrefix
from openpilot.selfdrive.controls.lib.drive_helpers import MAX_LATERAL_JERK, clip_curvature
from openpilot.selfdrive.modeld.constants import ModelConstants
from openpilot.starpilot.lateral import lane_change_finish as lcf
from openpilot.starpilot.lateral.lane_change_finish import MAX_ACCEL, RAMP_UP, LaneChangeFinish
from openpilot.starpilot.lateral.lane_change_preferences import DOCUMENT_VERSION, KEY, LaneChangePolicy, LiveLaneChangePolicy, SavedLaneChange, decode, to_value

STARTING = log.LaneChangeState.laneChangeStarting
X, T = np.array(ModelConstants.X_IDXS), np.array(ModelConstants.T_IDXS)
V, LANE = 39.0, 3.4
SIDES, BENDS = (-1, 1), (-7e-4, 0.0, 7e-4)   # left/right change, left/straight/right bend


def model(side=-1, bend=0.0, distance=1.2, rate=0.3, accel=0.0, gap=0.0, move=1.0, speed=V, state=STARTING,
          outer=LANE, edge=5.0, std=0.05, outer_std=0.2, desire=1.0):
  """What the model sees `distance` m before the target-side line, moving to it at `rate` m/s. accel: the sideways acceleration it asks for;
  gap: how much more its plan asks for; move: how far its plan still goes to the target within 2 s."""
  slope = -side * rate / speed
  shape = bend * X ** 2 / 2 + slope * X
  near = side * distance
  ys = {(2 if side > 0 else 1): near, (1 if side > 0 else 2): near - side * LANE, (3 if side > 0 else 0): near + side * outer,
        (0 if side > 0 else 3): near - side * 2 * LANE}
  stds = [std] * 4
  stds[3 if side > 0 else 0] = outer_std
  action = bend + side * accel / speed ** 2
  plan = action + side * gap / speed ** 2
  desires = [0.0] * 8
  desires[log.Desire.laneChangeLeft if side < 0 else log.Desire.laneChangeRight] = desire
  px = speed * T
  return NS(meta=NS(laneChangeState=state, desireState=desires,
                    laneChangeDirection=log.LaneChangeDirection.left if side < 0 else log.LaneChangeDirection.right),
            laneLines=[NS(x=X, y=ys[i] + shape) for i in range(4)], laneLineStds=stds,
            roadEdges=[NS(y=(near + side * edge if (i == 1) == (side > 0) else near - side * 3 * LANE) + shape) for i in range(2)],
            position=NS(x=px, y=bend * px ** 2 / 2 + slope * px + side * move * np.minimum(T / 2, 1)),
            orientation=NS(z=speed * plan * T), orientationRate=NS(z=np.full(len(T), speed * plan)), action=NS(desiredCurvature=action))


def car(side=-1, speed=V, torque=0.0, **kwargs):
  """torque: toward the target lane."""
  return NS(**({"vEgo": speed, "steeringTorque": -side * torque, "steeringPressed": False, "leftBlinker": side < 0, "rightBlinker": side > 0,
                    "leftBlindspot": False, "rightBlindspot": False} | kwargs))


def drive(side=-1, bend=0.0, seconds=6.0, fade=-0.3, rate=0.6, distance=1.7, until=None, at=lambda t: {}, helper=None, **kwargs):
  """Closed loop on a car whose model lets the sideways speed fade. at(t) returns changes: model=, car=, update=."""
  helper = helper or LaneChangeFinish()
  rows, queue = [], [0.0] * 30   # EPS and wheel answer 0.3 s later
  for tick in range(int(seconds * 100)):
    t = tick / 100
    change = at(t)
    accel = fade if rate > 0 and t > 1 else 0.0
    if tick % 5 == 0:
      seen = model(side, bend, distance, rate, **({"accel": accel} | kwargs | change.get("model", {})))
      ns = 1_000_000_000 + tick * 10_000_000
    applied = queue.pop(0)
    push = helper.update(**({"enabled": True, "active": True, "model": seen, "model_ns": ns, "CS": car(side, **change.get("car", {})),
                                 "curvature": bend + side * (accel + applied) / V ** 2} | change.get("update", {})))
    queue.append(side * push * V ** 2)
    rate += (accel + applied) * 0.01
    distance -= rate * 0.01
    rows.append((t, side * push * V ** 2, rate, distance))
    if until is not None and distance < until:
      break
  return np.array(rows), helper


@pytest.mark.parametrize("bend", BENDS)
@pytest.mark.parametrize("side", SIDES)
def test_stall_is_carried_to_the_line_and_released_there(side, bend):
  stalled, _ = drive(side, bend, at=lambda t: {"update": {"enabled": False}})
  assert stalled[:, 3].min() > 0.4 and not stalled[:, 1].any()
  rows, _ = drive(side, bend)
  t, push, rate, distance = rows.T
  crossed = np.flatnonzero(distance < 0.05)[0]
  assert t[crossed] < 5.5
  assert push.min() >= 0.0 and 0.1 < push.max() <= MAX_ACCEL + 1e-9   # one-sided and capped
  assert not push[t < lcf.START_S].any()
  assert np.diff(push).max() <= RAMP_UP * 0.01 + 1e-9 and np.diff(push).min() >= -lcf.RAMP_DOWN * 0.01 - 1e-9   # fades in and out
  assert rate.max() < lcf.MAX_RATE + 0.05
  assert not push[crossed + 45:].any()   # gone 0.45 s after the line
  assert distance.min() > -LANE / 2   # never past the middle of the target lane


@pytest.mark.parametrize("side", SIDES)
def test_mirror_image(side):
  a, b = drive(side, 7e-4)[0], drive(-side, -7e-4)[0]
  np.testing.assert_allclose(a, b, atol=1e-9)


@pytest.mark.parametrize("bend", BENDS)
@pytest.mark.parametrize("side", SIDES)
def test_a_change_that_goes_well_is_left_alone(side, bend):
  rows, _ = drive(side, bend, fade=0.0, rate=0.75, distance=2.0)
  assert not rows[:, 1].any()


@pytest.mark.parametrize("side", SIDES)
def test_action_below_the_model_plan_gets_the_difference(side):
  for gap, expected in ((0.1, 0.0), (0.3, 0.15), (2.0, MAX_ACCEL), (-2.0, 0.0)):
    helper = LaneChangeFinish()
    for tick in range(250):
      push = helper.update(enabled=True, active=True, model=model(side, 5e-4, rate=0.65, distance=0.3, gap=gap), model_ns=1 + tick // 5 * 50_000_000,
                           CS=car(side), curvature=5e-4)
    assert side * push * V ** 2 == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize("side", SIDES)
def test_plan_difference_waits_a_second_and_never_adds_to_a_quick_change(side):
  for rate, last in ((0.8, 1.0), (0.9, 4.0)):
    helper = LaneChangeFinish()
    for tick in range(int(last * 100)):
      push = helper.update(enabled=True, active=True, model=model(side, rate=rate, gap=0.5), model_ns=1 + tick // 5 * 50_000_000,
                           CS=car(side), curvature=0.0)
      assert push == 0.0


@pytest.mark.parametrize("side", SIDES)
def test_constant_plan_difference_does_not_swing(side):
  rows, _ = drive(side, fade=0.0, rate=0.7, distance=2.6, gap=0.55)
  t, push, rate, distance = rows[rows[:, 3] > 0.05].T
  assert rate.max() < lcf.MAX_RATE + 0.05
  peak = int(push.argmax())
  assert push[peak] > 0.05
  assert push[peak:].max() - push[peak:].min() < 0.3 and (np.diff(np.sign(np.diff(push[peak:])[np.abs(np.diff(push[peak:])) > 1e-3])) != 0).sum() <= 1


@pytest.mark.parametrize("closes", ["line", "edge", "both", "nothing"])
@pytest.mark.parametrize("side", SIDES)
def test_a_lane_that_ends_ahead_is_no_target(side, closes):
  helper, pushes = LaneChangeFinish(), []
  for tick in range(400):
    seen = model(side, rate=0.3)
    closing = side * np.minimum(X / 80.0, 1.0)
    outer, edge = (3, 1) if side > 0 else (0, 0)
    if closes in ("line", "both"):
      seen.laneLines[outer].y = seen.laneLines[outer].y - closing * LANE
    if closes in ("edge", "both"):
      seen.roadEdges[edge].y = seen.roadEdges[edge].y - closing * 5.0
    pushes.append(helper.update(enabled=True, active=True, model=seen, model_ns=1 + tick // 5 * 50_000_000, CS=car(side), curvature=0.0))
  assert any(pushes) == (closes == "nothing")


@pytest.mark.parametrize("side", SIDES)
def test_switched_on_during_a_change_waits_for_the_next(side):
  rows, helper = drive(side, at=lambda t: {"update": {"enabled": t >= 1.5}})
  assert not rows[:, 1].any()
  helper.update(enabled=True, active=True, model=model(side, state=log.LaneChangeState.off), model_ns=99, CS=car(side), curvature=0.0)
  assert drive(side, helper=helper)[0][:, 1].max() > 0.1


BLOCKED = {
  "blind spot": {"car": lambda s: {"leftBlindspot" if s < 0 else "rightBlindspot": True}},
  "blinker off": {"car": lambda s: {"leftBlinker": False, "rightBlinker": False}},
  "hazard lights": {"car": lambda s: {"leftBlinker": True, "rightBlinker": True}},
  "driver against": {"car": lambda s: {"torque": -800}},
  "driver steering": {"car": lambda s: {"steeringPressed": True, "torque": 1500}},
  "below highway speed": {"car": lambda s: {"speed": 26.0}},
  "lateral off": {"update": lambda s: {"active": False}},
  "switch off": {"update": lambda s: {"enabled": False}},
  "own lines uncertain": {"model": lambda s: {"std": 0.25}},
  "outer line uncertain": {"model": lambda s: {"outer_std": 0.6}},
  "no lane beyond the line": {"model": lambda s: {"outer": 1.9}},
  "too wide for one lane": {"model": lambda s: {"outer": 5.5, "edge": 8.0}},
  "road edge": {"model": lambda s: {"edge": 1.5}},
  "model gave up": {"model": lambda s: {"desire": 0.4}},
  "model plans no move": {"model": lambda s: {"move": 0.1}},
  "not a number": {"model": lambda s: {"gap": float("nan")}},
  "other state": {"model": lambda s: {"state": log.LaneChangeState.preLaneChange}},
}


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("name", BLOCKED)
def test_each_guard_keeps_it_off(name, side):
  rows, _ = drive(side, 5e-4, seconds=6.0, at=lambda t: {k: f(side) for k, f in BLOCKED[name].items()})
  assert not rows[:, 1].any()


@pytest.mark.parametrize("side", SIDES)
def test_finish_stays_off_before_start(side):
  rows, _ = drive(side, 5e-4, seconds=1.0)
  assert not rows[:, 1].any()


@pytest.mark.parametrize("side", SIDES)
def test_driver_blind_spot_and_blinker_stop_it_at_once(side):
  spot = "leftBlindspot" if side < 0 else "rightBlindspot"
  blinker = "leftBlinker" if side < 0 else "rightBlinker"
  for change, returns in (({"torque": -800}, False), ({spot: True}, False), ({blinker: False}, False), ({"steeringPressed": True, "torque": 1500}, True)):
    rows, _ = drive(side, fade=-0.5, at=lambda t, c=change: {"car": c} if 2.5 <= t < 2.6 else {})
    push, t = rows[:, 1], rows[:, 0]
    assert push[t < 2.5][-1] > 0.05
    assert not push[(t >= 2.5) & (t < 2.6)].any()
    assert push[t >= 2.6].any() == returns   # only a push into the change may be followed by more help


@pytest.mark.parametrize("side", SIDES)
def test_hands_resting_on_the_wheel_do_not_stop_it(side):
  rows, _ = drive(side, at=lambda t: {"car": {"torque": -400}})
  assert rows[:, 1].max() > 0.1


@pytest.mark.parametrize("side", SIDES)
def test_soft_conditions_fade_it_out(side):
  for change in ({"desire": 0.4}, {"std": 0.3}, {"move": 0.0}, {"outer": 1.9}):
    rows, _ = drive(side, fade=-0.5, seconds=4.0, at=lambda t, c=change: {"model": c} if t >= 2.5 else {})
    push, t = rows[:, 1], rows[:, 0]
    assert push[t < 2.5][-1] > 0.05
    assert np.diff(push).min() >= -lcf.RAMP_DOWN * 0.01 - 1e-9
    assert not push[t > 2.9].any()


def test_time_limit_stale_model_and_renumbered_lines():
  slow = {"distance": 9.0, "rate": 0.1, "fade": 0.0}
  assert drive(seconds=6.0, **slow)[0][-1, 1] > 0.0
  assert drive(seconds=7.0, **slow)[0][-1, 1] == 0.0
  helper = LaneChangeFinish()
  for ns, distance, done in ((1, 0.8, False), (50_000_001, 0.7, False), (100_000_001, 3.9, True)):   # the line was crossed between two frames
    helper.update(enabled=True, active=True, model=model(distance=distance), model_ns=ns, CS=car(), curvature=0.0)
    assert helper.done is done
  helper = LaneChangeFinish()
  for ns, done in ((1, False), (300_000_001, True)):
    helper.update(enabled=True, active=True, model=model(), model_ns=ns, CS=car(), curvature=0.0)
    assert helper.done is done


def test_broken_model_arrays_end_it_without_an_exception():
  for broken in ({"laneLines": []}, {"roadEdges": []}, {"laneLineStds": []}, {"orientation": NS(z=[])}):
    seen = model()
    for name, value in broken.items():
      setattr(seen, name, value)
    helper = LaneChangeFinish()
    assert helper.update(enabled=True, active=True, model=seen, model_ns=1, CS=car(), curvature=0.0) == 0.0 and helper.done


def test_each_change_starts_fresh():
  _, helper = drive(at=lambda t: {"car": {"leftBlindspot": True}})
  assert helper.done
  drive(seconds=0.05, state=log.LaneChangeState.off, helper=helper)
  assert not helper.done and helper.accel == 0.0
  assert drive(helper=helper)[0][:, 1].max() > 0.1


def test_document_field_only_when_on_and_old_documents_read():
  assert "finishStalled" not in to_value(LaneChangePolicy())
  on = replace(LaneChangePolicy(), finish_stalled=True)
  document = to_value(on)
  assert document["version"] == DOCUMENT_VERSION and document["finishStalled"] is True
  assert decode(json.dumps(document).encode()) == on
  everything = replace(on, abort_on_blindspot=True, turn_desires=True, turn_desire_speed_mps=7.123456789012345, minimum_speed_mps=11.123456789012345)
  raw = json.dumps(to_value(everything), separators=(",", ":")).encode()
  assert decode(raw) == everything and len(raw) <= 512
  old = decode(json.dumps(to_value(LaneChangePolicy())).encode())
  assert old is not None and old.finish_stalled is False
  for value in (1, 0, "true", None):
    assert decode(json.dumps({**document, "finishStalled": value}).encode()) is None
  v6 = {**document, "version": 6}
  assert decode(json.dumps(v6).encode()) is None
  with pytest.raises(ValueError):
    to_value(replace(LaneChangePolicy(), finish_stalled=1))


def test_switching_off_is_immediate_and_on_waits_for_the_next_change():
  saved = [SavedLaneChange(b"on", replace(LaneChangePolicy(), finish_stalled=True))]
  live = LiveLaneChangePolicy(None, now_ns=1, settings_reader=lambda: saved[0])
  assert live.sample(2, signaling=True, maneuver_active=True).finish_stalled
  saved[0] = SavedLaneChange(b"off", LaneChangePolicy())
  assert not live.sample(3, signaling=True, maneuver_active=True).finish_stalled
  saved[0] = SavedLaneChange(b"on", replace(LaneChangePolicy(), finish_stalled=True))
  assert not live.sample(4, signaling=True, maneuver_active=True).finish_stalled
  assert live.sample(5).finish_stalled


def controls_run(monkeypatch, tmp_path, policy, *, candidate=CAR.HONDA_ACCORD, angle=True, side=-1, drop=False):
  """Real Controls.state_control through a stalled change; returns the published curvatures."""
  from openpilot.selfdrive.controls.controlsd import Controls
  monkeypatch.setenv("SIMULATION", "1")
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))
  with OpenpilotPrefix():
    cp = CarInterface.get_params(candidate, gen_empty_fingerprint(), [], True, False, False)
    if angle:
      cp.flags |= int(HondaFlags.MEPS_ANGLE_MODE)
      cp.steerControlType = structs.CarParams.SteerControlType.angle
    params = Params()
    params.put("CarParams", cp.to_bytes(), block=True)
    if policy is not None:
      params.put(KEY, to_value(policy), block=True)
    controls = Controls()
    assert (controls.lane_change_finish is not None) == (angle and candidate == CAR.HONDA_ACCORD)
    if drop:
      controls.lane_change_finish = None
    out = []   # a straight road: the steering angle of these messages is 0
    for tick in range(300):
      t = 1.0 + tick * 0.01
      state = messaging.new_message("carState", valid=True)
      cs = state.carState
      cs.vEgo, cs.canValid, cs.gearShifter = V, True, "drive"
      cs.leftBlinker, cs.rightBlinker = side < 0, side > 0
      selfdrive = messaging.new_message("selfdriveState", valid=True)
      selfdrive.selfdriveState.enabled = selfdrive.selfdriveState.active = True
      messages = [state, selfdrive, messaging.new_message("longitudinalPlan", valid=True)]
      if tick % 5 == 0:
        event = messaging.new_message("modelV2", valid=True)
        seen, m = model(side, distance=1.2, rate=0.2), event.modelV2
        m.meta.laneChangeState, m.meta.laneChangeDirection = "laneChangeStarting", "left" if side < 0 else "right"
        m.meta.desireState = seen.meta.desireState
        m.laneLines = [{"x": x.x.tolist(), "y": x.y.tolist()} for x in seen.laneLines]
        m.laneLineStds, m.roadEdges = seen.laneLineStds, [{"y": x.y.tolist()} for x in seen.roadEdges]
        m.position.x, m.position.y = seen.position.x.tolist(), seen.position.y.tolist()
        m.orientation.z, m.orientationRate.z = seen.orientation.z.tolist(), seen.orientationRate.z.tolist()
        m.action.desiredCurvature = seen.action.desiredCurvature
        messages.append(event)
      for msg in messages:
        msg.logMonoTime = int(t * 1e9)
      controls.sm.update_msgs(t, [messaging.log_from_bytes(msg.to_bytes()) for msg in messages])
      command, _ = controls.state_control()
      assert command.latActive
      out.append(controls.desired_curvature)
    return np.array(out)


@pytest.mark.parametrize("side", SIDES)
def test_controls_adds_it_only_with_the_switch_on(side, monkeypatch, tmp_path):
  on = replace(LaneChangePolicy(), finish_stalled=True)
  def run(policy, **kwargs):
    return controls_run(monkeypatch, tmp_path, policy, side=side, **kwargs)
  before = run(None, drop=True)
  assert run(None).tobytes() == run(LaneChangePolicy()).tobytes() == before.tobytes()
  assert run(replace(on, auto_lane_change=True)).tobytes() == before.tobytes()   # changes that may start without a nudge
  added = side * (run(on) - before) * V ** 2
  assert added.min() >= -1e-9 and 0.2 < added.max() <= MAX_ACCEL + 1e-6
  assert np.diff(added).max() <= RAMP_UP * 0.01 + 1e-6


def test_other_cars_have_no_helper(monkeypatch, tmp_path):
  on = replace(LaneChangePolicy(), finish_stalled=True)
  for candidate in (CAR.HONDA_ACCORD, CAR.HONDA_CIVIC_BOSCH):
    runs = [controls_run(monkeypatch, tmp_path, policy, candidate=candidate, angle=False) for policy in (None, on)]
    assert runs[0].tobytes() == runs[1].tobytes()


def test_curvature_limits_still_apply():
  for previous in (-5e-4, 5e-4):
    limited, _ = clip_curvature(V, previous, previous + MAX_ACCEL / V ** 2, 0.0)
    assert abs(limited - previous) <= MAX_LATERAL_JERK / V ** 2 * 0.01 + 1e-12
