"""Tell MR.ONE's C3XL clone from a real comma 3.

The clone reports device type "tici" like a real comma 3, so the device type alone cannot tell them apart. Its internal
panda can: the clone's is an F4 on USB, and the panda firmware puts its hardware type in the high byte of bcdDevice:
0x06 (DOS) with our firmware, 0x05 (the old UNO id) with MR.ONE's. A real comma 3 has an H7 TRES on SPI, and every
external USB panda the code still supports is an H7 (0x07 and up), so a real comma 3 never matches. This reads sysfs
only, so it works at boot before pandad runs.
"""
import os
import time

USB_DEVICES = "/sys/bus/usb/devices"
PANDA_VENDOR = "bbaa"
CLONE_HW_TYPES = ("05", "06")  # bcdDevice high byte: UNO id (MR.ONE firmware), DOS (ours)


def _read(path: str) -> str:
  try:
    with open(path) as f:
      return f.read().strip().lower()
  except OSError:
    return ""


def usb_dos_panda(usb_root: str = USB_DEVICES) -> bool:
  try:
    devices = os.listdir(usb_root)
  except OSError:
    return False
  for dev in devices:
    base = os.path.join(usb_root, dev)
    if _read(os.path.join(base, "idVendor")) == PANDA_VENDOR and _read(os.path.join(base, "bcdDevice"))[:2] in CLONE_HW_TYPES:
      return True
  return False


def is_c3xl_clone(device_type: str | None = None, usb_root: str = USB_DEVICES) -> bool:
  if device_type is None:
    from openpilot.common.hardware import HARDWARE
    device_type = HARDWARE.get_device_type()
  return device_type == "tici" and usb_dos_panda(usb_root)


class CloneCheck:
  """Manager-side check: once a clone is seen it stays seen; otherwise sysfs is read again at most every recheck_s."""
  def __init__(self, check=is_c3xl_clone, recheck_s: float = 10.0, clock=time.monotonic):
    self.check, self.recheck_s, self.clock = check, recheck_s, clock
    self.seen = False
    self.next_check = float("-inf")

  def __call__(self) -> bool:
    if not self.seen and self.clock() >= self.next_check:
      self.next_check = self.clock() + self.recheck_s
      try:
        self.seen = self.check()
      except Exception:
        self.seen = False
    return self.seen
