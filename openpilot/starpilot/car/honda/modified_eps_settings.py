"""Saved angle-mode settings (Min Steer Speed, Steering Angle Rate Limit, Follow Wheel During Override) for opendbc's Honda angle mode
(opendbc/car/honda/meps/modified_eps.py), refreshed
once a second."""
import math
import time

from opendbc.car.honda.meps.modified_eps import ANGLE_RATE_LIMIT_MAX_DEG_S, DEFAULT_SETTINGS, ModifiedEpsSettings

REFRESH_NS = 1_000_000_000
FOLLOW_KEY = "HondaEpsOverrideFollow"   # the Accord
FOLLOW_OTHER_CARS_KEY = "HondaEpsOverrideFollowOtherCars"   # every other angle-mode car


def _number(params, key, fallback, lo, hi):
  try:
    value = float(params.get(key, return_default=True))
  except (TypeError, ValueError, OverflowError, RuntimeError):
    return fallback
  return min(max(value, lo), hi) if math.isfinite(value) else fallback


def _flag(params, key, fallback):
  # like _number: an unset key reads as its registry default (get_bool would read it as off), and a store that cannot
  # answer leaves the built-in default
  try:
    value = params.get(key, return_default=True)
  except (TypeError, ValueError, OverflowError, RuntimeError):
    return fallback
  if value is None:
    return fallback
  if isinstance(value, (bytes, str)):
    return value in (b"1", "1")
  return bool(value)


def _test_flag(params, key) -> bool:
  # a test feature must not be able to stop the steering controller: a params library built without the key reads as off
  try:
    return _flag(params, key, False)
  except Exception:
    return False


def read_settings(params, accord: bool = False) -> ModifiedEpsSettings:
  # Follow Wheel During Override: the Accord, where it was validated, has its own key (default on). Every other angle-mode car reads
  # a second key (default off): the manager saves defaults, so the Accord's "1" is on every device. Quicker Unwind: Accord only
  d = DEFAULT_SETTINGS
  return ModifiedEpsSettings(
    min_steer_speed_mph=int(_number(params, "HondaMinSteerSpeed", d.min_steer_speed_mph, 0, 45)),
    angle_rate_limit_deg_s=min(_number(params, "HondaEpsAngleRateLimit", d.angle_rate_limit_deg_s, 0.0, ANGLE_RATE_LIMIT_MAX_DEG_S),
                               ANGLE_RATE_LIMIT_MAX_DEG_S),
    override_follow=_flag(params, FOLLOW_KEY, True) if accord else _test_flag(params, FOLLOW_OTHER_CARS_KEY),
    quick_unwind=bool(accord) and _test_flag(params, "HondaEpsQuickUnwind"),
  )


class ModifiedEpsPreferences:
  def __init__(self, params, clock=time.monotonic_ns, accord: bool = False):
    self.params = params
    self.clock = clock
    self.accord = bool(accord)
    self.value = read_settings(params, self.accord)
    self.read_ns = clock()
    self.background = False

  def refresh_settings(self) -> None:
    """card's settings thread: from the first call on, the control loop only uses the last value and never reads the files."""
    self.background = True
    self.value = read_settings(self.params, self.accord)

  def current(self) -> ModifiedEpsSettings:
    if self.background:
      return self.value
    now = self.clock()
    if now - self.read_ns >= REFRESH_NS:
      self.value = read_settings(self.params, self.accord)
      self.read_ns = now
    return self.value
