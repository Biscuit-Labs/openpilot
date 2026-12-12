#!/usr/bin/env python3
"""Beep the buzzer on GPIO 42 of MR.ONE's C3XL clone for warning alerts.

Port of MR.ONE's beep.py: three 10 ms pulses when selfdriveState.alertSound changes to refuse, prompt, warningSoft or
warningImmediate (the take-control alert, which MR.ONE's list leaves out). It touches the GPIO only on the clone
(clone.py); anywhere else it idles, and the manager only starts it on the clone.
"""
import os
import subprocess
import threading
import time

import openpilot.cereal.messaging as messaging
from openpilot.cereal import log
from openpilot.common.hardware.comma.clone import is_c3xl_clone
from openpilot.common.realtime import Ratekeeper
from openpilot.common.swaglog import cloudlog

AudibleAlert = log.SelfdriveState.AudibleAlert

BUZZER_GPIO = 42
GPIO_ROOT = "/sys/class/gpio"
GPIO_DIR = f"{GPIO_ROOT}/gpio{BUZZER_GPIO}"

WARNING_ALERTS = (AudibleAlert.refuse, AudibleAlert.prompt, AudibleAlert.warningSoft, AudibleAlert.warningImmediate)
WARNING_PULSES = 3
PULSE_S = 0.01


def write_sysfs(path: str, value: str) -> bool:
  try:
    with open(path, "w") as f:
      f.write(value)
    return True
  except PermissionError:
    r = subprocess.run(["sudo", "tee", path], input=value, text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return r.returncode == 0
  except OSError:
    return False


class Buzzerd:
  def __init__(self, write=write_sysfs, sleep=time.sleep):
    self.write, self.sleep = write, sleep
    self.current_alert = AudibleAlert.none
    self.lock = threading.Lock()

  def enable_gpio(self) -> bool:
    if not os.path.isdir(GPIO_DIR):
      self.write(f"{GPIO_ROOT}/export", str(BUZZER_GPIO))
    return os.path.isdir(GPIO_DIR) and self.write(f"{GPIO_DIR}/direction", "out")

  def _beep(self, on: bool) -> None:
    self.write(f"{GPIO_DIR}/value", "1" if on else "0")

  def warning(self) -> None:
    with self.lock:
      for _ in range(WARNING_PULSES):
        self._beep(True)
        self.sleep(PULSE_S)
        self._beep(False)
        self.sleep(PULSE_S)

  def update_alert(self, new_alert, start=lambda fn: threading.Thread(target=fn, daemon=True).start()) -> bool:
    if new_alert == self.current_alert:
      return False
    self.current_alert = new_alert
    if new_alert in WARNING_ALERTS:
      start(self.warning)
      return True
    return False

  def run(self) -> None:
    sm = messaging.SubMaster(['selfdriveState'])
    rk = Ratekeeper(20, print_delay_threshold=None)
    while True:
      sm.update(0)
      if sm.updated['selfdriveState']:
        self.update_alert(sm['selfdriveState'].alertSound.raw)
      rk.keep_time()


def main():
  buzzer = Buzzerd()
  if not is_c3xl_clone() or not buzzer.enable_gpio():
    # idle instead of exiting: the manager would restart a process that returns
    cloudlog.warning("buzzerd: not a C3XL clone or no buzzer gpio, idle")
    while True:
      time.sleep(3600)
  buzzer.run()


if __name__ == "__main__":
  main()
