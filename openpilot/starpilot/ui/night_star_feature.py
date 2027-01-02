"""The Night Star settings page: the fork's own settings, edited live (onroad too).

Every row here is read again while driving (the angle-mode rows once a second), except Angle Mode (Clarity and the
angle-profile cars), which picks the steering type and so applies at the next car start, and Steering Prediction Time
(any Honda in angle mode), which modeld reads when it starts and so is editable only while parked. The EPS owns the driver-override law
in angle mode, so there are no override rows; the modified-EPS torque rows are gone with that steering stage.
"""
import math

from openpilot.common.params import UnknownKeyName
from openpilot.starpilot.saved_document import commit_exact
from openpilot.starpilot.saved_source import read_saved
from openpilot.starpilot.ui.feature_settings_state import FeatureRow

SEATBELT_KEY = "DisableSeatbeltCheck"
ANGLE_MODE_KEY = "HondaMepsAngleMode"
QUICK_UNWIND_KEY = "HondaEpsQuickUnwind"   # opendbc meps/angle_mode.QUICK_UNWIND_PARAM; CarController reads it live
OVERRIDE_FOLLOW_KEY = "HondaEpsOverrideFollow"   # opendbc meps/angle_mode.OVERRIDE_FOLLOW_PARAM; CarController reads it live
FORCE_ANGLE_KEY = "HondaAccordForceAngleMode"   # opendbc meps/angle_mode.FORCE_ANGLE_TEST_PARAM; read once at car start
LOOKAHEAD_KEY = "HondaAngleLookaheadMs"   # nrdr's semantics (selfdrive/modeld/honda_angle_lookahead.py)
RADAR_RELAY_KEY = "RadarRelay"   # opendbc car/honda/radar_relay.RADAR_RELAY_PARAM; read once at car start
RADAR_OWN_GAS_KEY = "RadarRelayOwnGas"   # radar_relay.RADAR_OWN_GAS_PARAM; read once at car start
RADAR_KEYS = (RADAR_RELAY_KEY, RADAR_OWN_GAS_KEY)   # on the Vehicle page, beside the other radar rows
OFFROAD_ONLY = frozenset((LOOKAHEAD_KEY,))
CLAMP_ON_READ = frozenset(("HondaEpsAngleRateLimit",))   # a saved value above the maximum is read as the maximum
CLARITY = "HONDA_CLARITY"
ACCORD = "HONDA_ACCORD"


def _angle_image(cp) -> bool:
  """The vehicle runs an angle image ('+' in both separator slots, EPS build 0x0C on) on a car that can steer by angle: the
  Clarity, or a car with an angle profile (opendbc angle_profiles.py). Torque-PTM images (',') never get Angle Mode."""
  from opendbc.car.honda.meps.angle_profiles import ANGLE_PROFILES
  from opendbc.car.honda.values import is_angle_image
  if not (str(cp.carFingerprint) == CLARITY or str(cp.carFingerprint) in {str(c) for c in ANGLE_PROFILES}):
    return False
  return any(str(fw.ecu) == "eps" and is_angle_image(bytes(fw.fwVersion)) for fw in cp.carFw)


def _radar_relay_eligible(cp) -> bool:
  """openpilot longitudinal on a car with a patched radar (HondaFlags.RADAR_RELAY_FW, which interface._get_params sets)."""
  from opendbc.car.honda.values import HondaFlags
  return cp.brand == "honda" and bool(cp.flags & HondaFlags.RADAR_RELAY_FW) and cp.openpilotLongitudinalControl


# key -> (label, reason)
BOOL_ROWS = {
  ANGLE_MODE_KEY: ("Angle Mode",
                   ("Steers by wheel angle through the EPS's own angle loop. Needs an angle-mode EPS image " +
                    "(39990+XXX+YYY, '+' in the part number); a torque PTM image keeps torque mode. On a Clarity with any " +
                    'other EPS firmware steering stays unavailable, so turn this off. Applies at the next start.')),
  OVERRIDE_FOLLOW_KEY: ("Follow Wheel During Override",
                        ("Below about 27 mph, once you have turned the wheel more than 10 degrees away from where openpilot wants it, " +
                         "the steering target follows the wheel, so the EPS has nothing to pull against. After you let go it " +
                         "eases back onto the planned path from where the wheel is. Smaller corrections and higher speeds are " +
                         "unchanged. Off: the target stays on the plan during an override.")),
  FORCE_ANGLE_KEY: ("Force angle-based steering mode",
                    ('TEMPORARY TEST MODE. Honda Accord only, for cars without comma power, where openpilot cannot read the EPS ' +
                     'firmware version. Turn on ONLY if the EPS is flashed with the ATM Apollo angle steering firmware ' +
                     '(39990+TVA+A150, +A160 or +A340). openpilot then assumes that firmware and steers by angle (Angle Mode must ' +
                     'be on). With any other EPS firmware (stock, V300 or another mod) the EPS ignores the commands: openpilot ' +
                     'does NOT steer, and shows a steering fault about 2 seconds after each engage. Does nothing when the EPS ' +
                     'firmware can be read. This setting will be removed once the firmware can be detected without comma power. ' +
                     'Takes effect at the next car start.')),
  RADAR_RELAY_KEY: ("Radar Relay",
                    ("Keeps the factory radar on while openpilot drives. openpilot sends its speed request to the radar, the radar " +
                     "carries it out, and the radar's own emergency braking stays active. Only for a car with patched radar firmware. " +
                     "Off: openpilot turns the radar's control off, as before. Applies at the next start.")),
  RADAR_OWN_GAS_KEY: ("Use openpilot's Gas",
                      ("Off: the radar works out the gas itself, which gives smoother take-offs. On: openpilot controls the gas, as " +
                       "without Radar Relay. Braking is the same either way. Needs radar firmware v6, an older one ignores this. " +
                       "Applies at the next start.")),
  QUICK_UNWIND_KEY: ("Quicker Unwind (Test)",
                     ("After an override below about 27 mph, the steering target returns toward straight faster when the planned " +
                      "path has already straightened and the wheel is still turned far. Off: the gentle hand-back everywhere.")),
  SEATBELT_KEY: ("Disable Seatbelt Check", "Allow engaging and staying engaged with the driver's seatbelt unlatched."),
}
# key -> (label, reason, minimum, maximum, step, unit, integer)
NUMBER_ROWS = {
  "HondaEpsAngleRateLimit": ("Steering Angle Rate Limit",
                             ("Ceiling on how fast the desired wheel angle may move. 0 turns it off. " +
                              "The EPS's own limit is about 170 deg/s, so nothing above that is offered."),
                             0.0, 170.0, 10.0, "deg/s", True),
  "HondaMinSteerSpeed": ("Minimum Steer Speed", "Sends no steering below this speed. 0 steers down to a stop.", 0.0, 25.0, 1.0, "mph", True),
  LOOKAHEAD_KEY: ("Steering Prediction Time",
                  ("Angle mode only: how far ahead the driving model's steering action is taken, in place of the learned delay. " +
                   "0 keeps the previous timing. Only models with a timed action output use it. Change it while parked; " +
                   "applies at the next start."),
                  0.0, 400.0, 5.0, "ms", True),
}
KEYS = frozenset((*BOOL_ROWS, *NUMBER_ROWS))


def _format(number: float, integer: bool) -> str:
  return str(int(round(number))) if integer else str(round(number, 3))


class NightStarFeature:
  def __init__(self, owner):
    self.params = owner.params
    self.authority = owner.authority
    self.vehicle_params = owner.vehicle_params
    self.vehicle_fingerprint = owner.vehicle_fingerprint

  def capability(self):
    """(fingerprint, flags, True) for a Honda on a modified (angle-capable) EPS; (fingerprint, flags, None) for an angle image with
    angle mode off (its torque mode is stock, so EPS_MODIFIED is cleared and only the Angle Mode row applies); (fingerprint, flags,
    False) for an Accord whose EPS gave no firmware answer (Force angle-based steering mode); else None."""
    cp = self.vehicle_params()
    if cp is None:
      return None
    from opendbc.car.honda.meps.modified_eps import modified_eps
    from opendbc.car.honda.values import HondaFlags
    try:
      if str(cp.carFingerprint) == ACCORD and int(cp.flags) & int(HondaFlags.EPS_FW_UNREAD):
        return str(cp.carFingerprint), int(cp.flags), False   # no EPS firmware answer (no comma power): only the force switch
      if not modified_eps(cp):
        return (str(cp.carFingerprint), int(cp.flags), None) if _angle_image(cp) else None
    except (AttributeError, TypeError, ValueError):
      return None
    return str(cp.carFingerprint), int(cp.flags), True

  def _keys(self, capability) -> tuple[str, ...]:
    keys = []
    if capability is not None and capability[2] is False:   # Accord, EPS firmware unread: the temporary force switch and the
      keys.extend((FORCE_ANGLE_KEY, ANGLE_MODE_KEY))         # Angle Mode it needs (read once at car start)
    elif capability is not None and capability[2] is None:   # angle image, angle mode off: stock torque mode, only the switch back
      keys.append(ANGLE_MODE_KEY)
    elif capability is not None:
      flags = capability[1]
      from opendbc.car.honda.values import HondaFlags
      if flags & int(HondaFlags.MEPS_ANGLE_MODE):   # the Clarity like every other angle car: only while it runs its angle image
        # the two rows the honda CarController reads in angle mode, Angle Mode (read once at car start,
        # starpilot/car/honda/angle_mode_settings.py) and Steering Prediction Time (read once when modeld starts; parked only)
        keys.extend(("HondaEpsAngleRateLimit", "HondaMinSteerSpeed"))
        if capability[0] == "HONDA_ACCORD":   # Follow Wheel During Override: validated on the Accord only (controller_extensions.py reads it only there)
          keys.append(OVERRIDE_FOLLOW_KEY)
          if flags & int(HondaFlags.EPS_DECLARED):   # running on Force angle-based steering mode: keep the way back
            keys.append(FORCE_ANGLE_KEY)
          keys.append(QUICK_UNWIND_KEY)
        keys.extend((ANGLE_MODE_KEY, LOOKAHEAD_KEY))
    keys.append(SEATBELT_KEY)
    return tuple(keys)

  def _radar_keys(self) -> tuple[str, ...]:
    """Radar Relay and, with it on, Use openpilot's Gas; none on every car without a patched radar."""
    cp = self.vehicle_params()
    if cp is None or not _radar_relay_eligible(cp):
      return ()
    try:
      return RADAR_KEYS if self._saved_bool(RADAR_RELAY_KEY) else (RADAR_RELAY_KEY,)
    except UnknownKeyName:   # the params library is older than these settings: nothing to choose
      return ()

  def _saved_bool(self, key):
    raw, readable = read_saved(self.params, key, 8)
    if not readable or raw not in (None, b"0", b"1"):
      return None
    return (raw == b"1") if raw is not None else self._default_on(key)

  def _default_on(self, key) -> bool:
    # get_default_value is typed: True for a BOOL key whose default is "1" (no BOOL row defaulted on before Angle Mode)
    return self.params.get_default_value(key) in (True, "1", b"1")

  def _default(self, key) -> str:
    value = self.params.get_default_value(key)
    return "" if value is None else str(value)

  def _row(self, key, live, capability, parked=True) -> FeatureRow:
    raw, readable = read_saved(self.params, key, 32)
    allowed = live and (parked or key not in OFFROAD_ONLY)
    if key == SEATBELT_KEY:
      binding = {}
    elif key in RADAR_KEYS:
      binding = {"vehicle_fingerprint": self.vehicle_fingerprint()}
    else:
      binding = {"capability": capability, "vehicle_fingerprint": self.vehicle_fingerprint()}
    if key in BOOL_ROWS:
      label, reason = BOOL_ROWS[key]
      value = self._saved_bool(key) if readable else None
      valid = value is not None
      return FeatureRow(key, label, ("On" if value else "Off") if valid else "Invalid saved choice", source=raw,
                        choices=("Off", "On") if valid else (), default_value="On" if self._default_on(key) else "Off",
                        available=allowed and valid, reason=reason if valid else "Invalid saved choice", **binding)
    label, reason, low, high, step, unit, integer = NUMBER_ROWS[key]
    try:
      number = float(raw.decode() if raw is not None else self._default(key))
      if key in CLAMP_ON_READ and math.isfinite(number):
        number = min(number, high)   # the car side clamps the same way: a saved 1000 reads as the ceiling
      valid = readable and math.isfinite(number) and low <= number <= high
    except (ValueError, UnicodeDecodeError):
      number, valid = 0.0, False
    return FeatureRow(key, label, _format(number, integer) if valid else "Invalid saved value", source=raw,
                      step=step if valid else 0.0, minimum=low, maximum=high, unit=unit,
                      default_value=self._default(key) or None, available=allowed and valid,
                      reason=reason if valid else "Invalid saved value", **binding)

  def rows(self, parked):
    # these settings are live, except OFFROAD_ONLY (read at modeld start), editable only while parked
    capability = self.capability()
    live = self.authority("preferences")
    return tuple(self._row(key, live, capability, parked is True) for key in self._keys(capability))

  def radar_rows(self, parked):
    """The radar rows, shown on the Vehicle page and not here."""
    return tuple(self._row(key, self.authority("preferences"), None, parked is True) for key in self._radar_keys())

  def apply(self, request):
    key = request.key
    capability = self.capability()
    if (key not in (*self._keys(capability), *self._radar_keys()) or request.dependencies or request.related_source is not None or
        request.display_unit or request.direction):
      return False
    if key not in (SEATBELT_KEY, *RADAR_KEYS) and (request.capability is None or request.capability != capability):
      return False
    if key != SEATBELT_KEY and (not request.vehicle_fingerprint or self.vehicle_fingerprint() != request.vehicle_fingerprint):
      return False
    if key in BOOL_ROWS:
      if request.value not in ("Off", "On") or request.expected not in (None, b"0", b"1"):
        return False
      raw = b"1" if request.value == "On" else b"0"
    else:
      _, _, low, high, _, _, integer = NUMBER_ROWS[key]
      try:
        number = float(request.value)
      except ValueError:
        return False
      if not math.isfinite(number) or not low <= number <= high:   # off-grid is fine: the Clarity saved 219 deg/s
        return False
      if key == LOOKAHEAD_KEY and int(number) % 5 != 0:   # 0 or 5-400 ms in steps of 5, as nrdr
        return False
      raw = _format(number, integer).encode()

    if key in OFFROAD_ONLY and not self.params.get_bool("IsOffroad"):
      return False

    def authorized():
      return (self.authority("preferences") and self.capability() == capability and
              (key == SEATBELT_KEY or self.vehicle_fingerprint() == request.vehicle_fingerprint))

    result = commit_exact(self.params, key=key, max_bytes=32, expected=request.expected, raw=raw,
                          authorized=authorized, temp_prefix=".night-star-")
    return result.committed and result.verified
