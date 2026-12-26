"""Tests for the patched-radar 0x0E4 side channel (opendbc car/honda/radar_relay.py).

The checksum is validated with an independent copy of the Honda
checksum (ref_checksum), not the one under test.
"""
from opendbc.car.honda import radar_relay as rr

ADDR = 0x0E4


# Independent copy of the Honda checksum (the one under test is rr.honda_checksum).
def ref_checksum(address, d):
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


def make_frame(b0, b1, b2, b3, counter):
  """A 5-byte 0x0E4 frame with the given bytes 0-3, counter nibble, and a valid checksum."""
  d = bytearray([b0, b1, b2, b3, (counter & 0xF) << 4])
  d[4] |= ref_checksum(ADDR, d)
  return bytes(d)


def pack(dat, accel, active, hold, mute=True):
  return rr.pack_e4_side_channel(dat, accel, active, hold, mute)


def assert_checksum_valid(frame):
  assert len(frame) == 5
  assert frame[4] & 0x0F == ref_checksum(ADDR, frame)


BASE = make_frame(0x00, 0x00, 0x00, 0x00, 0)


def test_active_minus_3_5():
  # accel -3.5, active, hold False, mute True: byte2 & 0x30 == 0x30, byte3 == 0x64
  out = pack(BASE, -3.5, True, False)
  assert out[2] & 0x30 == 0x30
  assert out[3] == 0x64
  assert_checksum_valid(out)


def test_clip_and_bounds():
  # accel -4.0 -> 0x64 (clipped); +2.0 -> 0x10; +3.0 -> 0x10; -0.04 -> 0x00
  assert pack(BASE, -4.0, True, False)[3] == 0x64
  assert pack(BASE, +2.0, True, False)[3] == 0x10
  assert pack(BASE, +3.0, True, False)[3] == 0x10
  assert pack(BASE, -0.04, True, False)[3] == 0x00
  for accel in (-4.0, +2.0, +3.0, -0.04):
    assert_checksum_valid(pack(BASE, accel, True, False))


def test_hold_sets_bit_on_negative():
  # accel -2.0, hold True -> byte3 0xF0
  out = pack(BASE, -2.0, True, True)
  assert out[3] == 0xF0
  assert_checksum_valid(out)


def test_hold_not_set_on_positive():
  # hold True with accel +0.5 -> hold bit NOT set (byte3 0x04)
  out = pack(BASE, +0.5, True, True)
  assert out[3] == 0x04
  assert out[3] & 0x80 == 0
  assert_checksum_valid(out)


def test_inactive():
  # inactive (active False, mute True): byte2 & 0x30 == 0x10, byte3 == 0x00
  out = pack(BASE, -3.5, False, True)
  assert out[2] & 0x30 == 0x10
  assert out[3] == 0x00
  assert_checksum_valid(out)


def test_encode_request():
  assert rr.encode_request(-3.5) == -28
  assert rr.encode_request(-4.0) == -28   # clipped
  assert rr.encode_request(+2.0) == 16
  assert rr.encode_request(+3.0) == 16    # clipped
  assert rr.encode_request(-0.04) == 0
  assert rr.encode_request(-2.0) == -16
  assert rr.encode_request(+0.5) == 4


def test_other_bits_and_counter_unchanged():
  # bytes 0,1,2 (except bits 5:4) and the counter nibble are preserved, checksum valid.
  frames = [
    make_frame(0x00, 0x00, 0x4C, 0x00, 3),   # the frame whose byte 2 is 0x4C
    make_frame(0x12, 0x34, 0xA5, 0x7F, 0),
    make_frame(0xFF, 0x00, 0x80, 0x01, 1),
    make_frame(0x01, 0x02, 0x20, 0x80, 2),
  ]
  for dat in frames:
    for active in (True, False):
      for mute in (True, False):
        for hold in (True, False):
          out = rr.pack_e4_side_channel(dat, -2.0, active, hold, mute)
          assert out[0] == dat[0]
          assert out[1] == dat[1]
          # byte 2: only bits 5:4 (0x30) may change
          assert out[2] & ~0x30 == dat[2] & ~0x30
          # counter nibble (high nibble of byte 4) unchanged
          assert out[4] & 0xF0 == dat[4] & 0xF0
          assert_checksum_valid(out)
          # side-channel bits are exactly active/mute
          assert out[2] & 0x20 == (0x20 if active else 0)
          assert out[2] & 0x10 == (0x10 if mute else 0)


def test_checksum_matches_independent_copy():
  # radar_relay.honda_checksum agrees with the independent copy on several frames
  for dat in (BASE, make_frame(0x4C, 0x11, 0x22, 0x33, 5), make_frame(0x00, 0xFF, 0x4C, 0x64, 0)):
    assert rr.honda_checksum(ADDR, dat) == ref_checksum(ADDR, dat)


def test_relay_frames():
  # bus-1 0x0E4 unchanged, bus-0 stamped copy appended, owned addrs dropped, LKAS HUD moved to bus 0
  e4 = make_frame(0x00, 0x00, 0x00, 0x00, 1)
  e4_bus1 = (0x0E4, e4, 1)
  lkas_hud = (0x33D, b"\xAA" * 5, 1)
  can_sends = [e4_bus1, (0x1DF, b"\x00" * 8, 1), lkas_hud,
               (0x1EF, b"\x00" * 8, 1), (0x30C, b"\x00" * 8, 1), (0x39F, b"\x00" * 8, 1)]

  out = rr.relay_frames(can_sends, radar_bus=0, accel=-2.0, active=True, hold=True)

  out_addrs = [f[0] for f in out]
  for owned in (0x1DF, 0x1EF, 0x30C, 0x39F):
    assert owned not in out_addrs

  # the powertrain-bus 0x0E4 is unchanged
  bus1_e4 = [f for f in out if f[0] == 0x0E4 and f[2] == 1]
  assert len(bus1_e4) == 1
  assert bus1_e4[0][1] == e4

  # a stamped copy is appended on the radar bus
  bus0_e4 = [f for f in out if f[0] == 0x0E4 and f[2] == 0]
  assert len(bus0_e4) == 1
  stamped = bus0_e4[0][1]
  assert len(stamped) == 5
  assert stamped[2] & 0x30 == 0x30  # active + mute
  assert stamped[3] == 0xF0         # hold + request -16 (accel -2.0, hold True)
  assert_checksum_valid(stamped)

  # the LKAS HUD moved to the radar bus (bytes unchanged)
  lkas_out = [f for f in out if f[0] == 0x33D]
  assert len(lkas_out) == 1
  assert lkas_out[0] == (0x33D, b"\xAA" * 5, 0)

  # other frames unchanged and in order: bus-1 0x0E4, stamped copy, lkas_hud (now on bus 0)
  assert out[0] == e4_bus1
  assert out[1][0] == 0x0E4 and out[1][2] == 0
  assert out[2] == (0x33D, b"\xAA" * 5, 0)
  assert len(out) == 3


def test_relay_frames_inactive():
  e4 = make_frame(0x00, 0x00, 0x00, 0x00, 2)
  can_sends = [(0x0E4, e4, 1), (0x1DF, b"\x00" * 8, 1)]
  out = rr.relay_frames(can_sends, radar_bus=0, accel=0.0, active=False, hold=False)
  bus0_e4 = [f for f in out if f[0] == 0x0E4 and f[2] == 0][0]
  stamped = bus0_e4[1]
  assert stamped[2] & 0x30 == 0x10  # mute only, active clear
  assert stamped[3] == 0x00         # inactive: byte 3 = 0
  assert_checksum_valid(stamped)
  assert 0x1DF not in [f[0] for f in out]
