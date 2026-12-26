"""Openpilot longitudinal through a patched Bosch radar that stays on (HondaFlags.RADAR_RELAY)."""
_RELAY_BITS, _BOSCH_LONG_BIT = 512 | 64, 2   # both bits: 512 alone with BOSCH_LONG is the Insight's signed gas (514, 2594)
_NOT_CLASSIC_BITS = 8 | 16 | 1024   # radarless, CAN FD, alternate-radar AOL


def relay_param_mask(param: int) -> int:
  """The relay bits (512 | 64) of a Honda Bosch safety param (honda.h honda_param_is_relay), 0 when the word has no relay.
  512 without 64 is the Insight's signed gas (514, 2594) or StarPilot's STOCK_TJA (512, 513, 1570, 1571); 64 with 16 is the
  CAN FD Accord's MVL word (80, 81)."""
  wanted = _RELAY_BITS | _BOSCH_LONG_BIT
  return _RELAY_BITS if (param & (wanted | _NOT_CLASSIC_BITS)) == wanted else 0
