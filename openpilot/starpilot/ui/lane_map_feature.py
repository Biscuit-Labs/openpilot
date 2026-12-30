"""The Lane Map page: how the live lane map attaches to the driving model (starpilot/lane_map/settings.py).

Every row is read again while driving (lane_map_live and the onroad view once a second, modeld every few seconds),
so all are editable onroad too. Fill Gaps and Blend act through Blendful only; while Blendful is not running their
reason says so, but they can still be set beforehand. Map Turn Assist steers by itself and needs neither; it is
not the torque page's Turn Assist (the TurnAssist key).
"""
import math

from openpilot.starpilot.lane_map import settings as lane_map_settings
from openpilot.starpilot.saved_document import commit_exact
from openpilot.starpilot.saved_source import read_saved
from openpilot.starpilot.ui.feature_settings_state import FeatureRow

SHADOW, OVERLAY, FILL, BLEND, STRENGTH, TURNS, TURN_STRENGTH, TURN_SPEED, ROUTE, LINE_GUARD = (
  lane_map_settings.SHADOW, lane_map_settings.OVERLAY, lane_map_settings.FILL_GAPS, lane_map_settings.BLEND,
  lane_map_settings.BLEND_STRENGTH, lane_map_settings.TURN_ASSIST, lane_map_settings.TURN_STRENGTH,
  lane_map_settings.TURN_SPEED, lane_map_settings.ROUTE, lane_map_settings.LINE_GUARD)
BOOL_ROWS = {
  SHADOW: ("Shadow Mode", "Match each drive to the lane map and log how far the map's lines are from the model's. Never steers."),
  OVERLAY: ("Show Map Lanes", "Draw the lane map's lines and road edges on the driving view while the drive is matched to it."),
  FILL: ("Fill Gaps", "When the model cannot see a lane line well, Blendful uses the map's line in its place."),
  BLEND: ("Blend Into Path", "Mix the map's lane lines into the model's for Blendful, by Blend Strength."),
  TURNS: ("Map Turn Assist", "In turns you have driven before, steer toward the path you took, once the model itself starts the turn. " +
          "In a left turn lane beside a curb, wait for the turn before asking the model for it."),
  TURN_SPEED: ("Slow for Mapped Turns", "With the blinker on, slow for a turn you have driven before to a speed it can be steered at."),
  ROUTE: ("Use Navigation Route", "With a route, follow the mapped turn it takes and slow for that turn's shape. Never starts a turn."),
  LINE_GUARD: ("Turn Line Guard", "After a left or right turn, keep right of the lane line the camera sees on the left. Needs no map."),
}
# label, reason, minimum, maximum, step, unit, default, the toggle it belongs to
STRENGTH_ROWS = {
  STRENGTH: ("Blend Strength", "The map's share of each lane line Blendful sees, scaled by how sure the match is.", 5.0, 100.0, 5.0, "%",
             lane_map_settings.BLEND_STRENGTH_DEFAULT, BLEND),
  TURN_STRENGTH: ("Map Turn Strength", "How far Map Turn Assist goes from the model's steering toward the mapped path.", 10.0, 100.0, 5.0, "%",
                  lane_map_settings.TURN_STRENGTH_DEFAULT, TURNS),
}
KEYS = frozenset((*BOOL_ROWS, *STRENGTH_ROWS))
BLENDFUL_KEYS = frozenset((FILL, BLEND))
ORDER = (SHADOW, OVERLAY, FILL, BLEND, STRENGTH, TURNS, TURN_STRENGTH, TURN_SPEED, ROUTE, LINE_GUARD)
MAX_BYTES = 16


class LaneMapFeature:
  def __init__(self, owner):
    self.params = owner.params
    self.authority = owner.authority
    self._owner_value = owner._value

  def _raw(self, key) -> bytes | None:
    return read_saved(self.params, key, MAX_BYTES)[0]

  def _saved_bool(self, key) -> bool | None:
    raw, readable = read_saved(self.params, key, MAX_BYTES)
    if not readable or raw not in (None, b"0", b"1"):
      return None
    return raw == b"1"

  def _blendful_reason(self) -> str | None:
    """Why Blendful is not running, or None when it is set to run."""
    blendful, _, _ = self._owner_value("Blendful")
    centering, _, _ = self._owner_value("LaneCentering")
    if blendful != "1":
      return "Needs Blendful on (Lane Centering page); no effect until then"
    if centering == "1":
      return "Needs Lane Centering off, so Blendful can run; no effect until then"
    return None

  def _bool_row(self, key, live) -> FeatureRow:
    label, reason = BOOL_ROWS[key]
    value = self._saved_bool(key)
    valid = value is not None
    if valid and key in BLENDFUL_KEYS and (gap := self._blendful_reason()):
      reason = gap
    return FeatureRow(key, label, ("On" if value else "Off") if valid else "Invalid saved choice",
                      source=self._raw(key), choices=("Off", "On") if valid else (),
                      default_value="Off", available=live and valid, reason=reason if valid else "Invalid saved choice")

  def _strength_row(self, key, live) -> FeatureRow:
    label, reason, low, high, step, unit, default, toggle = STRENGTH_ROWS[key]
    raw, readable = read_saved(self.params, key, MAX_BYTES)
    try:
      number = float(raw.decode()) * 100 if raw is not None else default * 100
      valid = readable and math.isfinite(number) and low - 1e-6 <= number <= high + 1e-6
    except (ValueError, UnicodeDecodeError):
      number, valid = 0.0, False
    toggle_on = self._saved_bool(toggle) is True
    if valid and not toggle_on:
      reason = f"Turn on {BOOL_ROWS[toggle][0]} to set its strength"
    return FeatureRow(key, label, str(int(round(number))) if valid else "Invalid saved value", source=raw,
                      step=step if valid else 0.0, minimum=low, maximum=high, unit=unit,
                      default_value=str(int(round(default * 100))),
                      available=live and valid and toggle_on, reason=reason if valid else "Invalid saved value")

  def rows(self, parked) -> tuple[FeatureRow, ...]:
    del parked   # every row is live
    live = self.authority("preferences")
    return tuple(self._strength_row(key, live) if key in STRENGTH_ROWS else self._bool_row(key, live) for key in ORDER)

  def apply(self, request) -> bool:
    key = request.key
    if key not in KEYS or request.dependencies or request.related_source is not None or request.display_unit or request.direction:
      return False
    if key in BOOL_ROWS:
      if request.value not in ("Off", "On") or request.expected not in (None, b"0", b"1"):
        return False
      raw = b"1" if request.value == "On" else b"0"
    else:
      _, _, low, high, _, _, _, toggle = STRENGTH_ROWS[key]
      if self._saved_bool(toggle) is not True:
        return False
      try:
        percent = float(request.value)
      except ValueError:
        return False
      if not math.isfinite(percent) or not low <= percent <= high:
        return False
      raw = f"{percent / 100:.2f}".encode()

    result = commit_exact(self.params, key=key, max_bytes=MAX_BYTES, expected=request.expected, raw=raw,
                          authorized=lambda: self.authority("preferences"), temp_prefix=".lane-map-")
    return result.committed and result.verified
