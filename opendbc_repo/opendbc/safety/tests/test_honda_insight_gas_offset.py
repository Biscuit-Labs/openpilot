from typing import cast

import pytest

from opendbc.can import CANPacker
from opendbc.car.honda.hondacan import honda_checksum
from opendbc.car.structs import CarParams
from opendbc.safety.tests.libsafety import libsafety_py

BOSCH = CarParams.SafetyModel.hondaBosch
OFFSET_MODEL = CarParams.SafetyModel.hondaInsightGasOffset
LONG = 0x2
ANGLE_PROFILE = 0x3002  # Insight angle profile 1 with Bosch long (HondaSafetyFlags.ANGLE | profile bit 13 | BOSCH_LONG)
ENROLLED = (LONG, ANGLE_PROFILE)


class InsightPolicy:
  """Exercise the real safety hooks using ordinary Insight RX messages for every authority transition."""
  def __init__(self, param, model=OFFSET_MODEL, safety=None):
    self.safety = cast(libsafety_py.LibSafety, libsafety_py.libsafety if safety is None else safety)
    self.packer = CANPacker("honda_insight_ex_2019_can_generated")
    self.configure(param, model)

  def configure(self, param, model=OFFSET_MODEL):
    assert self.safety.set_safety_hooks(model, int(param)) == 0
    self.safety.init_tests()
    self.safety.set_timer(100_000)

  def rx(self, name, **values):
    addr, data, bus = self.packer.make_can_msg(name, 1, values)
    assert self.safety.safety_rx_hook(libsafety_py.make_CANPacket(addr, bus, data))

  def engage(self, *, speed=18, with_pedals=True):
    self.rx("SCM_FEEDBACK", MAIN_ON=1)
    if with_pedals:
      self.rx("POWERTRAIN_DATA", BRAKE_PRESSED=0, PEDAL_GAS=0)
    self.rx("ENGINE_DATA", XMISSION_SPEED=speed)
    self.rx("EPS_LINEAR_ANGLE", LINEAR_ANGLE=0)
    self.rx("SCM_BUTTONS", CRUISE_BUTTONS=3)
    self.rx("SCM_BUTTONS", CRUISE_BUTTONS=0)
    assert self.safety.get_controls_allowed()

  def tx(self, raw_gas, *, bus=1, addr=0x1DF, length=8, **signals):
    values = {"CONTROL_ON": 5, "STANDSTILL_RELEASE": 1, **signals}
    _, data, _ = self.packer.make_can_msg("ACC_CONTROL", bus, values)
    data = bytearray(data)
    # Set the on-wire signed word independently of all GAS_COMMAND DBC conversion.
    data[:2] = raw_gas.to_bytes(2, "big", signed=True)
    data[-1] &= 0xF0
    data[-1] |= honda_checksum(addr, None, data)
    return bool(self.safety.safety_tx_hook(libsafety_py.make_CANPacket(addr, bus, data[:length])))


@pytest.mark.parametrize("param", ENROLLED)
def test_enrolled_signed_range_and_baseline_fallback(param):
  p = InsightPolicy(param)
  assert p.safety.get_current_safety_mode() == OFFSET_MODEL
  assert not p.tx(-1)
  p.engage()
  for raw_gas in range(-128, 0):
    assert p.tx(raw_gas)
  for raw_gas in (-30000, 0, 1, 127, 128, 1472, 1600, 2000):
    assert p.tx(raw_gas)
  for raw_gas in (-32768, -30128, -29999, -129, 2001, 2200, 2201, 32767):
    assert not p.tx(raw_gas)

  for changed in ({"STANDSTILL": 1}, {"STANDSTILL_RELEASE": 0}, {"BRAKE_REQUEST": 1}, {"BRAKE_LIGHTS": 1},
                  {"CONTROL_ON": 0}, {"CONTROL_ON": 1}, {"CONTROL_ON": 4}, {"CONTROL_ON": 7}):
    assert not p.tx(-1, **changed)
    assert p.tx(10, **changed)  # Original nonnegative gas remains valid under the original rules.
    assert p.tx(-30000, **changed)
  for address in (0x1DE, 0x1E0):
    assert not p.tx(-1, addr=address)
  for bus in (0, 2):
    assert not p.tx(-1, bus=bus)
  for length in (4, 6, 7):
    assert not p.tx(-1, length=length)

  for signal in ("AEB_STATUS", "AEB_PREPARE", "AEB_BRAKING"):
    assert not p.tx(-1, **{signal: 1})
    assert not p.tx(-30000, **{signal: 1})
  for accel, allowed in [(-3.51, False), (-3.5, True), (3.5, True), (3.51, False)]:
    assert p.tx(-1, ACCEL_COMMAND=accel) == allowed


@pytest.mark.parametrize("param", ENROLLED)
def test_mode_boundaries_and_rx_driven_overrides(param):
  p = InsightPolicy(param)
  p.engage(with_pedals=False)
  assert not p.tx(-1)  # Missing pedal observation at startup, before first safety_tick.
  p.rx("POWERTRAIN_DATA", BRAKE_PRESSED=0, PEDAL_GAS=0)
  assert p.tx(-1)
  p.rx("ENGINE_DATA", XMISSION_SPEED=0)
  assert not p.tx(-1)
  assert p.tx(0)
  p.rx("ENGINE_DATA", XMISSION_SPEED=18)
  assert p.tx(-1)
  for pedal in ({"BRAKE_PRESSED": 1}, {"PEDAL_GAS": 1}):
    p.rx("POWERTRAIN_DATA", **pedal)
    assert not p.tx(-1)
    assert p.tx(-30000)
    p.engage()
    assert p.tx(-1)

  p.rx("SCM_BUTTONS", CRUISE_BUTTONS=2)
  assert not p.tx(-1)
  assert not p.tx(1)
  assert p.tx(-30000)
  p.engage()
  p.safety.set_timer(1_101_000)
  assert not p.tx(-128)  # Stale inputs, even if the periodic safety_tick is pending.
  p.safety.safety_tick()
  assert not p.tx(-1)
  p.engage()
  p.safety.safety_tick()
  assert p.tx(-1)

  # Original relay check still prohibits output after observing ACC_CONTROL on the destination bus.
  assert p.safety.safety_rx_hook(libsafety_py.make_CANPacket(0x1DF, 1, bytes(8)))
  assert not p.tx(-1)
  assert not p.tx(-30000)
  p.configure(param)
  assert not p.tx(-1)  # No permission or motion is inherited across a Panda safety restart.
  p.engage()
  assert p.tx(-1)
  p.configure(param, BOSCH)  # Same word under plain hondaBosch: offset off.
  p.engage()
  assert not p.tx(-1)
  assert p.tx(-30000)


@pytest.mark.parametrize("param", [0, 0x1, 0x2 | 0x1, 0x2 | 0x4, 0x2 | 0x8, 0x2 | 0x10, 0x2 | 0x80, 0x2 | 0x1000, 0x2 | 0x2000,
                                   0x3002 | 0x4000, 0x1002, 0x3000, 0x2002 | 0x100, 0x2 | 0x200])
def test_non_enrolled_words_never_offset(param):
  p = InsightPolicy(param)
  try:
    p.engage()  # Some words cannot even engage (different RX layout); the offset must be refused either way.
  except AssertionError:
    pass
  # Odyssey long (bit 2 with long) legitimately allows gas down to -60 on every Bosch model, so -1 is accepted there
  # with or without the offset; every other non-enrolled word must refuse it.
  odyssey_long = (int(param) & 0x6) == 0x6
  assert p.tx(-1) == odyssey_long
  plain = InsightPolicy(param, model=BOSCH)
  try:
    plain.engage()
  except AssertionError:
    pass
  assert p.tx(-1) == plain.tx(-1)  # The offset model adds nothing over plain hondaBosch for these words.


@pytest.mark.parametrize("param", ENROLLED)
def test_plain_bosch_never_offsets(param):
  p = InsightPolicy(param, model=BOSCH)
  assert p.safety.get_current_safety_mode() == BOSCH
  p.engage()
  assert not p.tx(-1)
  assert not p.tx(-128)
  assert p.tx(-30000)


@pytest.mark.parametrize("damage", ["checksum", "repeat"])
def test_bad_rx_disallows_signed_gas(damage):
  p = InsightPolicy(LONG)
  p.engage()
  assert p.tx(-1)
  addr, data, bus = p.packer.make_can_msg("POWERTRAIN_DATA", 1, {})
  if damage == "checksum":
    packet = libsafety_py.make_CANPacket(addr, bus, data[:-1] + bytes([data[-1] ^ 1]))
    assert not p.safety.safety_rx_hook(packet)
  else:
    packet = libsafety_py.make_CANPacket(addr, bus, data)
    assert p.safety.safety_rx_hook(packet)
    for _ in range(4):
      assert p.safety.safety_rx_hook(packet)
    assert not p.safety.safety_rx_hook(packet)
  assert not p.tx(-1)
  assert p.tx(-30000)


def test_production_build_does_not_enroll():
  library = libsafety_py._build_libsafety(release=True)
  safety = cast(libsafety_py.LibSafety, libsafety_py.ffi.dlopen(library))
  # The model is registered only under ALLOW_DEBUG; a release build cannot select it at all.
  assert safety.set_safety_hooks(OFFSET_MODEL, LONG) != 0 or safety.get_current_safety_mode() != OFFSET_MODEL


# XCP read-only diagnostics carve-out (bus 1, addr 0x1EC00079) must be identical under hondaBosch and hondaInsightGasOffset.
XCP_ADDR = 0x1EC00079
XCP_RESP_ADDR = 0x1EC00078


@pytest.mark.parametrize("model", [BOSCH, OFFSET_MODEL])
@pytest.mark.parametrize("param", ENROLLED)
def test_xcp_request_frames(model, param):
  p = InsightPolicy(param, model)
  mk = lambda addr, bus, data: bool(p.safety.safety_tx_hook(libsafety_py.make_CANPacket(addr, bus, data)))  # noqa: E731
  for cmd in (0xFF, 0xFE, 0xFD, 0xF8, 0xF7):
    assert mk(XCP_ADDR, 1, bytes([cmd]) + bytes(7)), hex(cmd)
  for sz in (1, 2, 6, 7):
    assert mk(XCP_ADDR, 1, bytes([0xF4, sz, 0, 0]) + b"\x40\x03\x71\xB4"), sz
  for bad_cmd in (0xF5, 0xF0, 0xD5, 0x00):
    assert not mk(XCP_ADDR, 1, bytes([bad_cmd]) + bytes(7))
  assert not mk(XCP_ADDR, 1, b"\xFF\x00" + bytes(5))
  assert not mk(XCP_ADDR, 0, b"\xFF\x00" + bytes(6))
  for bad in (b"\xF4\x00\x00\x00\x40\x03\x71\xB4", b"\xF4\x08\x00\x00\x40\x03\x71\xB4",
              b"\xF4\x06\x01\x00\x40\x03\x71\xB4", b"\xF4\x06\x00\x01\x40\x03\x71\xB4"):
    assert not mk(XCP_ADDR, 1, bad)


@pytest.mark.parametrize("model", [BOSCH, OFFSET_MODEL])
@pytest.mark.parametrize("param", ENROLLED)
def test_xcp_response_frames_identical_across_models(model, param):
  """Response frames (radar to panda, bus 1) take the same rx/fwd path under both models: compare against hondaBosch."""
  def observe(m):
    p = InsightPolicy(param, m)
    out = []
    for data in (bytes([0xFF]) + bytes(7), bytes([0xFF, 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06])):
      pkt = libsafety_py.make_CANPacket(XCP_RESP_ADDR, 1, data)
      out.append((bool(p.safety.safety_rx_hook(pkt)), p.safety.safety_fwd_hook(1, XCP_RESP_ADDR), p.safety.safety_fwd_hook(0, XCP_RESP_ADDR)))
    return out
  assert observe(model) == observe(BOSCH)


# The AOL pair (CLASSIC_LONG_AOL | AOL_BOSCH_LONG) is added by card.py to an Insight that runs the offset model.
AOL_PAIR = 0x820


@pytest.mark.parametrize("param", [LONG | AOL_PAIR, ANGLE_PROFILE | AOL_PAIR])
def test_exact_aol_pair_keeps_the_signed_range(param):
  p = InsightPolicy(param)
  assert p.safety.get_current_safety_mode() == OFFSET_MODEL
  p.engage()
  for raw_gas in (-128, -64, -1):
    assert p.tx(raw_gas)
  assert not p.tx(-129)


@pytest.mark.parametrize("param", [0x22, 0x802, 0x3022])
def test_partial_aol_bits_never_offset(param):
  p = InsightPolicy(param)
  try:
    p.engage()
  except AssertionError:
    pass
  assert not p.tx(-1)
