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

These are the "v5" frames. A "v6" radar announces itself with a status frame (0x0FFF0200, RADAR_RELAY_STATUS in the DBC) and also takes
v6 frames (byte 4 bits 7:6 = 3), two alternating halves by the counter's bit 0. Bytes 0-1 then carry no steering:

  byte  bits  even counter (half A)       odd counter (half B)
  0     7:0   set speed (0x30C kph, 0 =   bit 7 gas idle, bits 6:0 gas bits 10:4
              none)
  1     7:4   FINE, signed                same
  1     3:0   openpilot's gas, brake,     gas bits 3:0
              release, enabled
  2           0x10 mute | 0x20 active, every other bit 0
  3           hold, Q (as above)          same

The request is 16 x Q + FINE in 1/128 m/s^2. Both halves of a pair carry the values of one longitudinal tick.
"""
# The RadarRelay setting (common/params_keys.h, default off), read once at car start by card's startup hook
# (starpilot/car/honda/radar_relay_settings.py). Off: every CAN frame is as without this module.
RADAR_RELAY_PARAM = "RadarRelay"
# Vehicle page row "Use openpilot's Gas" (v6 radar only) and the hidden switch that keeps the v5 frames for a whole drive
RADAR_OWN_GAS_PARAM = "RadarRelayOwnGas"
RADAR_V5_FRAMES_PARAM = "RadarRelayV5Frames"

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

V6 = 6                 # the status frame's VERSION
V6_GUARD = 0x80        # its FLAGS: the radar takes no request yet (until about 5 s after its power-up)
V6_CRUISE_RUNNING = frozenset((0x8, 0x9, 0xA, 0xB, 0xC, 0xD))  # its CRUISE_STATE: the radar's own cruise is on (8 = driver on the gas)
# Its BUILD, for radars that end their own cruise by themselves after openpilot (moving: 0.5 s after ENABLED 0; at a stop they keep
# holding the car) and start it by themselves for an enabled openpilot.
V6_ENDS_CRUISE_BUILDS = frozenset((91,))
V6_MARKER = 0xC0       # byte 4 bits 7:6
V6_SCALE = 128         # request counts per m/s^2
V6_LIMIT = 448         # 3.5 m/s^2
V6_BRAKE = -128        # from -1.0 m/s^2 on a request is a brake request, whatever the brake bit says
V6_GAS_MAX = 2000
GAS_IDLE = -30000      # 0x1DF GAS_COMMAND without gas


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


def encode_v6(accel: float) -> tuple[int, int]:
  """accel (m/s^2) -> (Q, FINE): 16 x Q + FINE = the request in 1/128 m/s^2, clipped to +-3.5 m/s^2."""
  v = min(max(round(accel * V6_SCALE), -V6_LIMIT), V6_LIMIT)
  q = (v + 8) >> 4
  return q, v - 16 * q


def pack_e4_v6(counter: int, accel: float, active: bool, enabled: bool, hold: bool, release: bool, brake: bool, gas: int, gas_mode: bool,
               set_speed: int) -> bytes:
  """One v6 half of 0x0E4, by the counter. The bits are openpilot's own 0x1DF bits, except: a positive request never brakes or
  holds, and from V6_BRAKE on it always brakes (the radar's own rule). Gas goes out only as openpilot's gas (gas_mode)."""
  q, fine = encode_v6(accel) if active else (0, 0)
  v = 16 * q + fine
  hold = active and hold and v < 0
  brake = active and ((brake and v <= 0) or v <= V6_BRAKE)
  if counter & 1:
    idle = not active or not gas_mode or brake or gas < 0
    gas = 0 if idle else min(gas, V6_GAS_MAX)
    b0, low = (0x80 if idle else 0) | (gas >> 4), gas & 0xF
  else:
    b0 = set_speed if enabled and 8 <= set_speed <= 160 else 0
    low = (8 if gas_mode else 0) | (4 if brake else 0) | (2 if active and release and not hold else 0) | (1 if enabled else 0)
  d = bytearray((b0, (fine & 0xF) << 4 | low, MUTE_BIT | (ACTIVE_BIT if active else 0), (HOLD_BIT if hold else 0) | (q & 0x7F),
                 V6_MARKER | (counter & 3) << 4))
  d[4] |= honda_checksum(STEERING_CONTROL_ADDR, d)
  return bytes(d)


class LinkV6:
  """The values of the v6 frames. They are taken over when half A goes out, so half B never differs from it."""
  def __init__(self):
    self.started = False
    self.tick = self.sent = {"accel": 0.0, "active": False, "enabled": False, "hold": False, "release": False, "brake": False,
                             "gas": GAS_IDLE, "gas_mode": False, "set_speed": 0}

  def update(self, can_sends, accel, enabled, gas_mode, set_speed):
    """On a longitudinal tick: the request, with gas, brake, hold and release read from the 0x1DF openpilot built (and does not send)."""
    for addr, dat, _ in can_sends:
      if addr == 0x1DF:
        hold, release = bool(dat[4] & 0x08), bool(dat[4] & 0x10)
        self.tick = {"accel": accel, "active": hold or release, "enabled": enabled, "hold": hold, "release": release,
                     "brake": bool(dat[4] & 0x04), "gas": int.from_bytes(dat[:2], "big", signed=True), "gas_mode": gas_mode,
                     "set_speed": set_speed}

  def pack(self, dat: bytes, active: bool) -> bytes | None:
    """The v6 half for this 0x0E4 (its counter), None until the first half A. Not active any more: at once, also in half B."""
    counter = dat[4] >> 4
    if not counter & 1:
      self.started, self.sent = True, self.tick
    return pack_e4_v6(counter, **{**self.sent, "active": active and self.sent["active"]}) if self.started else None


def relay_frames(can_sends, radar_bus, accel, active, hold, v6: LinkV6 | None = None):
  """Apply the radar relay to a list of (addr, dat, bus) frames.

  The powertrain-bus 0x0E4 is kept unchanged; for every 0x0E4 a side-channel-stamped
  copy is appended on the radar bus (where the patched radar reads it). The frames the radar now
  owns (0x1DF/0x1EF/0x30C/0x39F) are dropped. The LKAS HUD (0x33D/0x33DA/0x33DB) moves to the radar
  bus (the left-on radar sends its own 0x33D on the powertrain bus, so openpilot's must not). Every
  other frame is left unchanged and in order. v6 (the radar announced itself): v6 halves instead of the v5 copy.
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
      side = v6.pack(dat, active) if v6 is not None else None
      out.append((addr, side or pack_e4_side_channel(dat, accel, active, hold, mute=True), radar_bus))
  return out
