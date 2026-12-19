"""Derived XCP layouts: store, parked check (with negative controls), logger loading, and the table-FW path."""
import json
import random

import pytest

from openpilot.starpilot.car.honda import xcp_auto_setup, xcp_derived_layout as dl, xcp_radar_logger as lg

FW = "36802-ZZZ-A999"
BASE = 0x40030100
LAYOUT = {"array_b_base": BASE, "rec0": BASE + 16, "kin_offset": 16, "lat_offset": 22}
RECONSTRUCTED = {"status": "ok", "array_b_base": hex(BASE), "rec0": hex(BASE + 16), "kin_offset": 16, "lat_offset": 22, "hits": 5}
PAGES = [{"page_addr": 0x31000, "sha256": "ab" * 32, "zlib_b64": "xx", "size": 4096}]


class FakeClock:
  def __init__(self):
    self.t = 100.0

  def __call__(self):
    return self.t

  def sleep(self, s):
    self.t += s


class FakeBank:
  """A bank at `base` with three live slots whose X follows Vx in real (fake) time. Reads anywhere else return `other`."""

  def __init__(self, clock, base=BASE, hdr=16, other=b"\x00"):
    self.clock, self.rec0, self.other = clock, base + hdr, other
    self.live = {3: (6400, 640, 0xE000), 9: (3200, -256, 0xE000), 20: (12800, 0, 0xA000)}  # slot: (X0 raw, Vx raw, flags)

  def __call__(self, addr, size):
    slot, off = divmod(addr - self.rec0, dl.STRIDE)
    if not (0 <= slot < dl.NUM_SLOTS) or slot not in self.live:
      if 0 <= slot < dl.NUM_SLOTS:
        return bytes(size)
      return (self.other * size)[:size]
    x0, vx, flags = self.live[slot]
    x = x0 + int(vx / 256.0 * (self.clock.t - 100.0) * 128)
    if off == 16 and size == 6:
      return x.to_bytes(2, "big", signed=True) + vx.to_bytes(2, "big", signed=True) + bytes(2)
    if off == dl.FLAGS_OFFSET:
      return flags.to_bytes(2, "big")
    if off == 22 and size == 6:
      return bytes(6)
    if off == 2:
      return (50 + int((self.clock.t - 100.0) * 20)).to_bytes(2, "big")
    if off == 6:
      return (0x0400).to_bytes(2, "big")
    return bytes(size)


def _check(read, clock):
  return dl.parked_check(read, LAYOUT, sleep=clock.sleep, clock=clock)


def test_parked_check_passes_on_a_correct_layout():
  c = FakeClock()
  res = _check(FakeBank(c), c)
  assert res["ok"] is True, res
  assert res["live_slots"] == 3


def test_parked_check_negative_control_shifted_base():
  c = FakeClock()
  bank = FakeBank(c)
  shifted = lambda addr, size: bank(addr - 0x100, size)  # noqa: E731  (the layout under test is +0x100 from the real bank)
  res = _check(shifted, c)
  assert res["ok"] is False and res["reason"] == "no_live_slot", res


def test_parked_check_negative_control_random_bytes():
  c = FakeClock()
  for seed in range(20):
    rng = random.Random(seed)
    res = _check(lambda addr, size, rng=rng: bytes(rng.getrandbits(8) for _ in range(size)), c)
    assert res["ok"] is False, (seed, res)


def test_parked_check_negative_control_all_zero_and_failed_reads():
  c = FakeClock()
  assert _check(lambda a, s: bytes(s), c)["reason"] == "no_live_slot"

  def boom(a, s):
    raise RuntimeError("timeout")
  assert _check(boom, c)["reason"] == "read_failure"


def test_parked_check_rejects_x_that_does_not_follow_vx():
  c = FakeClock()
  bank = FakeBank(c)
  bank.live = {3: (6400, 640, 0xE000), 9: (3200, 0, 0xE000)}
  real = bank.__call__

  def frozen(addr, size):  # Vx claims 2.5 m/s but X never moves: kinematically inconsistent
    return real(addr, size) if not (addr - bank.rec0) // dl.STRIDE == 3 else FakeBank(FakeClock(), BASE)(addr, size)
  assert _check(frozen, c)["ok"] is False


def test_write_candidate_only_for_status_ok(tmp_path):
  assert dl.write_candidate(FW, {**RECONSTRUCTED, "status": "low_confidence"}, PAGES, tmp_path) is None
  assert dl.write_candidate(FW, {**RECONSTRUCTED, "status": "no_ram_base_found"}, PAGES, tmp_path) is None
  assert not (tmp_path / dl.SUBDIR).exists()
  doc = dl.write_candidate(FW, RECONSTRUCTED, PAGES, tmp_path)
  assert doc["status"] == "candidate" and doc["layout"] == LAYOUT
  assert doc["source_pages"] == [{"page_addr": 0x31000, "sha256": "ab" * 32}]
  on_disk = json.loads((tmp_path / dl.SUBDIR / f"{FW}.json").read_text())
  assert on_disk["status"] == "candidate"
  assert dl.load_usable(FW, tmp_path) == (BASE, BASE + 16, 16, 22)


def test_write_candidate_rejects_layout_outside_ram_window(tmp_path):
  assert dl.write_candidate(FW, {**RECONSTRUCTED, "array_b_base": hex(0x20000000), "rec0": hex(0x20000010)}, PAGES, tmp_path) is None


def test_rerun_keeps_progress_but_retries_rejected_parked(tmp_path):
  dl.write_candidate(FW, RECONSTRUCTED, PAGES, tmp_path)
  dl.set_status(FW, dl.VERIFIED, tmp_path)
  assert dl.write_candidate(FW, RECONSTRUCTED, PAGES, tmp_path)["status"] == "verified"
  dl.set_status(FW, dl.REJECTED_PARKED, tmp_path)
  assert dl.write_candidate(FW, RECONSTRUCTED, PAGES, tmp_path)["status"] == "candidate"


def test_logger_loads_only_usable_statuses_and_only_without_table_entry(tmp_path, monkeypatch):
  monkeypatch.setattr(xcp_auto_setup, "DIR", tmp_path)
  dl.write_candidate(FW, RECONSTRUCTED, PAGES)
  assert lg._derived_layout(FW) == lg._ArrayBLayout(BASE, BASE + 16, 16, 22)
  dl.set_status(FW, dl.VERIFIED)
  assert lg._derived_layout(FW) is not None
  for st in (dl.REJECTED_PARKED, dl.REJECTED_DRIVE, "bogus"):
    dl.set_status(FW, st)
    assert lg._derived_layout(FW) is None, st
  # a table FW never consults the derived store
  table_fw = next(iter(lg._ARRAY_B_LAYOUT_BY_FW))
  dl.write_candidate(table_fw, {**RECONSTRUCTED, "array_b_base": hex(BASE + 0x1000), "rec0": hex(BASE + 0x1010)}, PAGES)

  class CP:
    carFw = [type("F", (), {"ecu": "fwdRadar", "fwVersion": table_fw.encode()})()]
    carFingerprint = "HONDA_CIVIC_BOSCH"
  got = lg._resolve_array_b_layout_optional(CP())
  assert got == lg._ARRAY_B_LAYOUT_BY_FW[table_fw]


def test_corrupt_or_foreign_files_fail_closed(tmp_path):
  d = tmp_path / dl.SUBDIR
  d.mkdir()
  (d / f"{FW}.json").write_text("{not json")
  assert dl.load_usable(FW, tmp_path) is None
  (d / f"{FW}.json").write_text(json.dumps({"fw": FW, "status": "candidate", "layout": {**LAYOUT, "kin_offset": 99}}))
  assert dl.load_usable(FW, tmp_path) is None


def test_auto_finish_stores_candidate_and_runs_parked_check(tmp_path, monkeypatch):
  from openpilot.starpilot.car.honda import enable_bosch_a_xcp as tool
  c = FakeClock()
  bank = FakeBank(c)

  class X:
    def read_ram(self, addr, n):
      c.sleep(0.001)
      return bank(addr, n)
  enabled = []
  monkeypatch.setattr(tool, "_make_params", lambda: object())
  monkeypatch.setattr(tool, "_car_capable", lambda p: (True, ""))
  monkeypatch.setattr(tool, "_auto_enable_toggles", lambda p: enabled.append(1))
  monkeypatch.setattr(dl.time, "sleep", c.sleep)
  monkeypatch.setattr(dl.time, "monotonic", c)
  info = {}
  survey = {"reconstructed": RECONSTRUCTED, "pages": PAGES}
  tool._auto_derive_layout(survey, radar_fw=FW, xcp=X(), backup_dir=tmp_path, auto_info=info)
  assert dl.status(FW, tmp_path) == "candidate" and info["parked_check"]["ok"] and enabled == [1]

  # fail: a bank that is not there -> rejected_parked, toggles untouched
  bad = X()
  bad.read_ram = lambda addr, n: bytes(n)
  (tmp_path / dl.SUBDIR / f"{FW}.json").unlink()
  enabled.clear()
  tool._auto_derive_layout(survey, radar_fw=FW, xcp=bad, backup_dir=tmp_path, auto_info={})
  assert dl.status(FW, tmp_path) == "rejected_parked" and enabled == []
  assert dl.load_usable(FW, tmp_path) is None

  # low_confidence survey: nothing stored
  (tmp_path / dl.SUBDIR / f"{FW}.json").unlink()
  tool._auto_derive_layout({"reconstructed": {**RECONSTRUCTED, "status": "low_confidence"}, "pages": PAGES},
                           radar_fw=FW, xcp=bad, backup_dir=tmp_path, auto_info={})
  assert not (tmp_path / dl.SUBDIR / f"{FW}.json").exists()


def test_ram_read_window_is_enforced():
  from openpilot.starpilot.car.honda import enable_bosch_a_xcp as tool
  ok = bytes([0xF4, 6, 0, 0]) + (0x40030100).to_bytes(4, "big")
  assert tool.validate_xcp_cto(ok) == ok
  for addr in (0x4002FFF8, 0x4003BFFC, 0x20000000):
    with pytest.raises(ValueError):
      tool.validate_xcp_cto(bytes([0xF4, 6, 0, 0]) + addr.to_bytes(4, "big"))
