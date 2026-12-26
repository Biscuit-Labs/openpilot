"""Startup choice for the radar relay (opendbc car/honda/radar_relay.py).

RadarRelay (default off) is read once, in card's pre-create hook, before the car interface, its controller and the first CarParams
exist: the relay changes what openpilot sends and the safety word, so a change takes effect at the next car start. An unreadable setting
is the default.

interface._get_params marks a patched radar from its firmware (HondaFlags.RADAR_RELAY_FW), so a stock radar never gets the relay even
with the setting on. This hook sets HondaFlags.RADAR_RELAY and the RADAR_RELAY safety bits. Never together with the Insight's signed gas,
which card selects after this hook and only on a word without the relay (values.configure_insight_gas_offset).

Two more settings are read here, both for a v6 radar only: RadarRelayOwnGas (default off) and the hidden RadarRelayV5Frames (default
off), which keeps the v5 frames for the whole drive.
"""
from opendbc.car.honda.radar_relay import RADAR_OWN_GAS_PARAM, RADAR_RELAY_PARAM, RADAR_V5_FRAMES_PARAM

DEFAULT = False


def requested(params, key=RADAR_RELAY_PARAM) -> bool:
  try:
    value = params.get(key, return_default=True)
  except Exception:   # unknown key (params library not rebuilt), unreadable file
    return DEFAULT
  return DEFAULT if value is None else bool(value)


def prepare(cp, params):
  from opendbc.car.honda.values import HondaFlags, HondaSafetyFlags
  if not requested(params):
    return cp
  if (cp.flags & HondaFlags.RADAR_RELAY_FW and (cp.flags & HondaFlags.BOSCH) and
      not (cp.flags & (HondaFlags.BOSCH_RADARLESS | HondaFlags.INSIGHT_GAS_OFFSET)) and cp.openpilotLongitudinalControl):
    cp.flags |= HondaFlags.RADAR_RELAY.value
    cp.safetyConfigs[-1].safetyParam |= HondaSafetyFlags.RADAR_RELAY.value
    if requested(params, RADAR_OWN_GAS_PARAM):
      cp.flags |= HondaFlags.RADAR_OWN_GAS.value
    if requested(params, RADAR_V5_FRAMES_PARAM):
      cp.flags |= HondaFlags.RADAR_RELAY_V5.value
  return cp
