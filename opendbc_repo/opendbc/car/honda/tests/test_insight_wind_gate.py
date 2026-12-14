"""Insight gas-offset wind learning gate (adapted from Zakaria PR #13). Insight with the offset ON only."""
import math
from types import SimpleNamespace

import pytest

from opendbc.car import gen_empty_fingerprint, structs
from opendbc.car.honda import bosch_gas_alpha
from opendbc.car.honda.bosch_longitudinal import BoschLongitudinal
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, CarControllerParams, HondaSafetyFlags

SM = structs.CarParams.SafetyModel
SPEED = 20.0


@pytest.fixture(autouse=True)
def isolated_gas_alpha(tmp_path, monkeypatch):
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))


def owner(car=CAR.HONDA_INSIGHT, offset=True):
  cp = CarInterface.get_params(car, gen_empty_fingerprint(), [], True, False, False)
  cp.fingerprintSource = structs.CarParams.FingerprintSource.can
  if offset:
    cp.safetyConfigs[0].safetyModel = SM.hondaInsightGasOffset
    cp.safetyConfigs[0].safetyParam = int(HondaSafetyFlags.BOSCH_LONG)
  ctrl = BoschLongitudinal(cp, CarControllerParams(cp))
  ctrl.set_factors(1.0, 1.0)
  return ctrl


def frame_in(accel=0.5, measured=0.0, **over):
  cc = structs.CarControl(enabled=True, longActive=True)
  cc.actuators.longControlState = structs.CarControl.Actuators.LongControlState.pid
  cc.orientationNED = [0.0, 0.0, 0.0]
  out = dict(vEgo=SPEED, aEgo=measured, gasPressed=False, brakePressed=False, canValid=True, standstill=False,
             stockAeb=False, brakeHoldActive=False, parkingBrake=False)
  out.update(over)
  return cc, SimpleNamespace(out=SimpleNamespace(**out)), accel


def run(ctrl, n, start=0, word=300, accel=0.5, measured=0.0, braking=False, force=None, **over):
  """n ACC frames (every other control frame); returns the next control frame."""
  frame = start
  for _ in range(n):
    cc, cs, acc = frame_in(accel, measured, **over)
    _, _, f, _ = ctrl.update(cc, cs, acc)
    cmds = [(0x1DF, int(word).to_bytes(2, "big", signed=True) + bytes(6), 1)]
    ctrl.learn_insight_wind(cc, cs, cmds, f if force is None else force, braking, frame)
    frame += 2
  return frame


DELAY_FRAMES = 25  # longitudinalActuatorDelay 0.5 s / 20 ms ACC period


def test_gate_only_on_offset_insight():
  assert owner(offset=True).insight_wind_gate
  assert not owner(offset=False).insight_wind_gate
  assert not owner(CAR.HONDA_CIVIC_BOSCH, offset=False).insight_wind_gate
  assert not owner(CAR.HONDA_CRV_5G, offset=False).insight_wind_gate


def test_offset_off_insight_keeps_inline_learning_and_gate_is_inert():
  ctrl = owner(offset=False)
  run(ctrl, 3)
  assert ctrl.bosch_wind_factor > 1.0  # shared inline update, unchanged
  before = ctrl.bosch_wind_factor
  cc, cs, _ = frame_in()
  ctrl.learn_insight_wind(cc, cs, [(0x1DF, bytes([1, 0]) + bytes(6), 1)], 5.0, False, 1000)
  assert ctrl.bosch_wind_factor == before


def test_offset_on_inline_wind_update_is_replaced_by_the_gate():
  ctrl = owner()
  cc, cs, acc = frame_in()
  for _ in range(5):
    ctrl.update(cc, cs, acc)
  assert ctrl.bosch_wind_factor == 1.0  # update() alone never moves it


def test_waits_for_sustained_propulsion_then_learns_up():
  ctrl = owner()
  run(ctrl, DELAY_FRAMES)  # the run starts at frame 0; 25 ACC frames = 48 control frames = 0.48 s
  assert ctrl.bosch_wind_factor == 1.0
  run(ctrl, 3, start=2 * DELAY_FRAMES)
  assert ctrl.bosch_wind_factor > 1.0


def test_rate_and_bounds_are_the_existing_insight_tune():
  ctrl = owner()
  assert ctrl.wind_learn_speed == 3000.0 and ctrl.wind_bounds == (0.5, 1.5)
  run(ctrl, DELAY_FRAMES + 1)
  f = run(ctrl, 1, start=2 * (DELAY_FRAMES + 1))
  step = 1.0 + ctrl.last_wind_brake / 3000.0
  before = ctrl.bosch_wind_factor
  run(ctrl, 1, start=f)
  assert ctrl.bosch_wind_factor == pytest.approx(before * step)
  ctrl.bosch_wind_factor = 1.5
  run(ctrl, 1, start=f + 2)
  assert ctrl.bosch_wind_factor == 1.5  # upper bound


def test_downward_learning_when_measured_accel_is_high():
  ctrl = owner()
  f = run(ctrl, DELAY_FRAMES + 2, measured=1.5)
  assert ctrl.bosch_wind_factor < 1.0
  assert f > 0


@pytest.mark.parametrize("word", [0, -128, -1, -30000])
def test_nonpositive_packed_gas_never_trains(word):
  ctrl = owner()
  run(ctrl, 2 * DELAY_FRAMES, word=word)
  assert ctrl.bosch_wind_factor == 1.0


def test_positive_demand_with_zero_packed_gas_cannot_train():
  ctrl = owner()
  run(ctrl, 2 * DELAY_FRAMES, word=0, accel=2.0)  # force > 0 but the wire word is a coast/zero word
  assert ctrl.bosch_wind_factor == 1.0


INVALID = [
  ("brake_latch", dict(braking=True)),
  ("gas_pressed", dict(gasPressed=True)),
  ("brake_pressed", dict(brakePressed=True)),
  ("can_invalid", dict(canValid=False)),
  ("standstill", dict(standstill=True)),
  ("stock_aeb", dict(stockAeb=True)),
  ("brake_hold", dict(brakeHoldActive=True)),
  ("parking_brake", dict(parkingBrake=True)),
  ("nan_vego", dict(vEgo=math.nan)),
  ("zero_vego", dict(vEgo=0.0)),
  ("nan_aego", dict(measured=math.nan)),
  ("force_zero", dict(force=0.0)),
  ("force_nonfinite", dict(force=math.nan)),
]


@pytest.mark.parametrize("name,over", INVALID, ids=[n for n, _ in INVALID])
def test_invalid_sample_never_trains_and_resets_the_run(name, over):
  ctrl = owner()
  run(ctrl, 3 * DELAY_FRAMES, **over)
  assert ctrl.bosch_wind_factor == 1.0
  # a valid run learned, then one bad sample: the next valid frames must wait the delay again
  ctrl = owner()
  f = run(ctrl, DELAY_FRAMES + 3)
  assert ctrl.bosch_wind_factor > 1.0
  learned = ctrl.bosch_wind_factor
  f = run(ctrl, 1, start=f, **over)
  assert ctrl.bosch_wind_factor == learned
  run(ctrl, DELAY_FRAMES - 2, start=f)
  assert ctrl.bosch_wind_factor == learned


def test_not_enabled_or_not_pid_or_bad_pitch():
  for mut in ("disabled", "state", "pitch_nan", "no_pitch"):
    ctrl = owner()
    frame = 0
    for _ in range(3 * DELAY_FRAMES):
      cc, cs, acc = frame_in()
      if mut == "disabled":
        cc.enabled = False
      elif mut == "state":
        cc.actuators.longControlState = structs.CarControl.Actuators.LongControlState.stopping
      elif mut == "pitch_nan":
        cc.orientationNED = [0.0, math.nan, 0.0]
      else:
        cc.orientationNED = []
      _, _, f, _ = ctrl.update(cc, cs, acc)
      ctrl.learn_insight_wind(cc, cs, [(0x1DF, (300).to_bytes(2, "big") + bytes(6), 1)], f, False, frame)
      frame += 2
    assert ctrl.bosch_wind_factor == 1.0, mut


def test_skipped_acc_frame_breaks_the_run():
  ctrl = owner()
  f = run(ctrl, DELAY_FRAMES + 3)
  learned = ctrl.bosch_wind_factor
  assert learned > 1.0
  run(ctrl, DELAY_FRAMES - 2, start=f + 2)  # one skipped ACC frame
  assert ctrl.bosch_wind_factor == learned


def test_force_ceiling_blocks_upward_but_not_downward():
  ctrl = owner()
  top = ctrl.params.BOSCH_ACCEL_MAX
  run(ctrl, 3 * DELAY_FRAMES, force=top + 0.1)
  assert ctrl.bosch_wind_factor == 1.0
  run(ctrl, 3 * DELAY_FRAMES, measured=1.5, force=top + 0.1)
  assert ctrl.bosch_wind_factor < 1.0


def test_actual_gas_limit_not_force_limit():
  ctrl = owner()
  cc, cs, acc = frame_in()
  frame = 0
  for _ in range(3 * DELAY_FRAMES):
    _, _, f, _ = ctrl.update(cc, cs, acc)
    ctrl.gas = float(ctrl.params.BOSCH_GAS_LOOKUP_V[-1]) - 0.4  # rounds up to the last table entry
    ctrl.learn_insight_wind(cc, cs, [(0x1DF, (300).to_bytes(2, "big") + bytes(6), 1)], 1.0, False, frame)
    frame += 2
  assert ctrl.bosch_wind_factor == 1.0
  ctrl.gas = float(ctrl.params.BOSCH_GAS_LOOKUP_V[-1]) - 0.6  # rounds below it: learning resumes
  for _ in range(3 * DELAY_FRAMES):
    ctrl.learn_insight_wind(cc, cs, [(0x1DF, (300).to_bytes(2, "big") + bytes(6), 1)], 1.0, False, frame)
    frame += 2
  assert ctrl.bosch_wind_factor > 1.0


@pytest.mark.parametrize("flag", ["coast_in", "launch_window_open", "launch_open"])
def test_coast_and_launch_windows_never_train(flag):
  ctrl = owner()
  cc, cs, acc = frame_in()
  frame = 0
  for _ in range(3 * DELAY_FRAMES):
    _, _, f, _ = ctrl.update(cc, cs, acc)
    setattr(ctrl, flag, True)
    ctrl.learn_insight_wind(cc, cs, [(0x1DF, (300).to_bytes(2, "big") + bytes(6), 1)], f, False, frame)
    frame += 2
  assert ctrl.bosch_wind_factor == 1.0
