"""Manager-side one-shot for Galaxy's "Set up XCP automatically" button.

Galaxy only writes a request file. This runs in the manager loop: when the request exists and the device is offroad
(started False, which includes Offroad drive mode with ignition on) it holds pandad off, waits for it to exit, runs
`enable_bosch_a_xcp.py --auto --parked` as a child with a hard timeout, writes the result file, then releases pandad.
The request is deleted BEFORE anything runs so a crash cannot loop. It never kills any process but its own child.
"""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from openpilot.common.swaglog import cloudlog
from openpilot.starpilot.car.honda import xcp_auto_setup as files

SCRIPT = Path(__file__).resolve().parents[2] / "starpilot" / "car" / "honda" / "enable_bosch_a_xcp.py"
TIMEOUT_S = 180
PANDAD_EXIT_WAIT_S = 20.0
KEYWORDS = ("disabled cleanly", "supported", "NEXT STEP", "ERROR", "not mapped", "NOT turned on")


def _summary(out: str, err: str) -> tuple[list[str], str]:
  lines = [ln.strip() for ln in (out + "\n" + err).splitlines() if ln.strip()]
  lines = lines[-15:]
  headline = next((ln for ln in reversed(lines) if any(k in ln for k in KEYWORDS)), lines[-1] if lines else "")
  return [ln[:300] for ln in lines], headline[:300]


class XcpAutoSetup:
  def __init__(self, directory: Path = files.DIR, *, run=subprocess.run, clock=files._now, sleep=time.sleep,
               timeout=TIMEOUT_S, pandad_wait=PANDAD_EXIT_WAIT_S, script=SCRIPT, threaded=True):
    self.dir, self.run, self.clock, self.sleep = directory, run, clock, sleep
    self.timeout, self.pandad_wait, self.script, self.threaded = timeout, pandad_wait, script, threaded
    self.held = threading.Event()  # pandad must not run while set
    self.started = False
    self.lock = False
    self._busy = False

  def _result(self, status: str, headline: str, exit_code=None, lines=None) -> None:
    try:
      files.write_result(self.dir, {"status": status, "headline": headline, "exit_code": exit_code,
                                    "lines": lines or [], "finished_at": self.clock()})
    except OSError:
      cloudlog.exception("xcp auto setup: could not write result")

  def step(self, started: bool, pandad_alive, ignition: bool = True) -> None:
    """Call once per manager loop, before ensure_running."""
    self.started = started
    if self._busy or not files.pending(self.dir):
      return
    lock = (self.dir / files.LOCK_REQUEST_NAME).exists()
    try:  # first, so a crash can never loop
      for name in (files.REQUEST_NAME, files.LOCK_REQUEST_NAME):
        (self.dir / name).unlink(missing_ok=True)
    except OSError:
      return
    if lock and not files.unlock_completed(self.dir):
      self._result("refused", "refused: XCP is not set up, so there is nothing to lock.")
      return
    self.lock = lock
    if not ignition:
      self._result("refused", "refused: ignition is off. Turn the ignition (accessory mode) on with the car parked, then try again.")
      return
    if started:
      cloudlog.warning("xcp auto setup: refused, device is onroad")
      self._result("refused", "refused: onroad. Set Drive Mode to Offroad (ignition on, car parked), then try again.")
      return
    cloudlog.warning("xcp auto setup: starting, holding pandad off")
    self.held.set()
    self._busy = True
    if self.threaded:
      threading.Thread(target=self._work, args=(pandad_alive,), daemon=True, name="xcp_auto_setup").start()
    else:
      self._work(pandad_alive)

  def _work(self, pandad_alive) -> None:
    try:
      waited = 0.0
      while pandad_alive() and waited < self.pandad_wait:
        self.sleep(0.25)
        waited += 0.25
      if pandad_alive():
        self._result("refused", "refused: pandad did not stop in time; nothing was changed.")
        return
      if self.started:
        self._result("refused", "refused: the car went onroad before the setup could start; nothing was changed.")
        return
      env = dict(os.environ, XCP_AUTO_FROM_GALAXY="1")
      try:
        mode = "--disable" if self.lock else "--auto"
        proc = self.run([sys.executable, str(self.script), mode, "--parked"], capture_output=True, text=True,
                        timeout=self.timeout, env=env)
      except subprocess.TimeoutExpired:
        self._result("timeout", f"timeout after {self.timeout} s. Check the radar state, or run --restore over SSH.")
        return
      lines, headline = _summary(proc.stdout or "", proc.stderr or "")
      if self.lock and proc.returncode == 0:
        old = files.read_state(self.dir) or {}
        files.write_state(self.dir, fw=str(old.get("fw", "")), unlocked=False, survey=str(old.get("survey", "not_needed")))
      self._result("ok" if proc.returncode == 0 else "failed", headline, proc.returncode, lines)
      cloudlog.warning(f"xcp auto setup: finished rc={proc.returncode}: {headline}")
    except Exception as exc:
      cloudlog.exception("xcp auto setup failed")
      self._result("failed", f"internal error: {type(exc).__name__}")
    finally:
      self.held.clear()
      self._busy = False


ONESHOT = XcpAutoSetup()


def pandad_allowed(started, params, CP) -> bool:
  """should_run condition for pandad: always, except while the one-shot holds it off."""
  return not ONESHOT.held.is_set()
