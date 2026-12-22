"""Insight signed gas. Select once before CarInterface construction, verify each live Panda receipt."""
import time

from opendbc.car.honda.values import CAR, configure_insight_gas_offset, insight_gas_offset_enabled

MAX_AGE_NS = 1_000_000_000


def supported(states):
  return (len(states) == 1 and states[0].pandaType == "cuatro" and
          getattr(states[0], "hondaInsightGasOffsetSupported", False))


def current_support():
  # Ask for a fresh sample even when the AOL preference just recreated Card's SubMaster.
  from openpilot.cereal import messaging
  sock = messaging.sub_sock("pandaStates", conflate=True, timeout=750)
  msg = messaging.recv_one(sock)
  return (msg is not None and msg.valid and 0 <= time.clock_gettime_ns(time.CLOCK_BOOTTIME) - msg.logMonoTime <= MAX_AGE_NS
          and supported(msg.pandaStates))


def requested(params):
  try:
    return bool(params.get("HondaInsightGasOffset", return_default=True))
  except Exception:  # unknown key (params library not rebuilt), unreadable file: keep the plain gas path
    return False


def prepare(cp, fingerprints, read_support=current_support):
  # The alternate brake layout has a different Panda RX path. A saved car selection
  # alone is insufficient, even with a matching Panda.
  if (cp.carFingerprint == CAR.HONDA_INSIGHT and cp.openpilotLongitudinalControl and
      0x1BE not in fingerprints.get(1, {}) and not cp.fuzzyFingerprint and cp.fingerprintSource != "fixed"
      and read_support()):
    return configure_insight_gas_offset(cp)
  return False


def update_authority(controller, cp, sm, now_ns):
  controller.insight_panda_authority = False
  controller.insight_panda_ready = False
  stamp = sm.logMonoTime["pandaStates"]
  if not (insight_gas_offset_enabled(cp) and sm.valid["pandaStates"] and 0 < stamp <= now_ns <= stamp + MAX_AGE_NS):
    return
  states = sm["pandaStates"]
  cfg = cp.safetyConfigs[0]
  controller.insight_panda_ready = (supported(states) and states[0].safetyModel == cfg.safetyModel and
                                   states[0].safetyParam == cfg.safetyParam and
                                   states[0].alternativeExperience == cp.alternativeExperience)
  if controller.insight_panda_ready:
    ps = states[0]
    controller.insight_panda_authority = (sm.freq_ok["pandaStates"] and ps.controlsAllowed and
                                         not ps.safetyRxChecksInvalid and not ps.heartbeatLost)


def update_state(card, state):
  # Use the same receipt for the state we publish and the ensuing controller apply.
  # controlsAllowed can be false before engagement or during a pedal override.
  # Only loss of the profile or its motion source is a cruise fault here.
  controller = card.CI.CC
  update_authority(controller, card.CP, card.sm, time.clock_gettime_ns(time.CLOCK_BOOTTIME))
  if not hasattr(card.CI.CS, "lowspeed_source"):
    controller.insight_panda_ready = controller.insight_panda_authority = False
  if not controller.insight_panda_ready:
    state.accFaulted = True  # CarEvents blocks entry and immediately disengages active control.
