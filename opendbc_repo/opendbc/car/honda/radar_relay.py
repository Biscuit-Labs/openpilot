"""openpilot longitudinal through a patched Bosch radar that stays on (HondaFlags.RADAR_RELAY). The firmware list is
values.RADAR_RELAY_FW_VERSIONS.

The patched radar reads openpilot's longitudinal request from the steering frame 0x0E4 (STEERING_CONTROL) that it receives on its own
bus. The frame has spare fields the stock radar ignores; the patched radar acts on them and strips them before it passes the frame on to
the powertrain bus:

  byte 2 bit 5 (0x20)  request active (set only while openpilot longitudinal is active)
  byte 2 bit 4 (0x10)  mute: the radar stops relaying its own 0x0E4 while set
  byte 3 bit 7         hold flag
  byte 3 bits 6:0      signed 7-bit request, units of 0.125 m/s^2

The radar carries the request out through its stock output stage and keeps its own AEB, so openpilot must stop sending 0x1DF / 0x1EF /
0x30C / 0x39F and stop silencing the radar.
"""
# The RadarRelay setting (common/params_keys.h, default off), read once at car start by card's startup hook
# (starpilot/car/honda/radar_relay_settings.py). Off: every CAN frame is as without this module.
RADAR_RELAY_PARAM = "RadarRelay"

_RELAY_BITS, _BOSCH_LONG_BIT = 512 | 64, 2   # both bits: 512 alone with BOSCH_LONG is the Insight's signed gas (514, 2594)
_NOT_CLASSIC_BITS = 8 | 16 | 1024   # radarless, CAN FD, alternate-radar AOL


def relay_param_mask(param: int) -> int:
  """The relay bits (512 | 64) of a Honda Bosch safety param (honda.h honda_param_is_relay), 0 when the word has no relay.
  512 without 64 is the Insight's signed gas (514, 2594) or StarPilot's STOCK_TJA (512, 513, 1570, 1571); 64 with 16 is the
  CAN FD Accord's MVL word (80, 81)."""
  wanted = _RELAY_BITS | _BOSCH_LONG_BIT
  return _RELAY_BITS if (param & (wanted | _NOT_CLASSIC_BITS)) == wanted else 0


STEERING_CONTROL_ADDR = 0x0E4
# Frames the radar itself sends while it owns longitudinal (openpilot must not).
RADAR_OWNED_ADDRS = frozenset((0x1DF, 0x1EF, 0x30C, 0x39F))
# LKAS HUD: the left-on radar sends its own 0x33D on the powertrain bus every 100 ms, so openpilot's
# must move to the radar bus (the radar forwards it to the powertrain, like stock Bosch).
LKAS_HUD_ADDRS = frozenset((0x33D, 0x33DA, 0x33DB))

BYTE2 = 2
BYTE3 = 3
ACTIVE_BIT = 0x20  # byte 2 bit 5
MUTE_BIT = 0x10    # byte 2 bit 4
SIDE_BITS = ACTIVE_BIT | MUTE_BIT
HOLD_BIT = 0x80    # byte 3 bit 7
REQ_SCALE = 0.125  # m/s^2 per request count
REQ_MIN = -28      # -3.5 m/s^2
REQ_MAX = 16       # +2.0 m/s^2


def honda_checksum(address: int, d) -> int:
  # The low nibble of the last byte is the checksum, the high nibble is the counter (kept as packed).
  s = 0
  a = address
  while a:
    s += a & 0xF
    a >>= 4
  for i, x in enumerate(d):
    if i == len(d) - 1:
      x >>= 4
    s += (x & 0xF) + (x >> 4)
  return (8 - s) & 0xF


def encode_request(accel: float) -> int:
  """accel (m/s^2) -> signed 7-bit request: clip(round(accel / 0.125), -28, +16)."""
  q = round(accel / REQ_SCALE)
  if q < REQ_MIN:
    q = REQ_MIN
  elif q > REQ_MAX:
    q = REQ_MAX
  return q


def pack_e4_side_channel(dat: bytes, accel: float, active: bool, hold: bool, mute: bool) -> bytes:
  """Return the 0x0E4 payload with the side channel stamped and the checksum recomputed.

  Sets byte 2 bits 5:4 (active, mute) and byte 3 (hold + request), keeps every other
  bit of the frame (including the counter nibble) unchanged, and rewrites only the
  checksum nibble. Inactive frames carry active = 0 and byte 3 = 0x00. The hold bit is
  applied only when the request is negative (a positive request never holds).
  """
  d = bytearray(dat)

  b2 = d[BYTE2] & ~SIDE_BITS
  if active:
    b2 |= ACTIVE_BIT
  if mute:
    b2 |= MUTE_BIT
  d[BYTE2] = b2

  if active:
    req = encode_request(accel)
    hold_bit = HOLD_BIT if (hold and req < 0) else 0
    d[BYTE3] = hold_bit | (req & 0x7F)
  else:
    d[BYTE3] = 0x00

  counter = d[-1] & 0xF0  # high nibble of the last byte: keep as packed
  d[-1] = counter | honda_checksum(STEERING_CONTROL_ADDR, d)
  return bytes(d)


def relay_frames(can_sends, radar_bus, accel, active, hold):
  """Apply the radar relay to a list of (addr, dat, bus) frames.

  The powertrain-bus 0x0E4 is kept unchanged; for every 0x0E4 a side-channel-stamped
  copy is appended on the radar bus (where the patched radar reads it). The frames the radar now
  owns (0x1DF/0x1EF/0x30C/0x39F) are dropped. The LKAS HUD (0x33D/0x33DA/0x33DB) moves to the radar
  bus (the left-on radar sends its own 0x33D on the powertrain bus, so openpilot's must not). Every
  other frame is left unchanged and in order.
  """
  out = []
  for frame in can_sends:
    addr, dat, bus = frame[0], frame[1], frame[2]
    if addr in RADAR_OWNED_ADDRS:
      continue
    if addr in LKAS_HUD_ADDRS:
      out.append((addr, dat, radar_bus))
    else:
      out.append((addr, dat, bus))
    if addr == STEERING_CONTROL_ADDR:
      out.append((addr, pack_e4_side_channel(dat, accel, active, hold, mute=True), radar_bus))
  return out
