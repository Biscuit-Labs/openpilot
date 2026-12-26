"""C3XL clone detection, and the sound pieces that use it: a real comma 3 must never match."""
import re
from pathlib import Path

import pytest

from openpilot.cereal import log
from openpilot.common.hardware.comma import amplifier, buzzerd, clone

AudibleAlert = log.SelfdriveState.AudibleAlert

# the ids our panda firmware really reports: a hard-coded copy here once hid a check that never matched the device
PANDA_CONFIG = (Path(__file__).resolve().parents[5] / "panda" / "board" / "config.h").read_text()
FIRMWARE_VENDOR = re.search(r"#define USB_VID 0x([0-9A-Fa-f]{4})U", PANDA_CONFIG).group(1).lower()
FIRMWARE_PRODUCTS = [p.lower() for p in re.findall(r"#define USB_PID 0x([0-9A-Fa-f]{4})U", PANDA_CONFIG)]


def _usb(tmp_path, *devices, product="ddcc"):
  for i, (vendor, bcd) in enumerate(devices):
    d = tmp_path / f"1-{i}"
    d.mkdir()
    (d / "idVendor").write_text(vendor + "\n")
    (d / "idProduct").write_text(product + "\n")
    (d / "bcdDevice").write_text(bcd + "\n")
  return str(tmp_path)


@pytest.mark.parametrize("vendor", ["3801", "bbaa"])
@pytest.mark.parametrize("bcd", ["0601", "0500", "0501"])
def test_a_tici_with_the_clone_panda_board_is_the_clone(tmp_path, bcd, vendor):
  # 0601: our F4 firmware found the board through the UNO straps; 05xx: MR.ONE's bootstub
  assert clone.is_c3xl_clone("tici", _usb(tmp_path, ("2c7c", "0318"), (vendor, bcd)))


@pytest.mark.parametrize("product", FIRMWARE_PRODUCTS)
def test_the_clone_is_found_by_the_ids_in_our_firmware(tmp_path, product):
  assert len(FIRMWARE_PRODUCTS) == 2  # app and bootstub
  assert clone.is_c3xl_clone("tici", _usb(tmp_path, (FIRMWARE_VENDOR, "0601"), product=product))


def test_another_comma_usb_device_is_not_the_clone(tmp_path):
  assert not clone.is_c3xl_clone("tici", _usb(tmp_path, (FIRMWARE_VENDOR, "0601"), product="ddcf"))


@pytest.mark.parametrize("devices", [
  (),                                   # real comma 3: TRES on SPI, nothing on USB
  (("2c7c", "0318"),),                  # its modem
  ((FIRMWARE_VENDOR, "0600"),),                  # early comma 3: internal DOS (F4) over USB
  ((FIRMWARE_VENDOR, "0600"), (FIRMWARE_VENDOR, "0700")),  # early comma 3 with an external red panda
  ((FIRMWARE_VENDOR, "0700"),),                  # an external red panda (H7)
  ((FIRMWARE_VENDOR, "0900"), (FIRMWARE_VENDOR, "0a00")),  # H7 ids
  (("1d6b", "0601"),),                  # another vendor with the same bcd
])
def test_a_real_comma_3_is_never_the_clone(tmp_path, devices):
  assert not clone.is_c3xl_clone("tici", _usb(tmp_path, *devices))


@pytest.mark.parametrize("device", ["tizi", "mici", "pc"])
def test_other_devices_are_never_the_clone(tmp_path, device):
  assert not clone.is_c3xl_clone(device, _usb(tmp_path, (FIRMWARE_VENDOR, "0601")))


def test_missing_sysfs_is_not_the_clone(tmp_path):
  assert not clone.is_c3xl_clone("tici", str(tmp_path / "missing"))


def test_clone_check_caches_a_match_and_rechecks_a_miss_slowly():
  now, calls, answer = [0.0], [], [False]
  check = clone.CloneCheck(check=lambda: calls.append(1) or answer[0], recheck_s=10.0, clock=lambda: now[0])
  assert not check() and not check() and len(calls) == 1
  now[0], answer[0] = 10.0, True
  assert check() and len(calls) == 2
  answer[0] = False
  assert check() and len(calls) == 2  # stays a clone


def test_clone_check_survives_a_failing_check():
  def boom():
    raise OSError
  assert not clone.CloneCheck(check=boom)()


def test_only_the_clone_takes_the_tizi_amp_set(monkeypatch):
  monkeypatch.setattr(clone, "is_c3xl_clone", lambda device_type=None, usb_root=None: False)
  assert amplifier.Amplifier.config_model("tici") == "tici"
  monkeypatch.setattr(clone, "is_c3xl_clone", lambda device_type=None, usb_root=None: True)
  assert amplifier.Amplifier.config_model("tici") == "tizi"
  assert amplifier.Amplifier.config_model("tizi") == "tizi"


@pytest.mark.parametrize("alert", [AudibleAlert.refuse, AudibleAlert.prompt, AudibleAlert.warningSoft,
                                   AudibleAlert.warningImmediate])
def test_warning_alerts_beep_three_pulses(alert):
  writes = []
  b = buzzerd.Buzzerd(write=lambda path, value: writes.append((path, value)) or True, sleep=lambda s: None)
  assert b.update_alert(alert, start=lambda fn: fn())
  assert [v for _, v in writes] == ["1", "0"] * 3
  assert all(p == f"{buzzerd.GPIO_DIR}/value" for p, _ in writes)
  assert not b.update_alert(alert, start=lambda fn: fn())  # same alert again: no beep


@pytest.mark.parametrize("alert", [AudibleAlert.none, AudibleAlert.engage, AudibleAlert.disengage])
def test_other_alerts_do_not_beep(alert):
  b = buzzerd.Buzzerd(write=lambda path, value: pytest.fail("beeped"), sleep=lambda s: None)
  b.current_alert = AudibleAlert.prompt
  assert not b.update_alert(alert, start=lambda fn: fn())


def test_buzzerd_never_touches_the_gpio_off_the_clone(monkeypatch):
  monkeypatch.setattr(buzzerd, "is_c3xl_clone", lambda: False)
  monkeypatch.setattr(buzzerd.Buzzerd, "enable_gpio", lambda self: pytest.fail("gpio touched"))
  class Done(Exception):
    pass
  def stop(_):
    raise Done
  monkeypatch.setattr(buzzerd.time, "sleep", stop)
  with pytest.raises(Done):
    buzzerd.main()


def test_manager_starts_buzzerd_only_on_the_clone(monkeypatch):
  from openpilot.system.manager import process_config as pc
  proc = next(p for p in pc.procs if p.name == "buzzerd")
  assert proc.should_run is pc.c3xl_clone
  monkeypatch.setattr(pc, "_c3xl_clone", lambda: False)
  assert not pc.c3xl_clone(True, None, None)
  monkeypatch.setattr(pc, "_c3xl_clone", lambda: True)
  assert pc.c3xl_clone(False, None, None)
