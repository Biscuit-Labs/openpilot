"""Files shared by the Galaxy "Set up XCP automatically" button, the manager one-shot and enable_bosch_a_xcp.py.

Galaxy writes a request file; the manager (system/manager/xcp_auto_oneshot.py) runs the script and writes a result
file; the script writes a state file when XCP is unlocked. All live next to the FD07 backups. No params.
"""
from __future__ import annotations

import contextlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

DIR = Path("/data/xcp_fd07_backups")
REQUEST_NAME = "auto_setup_request.json"
LOCK_REQUEST_NAME = "auto_lock_request.json"
RESULT_NAME = "auto_setup_result.json"
STATE_NAME = "xcp_auto_state.json"
KEY = "xcp_auto_setup"
LABEL = "Set up XCP automatically"
LOCK_KEY = "xcp_auto_lock"
LOCK_LABEL = "Lock XCP (back to stock)"
RUN_TIMEOUT_S = 180  # hard timeout of the child script (the manager one-shot uses this)
RUNNING_STALE_S = RUN_TIMEOUT_S + 30  # a "running" result older than this is a crashed manager, not a live run
XCP_STILL_ANSWERS = "XCP_STILL_ANSWERS"  # line enable_bosch_a_xcp.py prints when XCP still replies after a disable
RUNNING_VALUE = "Running"


def _now() -> float:
  return datetime.now(UTC).timestamp()


def _atomic_write(path: Path, doc: dict) -> None:
  path.parent.mkdir(parents=True, exist_ok=True)
  fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
  try:
    with os.fdopen(fd, "w") as f:
      f.write(json.dumps(doc, indent=2, sort_keys=True) + "\n")
      f.flush()
      os.fsync(f.fileno())
    os.replace(tmp, path)
  except BaseException:
    with contextlib.suppress(OSError):
      os.unlink(tmp)
    raise


def _read(path: Path) -> dict | None:
  try:
    if path.stat().st_size > 65536:
      return None
    doc = json.loads(path.read_text("utf-8"))
  except (OSError, ValueError):
    return None
  return doc if isinstance(doc, dict) else None


def write_request(directory: Path = DIR, now=_now) -> bool:
  try:
    _atomic_write(directory / REQUEST_NAME, {"requested_at": now()})
  except OSError:
    return False
  return True


def write_lock_request(directory: Path = DIR, now=_now) -> bool:
  try:
    _atomic_write(directory / LOCK_REQUEST_NAME, {"requested_at": now()})
  except OSError:
    return False
  return True


def pending(directory: Path = DIR) -> bool:
  """True while a setup or lock request is waiting for the manager."""
  return (directory / REQUEST_NAME).exists() or (directory / LOCK_REQUEST_NAME).exists()


def read_result(directory: Path = DIR) -> dict | None:
  return _read(directory / RESULT_NAME)


def write_result(directory: Path, doc: dict) -> None:
  _atomic_write(directory / RESULT_NAME, doc)


def running(directory: Path = DIR, now=_now) -> bool:
  """True while the last result says a run is in progress and it is younger than RUNNING_STALE_S."""
  result = read_result(directory)
  if not result or result.get("status") != "running":
    return False
  started = result.get("started_at")
  return isinstance(started, (int, float)) and 0 <= now() - started < RUNNING_STALE_S


def read_state(directory: Path = DIR) -> dict | None:
  return _read(directory / STATE_NAME)


def unlock_completed(directory: Path | None = None) -> bool:
  """True only when the state file exists, parses and says unlocked == True (the "Set up XCP automatically" run succeeded).

  Gates XCP Radar Assist in the UI and at runtime. Fails closed on a missing/corrupt/oversize file.
  """
  state = read_state(DIR if directory is None else directory)  # DIR resolved at call time so tests can point it elsewhere
  return state is not None and state.get("unlocked") is True


def fw_verified_for_features(directory: Path | None = None) -> bool:
  """Second gate for XCP Radar Assist, always used together with unlock_completed().

  True when the state file's radar FW is in the logger's table, or its derived layout (xcp_derived_layout) is "verified".
  A candidate or rejected derived layout, or a state file without a FW, is False. With no state file there is nothing to
  gate (True) because unlock_completed() is already False then.
  """
  directory = DIR if directory is None else directory
  state = read_state(directory)
  if state is None:
    return True
  fw = state.get("fw")
  if not isinstance(fw, str) or not fw:
    return False
  if fw_is_mapped(fw):
    return True
  from openpilot.starpilot.car.honda import xcp_derived_layout

  return xcp_derived_layout.status(fw, directory) == xcp_derived_layout.VERIFIED


def locked_message(directory: Path | None = None) -> str:
  """Text for the locked rows: LOCKED_MESSAGE, or the verification progress / rejection once XCP itself is unlocked."""
  directory = DIR if directory is None else directory
  if not unlock_completed(directory):
    return LOCKED_MESSAGE
  from openpilot.starpilot.car.honda import xcp_derived_layout

  state = read_state(directory) or {}
  return xcp_derived_layout.ui_message(state.get("fw"), directory) or LOCKED_MESSAGE


LOCKED_VALUE = "Locked"  # same string as feature_settings_state.LOCKED_VALUE (the device UI keys its info dialog on it)
LOCKED_MESSAGE = f"XCP is locked. Unlock it first: Vehicle Settings > {LABEL} (park the car, ignition on, Drive Mode set to Offroad)."


def write_state(directory: Path, *, fw: str, unlocked: bool, survey: str, now=_now) -> None:
  """survey: "not_needed" (FW already mapped), "done" or "needed" (unmapped FW, survey not captured)."""
  _atomic_write(directory / STATE_NAME, {"fw": fw, "unlocked": bool(unlocked), "survey": survey, "updated_at": now()})


def fw_is_mapped(radar_fw: str) -> bool:
  """Exact radar-FW match in the logger's Array B table, using the logger's own FW-string normalization.

  The fingerprint/Civic fallback in the logger never counts.
  """
  from openpilot.starpilot.car.honda import xcp_radar_logger as logger

  cp = SimpleNamespace(carFw=[SimpleNamespace(ecu="fwdRadar", fwVersion=str(radar_fw).encode("ascii", errors="ignore"))])
  fw = logger._extract_fwd_radar_fw(cp)
  return fw is not None and fw in logger._ARRAY_B_LAYOUT_BY_FW


def cp_radar_fw(cp) -> str | None:
  from openpilot.starpilot.car.honda import xcp_radar_logger as logger

  return logger._extract_fwd_radar_fw(cp)


def button_status(radar_fw: str | None, capable: bool, directory: Path = DIR) -> tuple[bool, str, str]:
  """(available, value, reason) for the Galaxy row. Grayed when pending, not capable, or already set up."""
  result = read_result(directory)
  last = ""
  if result:
    last = f" Last run: {result.get('status', 'unknown')}" + (f" - {result['headline']}" if result.get("headline") else "") + "."
  if running(directory):
    return False, RUNNING_VALUE, "Running. Keep the car parked with ignition on; this takes up to 3 minutes."
  if pending(directory):
    return False, "Requested", "Waiting for the manager to start it. Keep the car parked with ignition on."
  if not capable:
    return False, "Unavailable", "Not available for this vehicle or branch."
  state = read_state(directory) or {}
  if radar_fw and fw_is_mapped(radar_fw) and state.get("unlocked") is True and state.get("fw") == radar_fw:
    return False, "Done", f"Radar firmware {radar_fw} is already supported and XCP is unlocked."
  value = str(result.get("status", "Ready")).capitalize() if result else "Ready"
  return True, value, "Unlocks XCP and turns on XCP Radar Assist, or captures a survey for a new radar firmware." + last


def lock_button_status(capable: bool, directory: Path | None = None) -> tuple[bool, str, str] | None:
  """(available, value, reason) for the Lock row, or None (row hidden) unless the automatic unlock completed."""
  directory = DIR if directory is None else directory
  if not capable or not unlock_completed(directory):
    return None
  if running(directory):
    return False, RUNNING_VALUE, "Running. Keep the car parked with ignition on; this takes under a minute."
  if pending(directory):
    return False, "Requested", "Waiting for the manager to start it. Keep the car parked with ignition on."
  return True, "Ready", "Turns the radar's XCP access back off (stock setting) and locks XCP Radar Assist."
