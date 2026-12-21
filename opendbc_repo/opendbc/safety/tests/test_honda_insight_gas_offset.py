"""Raw signed ACC_CONTROL gas words under the Insight's exact Bosch Long profiles."""
import unittest
from pathlib import Path

from opendbc.can import CANPacker
from opendbc.car.honda.hondacan import honda_checksum
from opendbc.car.structs import CarParams
from opendbc.safety.tests.libsafety import libsafety_py


# Independent wire values: ordinary Alpha Long and classic AOL, each in torque and ATM row 1.
PROFILES = ((514, 0), (2594, 32), (12802, 0), (14882, 32))
MARKER = b"honda-insight-acc-offset/atm-v1:01df-128"


class TestHondaInsightGasOffset(unittest.TestCase):
  def setUp(self):
    self.safety = libsafety_py.libsafety
    self.packer = CANPacker("honda_insight_ex_2019_can_generated")

  def tearDown(self):
    self.safety.set_alternative_experience(0)
    self.safety.set_safety_hooks(CarParams.SafetyModel.noOutput, 0)

  def configure(self, param, experience):
    self.safety.set_alternative_experience(experience)
    self.assertEqual(self.safety.set_safety_hooks(CarParams.SafetyModel.hondaBosch, param), 0)
    self.safety.init_tests()  # Advance past the relay grace period. Also resets alternative experience.
    self.safety.set_alternative_experience(experience)
    self.safety.set_timer(1_000_000)
    self.safety.set_aol_test_heartbeat(True)

  def rx(self, name, **values):
    addr, data, bus = self.packer.make_can_msg(name, 1, values)
    self.assertTrue(self.safety.safety_rx_hook(libsafety_py.make_CANPacket(addr, bus, data)), name)

  def engage(self, *, pedals=True):
    self.rx("SCM_FEEDBACK", MAIN_ON=1)
    if pedals:
      self.rx("POWERTRAIN_DATA", BRAKE_PRESSED=0, PEDAL_GAS=0)
    self.rx("ENGINE_DATA", XMISSION_SPEED=18)
    self.rx("EPS_LINEAR_ANGLE", LINEAR_ANGLE=0)
    self.rx("STEER_STATUS", STEER_STATUS=0)
    self.rx("GEARBOX_AUTO", GEAR_SHIFTER=4)
    self.rx("SCM_BUTTONS", CRUISE_BUTTONS=3)
    self.rx("SCM_BUTTONS", CRUISE_BUTTONS=0)
    self.safety.aol_set_host_request(3)

  def tx(self, gas, *, bus=1, length=8, **signals):
    values = {"CONTROL_ON": 5, "STANDSTILL_RELEASE": 1, **signals}
    addr, data, _ = self.packer.make_can_msg("ACC_CONTROL", bus, values)
    raw = bytearray(data)
    raw[:2] = gas.to_bytes(2, "big", signed=True)
    raw[-1] &= 0xF0
    raw[-1] |= honda_checksum(addr, None, raw)
    return self.safety.safety_tx_hook(libsafety_py.make_CANPacket(addr, bus, raw[:length]))

  def test_exact_words_and_command_bounds(self):
    self.assertIn(MARKER, Path(libsafety_py.libpath).read_bytes())
    for param, experience in PROFILES:
      with self.subTest(param=param):
        self.configure(param, experience)
        self.assertEqual(self.safety.get_current_safety_param(), param)
        self.assertFalse(self.tx(-1))
        self.engage()
        for gas in (*range(-128, 1), 1, 2000, -30000):
          self.assertTrue(self.tx(gas), gas)
        for gas in (-32768, -30001, -29999, -129, 2001, 32767):
          self.assertFalse(self.tx(gas), gas)
        for accel, allowed in ((-3.51, False), (-3.5, True), (2., True), (2.01, False)):
          self.assertEqual(self.tx(-1, ACCEL_COMMAND=accel), allowed)
        self.assertTrue(self.tx(1, ACCEL_COMMAND=3.5))
        for change in ({"BRAKE_REQUEST": 1}, {"BRAKE_LIGHTS": 1}, {"CONTROL_ON": 0}, {"CONTROL_ON": 7},
                       {"STANDSTILL": 1}, {"STANDSTILL_RELEASE": 0}):
          self.assertFalse(self.tx(-1, **change), change)
          self.assertTrue(self.tx(-30000, **change))
        for flag in ("AEB_STATUS", "AEB_PREPARE", "AEB_BRAKING"):
          self.assertFalse(self.tx(-1, **{flag: 1}))
          self.assertFalse(self.tx(-30000, **{flag: 1}))
        for bus in (0, 2):
          self.assertFalse(self.tx(-1, bus=bus))
        self.assertFalse(self.tx(-1, length=7))

  def test_missing_stale_invalid_or_overridden_inputs(self):
    for param, experience in PROFILES:
      with self.subTest(param=param):
        self.configure(param, experience)
        self.engage(pedals=False)
        self.assertFalse(self.tx(-1))
        self.engage()
        self.assertTrue(self.tx(-1))
        for name, values in (("ENGINE_DATA", {"XMISSION_SPEED": 0}), ("POWERTRAIN_DATA", {"PEDAL_GAS": 1}),
                             ("POWERTRAIN_DATA", {"BRAKE_PRESSED": 1}), ("SCM_BUTTONS", {"CRUISE_BUTTONS": 2}),
                             ("SCM_FEEDBACK", {"MAIN_ON": 0})):
          self.rx(name, **values)
          self.assertFalse(self.tx(-1), name)
          self.assertTrue(self.tx(-30000))
          self.engage()
          self.assertTrue(self.tx(-1))
        self.safety.set_timer(1_100_001)  # 100 Hz powertrain input stale before safety_tick.
        self.assertFalse(self.tx(-1))
        self.engage()
        self.assertTrue(self.tx(-1))
        addr, data, bus = self.packer.make_can_msg("POWERTRAIN_DATA", 1, {})
        self.assertFalse(self.safety.safety_rx_hook(libsafety_py.make_CANPacket(addr, bus, data[:-1] + bytes([data[-1] ^ 1]))))
        self.assertFalse(self.tx(-1))
        self.engage()
        self.assertTrue(self.tx(-1))
        self.safety.safety_rx_hook(libsafety_py.make_CANPacket(0x1DF, 1, bytes(8)))
        self.assertTrue(self.safety.get_relay_malfunction())
        self.assertFalse(self.tx(-1))
        self.assertFalse(self.tx(-30000))

  def test_lagging_rx_requires_fresh_inputs_and_a_clean_safety_tick(self):
    for param, experience in PROFILES:
      with self.subTest(param=param):
        self.configure(param, experience)
        self.engage()
        self.assertTrue(self.tx(-1))
        self.safety.set_timer(2_000_001)
        self.safety.safety_tick()
        self.engage()
        self.assertFalse(self.tx(-1))
        self.safety.safety_tick()
        self.engage()
        self.assertTrue(self.tx(-1))

  def test_odyssey_bridge_stays_independent(self):
    for word in (6, 1062):
      with self.subTest(word=word):
        self.configure(word, 32 if word == 1062 else 0)
        self.engage()
        self.assertTrue(self.tx(-60))
        self.assertFalse(self.tx(-61))
        self.assertFalse(self.tx(-128))

  def test_marked_aol_still_requires_longitudinal_permission(self):
    for param in (2594, 14882):
      self.configure(param, 32)
      self.engage()
      self.assertEqual(self.safety.aol_get_permission_mask(), 3)
      self.safety.aol_set_host_request(1)
      self.assertFalse(self.tx(-1))
      self.safety.aol_set_host_request(3)
      self.assertTrue(self.tx(-1))
      self.rx("GEARBOX_AUTO", GEAR_SHIFTER=2)
      self.assertFalse(self.tx(-1))
      self.assertTrue(self.tx(-30000))

  def test_reconfiguration_other_profiles_and_mixed_words(self):
    self.configure(514, 0)
    self.engage()
    self.assertTrue(self.tx(-128))
    for word in (0, 2, 512, 513, 515, 518, 522, 530, 546, 642, 1570, 1571, 2082, 2595, 0x1000 | 514, 0x5000 | 514, 0x3100 | 514):
      with self.subTest(word=word):
        self.configure(word, 32 if word & 32 else 0)
        self.engage()
        self.assertFalse(self.tx(-128))
        self.assertFalse(self.tx(-1))
        if word in (2, 2082):
          self.assertTrue(self.tx(0))
    for param, experience in PROFILES:
      self.configure(param, experience ^ 32)
      self.assertNotEqual(self.safety.get_current_safety_param(), param)
      self.engage()
      self.assertFalse(self.tx(-1))

  def test_release_build_does_not_advertise_or_enable_signed_gas(self):
    path = libsafety_py._build_libsafety(release=True)
    self.assertNotIn(MARKER, Path(path).read_bytes())
    self.safety = libsafety_py.ffi.dlopen(path)
    for param, experience in PROFILES:
      self.configure(param, experience)
      self.assertNotEqual(self.safety.get_current_safety_param(), param)
      self.engage()
      self.assertFalse(self.tx(-1))
      self.assertFalse(self.tx(0))
