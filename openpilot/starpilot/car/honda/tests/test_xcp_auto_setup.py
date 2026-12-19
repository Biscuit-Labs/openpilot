"""Galaxy "Set up XCP automatically": request/result/state files, grey-out, and the manager one-shot."""
import json
import pytest
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace

from openpilot.starpilot.car.honda import xcp_auto_setup as files
from openpilot.starpilot.car.honda import xcp_radar_logger as logger
from openpilot.system.manager.xcp_auto_oneshot import XcpAutoSetup, pandad_allowed, ONESHOT


def _nn(value):
  """The value, asserted not None (narrows Optional results for the type checker)."""
  assert value is not None
  return value

MAPPED_FW = next(iter(logger._ARRAY_B_LAYOUT_BY_FW))


def _oneshot(tmp_path, run, alive=lambda: False, **kw):
  return XcpAutoSetup(tmp_path, run=run, sleep=lambda s: None, threaded=False, **kw), alive


def _done(rc=0, out="FW x supported: XCP unlocked\n", err=""):
  return lambda *a, **k: SimpleNamespace(returncode=rc, stdout=out, stderr=err)


# ---- grey-out -------------------------------------------------------------------------------------------------

def test_available_when_capable_and_not_done(tmp_path):
  ok, value, reason = files.button_status(MAPPED_FW, True, tmp_path)
  assert ok and value == "Ready" and reason


def test_greyed_when_mapped_fw_and_unlock_confirmed(tmp_path):
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=True, survey="not_needed")
  ok, value, reason = files.button_status(MAPPED_FW, True, tmp_path)
  assert not ok and value == "Done" and MAPPED_FW in reason


def test_state_for_other_fw_or_locked_does_not_grey(tmp_path):
  files.write_state(tmp_path, fw="36802-OTHER-0000", unlocked=True, survey="not_needed")
  assert files.button_status(MAPPED_FW, True, tmp_path)[0]
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=False, survey="needed")
  assert files.button_status(MAPPED_FW, True, tmp_path)[0]


def test_unmapped_fw_stays_available_even_after_unlock(tmp_path):
  files.write_state(tmp_path, fw="36802-NEW-0000", unlocked=True, survey="done")
  assert files.button_status("36802-NEW-0000", True, tmp_path)[0]  # may need to be re-run for a fresh survey


def test_greyed_when_not_capable(tmp_path):
  ok, value, reason = files.button_status(MAPPED_FW, False, tmp_path)
  assert not ok and reason


def test_greyed_when_request_pending(tmp_path):
  assert files.write_request(tmp_path)
  ok, value, reason = files.button_status(MAPPED_FW, True, tmp_path)
  assert not ok and value == "Requested"


def test_last_result_is_shown(tmp_path):
  files.write_result(tmp_path, {"status": "ok", "headline": "XCP unlocked"})
  _, value, reason = files.button_status(MAPPED_FW, True, tmp_path)
  assert value == "Ok" and "XCP unlocked" in reason


# ---- Galaxy request write -------------------------------------------------------------------------------------

def test_write_request_is_atomic_and_has_timestamp(tmp_path):
  assert files.write_request(tmp_path, now=lambda: 123.0)
  assert json.loads((tmp_path / files.REQUEST_NAME).read_text()) == {"requested_at": 123.0}
  assert [p.name for p in tmp_path.iterdir()] == [files.REQUEST_NAME]


def test_feature_apply_setup_writes_request_only_on_confirm(tmp_path):
  from openpilot.starpilot.ui.honda_xcp_radar_feature import HondaXcpRadarFeature

  cp = SimpleNamespace(brand="honda")
  owner = SimpleNamespace(vehicle_params=lambda: cp, params=None, authority=lambda name: True,
                          vehicle_fingerprint=lambda: "FP")
  feature = HondaXcpRadarFeature(owner, galaxy=lambda: True)
  feature.directory = tmp_path
  feature.capability = lambda: ("honda", "xcp")
  feature._setup_status = lambda: (True, "Ready", "")

  def req(**kw):
    base = {"key": files.KEY, "value": "confirm", "dependencies": (), "related_source": None,
            "capability": ("honda", "xcp"), "vehicle_fingerprint": "FP"}
    base.update(kw)
    return SimpleNamespace(**base)

  assert not feature.apply_setup(req(value="On"))
  assert not feature.apply_setup(req(vehicle_fingerprint="OTHER"))
  assert not feature.apply_setup(req(capability=("x", "y")))
  assert not files.pending(tmp_path)
  feature._setup_status = lambda: (False, "Done", "already")
  assert not feature.apply_setup(req())
  assert not files.pending(tmp_path)
  feature._setup_status = lambda: (True, "Ready", "")
  assert feature.apply_setup(req())
  assert files.pending(tmp_path)


# ---- manager one-shot -----------------------------------------------------------------------------------------

def test_no_request_does_nothing(tmp_path):
  calls = []
  o, alive = _oneshot(tmp_path, lambda *a, **k: calls.append(a))
  o.step(False, alive)
  assert not calls and not o.held.is_set()


def test_request_runs_script_holds_pandad_and_writes_result(tmp_path):
  files.write_request(tmp_path)
  seen = {}

  def run(cmd, **kw):
    seen["cmd"], seen["timeout"] = cmd, kw["timeout"]
    seen["held"] = o.held.is_set()
    seen["request_gone"] = not files.pending(tmp_path)
    return SimpleNamespace(returncode=0, stdout="noise\nFW x supported: XCP unlocked\n", stderr="")

  o, alive = _oneshot(tmp_path, run)
  o.step(False, alive)
  assert seen["cmd"][-2:] == ["--auto", "--parked"] and seen["timeout"] == 180
  assert seen["held"] and seen["request_gone"]  # pandad held and the request deleted BEFORE the child ran
  assert not o.held.is_set()  # released afterwards
  res = files.read_result(tmp_path) or {}
  assert res["status"] == "ok" and res["exit_code"] == 0 and "supported" in res["headline"]


def test_waits_for_pandad_exit_before_running(tmp_path):
  files.write_request(tmp_path)
  state: dict = {"alive": 3, "ran_while_alive": None}

  def alive():
    state["alive"] -= 1
    return state["alive"] > 0

  def run(cmd, **kw):
    state["ran_while_alive"] = state["alive"] > 0
    return SimpleNamespace(returncode=0, stdout="ok", stderr="")

  o, _ = _oneshot(tmp_path, run)
  o.step(False, alive)
  assert state["ran_while_alive"] is False


def test_pandad_never_exits_is_refused_without_running(tmp_path):
  files.write_request(tmp_path)
  calls = []
  o, _ = _oneshot(tmp_path, lambda *a, **k: calls.append(a), pandad_wait=1.0)
  o.step(False, lambda: True)
  assert not calls and (files.read_result(tmp_path) or {})["status"] == "refused" and not o.held.is_set()


def test_onroad_is_refused_and_request_deleted(tmp_path):
  files.write_request(tmp_path)
  calls = []
  o, alive = _oneshot(tmp_path, lambda *a, **k: calls.append(a))
  o.step(True, alive)
  assert not calls and not files.pending(tmp_path) and not o.held.is_set()
  res = files.read_result(tmp_path) or {}
  assert res["status"] == "refused" and "onroad" in res["headline"] and "Offroad" in res["headline"]


def test_timeout_writes_result_and_releases(tmp_path):
  files.write_request(tmp_path)

  def run(cmd, **kw):
    raise subprocess.TimeoutExpired(cmd, kw["timeout"])

  o, alive = _oneshot(tmp_path, run)
  o.step(False, alive)
  assert (files.read_result(tmp_path) or {})["status"] == "timeout" and not o.held.is_set()


def test_child_failure_recorded(tmp_path):
  files.write_request(tmp_path)
  o, alive = _oneshot(tmp_path, _done(1, "", "ERROR: pandad is running\n"))
  o.step(False, alive)
  res = files.read_result(tmp_path) or {}
  assert res["status"] == "failed" and res["exit_code"] == 1 and "ERROR" in res["headline"]


def test_crash_cannot_loop_and_releases_hold(tmp_path):
  files.write_request(tmp_path)

  def run(cmd, **kw):
    raise RuntimeError("boom")

  o, alive = _oneshot(tmp_path, run)
  o.step(False, alive)
  assert not files.pending(tmp_path) and not o.held.is_set()
  assert (files.read_result(tmp_path) or {})["status"] == "failed"
  calls = []
  o.run = lambda *a, **k: calls.append(a)
  o.step(False, alive)  # nothing left to run
  assert not calls


def test_pandad_gate_follows_hold():
  assert pandad_allowed(False, None, None)
  ONESHOT.held.set()
  try:
    assert not pandad_allowed(False, None, None)
  finally:
    ONESHOT.held.clear()
  assert pandad_allowed(False, None, None)


def test_script_explains_itself_unless_launched_by_galaxy(monkeypatch, capsys):
  from openpilot.starpilot.car.honda import enable_bosch_a_xcp as script

  monkeypatch.setattr(script, "run", lambda argv=None: None)
  monkeypatch.delenv("XCP_AUTO_FROM_GALAXY", raising=False)
  assert script.main([]) == 0
  out = capsys.readouterr().out
  assert "Galaxy" in out and "--restore" in out and "--auto --parked" in out
  monkeypatch.setenv("XCP_AUTO_FROM_GALAXY", "1")
  script.main([])
  assert capsys.readouterr().out == ""


# ---- unlock gate (hides/blocks XCP Radar Assist until the automatic unlock succeeded) ----------------

def test_unlock_completed_gate(tmp_path):
  assert files.unlock_completed(tmp_path) is False  # missing
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=False, survey="needed")
  assert files.unlock_completed(tmp_path) is False
  (tmp_path / files.STATE_NAME).write_text("{not json")
  assert files.unlock_completed(tmp_path) is False  # corrupt
  (tmp_path / files.STATE_NAME).write_text('{"unlocked": "yes"}')
  assert files.unlock_completed(tmp_path) is False  # not exactly True
  files.write_state(tmp_path, fw="unmapped-fw", unlocked=True, survey="needed")
  assert files.unlock_completed(tmp_path) is True  # any FW


def test_runtime_gate_follows_state_file(tmp_path, monkeypatch):
  from openpilot.starpilot.car.honda import xcp_radar_assist as assist

  class SavedParams:
    def get_param_path(self, key=""):
      return str(tmp_path / "params" / key)

  (tmp_path / "params").mkdir()
  (tmp_path / "params" / assist.KEY).write_bytes(b"1")
  monkeypatch.setattr(files, "DIR", tmp_path / "state")
  assert assist.lead_policy_enabled(SavedParams()) is False  # stored "1" ignored without the unlock
  files.write_state(tmp_path / "state", fw="36802-NEW-0000", unlocked=True, survey="done")
  assert assist.lead_policy_enabled(SavedParams()) is False  # unlocked but the FW is not mapped and not verified
  files.write_state(tmp_path / "state", fw=MAPPED_FW, unlocked=True, survey="not_needed")
  assert assist.lead_policy_enabled(SavedParams()) is True


def test_oneshot_refuses_stale_request_without_ignition(tmp_path):
  calls = []
  oneshot, alive = _oneshot(tmp_path, lambda *a, **k: calls.append(a))
  files.write_request(tmp_path)
  oneshot.step(False, alive, ignition=False)
  assert not calls and not files.pending(tmp_path) and _nn(files.read_result(tmp_path))["status"] == "refused"


# ---- Lock XCP (back to stock) -----------------------------------------------------------------------------------

def test_lock_button_hidden_until_unlocked(tmp_path):
  assert files.lock_button_status(True, tmp_path) is None
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=True, survey="not_needed")
  assert files.lock_button_status(False, tmp_path) is None  # not capable
  ok, value, _ = _nn(files.lock_button_status(True, tmp_path))
  assert ok and value == "Ready"
  files.write_lock_request(tmp_path)
  assert _nn(files.lock_button_status(True, tmp_path))[0] is False and files.pending(tmp_path)


def test_lock_request_runs_disable_and_flips_state(tmp_path):
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=True, survey="not_needed")
  calls = []
  oneshot, alive = _oneshot(tmp_path, lambda cmd, **k: calls.append(cmd) or _done(out="XCP post-disable CONNECT: NO REPLY (disabled cleanly)\n")())
  files.write_lock_request(tmp_path)
  oneshot.step(False, alive)
  assert calls and calls[0][2:] == ["--disable", "--parked"]
  assert not files.pending(tmp_path) and _nn(files.read_result(tmp_path))["status"] == "ok"
  assert files.unlock_completed(tmp_path) is False and _nn(files.read_state(tmp_path))["fw"] == MAPPED_FW


def test_lock_failure_keeps_state(tmp_path):
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=True, survey="not_needed")
  oneshot, alive = _oneshot(tmp_path, _done(rc=1, out="ERROR: radar did not answer\n"))
  files.write_lock_request(tmp_path)
  oneshot.step(False, alive)
  assert files.unlock_completed(tmp_path) is True
  assert _nn(files.read_result(tmp_path))["status"] == "failed" and "radar did not answer" in _nn(files.read_result(tmp_path))["headline"]


def test_lock_refused_when_onroad_or_not_unlocked(tmp_path):
  calls = []
  oneshot, alive = _oneshot(tmp_path, lambda *a, **k: calls.append(a))
  files.write_lock_request(tmp_path)
  oneshot.step(False, alive)  # no state file: nothing to lock
  assert not calls and _nn(files.read_result(tmp_path))["status"] == "refused"
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=True, survey="not_needed")
  files.write_lock_request(tmp_path)
  oneshot.step(True, alive)  # onroad
  assert not calls and files.unlock_completed(tmp_path) is True


# ---- XCP toggles: always visible, locked until the unlock completed ----------------------------------------------

def _feature(tmp_path, monkeypatch):
  from openpilot.starpilot.ui import honda_xcp_radar_feature as mod

  class Owner:
    params = None

    def authority(self, name):
      return True

    def vehicle_fingerprint(self):
      return "fp"

    def vehicle_params(self):
      return None

  feature = mod.HondaXcpRadarFeature(Owner(), galaxy=lambda: True)
  feature.directory = tmp_path
  monkeypatch.setattr(mod, "capability", lambda cp, params=None: ("cap",))
  monkeypatch.setattr(mod, "assist_capability", lambda cp, params=None: ("cap",))
  monkeypatch.setattr(mod, "read_saved", lambda params, key, n: (None, True))
  return feature, mod


def test_toggles_visible_but_locked_until_unlocked(tmp_path, monkeypatch):
  from openpilot.starpilot.ui.feature_settings_state import FeatureSettingsRequest
  feature, mod = _feature(tmp_path, monkeypatch)
  rows = feature.toggle_rows()
  assert [r.key for r in rows] == ["AlphaHondaXcpRadarAssist"]  # one combined toggle
  assert all(r.value == files.LOCKED_VALUE and not r.choices and r.reason == files.LOCKED_MESSAGE for r in rows)
  assert [r.key for r in feature.rows()][:1] == [files.KEY]  # Vehicle page: setup row first, then the toggles
  assert not any(r.key == files.LOCK_KEY for r in feature.rows())
  req = FeatureSettingsRequest("AlphaHondaXcpRadarAssist", None, "On", confirmation=True, capability=("cap",), vehicle_fingerprint="fp")
  assert feature.apply(req) is False
  assert feature.apply(FeatureSettingsRequest("HondaXcpLeadPolicy", None, "On", confirmation=True)) is False  # deprecated key

  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=True, survey="not_needed")
  rows = feature.toggle_rows()
  assert all(r.value == "On" and r.default_value == "On" and r.choices == ("Off", "On") for r in rows)  # default on once unlocked
  assert files.LOCK_KEY in [r.key for r in feature.rows()]


def test_galaxy_locked_toggle_question_is_the_unlock_message():
  pytest.importorskip("raylib_nb")  # galaxy.settings imports the device UI stack
  from dataclasses import replace
  from openpilot.starpilot.galaxy import settings as galaxy
  from openpilot.starpilot.ui.feature_settings_state import FeatureRow, FeatureSettingsRequest
  row = FeatureRow("AlphaHondaXcpRadarAssist", "XCP Radar Assist", files.LOCKED_VALUE, available=True)
  assert galaxy._xcp_locked(row) and not galaxy._xcp_locked(replace(row, value="Off"))
  assert galaxy._question(row, FeatureSettingsRequest(row.key, None, "confirm", confirmation=True)) == files.LOCKED_MESSAGE


def test_device_tap_on_locked_row_is_an_info_action_with_no_request():
  from openpilot.starpilot.ui import feature_settings_state as fs
  assert fs.LOCKED_VALUE == files.LOCKED_VALUE
  row = fs.FeatureRow("AlphaHondaXcpRadarAssist", "XCP Radar Assist", files.LOCKED_VALUE, available=True, reason=files.LOCKED_MESSAGE)
  state = fs.FeatureSettingsState(rows=(row,), title="Vehicle")
  top = fs.feature_row_top(state)
  action = fs.FeatureInput.target(1900, top + fs.FEATURE_ROW_HEIGHT // 2, state)
  assert action == fs.FeatureUiAction("locked", row)
  assert fs.value_request(state, action) is None
  unlocked = fs.FeatureRow(row.key, row.label, "Off", choices=("Off", "On"), available=True, reason="x")
  assert _nn(fs.FeatureInput.target(1900, top + fs.FEATURE_ROW_HEIGHT // 2, fs.FeatureSettingsState(rows=(unlocked,), title="Vehicle"))).kind == "change"


# ---- running state, discarded presses, XCP still answering, retry wording -----------------------------------------

def test_second_and_lock_requests_during_a_run_are_discarded(tmp_path):
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=True, survey="not_needed")
  files.write_request(tmp_path)
  started, release, calls = threading.Event(), threading.Event(), []

  def run(cmd, **kw):
    calls.append(cmd)
    started.set()
    assert release.wait(10)
    return SimpleNamespace(returncode=0, stdout="FW x supported: XCP unlocked\n", stderr="")

  o = XcpAutoSetup(tmp_path, run=run, sleep=lambda s: None, threaded=True)
  o.step(False, lambda: False)
  assert started.wait(10)
  assert _nn(files.read_result(tmp_path))["status"] == "running"
  files.write_request(tmp_path)
  files.write_lock_request(tmp_path)
  o.step(False, lambda: False)
  assert not files.pending(tmp_path)  # deleted, not left queued
  release.set()
  for _ in range(1000):
    if not o._busy:
      break
    threading.Event().wait(0.01)
  assert not o._busy and not o.held.is_set()
  o.step(False, lambda: False)  # nothing queued behind the run
  assert len(calls) == 1 and calls[0][-2:] == ["--auto", "--parked"]
  assert _nn(files.read_result(tmp_path))["status"] == "ok"


def test_buttons_disabled_while_running(tmp_path):
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=True, survey="not_needed")
  files.write_result(tmp_path, {"status": "running", "action": "setup", "started_at": files._now() - 5})
  assert files.button_status("36802-NEW-0000", True, tmp_path)[:2] == (False, "Running")
  assert _nn(files.lock_button_status(True, tmp_path))[:2] == (False, "Running")
  seen = {}

  def run(cmd, **kw):
    seen["setup"] = files.button_status("36802-NEW-0000", True, tmp_path)
    seen["lock"] = files.lock_button_status(True, tmp_path)
    return SimpleNamespace(returncode=0, stdout="ok", stderr="")

  o, alive = _oneshot(tmp_path, run)
  files.write_lock_request(tmp_path)
  o.step(False, alive)  # real run: the row must say Running from inside the child
  assert seen["setup"][:2] == (False, "Running") and seen["lock"][:2] == (False, "Running")
  assert files.running(tmp_path) is False  # finished result replaced it


def test_stale_running_result_does_not_block(tmp_path):
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=True, survey="not_needed")
  files.write_result(tmp_path, {"status": "running", "action": "setup", "started_at": files._now() - files.RUNNING_STALE_S - 5})
  assert files.running(tmp_path) is False
  assert files.button_status("36802-NEW-0000", True, tmp_path)[0] is True
  assert _nn(files.lock_button_status(True, tmp_path))[:2] == (True, "Ready")
  files.write_result(tmp_path, {"status": "running"})  # no timestamp: not trusted either
  assert files.running(tmp_path) is False


def test_oneshot_timeout_matches_staleness_limit():
  assert files.RUNNING_STALE_S > XcpAutoSetup(Path("/nonexistent")).timeout


def test_lock_with_xcp_still_answering_gets_turn_car_off_headline(tmp_path):
  from openpilot.starpilot.car.honda import enable_bosch_a_xcp as script

  assert script.XCP_STILL_ANSWERS == files.XCP_STILL_ANSWERS
  files.write_state(tmp_path, fw=MAPPED_FW, unlocked=True, survey="not_needed")
  out = f"Wrote DID 0xFD07[3] = 0x00 (ACK + readback verified)\nXCP post-disable CONNECT: ff0001080000\n{files.XCP_STILL_ANSWERS}\n"
  o, alive = _oneshot(tmp_path, _done(out=out))
  files.write_lock_request(tmp_path)
  o.step(False, alive)
  res = _nn(files.read_result(tmp_path))
  assert res["status"] == "ok" and res["headline"] == "Locked, but the radar still answers XCP. Turn the car fully off and on."
  assert files.unlock_completed(tmp_path) is False  # the FD07 write was verified


def test_setup_failed_or_timeout_says_retry_is_safe(tmp_path):
  for run in (_done(1, "", "ERROR: XCP CONNECT failed\n"), lambda cmd, **kw: (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd, 1))):
    files.write_request(tmp_path)
    o, alive = _oneshot(tmp_path, run)
    o.step(False, alive)
    res = _nn(files.read_result(tmp_path))
    assert res["status"] in ("failed", "timeout")
    assert "may already be changed" in res["headline"] and "Set up again is safe" in res["headline"] and "--disable" in res["headline"]
