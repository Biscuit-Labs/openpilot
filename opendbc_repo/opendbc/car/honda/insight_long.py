from opendbc.car import DT_CTRL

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
