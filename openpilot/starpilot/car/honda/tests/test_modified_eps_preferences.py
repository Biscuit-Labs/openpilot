import tempfile
import unittest
from pathlib import Path

from opendbc.car.honda.meps.modified_eps import ANGLE_RATE_LIMIT_MAX_DEG_S, DEFAULT_SETTINGS
from openpilot.common.params import Params
from openpilot.starpilot.car.honda.modified_eps_settings import REFRESH_NS, ModifiedEpsPreferences, read_settings


class TestModifiedEpsPreferences(unittest.TestCase):
  def setUp(self):
    self.temporary = tempfile.TemporaryDirectory()
    self.addCleanup(self.temporary.cleanup)
    self.params = Params(str(Path(self.temporary.name) / 'params'))

  def test_unset_reads_the_registry_defaults(self):
    # the Steering Angle Rate Limit default is the 170 deg/s ceiling itself
    self.assertEqual(read_settings(self.params), DEFAULT_SETTINGS)
    self.assertEqual(DEFAULT_SETTINGS.angle_rate_limit_deg_s, ANGLE_RATE_LIMIT_MAX_DEG_S)

  def test_saved_angle_rate_limit_is_clamped_to_the_eps_slew_limit(self):
    for saved, expected in ((1000, 170.0), (171, 170.0), (170, 170.0), (100, 100.0), (0, 0.0)):
      self.params.put("HondaEpsAngleRateLimit", saved, block=True)
      self.assertEqual(read_settings(self.params).angle_rate_limit_deg_s, expected, saved)

  def test_saved_values_are_read_and_clamped(self):
    self.params.put("HondaMinSteerSpeed", 0, block=True)
    self.params.put("HondaEpsAngleRateLimit", 5000, block=True)
    settings = read_settings(self.params)
    self.assertEqual(settings.min_steer_speed_mph, 0)
    self.assertEqual(settings.angle_rate_limit_deg_s, ANGLE_RATE_LIMIT_MAX_DEG_S)   # 5000 reads as the 170 deg/s ceiling
    self.assertEqual(set(settings.__dataclass_fields__), {"min_steer_speed_mph", "angle_rate_limit_deg_s", "override_follow", "quick_unwind"})

  def test_follow_wheel_during_override_has_its_own_switch_on_the_accord_and_on_the_other_cars(self):
    self.assertFalse(DEFAULT_SETTINGS.override_follow)
    self.assertTrue(read_settings(self.params, accord=True).override_follow)    # never saved: on for the Accord
    self.assertFalse(read_settings(self.params).override_follow)                # and off for any other car
    # the manager saves defaults at start, so the Accord's "1" is on every device: it must not switch another car on
    self.params.put_bool("HondaEpsOverrideFollow", True, block=True)
    self.assertFalse(read_settings(self.params).override_follow)
    self.params.put_bool("HondaEpsOverrideFollowOtherCars", True, block=True)
    self.assertTrue(read_settings(self.params).override_follow)
    self.assertTrue(ModifiedEpsPreferences(self.params).current().override_follow)
    self.params.put_bool("HondaEpsOverrideFollow", False, block=True)
    self.assertFalse(read_settings(self.params, accord=True).override_follow)   # the other cars' switch does nothing on the Accord
    self.assertTrue(read_settings(self.params).override_follow)

  def test_quicker_unwind_is_off_until_saved_and_read_for_the_accord_only(self):
    self.assertFalse(DEFAULT_SETTINGS.quick_unwind)
    self.assertFalse(read_settings(self.params, accord=True).quick_unwind)
    self.params.put_bool("HondaEpsQuickUnwind", True, block=True)
    self.assertTrue(read_settings(self.params, accord=True).quick_unwind)
    self.assertFalse(read_settings(self.params).quick_unwind)

  def test_quicker_unwind_reads_as_off_when_the_store_does_not_know_the_key(self):
    class Old:
      def get(self, key, block=False, return_default=False):
        if key in ("HondaEpsQuickUnwind", "HondaEpsOverrideFollowOtherCars"):
          raise KeyError(key)
        return None
    self.assertFalse(read_settings(Old(), accord=True).quick_unwind)
    self.assertFalse(read_settings(Old()).override_follow)

  def test_a_store_without_the_switch_reads_as_on_for_the_accord(self):
    class Bare:
      def get(self, key, block=False, return_default=False):
        return None
    self.assertTrue(read_settings(Bare(), accord=True).override_follow)
    self.assertFalse(read_settings(Bare()).override_follow)

  def test_refreshes_once_a_second(self):
    now = [0]
    preferences = ModifiedEpsPreferences(self.params, clock=lambda: now[0])
    self.params.put("HondaMinSteerSpeed", 7, block=True)
    now[0] = REFRESH_NS - 1
    self.assertEqual(preferences.current().min_steer_speed_mph, 1)
    now[0] = REFRESH_NS
    self.assertEqual(preferences.current().min_steer_speed_mph, 7)


if __name__ == "__main__":
  unittest.main()
