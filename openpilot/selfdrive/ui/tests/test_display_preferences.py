"""Native Device policy with saved display choices and no hardware calls."""

from types import SimpleNamespace as NS
import tempfile
import unittest
from unittest.mock import Mock, patch

from openpilot.common.params import Params
from openpilot.selfdrive.ui import ui_state as module
from openpilot.system.ui.lib.application import MouseEvent, MousePos
from openpilot.starpilot.ui.display_preferences import AUTO, SCREEN_OFF, SCREEN_OFF_MINUTES, DisplayPreferences, read_preferences


class DisplayDeviceTests(unittest.TestCase):
  def setUp(self):
    temporary = tempfile.TemporaryDirectory()
    self.addCleanup(temporary.cleanup)
    self.params = Params(temporary.name)
    self.state = NS(params=self.params, started=False, ignition=False, light_sensor=-1,
                    projection_read_only=False, sm=NS(valid={}, alive={}), received_since_started=lambda _service: True)
    self.patches = [patch.object(module, "ui_state", self.state),
                    patch.object(module.gui_app, "big_ui", return_value=True),
                    patch.object(module.HARDWARE, "set_display_power"),
                    patch.object(module.HARDWARE, "set_screen_brightness")]
    for guard in self.patches:
      guard.start()
      self.addCleanup(guard.stop)
    filter_guard = patch.object(module.FirstOrderFilter, "update", autospec=True,
                                side_effect=lambda _filter, value: value)
    self.filter_update = filter_guard.start()
    self.addCleanup(filter_guard.stop)
    self.device = module.Device()

  def test_absent_master_matches_existing_auto_and_timeout_policy(self):
    self.device._refresh_display_preferences()
    self.assertFalse(self.device._display_preferences.enabled)
    self.assertEqual(self.device.interactive_timeout, 30)
    self.device._update_brightness()
    self.assertEqual(self.device._brightness_target, module.BACKLIGHT_OFFROAD)
    self.state.started = self.state.ignition = True
    self.state.light_sensor = 100
    self.assertEqual(self.device.interactive_timeout, 10)
    self.device._update_brightness()
    self.assertEqual(self.device._brightness_target, 100)
    self.device._awake = False
    self.device._update_brightness()
    self.assertEqual(self.device._brightness_target, 0)

  def test_manual_target_uses_existing_filter_and_wake_zero(self):
    self.params.put_bool("StarPilotDisplayPreferencesEnabled", True, block=True)
    self.params.put("ScreenBrightness", 40, block=True)
    self.params.put("ScreenBrightnessOnroad", 75, block=True)
    self.params.put("ScreenTimeout", 45, block=True)
    self.params.put("ScreenTimeoutOnroad", 20, block=True)
    self.device._refresh_display_preferences()
    self.assertEqual(self.device.interactive_timeout, 45)
    self.device._update_brightness()
    self.filter_update.assert_called_with(self.device._brightness_filter, 40)
    self.state.started = self.state.ignition = True
    self.assertEqual(self.device.interactive_timeout, 20)
    self.device._update_brightness()
    self.filter_update.assert_called_with(self.device._brightness_filter, 75)
    self.device._awake = False
    self.device._update_brightness()
    self.assertEqual(self.device._brightness_target, 0)
    self.device.set_override_interactive_timeout(7)
    self.assertEqual(self.device.interactive_timeout, 7)

  def test_bounded_reads_invalidation_and_ignition_transition(self):
    with patch.object(module, "read_preferences", wraps=read_preferences) as reads, \
         patch.object(module.time, "monotonic", side_effect=[10.0, 10.2, 11.1, 11.2]):
      self.device._refresh_display_preferences()
      self.device._refresh_display_preferences()
      self.assertEqual(reads.call_count, 1)
      self.device._refresh_display_preferences()
      self.assertEqual(reads.call_count, 2)
      self.device.invalidate_display_preferences()
      self.device._refresh_display_preferences()
      self.assertEqual(reads.call_count, 3)
    self.params.put_bool("StarPilotDisplayPreferencesEnabled", True, block=True)
    self.device.invalidate_display_preferences()
    self.device._refresh_display_preferences()
    self.device._interaction_time = 1
    with patch.object(self.device, "_reset_interactive_timeout", wraps=self.device._reset_interactive_timeout) as reset, \
         patch.object(module.time, "monotonic", return_value=100.):
      self.state.ignition = True
      self.device._update_wakefulness()
      reset.assert_called_once()
      self.assertEqual(self.device._interaction_time, 130.)
    self.assertTrue(self.device.awake)

  def test_forced_offroad_uses_parked_timeout_with_live_ignition(self):
    for saved in (False, True):
      with self.subTest(saved=saved):
        self.params.put_bool("StarPilotDisplayPreferencesEnabled", saved, block=True)
        self.params.put("ScreenTimeout", 5, block=True)
        self.params.put("ScreenTimeoutOnroad", 20, block=True)
        self.state.started = self.state.ignition = True
        device = module.Device()
        callback = Mock()
        device.add_interactive_timeout_callback(callback)
        with patch.object(device, "_start_brightness_thread"), \
             patch.object(module, "PC", False), \
             patch.object(module.gui_app, "_mouse_events", []), \
             patch.object(module.gui_app, "set_should_render"), \
             patch.object(module.time, "monotonic", return_value=100.) as clock:
          device.update()
          self.assertTrue(device.awake)
          self.state.started = False  # hardwared force-offroad, physical ignition remains ON.
          clock.return_value = 101.
          device.update()
          self.assertTrue(self.state.ignition)
          self.assertEqual(device.interactive_timeout, 5 if saved else 30)
          self.assertEqual(device._interaction_time, 106. if saved else 131.)
          self.assertTrue(device.awake)
          clock.return_value = 140.
          device.update()
          self.assertFalse(device.awake)
          module.HARDWARE.set_display_power.assert_called_with(False)
          callback.assert_called_once()
          clock.return_value = 140.1
          device.update()
          self.assertFalse(device.awake)
          self.assertEqual(device._brightness_target, 0)
          callback.assert_called_once()
          module.gui_app.mouse_events.append(MouseEvent(MousePos(0., 0.), 0, True, False, True, 141.))
          clock.return_value = 141.
          device.update()
          self.assertTrue(device.awake)
          module.HARDWARE.set_display_power.assert_called_with(True)
          module.gui_app.mouse_events.clear()
          self.state.started = True
          clock.return_value = 142.
          device.update()
          self.assertTrue(device.awake)
          self.assertEqual(device.interactive_timeout, 20 if saved else 10)
          clock.return_value = 200.
          device.update()
          self.assertTrue(device.awake)  # Effective onroad remains awake after its UI timeout.

  def test_invalid_saved_values_fail_to_existing_auto_policy(self):
    self.params.put_bool("StarPilotDisplayPreferencesEnabled", True, block=True)
    self.params.put("ScreenBrightnessOnroad", 0, block=True)
    saved = read_preferences(self.params, large=True)
    self.assertTrue(saved.enabled)
    self.assertEqual(saved.driving_brightness, 101)
    self.params.put("ScreenTimeoutOnroad", 999, block=True)
    self.assertEqual(read_preferences(self.params, large=True).driving_timeout, 10)

  def test_screen_off_timeout_single_tap_wake_and_critical_alerts(self):
    for large in (True, False):
      with self.subTest(large=large), patch.object(module.gui_app, "big_ui", return_value=large):
        self.state.sm = NS(valid={}, alive={})
        self.device = module.Device()
        self._check_screen_off_timeout_single_tap_wake_and_critical_alerts(large)

  def _check_screen_off_timeout_single_tap_wake_and_critical_alerts(self, large):
    self.params.put_bool(SCREEN_OFF, True, block=True)
    self.state.started = self.state.ignition = True
    with patch.object(self.device, "_start_brightness_thread"), \
         patch.object(module.gui_app, "_mouse_events", []), \
         patch.object(module.gui_app, "set_should_render") as render, \
         patch.object(module.time, "monotonic", return_value=100.) as clock:
      self.device.update()
      self.assertTrue(self.device.awake)
      self.assertEqual(self.device.interactive_timeout, 10 if large else 5)
      clock.return_value = 106.
      self.device.update()
      self.assertEqual(self.device.awake, large)
      clock.return_value = 111.
      self.device.update()
      self.assertFalse(self.device.awake)
      self.assertEqual(self.device._brightness_target, 0)
      render.assert_called_with(False)
      module.HARDWARE.set_display_power.assert_called_with(False)
      gui_events = module.gui_app.mouse_events
      gui_events.append(MouseEvent(MousePos(0., 0.), 0, True, False, True, 112.))
      clock.return_value = 112.
      self.device.update()
      self.assertTrue(self.device.awake)
      self.assertGreater(self.device._brightness_target, 0)
      self.assertEqual(gui_events, [])  # Wake press cannot activate an underlying button.
      render.assert_called_with(True)
      gui_events.append(MouseEvent(MousePos(0., 0.), 0, False, True, False, 112.1))
      clock.return_value = 112.1
      self.device.update()
      self.assertEqual(gui_events, [])  # Wake release is consumed too.
      clock.return_value = 123.
      self.device.update()
      self.assertFalse(self.device.awake)
      alert = NS(alertStatus=module.log.SelfdriveState.AlertStatus.critical, alertType="")
      class Messages(dict):
        valid = {"selfdriveState": True}
        alive = {"selfdriveState": True}
      self.state.sm = Messages(selfdriveState=alert)
      self.device.update()
      self.assertTrue(self.device.awake)
      alert.alertStatus = module.log.SelfdriveState.AlertStatus.normal
      clock.return_value = 124.
      self.device.update()
      self.assertTrue(self.device.awake)
      clock.return_value = 134.
      self.device.update()
      self.assertFalse(self.device.awake)
      self.assertTrue(self.device.toggle_screen_off())  # Existing controller shortcut also wakes automatic sleep.
      self.assertTrue(self.device.awake)
      clock.return_value = 155.
      self.device.update()
      self.assertFalse(self.device.awake)
      self.state.started = False
      self.device.update()
      self.assertTrue(self.device.awake)

  def test_screen_off_setting_changes_wake_and_use_saved_driving_timeout(self):
    self.params.put_bool("StarPilotDisplayPreferencesEnabled", True, block=True)
    self.params.put("ScreenTimeoutOnroad", 20, block=True)
    self.params.put_bool(SCREEN_OFF, True, block=True)
    self.state.started = self.state.ignition = True
    with patch.object(self.device, "_start_brightness_thread"), \
         patch.object(module.gui_app, "_mouse_events", []), \
         patch.object(module.gui_app, "set_should_render"), \
         patch.object(module.time, "monotonic", return_value=100.) as clock:
      self.device.update()
      clock.return_value = 111.
      self.device.update()
      self.assertTrue(self.device.awake)
      clock.return_value = 121.
      self.device.update()
      self.assertFalse(self.device.awake)
      self.params.put_bool(SCREEN_OFF, False, block=True)
      self.device.invalidate_display_preferences()
      self.device.update()
      self.assertTrue(self.device.awake)
      clock.return_value = 200.
      self.device.update()
      self.assertTrue(self.device.awake)

  def test_separate_minutes_timer_wakes_on_actions_without_delaying_interaction_timeout(self):
    self.params.put_bool(SCREEN_OFF, True, block=True)
    self.params.put(SCREEN_OFF_MINUTES, 1, block=True)
    self.state.started = self.state.ignition = True
    status = module.log.SelfdriveState.AlertStatus
    state = NS(state=NS(raw=0), active=False, alertType="", alertStatus=status.normal)
    axis = NS(lateralActive=False, longitudinalActive=False)

    class Messages(dict):
      valid = {"selfdriveState": True, "aolAxisState": True}
      alive = {"selfdriveState": True}

    self.state.sm = Messages(selfdriveState=state)
    callback = Mock()
    self.device.add_interactive_timeout_callback(callback)
    with (patch.object(self.device, "_start_brightness_thread"),
          patch.object(module.gui_app, "_mouse_events", []),
          patch.object(module.gui_app, "set_should_render"),
          patch.object(module, "current_axis", return_value=axis),
          patch.object(module.time, "monotonic", return_value=100.) as clock):
      self.device.update()
      clock.return_value = 111.
      self.device.update()
      callback.assert_called_once()
      self.assertTrue(self.device.awake)
      clock.return_value = 160.
      self.device.update()
      self.assertFalse(self.device.awake)
      state.state.raw = 1
      clock.return_value = 161.
      self.device.update()
      self.assertTrue(self.device.awake)
      clock.return_value = 221.
      self.device.update()
      self.assertFalse(self.device.awake)
      axis.lateralActive = True
      clock.return_value = 222.
      self.device.update()
      self.assertTrue(self.device.awake)
      clock.return_value = 282.
      self.device.update()
      self.assertFalse(self.device.awake)
      state.alertType = "newAlert"
      clock.return_value = 283.
      self.device.update()
      self.assertTrue(self.device.awake)
      self.assertTrue(self.device.toggle_screen_off())
      state.state.raw = 0
      self.device.update()
      self.assertFalse(self.device.awake)
      state.alertStatus = status.critical
      self.device.update()
      self.assertTrue(self.device.awake)

  def test_started_transition_refreshes_saved_profile_without_worker_restart(self):
    self.params.put_bool("StarPilotDisplayPreferencesEnabled", True, block=True)
    self.params.put("ScreenBrightnessOnroad", 80, block=True)
    with patch.object(self.device, "_start_brightness_thread") as start, \
         patch.object(module, "read_preferences", wraps=read_preferences) as reads:
      self.device.update()
      self.device.update()
      self.assertEqual(reads.call_count, 1)
      self.state.started = self.state.ignition = True
      self.device.update()
      self.assertEqual(reads.call_count, 2)
      self.assertEqual(self.filter_update.call_args.args[-1], 80)
      self.assertEqual(start.call_count, 3)

  def test_parked_timeout_callback_and_ignition_wake(self):
    self.params.put_bool("StarPilotDisplayPreferencesEnabled", True, block=True)
    self.params.put("ScreenTimeout", 5, block=True)
    self.device._refresh_display_preferences()
    callback = Mock()
    self.device.add_interactive_timeout_callback(callback)
    self.device._interaction_time = 1
    with patch.object(module, "PC", False), patch.object(module.gui_app, "set_should_render") as render:
      self.device._update_wakefulness()
      callback.assert_called_once()
      self.assertFalse(self.device.awake)
      render.assert_called_with(False)
      self.state.ignition = True
      self.device._update_wakefulness()
      self.assertTrue(self.device.awake)
      render.assert_called_with(True)


class BrightnessTests(unittest.TestCase):
  """Shown level over time with the real filter."""

  def setUp(self):
    self.status = module.log.SelfdriveState.AlertStatus
    self.alert = NS(alertStatus=self.status.normal, alertType="steerSaturated/warning")

    class Messages(dict):
      valid = {"selfdriveState": True}
      alive = {"selfdriveState": True}
      recv_time = {"selfdriveState": 100.}

    self.sm = Messages(selfdriveState=self.alert)
    self.state = NS(started=True, ignition=True, light_sensor=-1., projection_read_only=False, chestnut_loading=False, sm=self.sm,
                    received_since_started=lambda _service: True)
    self.gui = Mock(target_fps=60, mouse_events=[])
    for guard in (patch.object(module, "ui_state", self.state), patch.object(module, "gui_app", self.gui),
                  patch.object(module, "MICI_NIGHT_MODE", False), patch.object(module, "PC", False),
                  patch.object(module.HARDWARE, "set_display_power")):
      guard.start()
      self.addCleanup(guard.stop)
    clock = patch.object(module.time, "monotonic", return_value=100.)
    self.clock = clock.start()
    self.addCleanup(clock.stop)
    self.device = module.Device()

  def level(self, seconds=0.):
    for _ in range(max(1, round(seconds * 60))):
      self.device._update_brightness()
    return self.device._last_brightness

  def choose(self, driving=AUTO, parked=AUTO):
    self.device._display_preferences = DisplayPreferences(enabled=True, driving_brightness=driving, parked_brightness=parked)

  def test_chosen_level_shows_at_once(self):
    self.state.light_sensor = 100.
    self.assertGreater(self.level(60), 98)
    for chosen in (10, 80, 5, 100):
      self.choose(chosen)
      self.assertEqual(self.level(), chosen)
      self.assertEqual(self.level(5), chosen)

  def test_drive_start_and_end_show_the_saved_level_at_once(self):
    self.state.started = False
    self.choose(driving=10, parked=70)
    self.assertEqual(self.level(), 70)
    self.state.started = True
    self.assertEqual(self.level(), 10)
    self.state.started = False
    self.assertEqual(self.level(), 70)

  def test_back_to_auto_fades_in_a_few_seconds_then_auto_is_slow_again(self):
    self.state.light_sensor = 100.
    self.choose(10)
    self.level(1)
    self.choose()
    self.assertLess(self.level(), 35)  # a fade, not a jump
    self.assertGreater(self.level(6), 98)
    self.state.light_sensor = 8.
    self.assertGreater(self.level(1), 90)

  def test_auto_curve_changes_only_below_reading_8(self):
    def old(reading):
      return 30 + 70 * (reading / 903.3 if reading <= 8 else ((reading + 16) / 116) ** 3)

    def target(reading):
      self.state.light_sensor = reading
      with patch.object(self.device._brightness_filter, "update", side_effect=lambda value: value) as update:
        self.device._update_brightness()
      return update.call_args.args[0]

    for tenth in range(80, 1001):
      self.assertAlmostEqual(target(tenth / 10), old(tenth / 10), places=9)
    self.assertAlmostEqual(target(0.), 10.)
    self.assertAlmostEqual(target(4.), (10 + old(8)) / 2)
    self.assertAlmostEqual(target(7.9999), old(8), places=3)
    levels = [target(tenth / 10) for tenth in range(1001)]
    self.assertEqual(levels, sorted(levels))
    self.assertLess(max(b - a for a, b in zip(levels, levels[1:], strict=False)), .3)

  def test_dark_drive_reaches_10_percent_and_no_camera_does_not_dim(self):
    self.state.light_sensor = 0.
    self.assertEqual(self.level(60), 10)
    self.state.light_sensor = -1.
    self.assertEqual(self.level(60), module.BACKLIGHT_OFFROAD)
    self.state.started = False
    self.state.light_sensor = 0.
    self.assertEqual(self.level(60), module.BACKLIGHT_OFFROAD)

  def test_reading_near_dark_does_not_pump(self):
    self.state.light_sensor = 4.
    self.level(60)
    levels = []
    for _ in range(30):
      for reading in (0., 8.):
        self.state.light_sensor = reading
        levels.append(self.level(1))
    self.assertLessEqual(max(levels) - min(levels), 2)

  def test_daylight_after_the_dark_starts_at_the_old_minimum(self):
    self.state.light_sensor = 0.
    self.level(60)
    self.state.light_sensor = 90.  # street lights: slow as always
    self.assertLess(self.level(), 12)
    self.state.light_sensor = 99.
    self.assertLess(self.level(), 15)  # one bright light is no daylight
    self.clock.return_value += 2.
    self.assertLess(self.level(), 15)
    self.state.light_sensor = 90.
    self.level()
    self.state.light_sensor = 99.
    self.clock.return_value += 2.
    self.assertLess(self.level(), 15)  # the time starts again
    self.clock.return_value += 3.
    self.assertGreaterEqual(self.level(), 30)

  def test_night_start_from_a_dim_parked_level_stays_dim(self):
    # Readings as logged at night: none for 1 s, then 100 for 1.5 s, then dark.
    self.state.started = False
    self.choose(parked=10)
    self.assertEqual(self.level(1), 10)
    self.state.started = True
    levels = []
    for reading, seconds in ((-1., 1.), (100., 1.5), (0., 5.)):
      self.state.light_sensor = reading
      for _ in range(round(seconds * 60)):
        self.clock.return_value += 1 / 60
        levels.append(self.level())
    self.assertLessEqual(max(levels), 30)

  def test_important_alert_brightens_at_once_and_the_level_returns(self):
    for name, chosen, reading, normal, bright in (("auto at night", AUTO, 0., 10, 30), ("dim at night", 5, 0., 5, 30),
                                                  ("dim in daylight", 5, 100., 5, 100)):
      with self.subTest(name):
        self.choose(chosen)
        self.state.light_sensor = reading
        self.assertEqual(self.level(80), normal)
        for status in (self.status.userPrompt, self.status.critical):
          self.alert.alertStatus = status
          self.assertEqual(self.level(), bright)
          self.sm.alive["selfdriveState"] = False  # a short gap keeps the alert on the screen
          self.assertEqual(self.level(3), bright)
          self.sm.alive["selfdriveState"] = True
          self.alert.alertStatus = self.status.normal
          self.clock.return_value += 4.9
          self.assertEqual(self.level(), bright)  # and a repeating alert does not make it blink
          self.clock.return_value += .2
          self.assertEqual(self.level(), normal)
        self.sm.recv_time["selfdriveState"] = self.clock.return_value
        self.sm.alive["selfdriveState"] = False
        self.clock.return_value += 4.9
        self.assertEqual(self.level(), normal)
        self.clock.return_value += .2  # selfdriveState silent: the view shows its own critical alert
        self.assertEqual(self.level(), bright)
        self.sm.alive["selfdriveState"] = True
        self.clock.return_value += 6.

  def test_prompts_that_are_no_warning_leave_the_screen_alone(self):
    self.device._display_preferences = DisplayPreferences(enabled=True, turn_off_screen=True, driving_brightness=10)
    self.state.light_sensor = 100.
    self.device._reset_interactive_timeout()
    self.device._update_wakefulness()
    self.level(20)
    self.clock.return_value += 60.
    self.alert.alertStatus = self.status.userPrompt
    for kind in ("startupMaster/permanent", "brakeHold/warning", "resumeRequired/warning"):
      self.alert.alertType = kind
      self.device._update_wakefulness()
      self.assertFalse(self.device.awake)
    self.device._awake = True
    self.assertEqual(self.level(), 10)

  def test_orange_alert_lights_a_dark_screen_and_it_goes_dark_again(self):
    self.state.light_sensor = 0.
    for by_hand in (True, False):
      with self.subTest(by_hand=by_hand):
        self.device._display_preferences = DisplayPreferences(enabled=True, turn_off_screen=not by_hand, driving_brightness=10)
        self.device._reset_interactive_timeout()
        self.device._update_wakefulness()
        self.assertTrue(self.device.awake)
        if by_hand:
          self.assertTrue(self.device.toggle_screen_off())
        else:
          self.clock.return_value += 60.
        self.device._update_wakefulness()
        self.assertFalse(self.device.awake)
        self.assertEqual(self.level(), 0)
        self.alert.alertStatus = self.status.userPrompt
        self.device._update_wakefulness()
        self.assertTrue(self.device.awake)
        self.assertEqual(self.level(), 30)
        self.alert.alertStatus = self.status.normal
        self.clock.return_value += 4.9
        self.device._update_wakefulness()
        self.assertTrue(self.device.awake)
        self.clock.return_value += .2
        self.device._update_wakefulness()
        self.assertFalse(self.device.awake)
        self.assertEqual(self.level(), 0)
        self.device._screen_off = False

  def test_blind_spot_warning_lights_the_screen_without_a_native_alert(self):
    car = {"canValid": True, "canTimeout": False, "vEgo": 30., "leftBlinker": False, "rightBlinker": False,
           "leftBlindspot": False, "rightBlindspot": False}
    self.sm.valid = {"selfdriveState": True, "carState": True}
    self.sm.alive = {"selfdriveState": True, "carState": True}
    self.choose(10)
    self.assertTrue(self.device.toggle_screen_off())
    for changes, lit in (({"leftBlindspot": True}, False), ({"leftBlinker": True}, False),
                         ({"leftBlinker": True, "rightBlindspot": True}, False),
                         ({"leftBlinker": True, "rightBlinker": True, "leftBlindspot": True}, False),
                         ({"leftBlinker": True, "leftBlindspot": True, "vEgo": 0.}, False),
                         ({"leftBlinker": True, "leftBlindspot": True, "canValid": False}, False),
                         ({"leftBlinker": True, "leftBlindspot": True}, True),
                         ({"rightBlinker": True, "rightBlindspot": True}, True)):
      with self.subTest(changes):
        self.sm["carState"] = NS(**(car | changes))
        self.device._update_wakefulness()
        self.assertEqual(self.device.awake, lit)
        self.assertEqual(self.level(), 30 if lit else 0)
        self.sm["carState"] = NS(**car)
        self.clock.return_value += 6.
        self.device._update_wakefulness()
        self.assertFalse(self.device.awake)
    self.sm["carState"] = NS(**(car | {"leftBlinker": True, "leftBlindspot": True}))
    self.sm.alive["carState"] = False
    self.device._update_wakefulness()
    self.assertFalse(self.device.awake)

  def test_screen_off_button_during_an_alert_takes_effect_after_it(self):
    self.alert.alertStatus = self.status.userPrompt
    self.device._update_wakefulness()
    self.assertTrue(self.device.toggle_screen_off())
    self.assertTrue(self.device.awake)
    self.device._update_wakefulness()
    self.assertTrue(self.device.awake)
    self.alert.alertStatus = self.status.normal
    self.clock.return_value += 6.
    self.device._update_wakefulness()
    self.assertFalse(self.device.awake)

  def test_screen_off_button_can_be_taken_back_during_an_alert(self):
    for off_before, presses, awake in ((True, 1, True), (True, 2, False), (False, 1, False), (False, 2, True)):
      with self.subTest(off_before=off_before, presses=presses):
        self.device._screen_off = False
        self.device._update_wakefulness()
        if off_before:
          self.device.toggle_screen_off()
          self.device._update_wakefulness()
        self.assertEqual(self.device.awake, not off_before)
        self.alert.alertStatus = self.status.userPrompt
        self.device._update_wakefulness()
        for _ in range(presses):
          self.device.toggle_screen_off()
          self.assertTrue(self.device.awake)
        self.alert.alertStatus = self.status.normal
        self.clock.return_value += 6.
        self.device._update_wakefulness()
        self.assertEqual(self.device.awake, awake)

  def test_steering_paused_lights_the_screen_although_it_is_not_orange(self):
    self.assertTrue(self.device.toggle_screen_off())
    self.device._update_wakefulness()
    self.assertFalse(self.device.awake)
    self.alert.alertType = "aolAvailability/warning"
    self.device._update_wakefulness()
    self.assertTrue(self.device.awake)

  def test_silent_selfdrived_wakes_the_screen(self):
    self.assertTrue(self.device.toggle_screen_off())
    self.sm.alive["selfdriveState"] = False
    self.clock.return_value += 4.
    self.device._update_wakefulness()
    self.assertFalse(self.device.awake)
    self.clock.return_value += 2.
    self.device._update_wakefulness()
    self.assertTrue(self.device.awake)

  def test_alert_right_after_a_night_start_does_not_glare(self):
    self.state.started = False
    self.choose(driving=10, parked=100)
    self.level(1)
    self.state.started = True
    self.alert.alertStatus = self.status.userPrompt
    levels = []
    for reading, seconds in ((-1., 1.), (100., 1.5), (0., 5.)):
      self.state.light_sensor = reading
      levels += [self.level() for _ in range(round(seconds * 60))]
    self.assertLessEqual(max(levels), 45)

  def test_critical_alert_never_lowers_a_brighter_level_and_old_alerts_do_not_count(self):
    self.alert.alertStatus = self.status.critical
    self.choose(80)
    self.assertEqual(self.level(), 80)
    self.choose(10, 10)
    self.state.received_since_started = lambda _service: False
    self.clock.return_value += 6.
    self.assertEqual(self.level(), 10)
    self.state.received_since_started = lambda _service: True
    self.state.started = False
    self.assertEqual(self.level(), 10)

  def test_critical_alert_wakes_a_sleeping_screen_at_30_percent(self):
    self.state.light_sensor = 0.
    self.device._display_preferences = DisplayPreferences(enabled=True, turn_off_screen=True, driving_brightness=10)
    self.device._reset_interactive_timeout()
    self.device._update_wakefulness()
    self.clock.return_value = self.sm.recv_time["selfdriveState"] = 200.
    self.device._update_wakefulness()
    self.assertFalse(self.device.awake)
    self.assertEqual(self.level(), 0)
    self.alert.alertStatus = self.status.critical
    self.assertEqual(self.level(), 0)  # brightness alone never wakes the screen
    self.device._update_wakefulness()
    self.assertTrue(self.device.awake)
    self.assertEqual(self.level(), 30)

  def test_comma_four_keeps_its_filter_and_minimum(self):
    with patch.object(module, "MICI_NIGHT_MODE", True):
      self.state.light_sensor = 0.
      self.assertEqual(self.level(120), 30)
      self.assertAlmostEqual(self.gui.set_dim.call_args.args[0], .4, places=3)
      self.alert.alertStatus = self.status.critical
      self.choose(20)
      self.level(120)
      self.assertEqual(self.level(), 20)
      self.choose(100)
      self.assertEqual(self.level(), 20)
      self.assertAlmostEqual(self.level(10), 71, delta=1)
