"""Coast to Set Speed (HondaCoastToSetSpeed) and Coast Behind Far Cars (HondaLeadCoast): the rules, for both longitudinal planners.

Used as a base class by StarPilot's planner (selfdrive/controls/lib/longitudinal_planner.py) and openpilot's
(starpilot/longitudinal/upstream/planner.py). The planner owns self.mpc, self.fcw and self.force_stop_plan (None = no plan).
"""
import math

import numpy as np

from opendbc.car import ACCELERATION_DUE_TO_GRAVITY
from opendbc.car.honda.bosch_coast_learner import CivicCoastLearner, coast_prior
from opendbc.car.honda.bosch_longitudinal import bosch_a_harness
from openpilot.cereal import log
from openpilot.starpilot.longitudinal.downhill_coast import speed_error

LongitudinalPlanSource = log.LongitudinalPlan.LongitudinalPlanSource

# Coast to Set Speed (HondaCoastToSetSpeed, default off): after the driver lowers the set speed, the cruise plan
# coasts at the learned coast decel instead of braking, while nothing else (lead, stop, curve, ceiling, e2e, FCW)
# asks for the brakes. The lead/stop/e2e/FCW plans are never capped.
COAST_TO_SET_MARGIN_MPS = 0.3
COAST_TO_SET_LEAD_FOLLOW_S = 3.0
COAST_TO_SET_LEAD_MIN_GAP_M = 40.0
COAST_TO_SET_LEAD_OPENING_MPS = 0.5
COAST_TO_SET_NOT_SLOWING_ACCEL = -0.05
COAST_TO_SET_NOT_SLOWING_S = 2.0
COAST_TO_SET_DECEL_MIN = 0.15
COAST_TO_SET_DECEL_MAX = 0.5
COAST_TO_SET_DECEL_FALLBACK = 0.3

# Coast Behind Far Cars (HondaLeadCoast, default off): while a far lead limits the plan and coasting alone keeps a
# safe gap, the lead candidate coasts at the learned coast decel instead of braking; the cruise (Coast to Set Speed
# owns it), e2e, stop, curve and FCW plans are never capped by it.
LEAD_COAST_MIN_SPEED_MPS = 5.0
LEAD_COAST_MIN_GAP_M = 10.0
LEAD_COAST_GAP_FLOOR_M = 20.0
LEAD_COAST_STOP_DISTANCE_M = 6.0  # the planners' STOP_DISTANCE, on top of the follow time


class HondaCoastRules:
  def init_coast(self, CP, dt, coast_to_set_speed, lead_coast):
    # Coast to Set Speed (HondaCoastToSetSpeed) and Coast Behind Far Cars (HondaLeadCoast), both read once at start
    # like BoschCoastPreference: Honda Bosch-A with openpilot longitudinal only; inert on every other car. The coast
    # decel is the car's own trusted learner fit (HondaCoastC0/C2/Samples, same trust rule as Coast Before Braking),
    # else a fixed 0.3 m/s^2.
    self.coast_gate = False
    try:
      self.coast_gate = (CP is not None and CP.brand == "honda" and CP.openpilotLongitudinalControl
                         and bosch_a_harness(CP))
    except Exception:
      self.coast_gate = False
    self.coast_to_set = bool(coast_to_set_speed) and self.coast_gate
    self.lead_coast = bool(lead_coast) and self.coast_gate
    self.coast_to_set_learner = None
    if self.coast_gate:  # also for Coast Downhills, which can be switched on while driving
      from openpilot.common.params import Params
      try:
        params = Params()
        stored = (float(params.get("HondaCoastC0", return_default=True)),
                  float(params.get("HondaCoastC2", return_default=True)),
                  int(params.get("HondaCoastSamples", return_default=True)))
      except Exception:  # unreadable or malformed: the learner keeps its prior and stays untrusted (fallback decel)
        stored = (None, None, None)
      self.coast_to_set_learner = CivicCoastLearner(dt, coast_prior(CP.carFingerprint))
      self.coast_to_set_learner.load(*stored)
    self.coast_to_set_not_slowing = False  # downhill deactivation: coasting is not slowing the car
    self.coast_to_set_not_slowing_s = 0.0

  def _stop_forcing(self):
    return self.force_stop_plan is not None and self.force_stop_plan.forcing

  def _coast_decel(self, v_ego):
    """The shared coast decel (m/s^2, positive): the car's trusted learner fit clipped to [0.15, 0.5], else the
    0.3 fallback (the learner is not trusted, same trust rule as Coast Before Braking)."""
    decel = self.coast_to_set_learner.coast_decel(v_ego) if self.coast_to_set_learner is not None else None
    if decel is None:
      decel = COAST_TO_SET_DECEL_FALLBACK
    return float(np.clip(decel, COAST_TO_SET_DECEL_MIN, COAST_TO_SET_DECEL_MAX))

  def _downhill_error(self, v_cruise, v_ego, a_ego, pitch, *, limit, delay):
    """Coast Downhills, both planners: downhill_coast.speed_error() with this car's own coast: its level-road coast decel (every car
    without a trusted Honda fit: the 0.3 fallback) plus gravity. While the hill carries the car below the allowance, not slowing down
    says nothing about coasting on the road after it, so Coast to Set Speed does not give up over it."""
    if not math.isfinite(pitch):
      return None
    coast_accel = -self._coast_decel(v_ego) - ACCELERATION_DUE_TO_GRAVITY * math.sin(pitch)
    error = speed_error(v_cruise, v_ego, a_ego, pitch, limit=limit, delay=delay, coast_accel=coast_accel)
    if error is not None and v_ego < limit:
      self.coast_to_set_not_slowing = False
      self.coast_to_set_not_slowing_s = 0.0
    return error

  def _coast_to_set_step(self, v_ego, v_cruise, selected_mps, a_ego, radar_state, reset_state, source=None):
    """Coast to Set Speed: returns the coast decel (m/s^2) while active, else None. The cruise plan's lower limit is
    capped at -decel for this cycle; the lead, stop, e2e and FCW plans are never capped (they win the candidate
    minimum whenever they ask for more). RELEASE is instant: a lead in the gate, the plan source leaving 'cruise',
    any ceiling/stop/curve limit on v_cruise, FCW, or the not-slowing deactivation below.
    source: the plan source the planner chose last cycle. The planner must keep it from before mpc.update(), which
    sets mpc.source to lead0 / lead1 on every solve; None reads mpc.source as it is now."""
    if reset_state:
      self.coast_to_set_not_slowing = False
      self.coast_to_set_not_slowing_s = 0.0
      return None
    lead_in_gate = any(lead.present and lead.dRel < max(COAST_TO_SET_LEAD_FOLLOW_S * v_ego, COAST_TO_SET_LEAD_MIN_GAP_M) and
                       lead.vRel <= COAST_TO_SET_LEAD_OPENING_MPS
                       for lead in (radar_state.leadOne, radar_state.leadTwo))
    source = self.mpc.source if source is None else source
    if (source != LongitudinalPlanSource.cruise or v_cruise != selected_mps or
        v_ego <= v_cruise + COAST_TO_SET_MARGIN_MPS or self.fcw or self._stop_forcing() or lead_in_gate):
      self.coast_to_set_not_slowing_s = 0.0
      if v_ego <= v_cruise + COAST_TO_SET_MARGIN_MPS:
        self.coast_to_set_not_slowing = False  # back at the set speed: normal braking resumes
      return None
    if self.coast_to_set_not_slowing:
      # downhill: a_ego stayed above -0.05 for 2 s, coasting does not slow the car; deactivated until v_ego <= v_cruise + margin
      return None
    if a_ego > COAST_TO_SET_NOT_SLOWING_ACCEL:
      self.coast_to_set_not_slowing_s += self.dt
      if self.coast_to_set_not_slowing_s >= COAST_TO_SET_NOT_SLOWING_S:
        self.coast_to_set_not_slowing = True
        return None
    else:
      self.coast_to_set_not_slowing_s = 0.0
    return self._coast_decel(v_ego)

  def _coast_to_set_seed(self, v_ego, v_cruise, selected_mps, radar_state):
    """The coast decel for the planners' engage init (Stock Brake Feel: a_cruise starts at the cruise target while long is off or
    the driver is on the gas), else None. Without it, letting go of the gas above the set speed starts at full cruise
    braking and the rule can only ease that out. Called on reset frames only, after _coast_to_set_step cleared the timers."""
    if not self.coast_to_set:
      return None
    return self._coast_to_set_step(v_ego, v_cruise, selected_mps, -1.0, radar_state, False, source=LongitudinalPlanSource.cruise)

  def _lead_coast_metrics(self, v_ego, radar_state, source=None, follow_s=None):
    """The limiting lead of the plan source (lead0 -> leadOne, lead1 -> leadTwo) and its kinematics:
    a_need (signed decel needed to hold the 1 s / 10 m gap), the minimum gap a coast at -c would reach (a
    braking lead keeps braking, a speeding-up lead gets no credit) and the safety floor. None when the plan is not
    lead-limited or the lead is absent.
    source defaults to self.mpc.source: after mpc.update() that is the lead the solve was limited by."""
    source = self.mpc.source if source is None else source
    if source == LongitudinalPlanSource.lead0:
      lead = radar_state.leadOne
    elif source == LongitudinalPlanSource.lead1:
      lead = radar_state.leadTwo
    else:
      return None  # the lead candidate is not the limiting plan
    if not lead.present:
      return None
    c = self._coast_decel(v_ego)
    gap_min = max(1.0 * v_ego, LEAD_COAST_MIN_GAP_M)
    dRel, vRel = lead.dRel, lead.vRel
    if dRel <= gap_min:
      a_need = -math.inf
    elif vRel >= 0.0:
      a_need = 0.0
    else:
      a_need = -(vRel ** 2) / (2.0 * (dRel - gap_min))
    closing_decel = c + min(lead.aLeadK, 0.0)
    if closing_decel <= 0.0:
      pred_min_gap = 0.0
    elif vRel < 0.0:
      pred_min_gap = dRel - vRel ** 2 / (2.0 * closing_decel)
    else:
      pred_min_gap = dRel
    v_lead = v_ego + vRel
    gap_floor = max(1.2 * v_lead, LEAD_COAST_GAP_FLOOR_M)
    if follow_s is not None:  # never coast closer than the distance the planner itself would settle at behind this lead
      gap_floor = max(gap_floor, follow_s * v_lead + LEAD_COAST_STOP_DISTANCE_M)
    return {'c': c, 'a_need': a_need, 'pmg': pred_min_gap, 'gfl': gap_floor}

  def _lead_coast_step(self, v_ego, radar_state, reset_state, *, standstill: bool, stopping: bool, source=None, follow_s=None):
    """Coast Behind Far Cars (HondaLeadCoast): returns the coast decel (m/s^2) while the lead rule is ACTIVE, else
    None. The lead candidate's accel is capped at -decel for this cycle; the cruise, e2e, stop, curve and FCW plans
    are never capped (Coast to Set Speed owns the cruise plan). RELEASE is instant: any condition failing this
    cycle releases it. Evaluated after mpc.update(), so with the lead that limits this cycle's solve, and the same
    radar state the MPC sees. follow_s: the follow time of the driving personality."""
    if reset_state:
      return None
    m = self._lead_coast_metrics(v_ego, radar_state, source=source, follow_s=follow_s)
    if m is None:
      return None
    if v_ego <= LEAD_COAST_MIN_SPEED_MPS or standstill or stopping or self.fcw or self._stop_forcing():
      return None
    if m['a_need'] <= -m['c'] or m['pmg'] < m['gfl']:
      return None
    return m['c']
