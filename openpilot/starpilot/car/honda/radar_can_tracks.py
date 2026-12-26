"""Bosch-A radar tracks from normal CAN, for a patched radar (HondaFlags.RADAR_RELAY_FW, from values.RADAR_RELAY_FW_VERSIONS).

The patched radar broadcasts its own track table (the Array B records XCP reads) on the car-side bus. Two frames per track,
big-endian, extended id 0x0FFFttss (tt = frame type, ss = slot 0-39):

  type 0: X s16 1/128 m, Vx s16 1/256 m/s, Y s16 1/128 m, flags u16      each active track every 20 ms x ceil(N/4)
  type 1: Ax s16 1/2048 m/s2, Vy s16 1/256 m/s, u16 (not read), age u8 (saturates at 255), qual u8      every 20 ms x N

Bytes 4-5 of type 1 depend on the radar firmware: some send the record's subflags there, some the object's height. Subflags only feed
fields that are logged and not used for control (inPath), so they stay 0 here.

CanTrackReader is the XCP reader with its transport replaced: the frames fill the same slot records, so matching, publishing
(xcpRadar), logging and every consumer are the XCP path's own code. Nothing is transmitted and no XCP unlock is needed.
"""
from __future__ import annotations

from opendbc.car.honda.values import HondaFlags
from openpilot.starpilot.car.honda.xcp_radar_logger import NUM_SLOTS, XcpRadarLogger, decode_flags

TRACK_BUS = 1
TRACK_ID_BASE = 0x0FFF0000
TYPE_KIN, TYPE_EXTRA = 0, 1

# The radar only sends active tracks: a slot that goes quiet is gone. The slowest type 0 interval is 200 ms (40 tracks).
SLOT_TIMEOUT_NS = 350_000_000
RAW24_NONE = 0x8000
# A slot the radar hands to another object within one timeout: a jump no real object makes between two frames.
REUSE_JUMP_X_RAW = 8 * 128
REUSE_JUMP_Y_RAW = 4 * 128


def can_tracks_radar(cp) -> bool:
  """The connected radar broadcasts its tracks on CAN: a classic Honda Bosch with a patched radar (interface._get_params)."""
  try:
    return bool(cp is not None and cp.brand == "honda" and cp.flags & HondaFlags.RADAR_RELAY_FW)
  except (AttributeError, TypeError):   # not a complete CarParams
    return False


_CAN_FIELDS = None  # (address, src, dat) capnp fields, cached on first frame


def _s16(b: bytes) -> int:
  return int.from_bytes(b, "big", signed=True)


def _u16(b: bytes) -> int:
  return int.from_bytes(b, "big")


def track_frames(can_strs) -> list[tuple[int, int, bytes]]:
  """(slot, type, data) of every received track frame in a batch of raw `can` events; reads only the address of other frames
  (cached capnp fields, as the XCP reader does: this runs on every CAN frame of the car)."""
  global _CAN_FIELDS
  from openpilot.cereal import log
  out: list[tuple[int, int, bytes]] = []
  for raw in can_strs:
    with log.Event.from_bytes(raw, traversal_limit_in_words=2**64 - 1) as event:
      frames = event.can
      if _CAN_FIELDS is None and len(frames) > 0:
        fields = frames[0].schema.fields
        _CAN_FIELDS = (fields["address"], fields["src"], fields["dat"])
      if _CAN_FIELDS is None:
        continue
      addr_f, src_f, dat_f = _CAN_FIELDS
      for frame in frames:
        addr = frame._get_by_field(addr_f)
        if addr >> 16 != TRACK_ID_BASE >> 16 or frame._get_by_field(src_f) != TRACK_BUS:
          continue
        slot, typ = addr & 0xFF, (addr >> 8) & 0xFF
        if slot < NUM_SLOTS and typ in (TYPE_KIN, TYPE_EXTRA):
          dat = bytes(frame._get_by_field(dat_f))
          if len(dat) == 8:
            out.append((slot, typ, dat))
  return out


class CanTrackReader(XcpRadarLogger):
  def __init__(self, CP, *, params=None, pm=None, radar_topic=None, shm_path=None, assist_shm_path=None) -> None:
    # no sender: this reader never transmits. The base class enables itself only for a mapped XCP layout; here the firmware decides.
    super().__init__(CP, sender=None, params=params, pm=pm, radar_topic=radar_topic, use_io_thread=False,
                     sender_lock_path=None, shm_path=shm_path, assist_shm_path=assist_shm_path)
    self.enabled = can_tracks_radar(CP) and not bool(CP.passive)
    self.state = "READY" if self.enabled else "DISABLED"

  def step_io(self, can_strs, now_ns, *, v_ego=None, radar_data=None) -> bool:
    if not self.enabled:
      return False
    frames = track_frames(can_strs) if can_strs else []
    with self._lock:
      if v_ego is not None:
        self.last_v_ego = float(v_ego)
      for slot, typ, dat in frames:
        self._handle_track_locked(slot, typ, dat, now_ns)
      for slot in [s for s, r in self.active_slots.items() if now_ns - r["kin_updated_ns"] > SLOT_TIMEOUT_NS]:
        self._reset_slot_locked(slot)
    if radar_data is not None:
      self.observe_radar_tracks(radar_data, now_ns)
    self._maybe_log_20hz(now_ns)
    if frames:
      self._maybe_publish_assist_shm(now_ns)
    return False

  def _handle_track_locked(self, slot: int, typ: int, dat: bytes, now_ns: int) -> None:
    rec = self.slot_cache[slot]
    if typ == TYPE_EXTRA:
      if slot not in self.active_slots:   # its type 0 decides whether the slot is live
        return
      age = dat[6]
      if age < rec["age"] and rec["age_updated_ns"] > 0:   # the radar restarted the slot
        self._new_track_locked(rec)
      rec["Ax_raw"], rec["Vy_raw"] = _s16(dat[0:2]), _s16(dat[2:4])
      rec["age"] = rec["prev_age"] = age
      rec["qual"] = dat[7]
      rec["age_updated_ns"] = rec["qual_updated_ns"] = rec["updated_ns"] = now_ns
      return

    x, vx, y, flags = _s16(dat[0:2]), _s16(dat[2:4]), _s16(dat[4:6]), _u16(dat[6:8])
    if not flags & 0x2000:
      if slot in self.active_slots:
        self._reset_slot_locked(slot)
      return
    if slot in self.active_slots:
      born = decode_flags(flags, 0, 0)["stage"] == "birth" and decode_flags(rec["flags"], 0, 0)["stage"] in ("measured", "coasting")
      x_pred = rec["X_raw"] + rec["Vx_raw"] / 2 * (now_ns - rec["kin_updated_ns"]) / 1e9   # 1/128 m, from Vx in 1/256 m/s
      if born or abs(x - x_pred) > REUSE_JUMP_X_RAW or abs(y - rec["Y_raw"]) > REUSE_JUMP_Y_RAW:
        self._reset_slot_locked(slot)
        rec = self.slot_cache[slot]
    if slot not in self.active_slots:
      rec["radar_track_id"] = self._alloc_track_id_locked()
      rec["raw24"] = RAW24_NONE
      self.active_slots[slot] = rec
    changed = rec["kin_changed_ns"] == 0 or x != rec["X_raw"] or vx != rec["Vx_raw"]
    if changed:
      rec["kin_changed_ns"] = now_ns
      rec["kin_value_changes"] += 1
    rec["X_raw"], rec["Vx_raw"], rec["Y_raw"], rec["flags"] = x, vx, y, flags
    rec["kin_updated_ns"] = rec["lat_updated_ns"] = rec["flags_updated_ns"] = rec["updated_ns"] = now_ns
    if changed and self._assist_fast_publish_enabled and (
      slot == self._op_lead_slot or slot in self._select_priority_slots_locked()[:1]):
      self._assist_shm_dirty = True

  def _new_track_locked(self, rec: dict) -> None:
    rec["radar_track_id"] = self._alloc_track_id_locked()
    rec["kin_changed_ns"] = 0
    rec["kin_value_changes"] = 0
