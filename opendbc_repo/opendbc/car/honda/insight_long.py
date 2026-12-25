import math
from collections import deque

from opendbc.car import DT_CTRL, structs
from opendbc.car.honda.values import CarControllerParams

LongCtrlState = structs.CarControl.Actuators.LongControlState

# Insight brake request hysteresis on the pedal force (Zakaria 65bc23f57f): on below -0.12, off above -0.02, held in between.
INSIGHT_BRAKE_FORCE_ON = -0.12
INSIGHT_BRAKE_FORCE_RELEASE = -0.02
# Low-pass time constant (s) on hill_brake (sin(pitch)*g) seen by the Insight brake latch so short pitch bumps at
# steady speed do not flicker BRAKE_REQUEST (39:57-40:12 replay: 16 -> 4 transitions; 14-segment short holds < 1 s: 6 -> 1),
# while leaving accel itself unfiltered.
INSIGHT_BRAKE_HILL_TAU_S = 0.5


def update_insight_braking(braking: bool, gas_pedal_force: float, long_active: bool) -> bool:
  if not long_active:
    return False
  if braking:
    return gas_pedal_force <= INSIGHT_BRAKE_FORCE_RELEASE
  return gas_pedal_force < INSIGHT_BRAKE_FORCE_ON


class InsightCoastLog:
  """Log only, never actuates: nothing here is read back by the controller.

  Coast = long control active, no brake request (BoschLongitudinal's braking output is False) and no positive gas
  command on the wire. hondacan sends BoschLongitudinal's gas only while gas_force > min_gas (otherwise -30000), so
  the sent gas is gas_cmd if gas_force > min_gas else not positive; coast needs that to be <= 0. update() returns one
  log line on coast entry and one on exit, otherwise None, so the 50 Hz loop logs per event, not per frame."""

  def __init__(self, min_gas: float):
    self.min_gas = min_gas
    self.coasting = False
    self.start_frame = 0
    self.min_force = 0.0

  def update(self, frame, long_active, braking, gas_force, accel, gas_cmd, wind, hill, v_ego, a_ego, pitch, set_speed):
    sent_gas = gas_cmd if gas_force > self.min_gas else 0.0
    coast = bool(long_active) and not braking and sent_gas <= 0.0
    msg = None
    if coast and not self.coasting:
      self.start_frame = frame
      self.min_force = gas_force
      fields = (f"force={gas_force:.3f}", f"accel={accel:.3f}", f"wind={wind:.3f}", f"hill={hill:.3f}", f"gas={gas_cmd:.1f}",
                f"brake={int(bool(braking))}", f"vEgo={v_ego:.2f}", f"aEgo={a_ego:.3f}", f"pitch={pitch:.4f}", f"set={set_speed:.2f}")
      msg = "INSIGHT_COAST enter " + " ".join(fields)
    elif coast:
      self.min_force = min(self.min_force, gas_force)
    elif self.coasting:
      reason = "inactive" if not long_active else ("brake" if braking else "gas")
      fields = (f"reason={reason}", f"dur={(frame - self.start_frame) * DT_CTRL:.2f}s", f"min_force={self.min_force:.3f}",
                f"vEgo={v_ego:.2f}", f"set={set_speed:.2f}")
      msg = "INSIGHT_COAST exit " + " ".join(fields)
    self.coasting = coast
    return msg


OVERSHOOT_ACCEL = -0.05         # m/s^2: below this request while over set speed + margin, gas is withheld
OVERSHOOT_ARM_MARGIN = 0.3      # m/s: over the set speed by more than this arms the rule
OVERSHOOT_RELEASE_MARGIN = 0.1  # m/s: below set + this releases


class InsightLongGuard:
  """Insight only, openpilot long only. update() returns (accel, no_gas).

  Overshoot guard: v > set + OVERSHOOT_ARM_MARGIN with accel < OVERSHOOT_ACCEL withholds gas (coast) while the
  brake latch decides braking as before. Released when accel > 0, v < set + OVERSHOOT_RELEASE_MARGIN, or
  set_speed <= 0 (not valid). accel is always returned unchanged."""

  def __init__(self):
    self.overshoot = False

  def reset(self):
    self.overshoot = False

  def update(self, long_active, v_ego, set_speed, accel):
    if not long_active:
      self.reset()
      return accel, False
    if set_speed > 0.0 and v_ego > set_speed + OVERSHOOT_ARM_MARGIN and accel < OVERSHOOT_ACCEL:
      self.overshoot = True
    elif self.overshoot and (accel > 0.0 or v_ego < set_speed + OVERSHOOT_RELEASE_MARGIN or set_speed <= 0.0):
      self.overshoot = False
    return accel, self.overshoot


class InsightGasAlphaLearner:
  # ACC_CONTROL is sent every other control frame. Require 100 ms of stable
  # near-coast demand, plus clean control history through the response delay.
  STABLE_SAMPLES = 6
  MAX_REQUEST_SPAN = 0.1  # m/s²
  FORCE_SCALE = 1.0  # m/s²
  LEARN_SPEED = 1500.

  def __init__(self, delay):
    samples = delay / (2 * DT_CTRL)
    self.steps = math.floor(samples)
    self.fraction = samples - self.steps
    self.requests = deque(maxlen=max(self.STABLE_SAMPLES, math.ceil(samples) + 1))
    self.in_band = 0
    self.last_frame = -3

  def update(self, frame, alpha, request, measured, force, valid, limited, gas_word, at_set_speed):
    eligible = valid and not limited and gas_word is not None
    if not eligible or frame != self.last_frame + 2:
      self.requests.clear()
      self.in_band = 0
    if not eligible:
      return alpha

    self.last_frame = frame
    self.requests.append(request)
    self.in_band = self.in_band + 1 if -0.5 < force - alpha < 0.1 else 0
    assert self.requests.maxlen is not None
    if self.in_band < self.STABLE_SAMPLES or len(self.requests) < self.requests.maxlen:
      return alpha

    error = request - measured
    if not self.confirmed_error(self.requests, measured) or (at_set_speed and gas_word > 0 and error > 0.):
      return alpha

    # The multiplier update is proportional to force and acts on force again.
    # Give the bias less weight where the multiplier has more influence.
    weight = max(0., 1. - (max(0., force) / self.FORCE_SCALE) ** 2)
    correction = min(1., max(-1., weight * error)) / self.LEARN_SPEED
    return float(min(0.4, max(0., alpha + correction)))

  def confirmed_error(self, requests, measured):
    recent = list(requests)[-self.STABLE_SAMPLES:]
    lo, hi = min(recent), max(recent)
    if hi - lo > self.MAX_REQUEST_SPAN or lo <= measured <= hi:
      return 0.

    # 250 ms falls between sends 12 and 13. Require agreement on direction.
    delayed = requests[-1 - self.steps]
    if self.fraction:
      delayed += self.fraction * (requests[-2 - self.steps] - delayed)
    error = delayed - measured
    return error if error * (requests[-1] - measured) > 0. else 0.


class InsightGasFactorLearner:
  """Zakaria's gas factor learner. Uses the bias learner's stability window, but only on positive propulsion on the wire:
  a signed coast is never a gain observation."""
  LEARN_SPEED = 150.
  MIN_FACTOR, MAX_FACTOR = .1, 3.

  def __init__(self, delay):
    samples = delay / (2 * DT_CTRL)
    self.steps = math.floor(samples)
    self.fraction = samples - self.steps
    self.history = deque(maxlen=max(InsightGasAlphaLearner.STABLE_SAMPLES, math.ceil(samples) + 1))
    self.last_frame = -3
    self.before_max = None

  def reset(self):
    self.history.clear()
    self.before_max = None

  def delayed(self, index):
    value = self.history[-1 - self.steps][index]
    if self.fraction:
      value += self.fraction * (self.history[-2 - self.steps][index] - value)
    return value

  def update(self, frame, factor, request, measured, force, valid, limited, gas_word):
    if frame != self.last_frame + 2:
      self.reset()
    self.last_frame = frame
    if not valid or limited or gas_word is None or gas_word <= 0 or force <= 0.:
      self.reset()
      return factor

    # At high demand never increase beyond the last unsaturated factor.
    if self.before_max is None or force < CarControllerParams.BOSCH_ACCEL_MAX:
      self.before_max = factor
    self.history.append((request, force))
    assert self.history.maxlen is not None
    if len(self.history) < self.history.maxlen:
      return factor

    recent = [p[0] for p in list(self.history)[-InsightGasAlphaLearner.STABLE_SAMPLES:]]
    lo, hi = min(recent), max(recent)
    if hi - lo > InsightGasAlphaLearner.MAX_REQUEST_SPAN or lo <= measured <= hi:
      return factor

    # Learn only the part of the error that the current and the delayed request agree on, scaled by the
    # smaller demand and by the effort actually sent through the linear, unrestricted lookup.
    current = request - measured
    delayed = self.delayed(0) - measured
    if current * delayed <= 0.:
      return factor
    error = min(current, delayed, key=abs)
    effort = min(force, self.delayed(1), factor * force)
    updated = min(self.MAX_FACTOR, max(self.MIN_FACTOR, factor + error * effort / self.LEARN_SPEED))
    if force >= CarControllerParams.BOSCH_ACCEL_MAX:
      return min(self.before_max, updated)
    self.before_max = updated
    return updated


def insight_set_speed(state, hud_control):
  # The Insight can report 0 for the PCM cruise speed with openpilot longitudinal active.
  return state.cruiseState.speed if state.cruiseState.speed > 0.0 else hud_control.setSpeed


def insight_gas_word(commands):
  return next((int.from_bytes(data[:2], "big", signed=True) for addr, data, _ in commands if addr == 0x1DF), None)


class InsightLearners:
  """Learn gas factor, wind and gas bias from the current send and a continuous history of eligible 50 Hz sends."""

  def __init__(self, delay, wind_learn_speed, wind_bounds):
    self.delay = delay
    self.wind_learn_speed = wind_learn_speed
    self.wind_bounds = wind_bounds
    self.alpha = InsightGasAlphaLearner(delay)
    self.factor = InsightGasFactorLearner(delay)
    self.last_propulsion_frame = -3
    self.propulsion_start = 0

  def observe(self, frame, CC, state, commands, *, profile_valid, braking, request, force, gas, limited, drag, params, alpha, wind, factor):
    gas_word = insight_gas_word(commands)
    set_speed = insight_set_speed(state, CC.hudControl)
    valid = (profile_valid and CC.enabled and CC.longActive and CC.actuators.longControlState == LongCtrlState.pid and not braking
             and state.canValid and not state.standstill and not state.gasPressed and not state.brakePressed
             and not state.stockAeb and not state.brakeHoldActive and not state.parkingBrake
             and math.isfinite(state.vEgo) and state.vEgo > 0. and math.isfinite(state.aEgo)
             and len(CC.orientationNED) == 3 and math.isfinite(CC.orientationNED[1])
             and math.isfinite(request) and math.isfinite(force) and math.isfinite(set_speed))
    # Both profiles round the gas word before applying the integer offset.
    at_ceiling = gas >= params.BOSCH_GAS_LOOKUP_V[-1] - .5
    alpha = self.alpha.update(frame, alpha, request, state.aEgo, force, valid and state.vEgo >= 3.,
                              limited or at_ceiling, gas_word, state.vEgo >= set_speed)

    factor = self.factor.update(frame, factor, request, state.aEgo, force, valid, limited or at_ceiling, gas_word)

    # Alpha can learn from coasting. Wind needs sustained propulsion on the wire,
    # even when a positive force becomes a nonpositive word after the offset.
    if not valid or force <= 0. or gas_word is None or gas_word <= 0:
      return alpha, wind, factor
    # Use feedback only after a continuous actuator delay of positive,
    # unconstrained sends. Ramps, overrides and gaps restart the interval.
    error = request - state.aEgo

    if frame != self.last_propulsion_frame + 2:
      self.propulsion_start = frame
    self.last_propulsion_frame = frame
    if state.vEgo >= set_speed - 2. or (frame - self.propulsion_start) * DT_CTRL < self.delay:
      return alpha, wind, factor
    if error == 0. or (error > 0. and (force >= params.BOSCH_ACCEL_MAX or at_ceiling)):
      return alpha, wind, factor
    step = 1. + drag / self.wind_learn_speed
    wind *= step if error > 0. else 1. / step
    lo, hi = self.wind_bounds
    return alpha, min(hi, max(lo, wind)), factor
