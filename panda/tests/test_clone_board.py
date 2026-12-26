"""MR.ONE comma 3 clone boards: UNO-strapped F4 panda wired as a DOS (bootstub reports 0x05 or 0x00)."""
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from panda import Panda
from panda.python.constants import McuType
from panda.python.spi import PandaSpiHandle
from panda.python.usb import PandaUsbHandle


def _bulk_sizes(mcu_type, size):
  handle = MagicMock()
  handle.controlRead.return_value = b"\x00" * 4 + b"\xde\xad\xd0\x0d" + b"\x00" * 4
  Panda.flash_static(handle, b"\xaa" * size, mcu_type)
  return [len(c.args[1]) for c in handle.bulkWrite.call_args_list]


def test_f4_flashes_in_16_byte_chunks():
  sizes = _bulk_sizes(McuType.F4, 0x100)
  assert set(sizes) == {0x10} and sum(sizes) == 0x100


def test_other_mcus_keep_the_large_chunk():
  sizes = _bulk_sizes(McuType.H7, 0x400)
  assert set(sizes) == {0x200} and sum(sizes) == 0x400


def _panda(reply, bootstub=False, usb=True, descriptor=None):
  panda = Panda.__new__(Panda)
  panda._handle = MagicMock(spec=PandaUsbHandle if usb else PandaSpiHandle)
  if usb:
    panda._handle.bootstub_hw_type = descriptor
  panda._handle.controlRead.return_value = reply
  panda.bootstub = bootstub
  return panda


@pytest.mark.parametrize("reply,expected", [
  (b"\x05", Panda.HW_TYPE_DOS),  # clone bootstub / app
  (Panda.HW_TYPE_DOS, Panda.HW_TYPE_DOS),
  (Panda.HW_TYPE_TRES, Panda.HW_TYPE_TRES),
  (Panda.HW_TYPE_CUATRO, Panda.HW_TYPE_CUATRO),
])
def test_get_type_remaps_only_the_clone_id(reply, expected):
  assert _panda(reply).get_type() == expected


def test_the_remapped_type_is_an_f4():
  assert _panda(b"\x05").get_mcu_type() == McuType.F4


@pytest.mark.parametrize("descriptor", [None, b"\x00", b"\x23"])
def test_unknown_usb_bootstub_is_a_dos(descriptor):
  panda = _panda(Panda.HW_TYPE_UNKNOWN, bootstub=True, usb=True, descriptor=descriptor)
  assert panda.get_type() == Panda.HW_TYPE_DOS
  assert panda.get_mcu_type() == McuType.F4


@pytest.mark.parametrize("descriptor", Panda.SUPPORTED_DEVICES)
def test_unknown_bootstub_whose_descriptor_names_a_board_stays_unknown(descriptor):
  assert _panda(Panda.HW_TYPE_UNKNOWN, bootstub=True, descriptor=descriptor).get_type() == Panda.HW_TYPE_UNKNOWN


@pytest.mark.parametrize("bootstub,usb", [(False, True), (True, False)])
def test_unknown_stays_unknown_outside_a_usb_bootstub(bootstub, usb):
  assert _panda(Panda.HW_TYPE_UNKNOWN, bootstub=bootstub, usb=usb).get_type() == Panda.HW_TYPE_UNKNOWN


def test_the_f4_app_detects_uno_strapped_boards_as_a_dos():
  board = (Path(__file__).parents[1] / "board" / "stm32f4" / "board.h").read_text()
  detect = board[board.index("void detect_board_type"):]
  detect = detect[:detect.index("\n}\n")]
  assert "detect_with_pull(GPIOB, 15, PULL_UP)" in detect
  assert detect.count("current_board = &board_dos;") == 2


def _source(rel):
  return (Path(__file__).parents[1] / "board" / rel).read_text()


def test_only_the_uno_strap_fallback_sets_the_clone_marker():
  board = _source("stm32f4/board.h")
  detect = board[board.index("void detect_board_type"):]
  detect = detect[:detect.index("\n}\n")]
  first, fallback = detect.split("} else if (!detect_with_pull(GPIOB, 15, PULL_UP)) {")
  # a real comma 3 DOS (B1 and B7 low) keeps bcdDevice 0x0600; only the UNO-strapped clone board gets 0x0601
  assert "hw_variant" not in first
  assert "hw_variant = HW_VARIANT_UNO_STRAPS;" in fallback
  assert "#define HW_VARIANT_UNO_STRAPS 0x01U" in board


def _guarded_f4(src, needle):
  before = src[:src.index(needle)].splitlines()
  opened = [i for i, line in enumerate(before) if line.strip() == "#ifdef STM32F4"]
  closed = [i for i, line in enumerate(before) if line.strip() == "#endif"]
  return bool(opened) and (not closed or opened[-1] > closed[-1])


def test_the_marker_goes_in_the_bcddevice_low_byte_on_the_f4_only():
  # H7 pandas (every TRES, so every later comma 3) build exactly as before
  assert _guarded_f4(_source("drivers/usb.h"), "device_desc[12] = hw_variant;")
  assert _guarded_f4(_source("main_definitions.h"), "uint8_t hw_variant = 0U;")
  assert _guarded_f4(_source("bootstub_declarations.h"), "uint8_t hw_variant = 0U;")
  assert _guarded_f4(_source("main_declarations.h"), "extern uint8_t hw_variant;")
