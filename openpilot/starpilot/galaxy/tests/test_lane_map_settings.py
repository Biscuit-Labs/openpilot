import tempfile
import unittest

from openpilot.common.params import Params
from openpilot.starpilot.galaxy.settings import AuthorityContext, SettingsChanged, SettingsGateway
from openpilot.starpilot.galaxy.tests.test_night_star_settings import vehicle
from openpilot.starpilot.lane_map.settings import read as read_settings
from openpilot.starpilot.saved_source import read_saved


class TestLaneMapSettings(unittest.TestCase):
  def setUp(self):
    temporary = tempfile.TemporaryDirectory()
    self.addCleanup(temporary.cleanup)
    self.params = Params(temporary.name)
    cp = vehicle()
    self.context = AuthorityContext(False, cp, cp.to_bytes())   # driving: every row is live
    self.gateway = SettingsGateway(self.params, self, clock=lambda: 100.0)

  def sample(self) -> AuthorityContext:
    return self.context

  def page(self, page='lane_map'):
    return self.gateway.page(page, 'session', b'generation')

  def row(self, label):
    return next(row for row in self.page()['rows'] if row['label'] == label)

  def saved(self, key):
    return read_saved(self.params, key, 16)[0]

  def set(self, label, value=None, direction=0):
    page = self.page()
    index = next(i for i, row in enumerate(page['rows']) if row['label'] == label)
    intent = self.gateway.preview(page['view'], index, direction, 'session', b'generation', value=value)
    return self.gateway.confirm(intent['intent'], 'session', b'generation')

  def test_the_hub_links_the_page(self):
    self.assertIn('Lane Map', {row['label'] for row in self.page('hub')['rows']})

  def test_rows_default_off(self):
    self.assertEqual([row['label'] for row in self.page()['rows']],
                     ['Shadow Mode', 'Show Map Lanes', 'Fill Gaps', 'Blend Into Path', 'Blend Strength', 'Map Turn Assist', 'Map Turn Strength',
                      'Slow for Mapped Turns', 'Use Navigation Route', 'Turn Line Guard'])
    for label in ('Shadow Mode', 'Show Map Lanes', 'Fill Gaps', 'Blend Into Path', 'Map Turn Assist', 'Slow for Mapped Turns', 'Turn Line Guard'):
      self.assertEqual(self.row(label)['value'], 'Off')
      self.assertTrue(self.row(label)['available'])
    for label, value in (('Blend Strength', '30'), ('Map Turn Strength', '70')):
      self.assertEqual(self.row(label)['value'], value)
      self.assertFalse(self.row(label)['available'])

  def test_toggles_save_onroad(self):
    self.assertTrue(self.set('Shadow Mode', 'On'))
    self.assertEqual(self.saved('LaneMapShadow'), b'1')
    self.assertTrue(self.set('Show Map Lanes', 'On'))
    self.assertEqual(self.saved('LaneMapOverlay'), b'1')
    self.assertTrue(self.set('Fill Gaps', 'On'))
    self.assertEqual(self.saved('LaneMapFillGaps'), b'1')
    self.assertTrue(self.set('Fill Gaps', 'Off'))
    self.assertEqual(self.saved('LaneMapFillGaps'), b'0')

  def test_blendful_modes_say_when_blendful_is_off(self):
    self.params.put_bool('LaneCentering', False, block=True)
    self.assertIn('Needs Blendful on', self.row('Fill Gaps')['reason'])
    self.params.put_bool('Blendful', True, block=True)
    self.assertNotIn('no effect until then', self.row('Fill Gaps')['reason'])
    self.params.put_bool('LaneCentering', True, block=True)
    self.assertIn('Needs Lane Centering off', self.row('Blend Into Path')['reason'])

  def test_strength_needs_blend_and_saves_a_fraction(self):
    self.assertTrue(self.set('Blend Into Path', 'On'))
    row = self.row('Blend Strength')
    self.assertTrue(row['available'])
    self.assertEqual((row['minimum'], row['maximum'], row['unit']), (5.0, 100.0, '%'))
    self.assertTrue(self.set('Blend Strength', '45'))
    self.assertEqual(self.saved('LaneMapBlendStrength'), b'0.45')
    self.assertEqual(self.row('Blend Strength')['value'], '45')
    with self.assertRaises(SettingsChanged):
      self.set('Blend Strength', '150')

  def test_nothing_steers_or_runs_until_switched_on(self):
    self.assertIs(self.params.get_default_value('LaneMapTurnAssist'), False)
    opts = read_settings(self.params)
    self.assertFalse(opts.turn_assist or opts.control or opts.live)
    self.assertTrue(self.set('Map Turn Assist', 'On'))
    opts = read_settings(self.params)
    self.assertTrue(opts.turn_assist and opts.live)
    self.assertFalse(opts.control)

  def test_the_line_guard_needs_no_live_map_and_the_slowdown_does(self):
    self.assertTrue(self.set('Turn Line Guard', 'On'))
    opts = read_settings(self.params)
    self.assertTrue(opts.line_guard)
    self.assertFalse(opts.live or opts.turn_assist or opts.control)
    self.assertTrue(self.set('Slow for Mapped Turns', 'On'))
    opts = read_settings(self.params)
    self.assertTrue(opts.turn_speed and opts.live)
    self.assertFalse(opts.turn_assist)

  def test_the_route_needs_the_live_map(self):
    self.assertTrue(self.set('Use Navigation Route', 'On'))
    opts = read_settings(self.params)
    self.assertTrue(opts.route and opts.live)
    self.assertFalse(opts.turn_assist or opts.turn_speed or opts.control)

  def test_turn_assist_needs_no_blendful_and_its_strength_needs_it(self):
    self.assertNotIn('no effect until then', self.row('Map Turn Assist')['reason'])
    self.assertIn('Turn on Map Turn Assist', self.row('Map Turn Strength')['reason'])
    with self.assertRaises(SettingsChanged):
      self.set('Map Turn Strength', '50')
    self.assertTrue(self.set('Map Turn Assist', 'On'))
    self.assertEqual(self.saved('LaneMapTurnAssist'), b'1')
    self.assertTrue(self.set('Map Turn Strength', '50'))
    self.assertEqual(self.saved('LaneMapTurnStrength'), b'0.50')
    self.assertFalse(self.row('Blend Strength')['available'])
