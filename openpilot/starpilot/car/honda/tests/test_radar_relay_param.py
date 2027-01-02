"""Tests for the RadarRelay setting's route to the car side.

Covers the effective-enable decision: the RadarRelay param AND the patched-radar firmware check
(interface._get_params, from car_fw) AND Bosch AND not radarless AND openpilotLongitudinalControl.
A stock radar never gets relay mode even with the param on; the CarController and CarInterface.init
read the single RADAR_RELAY flag set by card's startup hook.
"""
import tempfile
import unittest
from unittest import mock

from opendbc.can import CANPacker
from opendbc.car import Bus, structs
from opendbc.car.honda.fingerprints import FW_VERSIONS
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.radar_relay import relay_param_mask
from opendbc.car.honda.stock_aol import BOSCH_WORDS, qualified
from opendbc.car.honda.values import CAR, DBC, HondaFlags, HondaSafetyFlags, RADAR_RELAY_FW_VERSIONS, configure_insight_gas_offset, \
                                     insight_gas_offset_enabled
from openpilot.common.params import Params
from openpilot.starpilot.car.honda.aol import native_accepts_cp, native_profile_supported, policy_for
from openpilot.starpilot.car.honda.radar_relay_settings import prepare

STOCK_RADAR = b'36802-TVA-A170\x00\x00'
PLUS_RADAR = b'36802+TVA+A170\x00\x00'
STOCK_RADAR_A160 = b'36802-TVA-A160\x00\x00'
PLUS_RADAR_A160 = b'36802+TVA+A160\x00\x00'


def vehicle(car=CAR.HONDA_ACCORD, radar_fw=STOCK_RADAR, alpha_long=True, messages=None):
  car_fw = [structs.CarParams.CarFw(ecu=structs.CarParams.Ecu.fwdRadar, fwVersion=radar_fw,
                                    address=0x18DAB0F1, subAddress=0)]
  cp = CarInterface.get_params(car, {0: {}, 1: messages or {}, 2: {}}, car_fw, alpha_long, False, False)
  cp.carFw = car_fw
  return cp


def params_with(radar_relay):
  temporary = tempfile.TemporaryDirectory()
  p = Params(temporary.name)
  if radar_relay is not None:
    p.put_bool("RadarRelay", radar_relay, block=True)
  return p, temporary


class TestRadarRelayParam(unittest.TestCase):
  def test_stock_radar_relay_off_even_with_param_on(self):
    # a stock radar: _get_params does not set RADAR_RELAY_FW, so the hook never enables relay
    cp = vehicle(radar_fw=STOCK_RADAR)
    self.assertFalse(cp.flags & HondaFlags.RADAR_RELAY_FW)
    p, tmp = params_with(True)
    try:
      cp = prepare(cp, p)
    finally:
      tmp.cleanup()
    self.assertFalse(cp.flags & HondaFlags.RADAR_RELAY)
    self.assertFalse(cp.safetyConfigs[-1].safetyParam & HondaSafetyFlags.RADAR_RELAY)

  def test_plus_radar_param_on_sets_flag_and_safety_param(self):
    cp = vehicle(radar_fw=PLUS_RADAR)
    self.assertTrue(cp.flags & HondaFlags.RADAR_RELAY_FW)
    self.assertTrue(cp.openpilotLongitudinalControl)
    p, tmp = params_with(True)
    try:
      cp = prepare(cp, p)
    finally:
      tmp.cleanup()
    self.assertTrue(cp.flags & HondaFlags.RADAR_RELAY)
    self.assertTrue(cp.safetyConfigs[-1].safetyParam & HondaSafetyFlags.RADAR_RELAY)

  def test_plus_radar_param_on_init_does_not_silence_radar(self):
    cp = vehicle(radar_fw=PLUS_RADAR)
    p, tmp = params_with(True)
    try:
      cp = prepare(cp, p)
    finally:
      tmp.cleanup()
    self.assertTrue(cp.flags & HondaFlags.RADAR_RELAY)
    with mock.patch("opendbc.car.honda.interface.disable_ecu") as disable:
      CarInterface.init(cp, can_recv=None, can_send=None)
      disable.assert_not_called()   # the relay leaves the radar on

  def test_plus_radar_param_off_is_todays_behaviour(self):
    # '+' radar with the param off: no RADAR_RELAY flag, no safety bit, and init silences the radar (stock)
    cp = vehicle(radar_fw=PLUS_RADAR)
    p, tmp = params_with(False)
    try:
      cp = prepare(cp, p)
    finally:
      tmp.cleanup()
    self.assertTrue(cp.flags & HondaFlags.RADAR_RELAY_FW)
    self.assertFalse(cp.flags & HondaFlags.RADAR_RELAY)
    self.assertFalse(cp.safetyConfigs[-1].safetyParam & HondaSafetyFlags.RADAR_RELAY)
    with mock.patch("opendbc.car.honda.interface.disable_ecu") as disable:
      CarInterface.init(cp, can_recv=None, can_send=None)
      disable.assert_called_once()   # stock: the radar is silenced

  def test_no_param_defaults_off(self):
    # the param unset (default off): a '+' radar does not get relay mode
    cp = vehicle(radar_fw=PLUS_RADAR)
    p, tmp = params_with(None)
    try:
      cp = prepare(cp, p)
    finally:
      tmp.cleanup()
    self.assertFalse(cp.flags & HondaFlags.RADAR_RELAY)

  def _aol_cp(self, relay):
    """As card does: params, startup hook, then the AOL policy's additions."""
    cp = vehicle(radar_fw=PLUS_RADAR)
    cp.fingerprintSource = structs.CarParams.FingerprintSource.fw
    cp.transmissionType = structs.CarParams.TransmissionType.automatic   # get_params saw no gear frame
    p, tmp = params_with(relay)
    try:
      cp = prepare(cp, p)
    finally:
      tmp.cleanup()
    policy = policy_for(cp)
    cp.safetyConfigs[-1].safetyParam |= policy.safety_param_addition
    cp.alternativeExperience |= policy.alternative_experience_addition
    return cp, policy

  def test_always_on_lateral_survives_the_patched_radar(self):
    # AOL checks the flags against a list and the safety word exactly: neither the patched radar nor its relay may drop it
    for relay in (False, True):
      with self.subTest(relay=relay):
        cp, policy = self._aol_cp(relay)
        param = int(cp.safetyConfigs[-1].safetyParam)
        self.assertEqual(relay_param_mask(param), 576 if relay else 0)
        self.assertTrue(policy.intent_supported and policy.explicit_latch)
        self.assertTrue(qualified(cp, marked_only=True))
        self.assertTrue(native_accepts_cp(cp, int(structs.CarParams.SafetyModel.hondaBosch), param))

  def test_relay_bit_must_match_the_flag(self):
    cp, _ = self._aol_cp(False)
    word = int(cp.safetyConfigs[-1].safetyParam)
    for bits in (512, 64, 576):
      cp.safetyConfigs[-1].safetyParam = word | bits
      self.assertFalse(qualified(cp, marked_only=True))

  def test_relay_bit_is_no_other_word(self):
    # no word StarPilot already uses reads as a relay (512 is also its STOCK_TJA / NIDEC_PEDAL_AOL / INSIGHT_GAS_OFFSET bit)
    self.assertEqual({w for w in BOSCH_WORDS if relay_param_mask(w)}, set())
    bosch = int(structs.CarParams.SafetyModel.hondaBosch)
    self.assertTrue(native_profile_supported(bosch, 2082 | 576))
    for word in (2082 | 512, 2082 | 64, 2082 | 576 | 1024):
      self.assertFalse(native_profile_supported(bosch, word))

  def test_no_relay_next_to_the_insights_signed_gas(self):
    # the two never share a flag or a word, whichever is chosen first
    self.assertFalse(HondaFlags.INSIGHT_GAS_OFFSET & (HondaFlags.RADAR_RELAY_FW | HondaFlags.RADAR_RELAY))
    for relay_first in (True, False):
      with self.subTest(relay_first=relay_first):
        cp = vehicle(car=CAR.HONDA_INSIGHT, radar_fw=PLUS_RADAR)
        cp.fingerprintSource = structs.CarParams.FingerprintSource.fw
        cp.brand = "honda"
        p, tmp = params_with(True)
        try:
          if relay_first:
            cp = prepare(cp, p)
          self.assertEqual(configure_insight_gas_offset(cp), not relay_first)
          cp = prepare(cp, p)
        finally:
          tmp.cleanup()
        self.assertEqual(int(cp.safetyConfigs[-1].safetyParam), 578 if relay_first else 514)
        self.assertEqual(bool(cp.flags & HondaFlags.RADAR_RELAY), relay_first)
        self.assertEqual(insight_gas_offset_enabled(cp), not relay_first)

  def test_settings_change_nothing_without_a_listed_radar(self):
    for car, radar_fw in ((CAR.HONDA_ACCORD, STOCK_RADAR), (CAR.HONDA_ACCORD, b'36802,TVA,A170\x00\x00'), (CAR.HONDA_ACCORD, STOCK_RADAR_A160),
                          (CAR.HONDA_CIVIC_BOSCH, b'36802-TBA-A160\x00\x00'), (CAR.HONDA_CRV_5G, b'36802-TLA-A070\x00\x00')):
      with self.subTest(car=car, radar_fw=radar_fw):
        cp = vehicle(car, radar_fw)
        self.assertTrue(cp.openpilotLongitudinalControl)
        before = cp.to_dict()
        p, tmp = params_with(True)
        try:
          self.assertEqual(prepare(cp, p).to_dict(), before)
        finally:
          tmp.cleanup()

  def test_the_accords_two_patched_radars_are_the_same_car(self):
    def prepared(radar_fw, messages, settings):
      cp = vehicle(radar_fw=radar_fw, messages=messages)
      with tempfile.TemporaryDirectory() as directory:
        p = Params(directory)
        for key in settings:
          p.put_bool(key, True, block=True)
        cp = prepare(cp, p)
      self.assertEqual(bytes(cp.carFw[0].fwVersion), radar_fw)
      cp.carFw = []
      return cp
    for messages in ({0x1A3: 8}, {0x191: 8}):   # torque converter automatic, CVT
      for settings in ((), ("RadarRelay",), ("RadarRelay", "RadarRelayOwnGas"), ("RadarRelay", "RadarRelayV5Frames")):
        with self.subTest(messages=messages, settings=settings):
          a170, a160 = (prepared(fw, messages, settings) for fw in (PLUS_RADAR, PLUS_RADAR_A160))
          self.assertTrue(a160.flags & HondaFlags.RADAR_RELAY_FW)
          self.assertEqual(bool(a160.flags & HondaFlags.RADAR_RELAY), bool(settings))
          self.assertEqual(a160.to_dict(), a170.to_dict())
          stock = prepared(STOCK_RADAR_A160, messages, settings)
          self.assertFalse(stock.flags & (HondaFlags.RADAR_RELAY_FW | HondaFlags.RADAR_RELAY | HondaFlags.RADAR_OWN_GAS | HondaFlags.RADAR_RELAY_V5))
          self.assertEqual(stock.to_dict(), prepared(STOCK_RADAR, messages, settings).to_dict())

  def test_gear_of_a_cvt_with_the_relay(self):
    # the Accord 1.5T has a CVT: its gear is in GEARBOX_CVT (0x191), and there is no GEARBOX_AUTO (0x1A3) on the bus
    for radar_fw in (PLUS_RADAR, PLUS_RADAR_A160):
      for address, name, transmission in ((0x191, "GEARBOX_CVT", structs.CarParams.TransmissionType.cvt),
                                          (0x1A3, "GEARBOX_AUTO", structs.CarParams.TransmissionType.automatic)):
        with self.subTest(radar_fw=radar_fw, name=name):
          cp = vehicle(radar_fw=radar_fw, messages={address: 8})
          p, tmp = params_with(True)
          try:
            cp = prepare(cp, p)
          finally:
            tmp.cleanup()
          self.assertTrue(cp.flags & HondaFlags.RADAR_RELAY)
          self.assertEqual(cp.transmissionType, transmission)
          ci, packer = CarInterface(cp), CANPacker(DBC[cp.carFingerprint][Bus.pt])
          ci.update([])
          codes = {gear: value for value, gear in ci.CS.shifter_values.items()}
          for i, (gear, expected) in enumerate((("P", structs.CarState.GearShifter.park), ("D", structs.CarState.GearShifter.drive),
                                                ("R", structs.CarState.GearShifter.reverse))):
            frame = packer.make_can_msg(name, 1, {"GEAR_SHIFTER": codes[gear]})
            self.assertEqual(frame[0], address)
            self.assertEqual(ci.update([((i + 1) * 100_000_000, [frame])]).gearShifter, expected)

  def test_every_listed_radar_belongs_to_one_car(self):
    # the list says what the radar can do, FW_VERSIONS which car it is in: a radar missing there would leave its car unrecognized
    radars = {car: {v.split(b"\x00", 1)[0] for (ecu, *_), versions in ecus.items() if ecu == structs.CarParams.Ecu.fwdRadar for v in versions}
              for car, ecus in FW_VERSIONS.items()}
    for fw in RADAR_RELAY_FW_VERSIONS:
      self.assertEqual(sum(fw in versions for versions in radars.values()), 1, fw)


class TestRadarSetSpeed(unittest.TestCase):
  """With the relay on, cruiseState.speed is the set speed the radar shows on the dash (its own ACC_HUD)."""

  def start(self, relay=True):
    cp = vehicle(radar_fw=PLUS_RADAR)
    cp.carVin = ""
    p, tmp = params_with(relay)
    try:
      cp = prepare(cp, p)
    finally:
      tmp.cleanup()
    self.ci = CarInterface(cp)
    self.packer = CANPacker(DBC[cp.carFingerprint][Bus.pt])
    self.parser = self.ci.can_parsers[Bus.pt]
    self.now = 0
    self.tick()  # the parser subscribes to the other messages on its first read

  def tick(self, dash=None, dt_ms=10, **signals):
    self.now += dt_ms * 1_000_000
    frames = [] if dash is None else [self.packer.make_can_msg("ACC_HUD", self.parser.bus, {"CRUISE_SPEED": dash, **signals})]
    return round(self.ci.update([(self.now, frames)]).cruiseState.speed * 3.6, 3)  # kph, a Float32 in carState

  def test_set_speed_follows_the_radar(self):
    self.start()
    self.assertEqual(self.tick(), 0)
    self.assertEqual(self.tick(56), 56)
    self.assertEqual(self.tick(), 56)          # held between the 10 Hz frames
    for blank in (252, 254, 255, 0, 161):
      self.assertEqual(self.tick(blank), 0)
      self.assertEqual(self.tick(160), 160)

  def test_stopped_frame_expires(self):
    self.start()
    self.tick(56)
    self.assertEqual(self.tick(dt_ms=190), 56)
    self.assertEqual(self.tick(), 0)

  def test_can_valid_never_depends_on_it(self):
    self.start()
    for address, state in self.parser.message_states.items():
      state.ignore_alive = state.ignore_alive or address != 0x30C
    self.tick(dt_ms=20_000)
    self.assertTrue(self.parser.can_valid)            # never seen
    for _ in range(20):
      self.assertEqual(self.tick(56, dt_ms=100, COUNTER=1), 56)
      self.assertTrue(self.parser.can_valid)          # counter stuck
    for _ in range(20):
      self.tick(dt_ms=1000)
      self.assertTrue(self.parser.can_valid)          # gone

  def test_relay_off_does_not_read_it(self):
    self.start(relay=False)
    self.assertEqual(self.tick(56), 0)
    self.assertNotIn(0x30C, self.parser.message_states)


if __name__ == "__main__":
  unittest.main()
