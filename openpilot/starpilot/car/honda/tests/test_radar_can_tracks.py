"""Radar tracks from the patched radar's CAN broadcast (radar_can_tracks.py) against the XCP reader they replace."""
import random
import threading
from types import SimpleNamespace

import pytest

from opendbc.car import structs
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR, HondaFlags
from openpilot.cereal import log
from openpilot.starpilot.car.honda import radar_can_tracks as ct
from openpilot.starpilot.car.honda import xcpd, xcp_auto_setup
from openpilot.starpilot.car.honda.xcp_radar_logger import NUM_SLOTS, STRIDE, XcpRadarLogger

MS = 1_000_000
T0 = 10_000 * MS


def make_cp(fw=b"36802+TVA+A170\x00\x00", flags=int(HondaFlags.BOSCH | HondaFlags.RADAR_RELAY_FW), brand="honda"):
  cp = structs.CarParams()
  cp.brand, cp.flags, cp.carFingerprint = brand, flags, "HONDA_ACCORD"
  cp.carFw = [structs.CarParams.CarFw(ecu=structs.CarParams.Ecu.fwdRadar, fwVersion=fw, address=0x18DAB0F1, subAddress=0)]
  return cp


def wire(frames, bus=ct.TRACK_BUS):
  msg = log.Event.new_message()
  for out, (addr, dat) in zip(msg.init("can", len(frames)), frames, strict=True):
    out.address, out.dat, out.src = addr, dat, bus
  return [msg.to_bytes()]


def record_frames(slot, rec):
  """The two frames the patched radar sends for one track record, laid out as the XCP reader reads it. Its bytes 4-5 are not read."""
  age = min(int.from_bytes(rec[2:4], "big"), 255)
  return [(0x0FFF0000 | slot, bytes(rec[18:22] + rec[24:26] + rec[106:108])),
          (0x0FFF0100 | slot, bytes(rec[22:24] + rec[28:30] + rec[6:8]) + bytes((age, rec[127])))]


def reader(fw=b"36802+TVA+A170\x00\x00"):
  r = ct.CanTrackReader(make_cp(fw))
  assert r.enabled
  return r


def targets(r, now):
  with r._lock:
    return sorted(r._collect_targets_locked(now)[2], key=lambda t: t["slot"])


def test_one_track_from_its_two_frames():
  # x=32 m, vx=-8 m/s, y=0.5 m, ax=-0.25, vy=0.5, age 4
  r = reader()
  r.step_io(wire([(0x0FFF0000, bytes.fromhex("1000f8000040e840")), (0x0FFF0100, bytes.fromhex("fe00008004400480"))]), T0)
  t, = targets(r, T0)
  assert (t["dRel_m"], t["vRel_mps"], t["yRel_m"]) == pytest.approx((32.0, -8.0, 0.5), abs=0.005)
  assert (t["ax_mps2"], t["vyRel_mps"], t["age"], t["qual"], t["flags"]) == pytest.approx((-0.25, 0.5, 4, 128, 0xE840), abs=1e-3)
  assert t["stage"] == "measured" and not t["ghost"]


@pytest.mark.parametrize("part", ("A170", "A160"))
def test_same_targets_as_the_xcp_reader(part):
  rng = random.Random(1)
  for _ in range(20):
    recs = {}
    for slot in rng.sample(range(NUM_SLOTS), 12):
      rec = bytearray(rng.randbytes(STRIDE))
      rec[2:4] = rng.randrange(256).to_bytes(2, "big")
      rec[106:108] = (rng.randrange(65536) | 0x2000).to_bytes(2, "big")
      recs[slot] = rec
    can, xcp = (reader(f"36802+TVA+{part}\0\0".encode()),
                XcpRadarLogger(make_cp(f"36802-TVA-{part}\0\0".encode()), sender_lock_path=None, shm_path=None))
    can.step_io(wire([f for s, rec in recs.items() for f in record_frames(s, rec)]), T0)
    for slot, rec in recs.items():
      for off, size in ((106, 2), (18, 6), (24, 6), (2, 6), (127, 2)):
        xcp._handle_f4_reply_locked(slot, off, size, b"\xff" + bytes(rec[off:off + size]), T0, T0)
    got, want = targets(can, T0), targets(xcp, T0)
    ignore = ("cls_conf", "subflags", "in_path", "radar_track_id", "op_track_id")   # not read from CAN (log only); ids are in arrival order
    assert [{k: v for k, v in t.items() if k not in ignore} for t in got] == [{k: v for k, v in t.items() if k not in ignore} for t in want]
    assert got


def kin(slot=3, x=40.0, vx=-2.0, y=0.5, flags=0xE800):
  return (0x0FFF0000 | slot, b"".join(round(v * k).to_bytes(2, "big", signed=True) for v, k in ((x, 128), (vx, 256), (y, 128))) +
          flags.to_bytes(2, "big"))


def test_a_slot_that_goes_quiet_is_dropped():
  r = reader()
  r.step_io(wire([kin()]), T0)
  r.step_io([], T0 + 250 * MS)
  assert targets(r, T0 + 250 * MS)[0]["stage"] == "stale"   # past 200 ms it is no measurement
  r.step_io([], T0 + 400 * MS)
  assert targets(r, T0 + 400 * MS) == []


def test_inactive_flag_drops_the_slot():
  r = reader()
  r.step_io(wire([kin()]), T0)
  r.step_io(wire([kin(flags=0x4000)]), T0 + 20 * MS)
  assert targets(r, T0 + 20 * MS) == []


@pytest.mark.parametrize("second", [kin(x=60.0), kin(y=6.0), kin(flags=0x6000)])
def test_a_reused_slot_is_a_new_track(second):
  r = reader()
  r.step_io(wire([kin(), (0x0FFF0103, bytes((0, 0, 0, 0, 4, 0, 50, 128)))]), T0)
  old, = targets(r, T0)
  r.step_io(wire([second]), T0 + 40 * MS)
  new, = targets(r, T0 + 40 * MS)
  assert new["radar_track_id"] != old["radar_track_id"] and new["age"] == 0 and not new["trust_accel"]


def test_fast_oncoming_traffic_keeps_its_track():
  r = reader()
  r.step_io(wire([kin(x=100.0, vx=-65.0)]), T0)
  old, = targets(r, T0)
  r.step_io(wire([kin(x=87.0, vx=-65.0)]), T0 + 200 * MS)
  assert targets(r, T0 + 200 * MS)[0]["radar_track_id"] == old["radar_track_id"]


def test_other_frames_are_ignored():
  r = reader()
  addr, dat = kin()
  r.step_io(wire([kin()], bus=0) + wire([kin()], bus=129) + wire([(addr, dat[:6]), (0x0FFF0028, dat), (0x0FFF0203, dat), (0x1DF, dat)]), T0)
  assert targets(r, T0) == []


@pytest.mark.parametrize(("car", "fw", "expected"), [
  (CAR.HONDA_ACCORD, b"36802+TVA+A170\x00\x00", True), (CAR.HONDA_ACCORD, b"36802-TVA-A170\x00\x00", False),
  (CAR.HONDA_ACCORD, b"36802,TVA,A170\x00\x00", False), (CAR.HONDA_CIVIC_BOSCH, b"36802-TBA-A160\x00\x00", False),
  (CAR.HONDA_ACCORD, b"36802+TVA+A160\x00\x00", True), (CAR.HONDA_ACCORD, b"36802-TVA-A160\x00\x00", False),
  (CAR.HONDA_CIVIC_BOSCH, b"36802+TBA+A160\x00\x00", True)])
def test_only_the_patched_radar(car, fw, expected, tmp_path):
  car_fw = [structs.CarParams.CarFw(ecu=structs.CarParams.Ecu.fwdRadar, fwVersion=fw, address=0x18DAB0F1, subAddress=0)]
  cp = CarInterface.get_params(car, {0: {}, 1: {}, 2: {}}, car_fw, True, False, False)
  cp.carFw = car_fw
  assert ct.can_tracks_radar(cp) is expected
  assert xcp_auto_setup.runtime_unlocked(cp, tmp_path) is expected   # no unlock state file there


def test_no_car_and_other_brands_have_no_patched_radar():
  assert not ct.can_tracks_radar(None) and not ct.can_tracks_radar(make_cp(brand="toyota"))   # the same bit means something else there


class _Pub:
  def __init__(self):
    self.sent = []

  def send(self, topic, dat):
    self.sent.append((topic, dat))


def test_xcpd_publishes_can_tracks_and_sends_nothing(monkeypatch):
  monkeypatch.setattr(xcpd, "unlock_completed", lambda *a: False)
  stop, pub, now, batches = threading.Event(), _Pub(), [T0], [wire([kin()]) for _ in range(10)]
  car_state = [SimpleNamespace(carState=SimpleNamespace(vEgo=20.0, standstill=False))]

  def drain(sock, wait_for_one=False):
    now[0] += 20 * MS
    if not batches:
      stop.set()
      return []
    return batches.pop()

  msg_mod = SimpleNamespace(sub_sock=lambda topic, **k: topic, PubMaster=lambda topics: pub, drain_sock_raw=drain,
                            recv_one_or_none=lambda sock: car_state.pop() if sock == "carState" and car_state else None)
  params = SimpleNamespace(get_bool=lambda k: True, get=lambda k: make_cp().to_bytes() if k == "CarParams" else None)

  def no_sender():
    raise AssertionError("the CAN reader must not open an XCP sender")
  monkeypatch.setattr(xcpd, "XcpTxSender", no_sender)
  xcpd.run_xcpd(params=params, messaging_mod=msg_mod, stop_event=stop, clock_ns=lambda: now[0])
  assert 3 <= len(pub.sent) <= 10 and {t for t, _ in pub.sent} == {"xcpRadar"}
  with log.Event.from_bytes(pub.sent[-1][1]) as event:
    target, = event.xcpRadar.targets
    assert (target.dRelM, target.vRelMps, target.yRelM, target.measured) == pytest.approx((40.0, -2.0, 0.5, True))
    assert event.xcpRadar.vEgo == 20.0
