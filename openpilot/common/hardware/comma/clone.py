"""Tell MR.ONE's C3XL clone from a real comma 3.

The clone reports device type "tici" like a real comma 3, so the device type alone cannot tell them apart, and its
internal panda is a DOS (F4 over USB) like the one in early comma 3s. What only the clone has is the board strapping: it
carries the old UNO straps, which our F4 firmware detects as a DOS through its fallback and marks in the low byte of
bcdDevice (0x0601). A real comma 3 DOS reports 0x0600, a TRES is on SPI, and every external USB panda still supported is
an H7 (0x07 and up), so none of them match. MR.ONE's bootstub reports the old UNO id (0x05xx), which no comma 3 does.
This reads sysfs only, so it works at boot; until pandad has flashed our firmware the clone may not be recognised.
"""
import os
import time

USB_DEVICES = "/sys/bus/usb/devices"
PANDA_VENDORS = ("3801", "bbaa")  # comma's registered id (our firmware, panda/board/config.h) and the older one
PANDA_PRODUCTS = ("ddcc", "ddee")  # app, bootstub
UNO_ID = "05"  # bcdDevice high byte the MR.ONE bootstub reports
DOS_UNO_STRAPS = "0601"  # DOS with the UNO-strap marker (our F4 firmware, panda/board/stm32f4/board.h)


def _read(path: str) -> str:
  try:
    with open(path) as f:
      return f.read().strip().lower()
  except OSError:
    return ""


def usb_clone_panda(usb_root: str = USB_DEVICES) -> bool:
  try:
    devices = os.listdir(usb_root)
  except OSError:
    return False
  for dev in devices:
    base = os.path.join(usb_root, dev)
    if _read(os.path.join(base, "idVendor")) not in PANDA_VENDORS or _read(os.path.join(base, "idProduct")) not in PANDA_PRODUCTS:
      continue
    bcd = _read(os.path.join(base, "bcdDevice"))
    if bcd == DOS_UNO_STRAPS or bcd[:2] == UNO_ID:
      return True
  return False


def is_c3xl_clone(device_type: str | None = None, usb_root: str = USB_DEVICES) -> bool:
  if device_type is None:
    from openpilot.common.hardware import HARDWARE
    device_type = HARDWARE.get_device_type()
  return device_type == "tici" and usb_clone_panda(usb_root)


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
