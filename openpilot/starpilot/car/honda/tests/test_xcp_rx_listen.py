"""Tests for the Bosch-A radar receive re-enable state machine (ported from unrealJune/openpilot 34fd778) in its
read-verify form: writes are disabled on this branch (RX_LISTEN_WRITES_ALLOWED = False)."""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace
import zlib

from opendbc.car.honda.values import HondaFlags
import openpilot.starpilot.car.honda.xcp_radar_logger as xcp_mod
from openpilot.starpilot.car.honda.tests.conftest import cp_with_radar_fw
from openpilot.starpilot.car.honda.xcp_radar_logger import XCP_BUS, XCP_DTO, XcpRadarLogger  # noqa: F401

MASK_ADDR = 0x4001E81C
SILENCED = 0x00000102
LISTENING = 0x00000182
TGV = "36802-TGV-A060"
# small fake flash regions: (address, size) -> bytes the fake radar returns
FAKE_REGIONS = ((0x1000, 20), (0x2000, 9))


def _fake_flash() -> dict[int, int]:
  flash: dict[int, int] = {}
  for i, (base, size) in enumerate(FAKE_REGIONS):
    for j in range(size):
      flash[base + j] = (i * 37 + j * 11 + 5) & 0xFF
  return flash


def _fake_checks(flash: dict[int, int], corrupt: bool = False) -> tuple:
  out = []
  for base, size in FAKE_REGIONS:
    crc = zlib.crc32(bytes(flash[base + j] for j in range(size)))
    out.append((base, size, crc ^ 1 if corrupt else crc))
  return tuple(out)


class FakeRadar:
  def __init__(self, mask: int, flash: dict[int, int], answer_rxl: bool = True):
    self.mask = mask
    self.flash = flash
    self.answer_rxl = answer_rxl
    self.frames: list[bytes] = []

  def reply(self, pkt: bytes) -> bytes | None:
    self.frames.append(pkt)
    pid = pkt[0]
    if pid == 0xF4:
      size, addr = pkt[1], int.from_bytes(pkt[4:8], "big")
      if addr == MASK_ADDR:
        return b"\xFF" + self.mask.to_bytes(4, "big")[:size]
      if addr in self.flash:
        return b"\xFF" + bytes(self.flash.get(addr + j, 0) for j in range(size))
      return b"\xFF" + bytes(size)
    if pid == 0xF8:
      return b"\xFF\x04\x12\x34\x56\x78"
    if pid == 0xF7:
      return b"\xFF\x00"
    if pid == 0xF6:
      return b"\xFF"
    if pid == 0xF0:
      self.mask = (self.mask & ~0xFF) | pkt[2]
      return b"\xFF"
    raise AssertionError(f"unexpected frame {pkt.hex()}")


def _make(monkeypatch, fw: str, *, mask: int, corrupt: bool = False, answer_rxl: bool = True, listen_rx=None):
  monkeypatch.setattr(xcp_mod.cloudlog, "event", lambda *a, **k: None)
  warnings: list[str] = []
  monkeypatch.setattr(xcp_mod.cloudlog, "warning", lambda msg, *a, **k: warnings.append(str(msg)))
  cp = cp_with_radar_fw(SimpleNamespace(brand="honda", flags=int(HondaFlags.BOSCH), passive=False), fw)
  logger = XcpRadarLogger(cp, listen_rx=listen_rx)
  flash = _fake_flash()
  if logger._rxl is not None:
    logger._rxl = dataclasses.replace(logger._rxl, flash_checks=_fake_checks(flash, corrupt))
  logger.state = "READY"
  logger._tx_armed = True
  logger._tx_armed_ns = 0
  logger.last_v_ego = 18.0
  return logger, FakeRadar(mask, flash, answer_rxl), warnings


def _run(logger: XcpRadarLogger, radar: FakeRadar, t: int, seconds: float, dt: int = 10_000_000) -> int:
  end = t + int(seconds * 1e9)
  with logger._lock:
    while t < end:
      pkt = logger._build_next_cto_locked(t)
      if pkt is not None:
        is_rxl = logger.in_flight is not None and logger.in_flight[0] == "RXL"
        rep = radar.reply(pkt)
        if rep is not None and (radar.answer_rxl or not is_rxl):
          logger._process_dto_locked(rep, t + 1_000_000)
      t += dt
  return t


def _is_write_frame(pkt: bytes) -> bool:
  return pkt[0] in (0xF6, 0xF0) or (pkt[0] == 0xF8 and pkt[2] == 0x01) or pkt[0] == 0xF7


def _mask_reads(radar: FakeRadar) -> list[bytes]:
  return [p for p in radar.frames if p[0] == 0xF4 and int.from_bytes(p[4:8], "big") == MASK_ADDR]


def test_no_rx_listen_layout_is_off_and_silent(monkeypatch):
  for fw in ("36802-TBA-A160", "36802-TNY-A030"):
    assert fw in xcp_mod._ARRAY_B_LAYOUT_BY_FW
    assert xcp_mod._ARRAY_B_LAYOUT_BY_FW[fw].rx_listen is None
    logger, radar, _ = _make(monkeypatch, fw, mask=SILENCED)
    assert logger._rxl_state["state"] == "off"
    _run(logger, radar, 20_000_000_000, 12.0)
    assert len(radar.frames) > 50  # many READY cycles ran
    assert not _mask_reads(radar)
    assert not any(p[0] in (0xF6, 0xF0) for p in radar.frames)
    assert logger._rxl_state["state"] == "off"
    logger.close()


def test_listen_rx_false_is_off_even_with_layout(monkeypatch):
  logger, radar, _ = _make(monkeypatch, TGV, mask=SILENCED, listen_rx=False)
  assert logger._rxl_state["state"] == "off"
  _run(logger, radar, 20_000_000_000, 5.0)
  assert not _mask_reads(radar)
  logger.close()


def test_silenced_read_only_goes_deaf_without_any_write_frame(monkeypatch):
  assert xcp_mod.RX_LISTEN_WRITES_ALLOWED is False
  logger, radar, warnings = _make(monkeypatch, TGV, mask=SILENCED)
  assert logger._rxl_state["state"] == "polling"
  t = _run(logger, radar, 20_000_000_000, 4.0)
  assert logger._rxl_state["state"] == "deaf"
  assert logger._rxl_state["mask"] == "0x00000102"
  assert logger._rxl_state["writes"] == 0
  assert not logger._rxl_active
  polls = _mask_reads(radar)
  assert polls and polls[0] == bytes([0xF4, 4, 0, 0]) + MASK_ADDR.to_bytes(4, "big")
  flash_addrs = {int.from_bytes(p[4:8], "big") for p in radar.frames if p[0] == 0xF4} & {0x1000, 0x1007, 0x100E, 0x2000, 0x2007}
  assert flash_addrs  # flash checks were read
  assert not any(_is_write_frame(p) for p in radar.frames)
  assert sum("receive group is off" in w and "0x00000102" in w and "not enabled" in w for w in warnings) == 1
  # later silenced polls stay deaf, do not re-run the flash checks and keep polling at 1 Hz
  n_flash = sum(1 for p in radar.frames if p[0] == 0xF4 and 0x1000 <= int.from_bytes(p[4:8], "big") < 0x3000)
  n_polls = len(_mask_reads(radar))
  _run(logger, radar, t, 6.0)
  assert logger._rxl_state["state"] == "deaf"
  assert sum(1 for p in radar.frames if p[0] == 0xF4 and 0x1000 <= int.from_bytes(p[4:8], "big") < 0x3000) == n_flash
  assert len(_mask_reads(radar)) >= n_polls + 4
  assert sum("receive group is off" in w for w in warnings) == 1
  assert not any(_is_write_frame(p) for p in radar.frames)
  logger.close()


def test_flash_crc_mismatch_never_writes(monkeypatch):
  logger, radar, _ = _make(monkeypatch, TGV, mask=SILENCED, corrupt=True)
  _run(logger, radar, 20_000_000_000, 8.0)
  assert logger._rxl_state["state"] == "fw_mismatch"
  assert not logger._rxl_enabled
  assert not any(_is_write_frame(p) for p in radar.frames)
  n = len(_mask_reads(radar))
  assert n == 1  # polling stopped for the process
  logger.close()


def test_full_sequence_when_writes_allowed(monkeypatch):
  monkeypatch.setattr(xcp_mod, "RX_LISTEN_WRITES_ALLOWED", True)
  logger, radar, _ = _make(monkeypatch, TGV, mask=SILENCED)
  _run(logger, radar, 20_000_000_000, 4.0)
  pids = [p[0] for p in radar.frames]
  assert bytes.fromhex("F60000004001E81F") in radar.frames
  assert bytes.fromhex("F001820000000000") in radar.frames
  assert pids.count(0xF6) == 1 and pids.count(0xF0) == 1
  assert bytes([0xF8, 0x00, 0x01]) + bytes(5) in radar.frames
  assert pids.index(0xF8) < pids.index(0xF7) < pids.index(0xF6) < pids.index(0xF0)
  assert radar.mask == LISTENING
  assert logger._rxl_state["state"] == "listening"
  assert logger._rxl_state["writes"] == 1
  assert not logger._rxl_active
  logger.close()


def test_listening_poll_runs_no_sequence(monkeypatch):
  logger, radar, _ = _make(monkeypatch, TGV, mask=LISTENING)
  _run(logger, radar, 20_000_000_000, 4.0)
  assert logger._rxl_state["state"] == "listening"
  assert _mask_reads(radar)
  assert not any(p[0] in (0xF6, 0xF0, 0xF8, 0xF7) for p in radar.frames)
  assert not any(0x1000 <= int.from_bytes(p[4:8], "big") < 0x3000 for p in radar.frames if p[0] == 0xF4)
  logger.close()


def test_three_step_timeouts_disable(monkeypatch):
  logger, radar, _ = _make(monkeypatch, TGV, mask=SILENCED, answer_rxl=False)
  _run(logger, radar, 20_000_000_000, 8.0)
  assert logger._rxl_state["state"] == "disabled"
  assert logger._rxl_state["errors"] == 3
  assert not logger._rxl_enabled
  assert not any(_is_write_frame(p) for p in radar.frames)
  logger.close()


def test_derived_layout_has_no_rx_listen():
  layout = xcp_mod._ArrayBLayout(*(0x40000000, 0x40000010, 16, 22))
  assert layout.rx_listen is None
  assert xcp_mod._ARRAY_B_LAYOUT_BY_FW[TGV].rx_listen is not None
  rxl = xcp_mod._ARRAY_B_LAYOUT_BY_FW[TGV].rx_listen
  assert rxl is not None
  assert (rxl.mask_addr, rxl.silenced_mask, rxl.listening_mask) == (0x4001E81C, 0x102, 0x182)
  assert len(rxl.flash_checks) == 5
  assert [fw for fw, lay in xcp_mod._ARRAY_B_LAYOUT_BY_FW.items() if lay.rx_listen is not None] == [TGV]
