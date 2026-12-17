"""Observable lane-change state sequences under optional saved preferences."""

from types import SimpleNamespace
import unittest

from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.selfdrive.controls.lib.desire_helper import AUTO_WIDTH_PAUSE_FRAMES, DesireHelper
from openpilot.starpilot.lateral.lane_change_preferences import LaneChangePolicy


def car(**changes):
  values = {"vEgo": 30 * CV.MPH_TO_MS, "leftBlinker": False, "rightBlinker": False,
            "steeringPressed": False, "steeringTorque": 0.0, "leftBlindspot": False, "rightBlindspot": False}
  values.update(changes)
  return SimpleNamespace(**values)


def observed(helper, state, active=True, probability=1.0):
  helper.update(state, active, probability)
  return helper.lane_change_state, helper.lane_change_direction, helper.desire


class DesireHelperPreferencesTests(unittest.TestCase):
  def test_auto_delay_geometry_and_manual_fallback(self):
    policy = LaneChangePolicy(True, 0.0, False, True, 0.10, 3.0)
    helper = DesireHelper(policy)
    left = car(leftBlinker=True)
    helper.update(left, True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual((helper.lane_change_state, helper.desire), (log.LaneChangeState.preLaneChange, log.Desire.none))
    helper.update(left, True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(helper.lane_change_state, log.LaneChangeState.preLaneChange)
    for _ in range(3):
      helper.update(left, True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual((helper.lane_change_state, helper.desire),
                     (log.LaneChangeState.laneChangeStarting, log.Desire.laneChangeLeft))

    blocked = DesireHelper(policy)
    blocked.update(left, True, 1.0, auto_evidence=False, engaged=True)
    for _ in range(10):
      blocked.update(left, True, 1.0, auto_evidence=False, engaged=True)
    self.assertEqual(blocked.lane_change_state, log.LaneChangeState.preLaneChange)
    blocked.update(car(leftBlinker=True, steeringPressed=True, steeringTorque=1), True, 1.0,
                   auto_evidence=False, engaged=True)
    self.assertEqual(blocked.lane_change_state, log.LaneChangeState.laneChangeStarting)

    delayed = DesireHelper(policy)
    delayed.update(left, True, 1.0, auto_evidence=True, engaged=True)
    delayed.update(left, True, 1.0, auto_evidence=True, engaged=True)
    delayed.update(left, True, 1.0, auto_evidence=False, engaged=True)
    delayed.update(left, True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(delayed.lane_change_state, log.LaneChangeState.preLaneChange)
    delayed.update(left, True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(delayed.lane_change_state, log.LaneChangeState.laneChangeStarting)

    disengaged = DesireHelper(policy)
    disengaged.update(left, True, 1.0, auto_evidence=True, engaged=True)
    disengaged.update(left, True, 1.0, auto_evidence=True, engaged=False)
    self.assertEqual(disengaged.lane_change_state, log.LaneChangeState.preLaneChange)
    disengaged.update(left, True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(disengaged.lane_change_state, log.LaneChangeState.preLaneChange)
    disengaged.update(car(leftBlinker=True, steeringPressed=True, steeringTorque=1), True, 1.0,
                       auto_evidence=False, engaged=False)
    self.assertEqual(disengaged.lane_change_state, log.LaneChangeState.laneChangeStarting)

  def test_auto_never_uses_blindspot_or_unengaged_and_hazards_disarm(self):
    policy = LaneChangePolicy(True, 0.0, True, True, 0.0, 3.0)
    helper = DesireHelper(policy)
    left = car(leftBlinker=True)
    helper.update(left, True, 1.0, auto_evidence=True, engaged=False)
    self.assertEqual(helper.lane_change_state, log.LaneChangeState.preLaneChange)
    helper.update(car(), True, 1.0, auto_evidence=True, engaged=True)
    helper.update(left, True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(helper.lane_change_state, log.LaneChangeState.preLaneChange)
    helper.update(car(leftBlinker=True, leftBlindspot=True), True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(helper.lane_change_state, log.LaneChangeState.preLaneChange)
    helper.update(car(leftBlinker=True, rightBlinker=True), True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(helper.lane_change_state, log.LaneChangeState.off)
    helper.update(car(rightBlinker=True), True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(helper.lane_change_state, log.LaneChangeState.preLaneChange)
    self.assertEqual(helper.auto_status, "manualRequired")
    helper.update(car(), True, 1.0, auto_evidence=True, engaged=True)
    helper.update(car(rightBlinker=True), True, 1.0, auto_evidence=True, engaged=True)
    helper.update(car(rightBlinker=True), True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual((helper.lane_change_state, helper.lane_change_direction, helper.desire),
                     (log.LaneChangeState.laneChangeStarting, log.LaneChangeDirection.right, log.Desire.laneChangeRight))
    for _ in range(30):
      helper.update(car(rightBlinker=True), True, 0.0, auto_evidence=True, engaged=True)
    self.assertEqual((helper.lane_change_state, helper.lane_change_direction, helper.desire),
                     (log.LaneChangeState.off, log.LaneChangeDirection.none, log.Desire.none))
    helper.update(car(leftBlinker=True), True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(helper.lane_change_state, log.LaneChangeState.off)

    manual = DesireHelper(LaneChangePolicy(True, 0.0, False, True, 0.0, 3.0))
    manual.update(car(leftBlinker=True), True, 1.0, auto_evidence=True, engaged=True)
    manual.update(car(leftBlinker=True, rightBlinker=True), True, 1.0, auto_evidence=True, engaged=True)
    manual.update(car(rightBlinker=True), True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(manual.lane_change_state, log.LaneChangeState.preLaneChange)
    manual.update(car(rightBlinker=True, steeringPressed=True, steeringTorque=-1), True, 1.0,
                  auto_evidence=False, engaged=True)
    self.assertEqual(manual.lane_change_state, log.LaneChangeState.laneChangeStarting)

  @staticmethod
  def width_helper(good_frames):
    """Auto lane change, 0.52 s delay (11 model frames), signal on, `good_frames` frames of evidence after entry."""
    helper = DesireHelper(LaneChangePolicy(auto_lane_change=True, auto_delay_s=0.52, minimum_speed_mps=0.0))
    left = car(leftBlinker=True)
    helper.update(left, True, 1.0, auto_evidence=True, engaged=True)
    for _ in range(good_frames):
      helper.update(left, True, 1.0, auto_evidence=True, engaged=True)
    return helper, left

  def test_width_dip_pauses_delay_and_lane_change_still_starts(self):
    for dip in (1, 2, 3):
      with self.subTest(dip=dip):
        helper, left = self.width_helper(4)
        before = helper.pre_lane_change_timer
        self.assertGreater(before, 0.0)
        for _ in range(dip):
          helper.update(left, True, 1.0, auto_evidence=False, lane_too_narrow=True, engaged=True)
          self.assertEqual(helper.pre_lane_change_timer, before)
          self.assertEqual(helper.auto_status, "waitingForDelay")
        for _ in range(6):
          helper.update(left, True, 1.0, auto_evidence=True, engaged=True)
        self.assertEqual(helper.lane_change_state, log.LaneChangeState.preLaneChange)
        helper.update(left, True, 1.0, auto_evidence=True, engaged=True)
        self.assertEqual((helper.lane_change_state, helper.desire),
                         (log.LaneChangeState.laneChangeStarting, log.Desire.laneChangeLeft))

  def test_width_pause_window_then_reset(self):
    helper, left = self.width_helper(4)
    before = helper.pre_lane_change_timer
    for _ in range(AUTO_WIDTH_PAUSE_FRAMES):
      helper.update(left, True, 1.0, auto_evidence=False, lane_too_narrow=True, engaged=True)
    self.assertEqual(helper.pre_lane_change_timer, before)
    helper.update(left, True, 1.0, auto_evidence=False, lane_too_narrow=True, engaged=True)
    self.assertEqual(helper.pre_lane_change_timer, 0.0)
    self.assertEqual(helper.auto_status, "laneUnavailable")
    # a later recovery starts the full delay again
    for _ in range(5):
      helper.update(left, True, 1.0, auto_evidence=True, engaged=True)
    self.assertEqual(helper.lane_change_state, log.LaneChangeState.preLaneChange)

  def test_width_pause_counts_consecutive_frames_only(self):
    helper, left = self.width_helper(4)
    for _ in range(3):
      for _ in range(AUTO_WIDTH_PAUSE_FRAMES):
        helper.update(left, True, 1.0, auto_evidence=False, lane_too_narrow=True, engaged=True)
      helper.update(left, True, 1.0, auto_evidence=True, engaged=True)
    self.assertGreater(helper.pre_lane_change_timer, 0.0)

  def test_blindspot_edge_signal_and_disengage_still_reset_during_a_dip(self):
    helper, left = self.width_helper(4)
    helper.update(car(leftBlinker=True, leftBlindspot=True), True, 1.0, auto_evidence=False, lane_too_narrow=True, engaged=True)
    self.assertEqual((helper.pre_lane_change_timer, helper.auto_status), (0.0, "blindspotBlocked"))
    helper, left = self.width_helper(4)
    helper.update(left, True, 1.0, auto_evidence=False, lane_too_narrow=False, engaged=True)  # road edge: not a width failure
    self.assertEqual((helper.pre_lane_change_timer, helper.auto_status), (0.0, "laneUnavailable"))
    helper, left = self.width_helper(4)
    helper.update(left, True, 1.0, auto_evidence=False, lane_too_narrow=True, engaged=False)
    self.assertEqual(helper.pre_lane_change_timer, 0.0)
    helper, left = self.width_helper(4)
    helper.update(car(leftBlinker=True, rightBlinker=True), True, 1.0, auto_evidence=False, lane_too_narrow=True, engaged=True)
    self.assertEqual(helper.pre_lane_change_timer, 0.0)
    helper, left = self.width_helper(4)
    helper.update(left, False, 1.0, auto_evidence=False, lane_too_narrow=True, engaged=True)  # lateral inactive
    self.assertEqual((helper.pre_lane_change_timer, helper.lane_change_state), (0.0, log.LaneChangeState.off))

  def test_absent_policy_keeps_stock_nudge_and_blindspot(self):
    helper = DesireHelper()
    self.assertEqual(observed(helper, car(leftBlinker=True)),
                     (log.LaneChangeState.preLaneChange, log.LaneChangeDirection.left, log.Desire.none))
    self.assertEqual(observed(helper, car(leftBlinker=True, steeringPressed=True, steeringTorque=1, leftBlindspot=True))[0],
                     log.LaneChangeState.preLaneChange)
    self.assertEqual(observed(helper, car(leftBlinker=True, steeringPressed=True, steeringTorque=1))[0],
                     log.LaneChangeState.laneChangeStarting)

  def test_disabled_and_speed_boundary(self):
    disabled = DesireHelper(LaneChangePolicy(False, 0.0, False))
    self.assertEqual(observed(disabled, car(leftBlinker=True, steeringPressed=True, steeringTorque=1)),
                     (log.LaneChangeState.off, log.LaneChangeDirection.none, log.Desire.none))
    minimum = 45 * CV.MPH_TO_MS
    helper = DesireHelper(LaneChangePolicy(True, minimum, False))
    self.assertEqual(observed(helper, car(leftBlinker=True, vEgo=minimum - 0.01))[0], log.LaneChangeState.off)
    observed(helper, car())
    self.assertEqual(observed(helper, car(leftBlinker=True, vEgo=minimum))[0], log.LaneChangeState.preLaneChange)

  def test_once_requires_both_blinkers_off_after_completion_and_interruption(self):
    helper = DesireHelper(LaneChangePolicy(True, 0.0, True))
    left = car(leftBlinker=True)
    nudged = car(leftBlinker=True, steeringPressed=True, steeringTorque=1)
    self.assertEqual(observed(helper, left)[0], log.LaneChangeState.preLaneChange)
    self.assertEqual(observed(helper, nudged),
                     (log.LaneChangeState.laneChangeStarting, log.LaneChangeDirection.left, log.Desire.laneChangeLeft))
    for _ in range(30):
      last = observed(helper, left, probability=0.0)
    self.assertEqual(last, (log.LaneChangeState.off, log.LaneChangeDirection.none, log.Desire.none))
    self.assertEqual(observed(helper, car(leftBlinker=True, rightBlinker=True))[0], log.LaneChangeState.off)
    self.assertEqual(observed(helper, car(rightBlinker=True, steeringPressed=True, steeringTorque=-1))[0], log.LaneChangeState.off)
    self.assertEqual(observed(helper, car(rightBlinker=True), active=False)[0], log.LaneChangeState.off)
    self.assertEqual(observed(helper, car(rightBlinker=True))[0], log.LaneChangeState.off)
    observed(helper, car())
    self.assertEqual(observed(helper, car(rightBlinker=True))[0], log.LaneChangeState.preLaneChange)

  def test_once_survives_timeout(self):
    helper = DesireHelper(LaneChangePolicy(True, 0.0, True))
    observed(helper, car(leftBlinker=True))
    observed(helper, car(leftBlinker=True, steeringPressed=True, steeringTorque=1))
    helper.lane_change_timer = 11.0
    self.assertEqual(observed(helper, car(leftBlinker=True))[0], log.LaneChangeState.off)
    self.assertEqual(observed(helper, car(rightBlinker=True))[0], log.LaneChangeState.off)
    observed(helper, car())
    self.assertEqual(observed(helper, car(rightBlinker=True))[0], log.LaneChangeState.preLaneChange)


if __name__ == "__main__":
  unittest.main()
