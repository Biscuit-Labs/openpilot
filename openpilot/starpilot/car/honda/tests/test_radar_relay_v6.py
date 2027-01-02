"""The v6 link to the patched radar (opendbc car/honda/radar_relay.py): two alternating 0x0E4 halves, checked against an
independent copy of the radar's decode, and the car side around it (protocol choice, own gas, limits, status frame, settings)."""
import itertools
from types import SimpleNamespace

import pytest

from opendbc.can import CANPacker
from opendbc.car import Bus, structs
from opendbc.car.can_definitions import CanData
from opendbc.car.honda import bosch_gas_alpha, radar_relay as rr
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.stock_aol import qualified
from opendbc.car.honda.values import CAR, DBC, HondaFlags
from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.selfdrive.car.car_events import CarEvents
from openpilot.starpilot.car import card_hooks
from openpilot.starpilot.car.honda.events import event_rules
from openpilot.starpilot.car.honda.radar_relay_settings import prepare
from openpilot.starpilot.car.honda.tests.test_radar_relay_param import PLUS_RADAR, vehicle

STATUS_ADDR = 0x0FFF0200
PID, STOPPING = structs.CarControl.Actuators.LongControlState.pid, structs.CarControl.Actuators.LongControlState.stopping


class Radar:
  """The radar's side, from the frame table alone: receive check, two halves with an age each, brake and own-gas rules."""
  def __init__(self):
    self.half, self.age, self.newest, self.counter, self.kind = [b"", b""], [99, 99], 0, None, 0

  def receive(self, dat):
    nibbles = sum((x & 0xF) + (x >> 4) for x in dat[:4]) + (dat[4] >> 4) + 0xE + 0x4
    if len(dat) != 5 or (8 - nibbles) & 0xF != dat[4] & 0xF or (dat[4] >> 4) & 3 == self.counter:
      return
    self.counter = (dat[4] >> 4) & 3
    if not dat[2] & 0x10:
      self.kind = 0
    elif dat[4] >> 6 == 3:
      phase = self.counter & 1
      self.kind, self.half[phase], self.age[phase], self.newest = 6, dat[:4], 0, phase
    else:
      self.kind, self.half[0], self.age[0], self.newest = 5, dat[:4], 0, 0

  def cycle(self):
    """The 20 ms cycle. None = no request taken from openpilot."""
    self.age = [min(a + 1, 99) for a in self.age]
    if self.kind != 6 or max(self.age) > 4:
      return None
    a, b = self.half
    w = self.half[self.newest]
    q, fine = ((x + half) % (2 * half) - half for x, half in ((w[3] & 0x7F, 64), (w[1] >> 4, 8)))
    v = max(-448, min(448, 16 * q + fine))
    brake = v < 0 and (bool(a[1] & 4) or v <= -128)
    gas = -30000 if b[0] & 0x80 else (b[0] & 0x7F) << 4 | b[1] & 0xF
    own = bool(a[1] & 8)
    if own and (brake or max(self.age) > 2):
      gas = -30000
    return SimpleNamespace(v=v, field=(25 * v + 16) >> 5, active=bool(w[2] & 0x20), hold=bool(w[3] & 0x80), brake=brake, release=bool(a[1] & 2),
                           enabled=bool(a[1] & 1), set_speed=a[0], own=own, gas=gas, steer=w[2] & 0xCF)


def pack(counter, accel=0.0, active=True, enabled=True, hold=False, release=True, brake=False, gas=-30000, gas_mode=False, set_speed=0):
  return rr.pack_e4_v6(counter, accel, active, enabled, hold, release, brake, gas, gas_mode, set_speed)


def decode(**kwargs):
  radar = Radar()
  for counter in (0, 1):
    radar.receive(pack(counter, **kwargs))
  return radar.cycle()


# *** frames ***

def test_every_request_arrives_exactly():
  for v in range(-448, 449):
    q, fine = rr.encode_v6(v / 128)
    assert -28 <= q <= 28 and -8 <= fine <= 7
    for counter in range(4):
      radar = Radar()
      radar.receive(pack(1 - (counter & 1), accel=v / 128))
      radar.receive(pack(counter, accel=v / 128))   # the newest half carries the request
      assert radar.cycle().v == v
  assert decode(accel=5.0).v == 448 and decode(accel=-5.0).v == -448
  # what the car reads: within a count of 0.01 m/s^2 of openpilot's own 0x1DF
  assert max(abs(decode(accel=c / 100).field - c) for c in range(-350, 351)) <= 1


def test_every_gas_arrives_exactly():
  for gas in range(2001):
    assert decode(accel=0.5, gas=gas, gas_mode=True).gas == gas
  assert decode(accel=0.5, gas=2001, gas_mode=True).gas == decode(accel=0.5, gas=9999, gas_mode=True).gas == 2000


def test_flags_and_rules():
  flags = ("active", "enabled", "hold", "release", "brake", "gas_mode")
  for values in itertools.product((False, True), repeat=len(flags)):
    k = dict(zip(flags, values, strict=True))
    for v, gas, set_speed in itertools.product((-448, -128, -127, -1, 0, 1, 448), (-30000, 0, 500), (0, 7, 8, 160, 161, 255)):
      for counter in range(4):
        dat = pack(counter, accel=v / 128, gas=gas, set_speed=set_speed, **k)
        assert dat[2] == (0x30 if k["active"] else 0x10)   # never a steering bit
        assert dat[4] >> 4 == 0xC | counter and dat[4] & 0xF == rr.honda_checksum(0xE4, dat)
        if not counter & 1:   # the brake bit itself, which the panda checks, not only what the radar makes of it
          assert bool(dat[1] & 4) == (k["active"] and (v <= -128 or k["brake"] and v <= 0))
      d = decode(accel=v / 128, gas=gas, set_speed=set_speed, **k)
      assert (d.active, d.enabled, d.v) == (k["active"], k["enabled"], v if k["active"] else 0)
      assert d.brake == (k["active"] and v < 0 and (k["brake"] or v <= -128))
      assert d.hold == (k["active"] and k["hold"] and v < 0)
      assert d.release == (k["active"] and k["release"] and not d.hold)
      drive = k["active"] and k["gas_mode"] and v > -128 and not (k["brake"] and v <= 0)
      assert d.gas == (gas if drive else -30000)
      assert d.set_speed == (set_speed if k["enabled"] and set_speed in (8, 160) else 0)


def test_link_starts_with_half_a_and_keeps_the_halves_together():
  steer = [rr.pack_e4_side_channel(bytes((0x12, 0x34, 0x4C, 0, c << 4)), 0, False, False, False) for c in range(4)]

  def acc(gas, b4):
    return [(0x1DF, gas.to_bytes(2, "big", signed=True) + bytes((0, 0, b4, 0, 0, 0)), 1)]

  link = rr.LinkV6()
  link.update(acc(500, 0x10), 1.0, True, True, 64)
  assert link.pack(steer[3], True) is None               # not yet: v5 frames until the first half A
  a, b = link.pack(steer[0], True), link.pack(steer[1], True)
  assert a == pack(0, 1.0, gas=500, gas_mode=True, set_speed=64) and b == pack(1, 1.0, gas=500, gas_mode=True)
  link.update(acc(-30000, 0x04 | 0x10), -0.5, True, True, 64)   # new values between the halves wait for the next half A
  assert link.pack(steer[3], True) == pack(3, 1.0, gas=500, gas_mode=True)
  assert link.pack(steer[0], True) == pack(0, -0.5, brake=True, gas_mode=True, set_speed=64)
  assert link.pack(steer[1], False) == pack(1, active=False, gas_mode=True)   # not active any more: at once
  link.update(acc(-30000, 0x00), 0.0, True, True, 64)
  assert link.pack(steer[2], True) == pack(2, active=False, gas_mode=True, set_speed=64)   # and only a new tick turns it on again


# *** car controller ***

@pytest.fixture(autouse=True)
def isolated_gas_alpha(tmp_path, monkeypatch):
  monkeypatch.setenv(bosch_gas_alpha.PATH_ENV, str(tmp_path / "alpha.json"))


def relay_cp(tmp_path, relay=True, own_gas=False, v5_frames=False, car=CAR.HONDA_ACCORD, radar_fw=PLUS_RADAR):
  params = Params(str(tmp_path / f"p{relay}{own_gas}{v5_frames}"))
  for key, value in (("RadarRelay", relay), ("RadarRelayOwnGas", own_gas), ("RadarRelayV5Frames", v5_frames)):
    params.put_bool(key, value, block=True)
  cp = vehicle(car, radar_fw)
  cp.carVin = ""
  return prepare(cp, params)


class Drive:
  def __init__(self, cp, proto=5):
    self.ci = CarInterface(cp)
    self.ci.update([])
    self.ci.CS.radar_proto = proto
    self.frame = 0

  def step(self, accel, state=PID, v_ego=15.0, a_ego=0.0, active=True, set_mph=40, enabled=None):
    self.ci.CS.out = structs.CarState(vEgo=v_ego, vEgoRaw=v_ego, aEgo=a_ego, canValid=True)
    cc = structs.CarControl(enabled=active if enabled is None else enabled, longActive=active, orientationNED=[0.0, 0.0, 0.0])
    cc.actuators.accel, cc.actuators.longControlState = accel, state
    cc.hudControl.speedVisible, cc.hudControl.setSpeed = active, set_mph * 0.44704
    frames = self.ci.apply(cc.as_reader(), self.frame * 10_000_000)[1]
    self.frame += 1
    return frames

  @property
  def learned(self):
    long = self.ci.CC.bosch_longitudinal
    return long.bosch_gas_factor, long.bosch_wind_factor, long.gas_alpha, long.launch_learner.gain


def script():
  """A drive with a stop, a launch, gas, coasting and braking; the car lags the request, so the learners have work."""
  for state, v_ego, start, end, n in ((PID, 20.0, 0.0, 1.2, 200), (PID, 20.0, 1.2, -0.3, 200), (PID, 15.0, -0.3, -2.5, 200), (PID, 5.0, -2.5, -0.5, 100),
                                      (STOPPING, 0.0, -0.5, -1.0, 100), (PID, 0.1, -0.2, 1.8, 100), (PID, 6.0, 1.8, 0.3, 300), (PID, 25.0, -0.15, 0.1, 200)):
    for i in range(n):
      accel = start + (end - start) * i / n
      yield {"accel": accel, "state": state, "v_ego": v_ego, "a_ego": 0.7 * accel}


@pytest.mark.parametrize("proto", (5, 6))
@pytest.mark.parametrize(("car", "radar_fw"), ((CAR.HONDA_CIVIC_BOSCH, b"36802+TBA+A160\x00\x00"), (CAR.HONDA_ACCORD, b"36802+TVA+A160\x00\x00")))
def test_every_patched_radar_gets_the_same_link(tmp_path, car, radar_fw, proto):
  new = {"car": car, "radar_fw": radar_fw}
  assert not relay_cp(tmp_path, relay=False, **new).flags & HondaFlags.RADAR_RELAY
  cars = [relay_cp(tmp_path, **kwargs) for kwargs in ({}, new)]
  assert all(cp.flags & HondaFlags.RADAR_RELAY and cp.safetyConfigs[-1].safetyParam & 576 == 576 for cp in cars)
  accord, other = (Drive(cp, proto) for cp in cars)
  requests = 0
  for step in script():
    links = [[(addr, dat, bus) for addr, dat, bus in d.step(**step) if addr == 0x0E4 and bus == 0 or addr in rr.RADAR_OWNED_ADDRS]
             for d in (accord, other)]
    assert links[0] == links[1] and all(addr == 0x0E4 for addr, _, _ in links[1])
    requests += len(links[1])
  assert requests == 1400


def test_own_gas_is_what_direct_control_sends(tmp_path):
  direct, relay = Drive(relay_cp(tmp_path, relay=False)), Drive(relay_cp(tmp_path, own_gas=True), proto=6)
  radar, seen = Radar(), {"gas": 0, "brake": 0, "hold": 0}
  for step in script():
    acc = next((dat for addr, dat, _ in direct.step(**step) if addr == 0x1DF), None)
    frames = relay.step(**step)
    assert not {addr for addr, *_ in frames} & {0x1DF, 0x1EF, 0x30C, 0x39F}
    radar.receive(next(dat for addr, dat, bus in frames if addr == 0xE4 and bus == 0))
    if relay.frame % 2:
      assert acc is not None
      expected = (int.from_bytes(acc[:2], "big", signed=True), acc[4])
      continue
    got, (gas, b4) = radar.cycle(), expected   # both halves of this tick are in
    assert got.own and got.set_speed == 64 and got.enabled and got.active
    if got.v > -128:
      assert got.gas == gas and got.brake == bool(b4 & 4 and got.v < 0)
      seen["gas"] += gas > 0
    else:
      assert got.brake and got.gas == -30000
    seen["brake"] += got.brake
    assert got.hold == bool(b4 & 8 and got.v < 0)
    seen["hold"] += got.hold
  assert min(seen.values()) > 20
  assert relay.learned == direct.learned != (1.0, 1.0, 0.0, 1.0)


@pytest.mark.parametrize("proto,own_gas", ((5, False), (5, True), (6, False)))
def test_the_radars_gas_teaches_openpilot_nothing(tmp_path, proto, own_gas):
  drive = Drive(relay_cp(tmp_path, own_gas=own_gas), proto)   # own gas needs a v6 radar
  before = drive.learned
  for step in script():
    drive.step(**step)
  assert drive.learned == before


def test_the_radar_is_told_who_makes_the_gas_and_who_drives(tmp_path):
  for own_gas in (False, True):
    drive, radar = Drive(relay_cp(tmp_path, own_gas=own_gas), proto=6), Radar()
    # driving, the driver on the gas (enabled, not active), off
    for active, enabled in ((True, True), (False, True), (False, False)):
      for _ in range(4):
        radar.receive(next(dat for addr, dat, bus in drive.step(0.8, active=active, enabled=enabled) if addr == 0xE4 and bus == 0))
      got = radar.cycle()
      assert (got.active, got.enabled, got.own) == (active, enabled, own_gas)
      assert (got.gas > 0) == (own_gas and active)


def test_acceleration_limit(tmp_path):
  for proto, expected in ((5, 2.0), (6, 3.5)):
    drive = Drive(relay_cp(tmp_path), proto)
    for _ in range(4):
      frames = drive.step(3.5)
    assert drive.ci.CC.accel == expected
  assert [f[1][3] for f in frames if f[0] == 0xE4 and f[2] == 0] == [28]


def test_v5_link_sends_v5_frames(tmp_path):
  drive = Drive(relay_cp(tmp_path))
  for step in script():
    frames = {(addr, bus): dat for addr, dat, bus in drive.step(**step)}
    own, radar = frames[(0xE4, 1)], frames[(0xE4, 0)]
    standstill = drive.ci.CC.stopping_counter > 0
    assert radar == rr.pack_e4_side_channel(own, drive.ci.CC.accel, True, standstill, True) and not radar[4] & 0xC0


# *** status frame, settings ***

class Status:
  def __init__(self, cp):
    self.ci, self.now = CarInterface(cp), 0
    self.packer, self.bus = CANPacker(DBC[cp.carFingerprint][Bus.pt]), self.ci.can_parsers[Bus.pt].bus
    self.tick()

  def tick(self, version=None, n=1, dash=None, flags=0):
    for i in range(n):
      self.now += 10_000_000
      frames = [] if version is None or i % 20 else [CanData(STATUS_ADDR, bytes((version, 1, flags, 0x60, 1, 0, 0, 0)), self.bus)]
      if dash is not None:
        frames.append(CanData(*self.packer.make_can_msg("ACC_HUD", self.bus, {"CRUISE_SPEED": dash})))
      self.out = self.ci.update([(self.now, frames)])
    return self.ci.CS.radar_proto, self.out.carFaultedNonCritical


def test_status_frame_picks_the_protocol_for_the_drive(tmp_path):
  s = Status(relay_cp(tmp_path))
  assert s.tick(n=3000) == (5, False)                 # an older patched radar never sends it: no fault either
  assert s.tick(version=7) == (5, False)              # not the version this build knows
  assert s.tick(version=6) == (6, False)              # late: from here on
  assert s.tick(version=6, n=1000) == (6, False)
  assert s.tick(n=30) == (6, False)                   # 200 ms period, 0.5 s allowed
  assert s.tick(n=30) == (6, True)
  assert s.tick(version=6, n=500) == (6, True)        # back: a restarted radar takes no request for 5 s, so not yet
  assert s.tick(version=6, n=200) == (6, False)
  assert s.tick(n=2000) == (6, True)                  # never back to v5 frames


def test_no_request_taken_yet(tmp_path):
  s = Status(relay_cp(tmp_path))
  # a normal start: not ready until the flag clears, then at once ready
  assert s.tick(version=6, n=400, flags=0x80) == (6, True)
  assert s.tick(version=6, flags=0x7F) == (6, False)
  assert s.tick(version=6, n=400, flags=0x7F) == (6, False)
  # the flag comes back: the radar restarted without a gap in the status frame. Long enough for the soft disable to finish
  assert s.tick(version=6, flags=0x80) == (6, True)
  assert s.tick(version=6, n=500) == (6, True)
  assert s.tick(version=6, n=120) == (6, False)
  # the same after a gap
  assert s.tick(n=100) == (6, True) and s.tick(version=6, n=700, flags=0x80) == (6, True)
  assert s.tick(version=6, n=500) == (6, True) and s.tick(version=6, n=120) == (6, False)


def test_not_ready_shows_nothing_until_someone_engages(tmp_path):
  from openpilot.selfdrive.selfdrived.events import ET, Events
  from openpilot.selfdrive.selfdrived.state import StateMachine
  names, rules = log.OnroadEvent.EventName, event_rules(relay_cp(tmp_path))

  def step(machine, *present):
    events = Events(rules)
    for name in present:
      events.add(name)
    enabled, active = machine.update(events)
    texts = [a.alert_text_2 for a in events.create_alerts(machine.current_alert_types, [None, None, None, False, machine.soft_disable_timer, None])]
    return enabled, active, texts

  off, on = StateMachine(), StateMachine()
  assert step(off, names.radarTempUnavailable) == (False, False, [])
  assert step(off, names.radarTempUnavailable, names.buttonEnable) == (False, False, ["Radar Not Ready: Wait a Few Seconds"])
  assert step(on, names.buttonEnable)[:2] == (True, True)
  assert step(on, names.radarTempUnavailable) == (True, True, ["Radar Stopped Responding: Use the Pedals"])
  for _ in range(400):   # the 6 s hold outlasts the soft disable
    enabled = step(on, names.radarTempUnavailable)[0]
  assert not enabled
  assert ET.PERMANENT not in rules[names.radarTempUnavailable]


def test_v5_frames_switch_ignores_the_status_frame(tmp_path):
  s = Status(relay_cp(tmp_path, v5_frames=True))
  assert s.tick(version=6, n=100, dash=56) == (5, False) and round(s.out.cruiseState.speed * 3.6) == 56
  assert s.tick(n=500) == (5, False)


def test_status_frame_never_decides_can_valid(tmp_path):
  s = Status(relay_cp(tmp_path))
  parser = s.ci.can_parsers[Bus.pt]
  s.tick(version=6)
  assert parser.message_states[STATUS_ADDR].ignore_alive
  assert STATUS_ADDR not in Status(relay_cp(tmp_path, relay=False)).ci.can_parsers[Bus.pt].message_states


def test_set_speed_source(tmp_path):
  # v5: cruise.py follows the dash. v6: the dash shows openpilot's, so nothing is read back and the buttons count here
  s = Status(relay_cp(tmp_path))
  helper = SimpleNamespace(radar_set_speed=True)
  card = SimpleNamespace(CI=s.ci, v_cruise_helper=helper)
  s.tick(dash=56)
  card_hooks.car_state(card, s.out)
  assert round(s.out.cruiseState.speed * 3.6) == 56 and helper.radar_set_speed
  s.tick(version=6, dash=56)
  card_hooks.car_state(card, s.out)
  assert s.out.cruiseState.speed == 0 and not helper.radar_set_speed


def test_a_silent_radar_soft_disables_with_an_alert(tmp_path):
  name = log.OnroadEvent.EventName.radarTempUnavailable
  for relay, fault in itertools.product((True, False), repeat=2):
    cp = relay_cp(tmp_path, relay=relay)
    state = structs.CarState(canValid=True, carFaultedNonCritical=fault)
    state.cruiseState.available = True
    events = {e.name.raw: e for e in CarEvents(cp).update(state, state, structs.CarControl()).to_msg()}
    assert (int(name) in events) == (relay and fault)
    if relay and fault:
      assert events[int(name)].softDisable and events[int(name)].noEntry and not events[int(name)].immediateDisable
  from openpilot.selfdrive.selfdrived.events import ET
  rules = event_rules(relay_cp(tmp_path))[name]
  assert rules[ET.SOFT_DISABLE](None, None, None, False, 300, None).alert_text_2 == "Radar Stopped Responding: Use the Pedals"
  assert name not in event_rules(relay_cp(tmp_path, relay=False))


def test_settings_are_read_with_the_relay_only(tmp_path):
  both = HondaFlags.RADAR_OWN_GAS | HondaFlags.RADAR_RELAY_V5
  assert not relay_cp(tmp_path).flags & both
  assert relay_cp(tmp_path, own_gas=True).flags & both == HondaFlags.RADAR_OWN_GAS
  assert relay_cp(tmp_path, v5_frames=True).flags & both == HondaFlags.RADAR_RELAY_V5
  assert not relay_cp(tmp_path, relay=False, own_gas=True, v5_frames=True).flags & both


def test_the_control_loop_reads_none_of_the_relays_settings(tmp_path, monkeypatch):
  from openpilot.starpilot.controller_extensions import configure_controller
  cp = relay_cp(tmp_path, own_gas=True)
  drive = Drive(cp, proto=6)
  configure_controller(drive.ci, Params(str(tmp_path / "pTrueTrueFalse")))
  card = SimpleNamespace(CI=drive.ci, v_cruise_helper=SimpleNamespace(radar_set_speed=True))

  def checked(read):
    def wrapper(self, key, *args, **kwargs):
      assert not str(key).startswith("RadarRelay"), "the relay's settings are read at car start only"
      return read(self, key, *args, **kwargs)
    return wrapper
  for name in ("get", "get_bool"):
    monkeypatch.setattr(Params, name, checked(getattr(Params, name)))
  for i, step in enumerate(script()):
    status = [CanData(STATUS_ADDR, bytes((6, 1, 0, 0x60, 1, 0, 0, 0)), 1)] if i % 20 == 0 else []
    card_hooks.car_state(card, drive.ci.update([((i + 1) * 10_000_000, status)]))
    drive.step(**step)


def test_always_on_lateral_keeps_working_with_every_choice(tmp_path):
  from openpilot.starpilot.car.honda.aol import policy_for
  for own_gas, v5_frames in itertools.product((True, False), repeat=2):
    cp = relay_cp(tmp_path, own_gas=own_gas, v5_frames=v5_frames)
    cp.fingerprintSource = structs.CarParams.FingerprintSource.fw
    cp.transmissionType = structs.CarParams.TransmissionType.automatic
    policy = policy_for(cp)
    cp.safetyConfigs[-1].safetyParam |= policy.safety_param_addition
    cp.alternativeExperience |= policy.alternative_experience_addition
    assert qualified(cp, marked_only=True)
