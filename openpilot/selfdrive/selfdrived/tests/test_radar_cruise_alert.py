"""Patched v6 Honda radar: the alert for a radar cruise that is not in openpilot's state, through selfdrived's own alert code."""
from copy import copy
from unittest.mock import MagicMock

import pytest

from opendbc.can import CANPacker
from opendbc.car.honda.hondacan import CanBus
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.radar_relay import V6_GUARD
from opendbc.car import Bus
from opendbc.car.honda.values import CAR, DBC, HondaFlags
from openpilot.cereal import log, messaging
from openpilot.selfdrive.selfdrived.events import ET, EVENT_NAME, EVENTS, Alert, AlertSize, AlertStatus, AudibleAlert, Priority, VisualAlert
from openpilot.selfdrive.selfdrived.tests.test_force_stop_alert import fixture
from openpilot.starpilot.car.honda import radar_cruise_alert

RELAY = HondaFlags.BOSCH | HondaFlags.RADAR_RELAY_FW | HondaFlags.RADAR_RELAY
OFF_TEXT = ("Radar Cruise Is Off", "Be Ready to Brake. Press + Again")
ON_TEXT = ("Radar Cruise Still On", "Main Switch Off and On to Clear It")
PACKER = CANPacker(DBC[CAR.HONDA_ACCORD][Bus.pt])
RUNNING = (8, 9, 0xA, 0xB, 0xC, 0xD)


def status(state, version=6, flags=0, bus=1, build=90):
  address, dat, _ = PACKER.make_can_msg('RADAR_RELAY_STATUS', bus, {'VERSION': version, 'BUILD': build, 'FLAGS': flags, 'KIND': 6, 'CRUISE_STATE': state})
  event = messaging.new_message('can', 3)
  # The address of the frame also turns up as data of another one, and the frame itself on the wrong bus.
  event.can[0] = log.CanData(address=0x1A4, dat=address.to_bytes(4, 'little') * 2, src=1)
  event.can[1] = log.CanData(address=address, dat=bytes(8), src=2)
  event.can[2] = log.CanData(address=address, dat=dat, src=bus)
  return event.to_bytes()


OTHER = messaging.new_message('can', 0).to_bytes()


class Drive:
  """100 Hz selfdrived alert cycles with a status frame every 200 ms."""
  def __init__(self, monkeypatch, flags=RELAY, brand='honda', olc=True, passive=False):
    self.sd, self.cs = fixture()
    self.sd.active, self.sd.aol_replay, self.sd.aol_last_intent = True, False, None
    self.sd.lane_status_session = self.sd.lane_status_sequence = 0
    self.sd.force_stop_hold_alert.active = lambda *a, **k: False
    self.queue, self.logged, self.tick = [], [], 0
    CP = self.sd.CP
    CP.brand, CP.carFingerprint, CP.flags, CP.openpilotLongitudinalControl = brand, CAR.HONDA_ACCORD, int(flags), olc
    CP.safetyConfigs, CP.passive = [{}], passive
    monkeypatch.setattr(messaging, 'sub_sock', lambda service, conflate: (service, conflate))
    monkeypatch.setattr(messaging, 'drain_sock_raw', self.drain)
    monkeypatch.setattr(radar_cruise_alert.cloudlog, 'event', lambda name, **kw: self.logged.append((name, kw)))
    self.sd.radar_cruise_alert = radar_cruise_alert.create(CP)

  def drain(self, sock):
    assert sock == ('can', False)
    queue, self.queue = self.queue, []
    return queue

  def run(self, seconds, state=None, enabled=True, extra=(), standstill=True, v_ego=None, **kw):
    """[(alert, sound)] of every cycle. state None: no status frame. v_ego None: 0 or 15 m/s as standstill says."""
    shown = []
    for _ in range(round(seconds * 100)):
      self.queue = [OTHER] + ([status(state, **kw)] if state is not None and self.tick % 20 == 0 else [])
      self.tick += 1
      self.sd.sm.frame += 1
      self.sd.enabled, self.cs.standstill = enabled, standstill
      self.cs.vEgo = (0. if standstill else 15.) if v_ego is None else v_ego
      self.sd.events.clear()
      self.sd.events.create_alerts = lambda *a, **k: list(extra)
      self.sd.update_alerts(self.cs)
      assert not self.sd.events.names   # never an event: it cannot end or block anything
      alert = self.sd.AM.current_alert
      shown.append(((alert.alert_text_1, alert.alert_text_2), alert.audible_alert))
    return shown


@pytest.fixture
def drive(monkeypatch):
  return Drive(monkeypatch)


def texts(shown):
  return [text for text, _ in shown]


def sounds(shown):
  """(start, length) of each sound in seconds."""
  out, start = [], None
  for i, (_, sound) in enumerate([*shown, (None, AudibleAlert.none)]):
    if sound != AudibleAlert.none and start is None:
      start = i
    elif sound == AudibleAlert.none and start is not None:
      out.append((start / 100, (i - start) / 100))
      start = None
  return out


@pytest.mark.parametrize('state', range(16))
def test_only_a_running_state_is_silent(drive, state):
  shown = texts(drive.run(3., state))
  if state in RUNNING:
    assert set(shown) == {('', '')}
  else:
    assert shown == [('', '')] * 100 + [OFF_TEXT] * 200   # after 1.0 s, then for as long as it lasts


def test_presentation(drive):
  drive.run(2., 4)
  alert = drive.sd.AM.current_alert
  assert (alert.alert_status, alert.alert_size, alert.priority) == (AlertStatus.userPrompt, AlertSize.mid, Priority.LOWER)
  assert alert.visual_alert == VisualAlert.none   # would go out on CAN
  assert alert.alert_type == 'radarCruise/refused'


def test_alert_lights_a_dark_screen(monkeypatch):
  ui_state = pytest.importorskip('openpilot.selfdrive.ui.ui_state')
  drive = Drive(monkeypatch)
  drive.run(2., 4)
  alert = drive.sd.AM.current_alert
  assert alert.alert_status == AlertStatus.userPrompt and not alert.alert_type.startswith(ui_state.QUIET_PROMPTS)


def test_normal_engagements_are_silent(drive):
  for _ in range(20):   # the radar follows an engagement after 0.2 s, its status frame up to 0.2 s later
    assert set(texts(drive.run(2., 4, enabled=False) + drive.run(.4, 4) + drive.run(2., 0xA))) == {('', '')}
  assert drive.logged == []


@pytest.mark.parametrize('state', range(16))
def test_radar_cruise_left_on(drive, state):
  drive.run(5., 0xA)
  shown = drive.run(60., state, enabled=False)
  if state not in RUNNING:
    assert set(texts(shown)) == {('', '')}
    return
  assert texts(shown) == [('', '')] * 100 + [ON_TEXT] * 5900
  assert sounds(shown) == [(1., 1.5)]   # once: nothing has to be done at once, and it can last for minutes
  assert set(texts(drive.run(5., 0xA))) == {('', '')}   # openpilot on again
  assert [(kw['kind'], kw['phase'], kw['state'], kw['duration']) for _, kw in drive.logged] == [
    ('leftover', 'alert', state, 1.01), ('leftover', 'end', 0xA, 60.)]


def boom(*args, **kwargs):
  raise RuntimeError('planted')


class Broken:
  """Every use fails, an attribute as well as an entry."""
  __getattr__ = __getitem__ = boom


def other_alert():
  other = Alert("OTHER", "", AlertStatus.normal, AlertSize.small, Priority.LOW, VisualAlert.none, AudibleAlert.none, 0.)
  other.alert_type, other.event_type = 'other/warning', 'warning'
  return other


BREAK = {
  'socket': lambda drive, m, patch: patch.setattr(messaging, 'drain_sock_raw', boom),
  'capnp': lambda drive, m, patch: patch.setattr(messaging, 'log_from_bytes', boom),
  'damaged message': lambda drive, m, patch: patch.setattr(messaging, 'drain_sock_raw', lambda sock: [m.address_bytes + b'x' * 13]),
  'parser': lambda drive, m, patch: patch.setattr(m, 'parser', Broken()),
  'status values': lambda drive, m, patch: patch.setattr(m, '_mismatch', boom),
  'log': lambda drive, m, patch: patch.setattr(radar_cruise_alert.cloudlog, 'event', boom),
  'alert': lambda drive, m, patch: patch.setitem(radar_cruise_alert.ALERTS, 'refused', ("only one text",)),
  'shown': lambda drive, m, patch: patch.setattr(m, '_shown', boom),
}


@pytest.mark.parametrize('up', (False, True), ids=('before the alert', 'during the alert'))
@pytest.mark.parametrize('step', BREAK)
def test_an_error_switches_only_this_alert_off(monkeypatch, step, up):
  failures = []
  monkeypatch.setattr(radar_cruise_alert.cloudlog, 'exception', failures.append)
  drive = Drive(monkeypatch)
  drive.run(2. if up else .5, 4, extra=[other_alert()])
  machine = getattr(drive.sd, 'state_machine', None)
  BREAK[step](drive, drive.sd.radar_cruise_alert, monkeypatch)
  shown = drive.run(3., 0xA if step == 'log' and up else 4, extra=[other_alert()])   # run() also checks that no event was added
  assert failures == [radar_cruise_alert.FAILED]   # logged once
  # gone within one status period, and from then on exactly what a car without the monitor shows
  drive.sd.radar_cruise_alert = None
  reference = drive.run(1., 4, extra=[other_alert()])
  assert texts(shown)[122:] == [("OTHER", "")] * 178 and shown[-100:] == reference
  assert drive.sd.enabled is True and getattr(drive.sd, 'state_machine', None) is machine


def test_an_error_at_the_start_leaves_the_car_without_the_alert(monkeypatch):
  failures = []
  drive = Drive(monkeypatch)
  monkeypatch.setattr(radar_cruise_alert.cloudlog, 'exception', failures.append)
  monkeypatch.setattr(messaging, 'sub_sock', boom)
  assert radar_cruise_alert.create(drive.sd.CP) is None and failures == [radar_cruise_alert.FAILED]


def test_a_full_queue_costs_one_decode(drive, monkeypatch):
  drive.run(.5, 0xA)
  decoded, decode = [], messaging.log_from_bytes
  monkeypatch.setattr(messaging, 'log_from_bytes', lambda dat: decoded.append(dat) or decode(dat))
  monkeypatch.setattr(messaging, 'drain_sock_raw', lambda sock: ([OTHER] * 19 + [status(0xA)]) * 200 + [status(4)] + [OTHER] * 5)
  drive.sd.radar_cruise_alert.update(True, 15.)
  assert len(decoded) == 1 and drive.sd.radar_cruise_alert.state == 4   # the newest frame


def test_long_gas_override_is_silent(drive):
  assert set(texts(drive.run(1., 0xA) + drive.run(120., 8) + drive.run(1., 0xA))) == {('', '')}


def test_brake_held_at_a_standstill(drive):
  # preEnabled is enabled: with the radar holding (0xD) all is well, before and after the brake is released
  assert set(texts(drive.run(5., 0xD) + drive.run(5., 0xC) + drive.run(2., 0xA))) == {('', '')}
  # refused while the brake is held
  drive.run(1., 4, enabled=False)
  assert texts(drive.run(5., 4))[-1] == OFF_TEXT
  assert texts(drive.run(1., 0xA))[-1] == ('', '')


def test_refusal_that_recovers(drive):
  assert texts(drive.run(2.2, 4))[-1] == OFF_TEXT
  assert set(texts(drive.run(3., 0xA))) == {('', '')}   # gone with the first status frame
  shown = drive.run(2., 4)   # a new one is confirmed anew and sounds again
  assert texts(shown) == [('', '')] * 100 + [OFF_TEXT] * 100 and sounds(shown) == [(1., 1.)]
  drive.run(1., 4, enabled=False)
  assert [(name, kw['kind'], kw['phase'], kw['state'], kw['duration']) for name, kw in drive.logged] == [
    ('honda_radar_cruise', 'refused', 'alert', 4, 1.01), ('honda_radar_cruise', 'refused', 'end', 10, 2.2),
    ('honda_radar_cruise', 'refused', 'alert', 4, 1.01), ('honda_radar_cruise', 'refused', 'end', 4, 2.)]


def test_short_refusal_is_only_logged(drive):
  assert set(texts(drive.run(.8, 4) + drive.run(1., 0xA))) == {('', '')}
  assert [(kw['phase'], kw['duration']) for _, kw in drive.logged] == [('end', .8)]


def test_sound_at_the_start_and_every_ten_seconds(drive):
  shown = drive.run(45., 4)
  assert sounds(shown) == [(1., 1.5), (11., 1.5), (21., 1.5), (31., 1.5), (41., 1.5)]
  assert texts(shown)[100:] == [OFF_TEXT] * 4400
  assert {sound for _, sound in shown} == {AudibleAlert.none, AudibleAlert.promptRepeat}


def test_sound_hidden_by_another_alert_is_made_up_for(drive):
  other = Alert("BRAKE!", "", AlertStatus.critical, AlertSize.full, Priority.HIGHEST, VisualAlert.none, AudibleAlert.none, 0.)
  other.alert_type, other.event_type = 'fcw/permanent', 'permanent'
  hidden = drive.run(4., 4, extra=[other])
  assert texts(hidden) == [("BRAKE!", "")] * 400 and sounds(hidden) == []
  assert sounds(drive.run(12., 4))[0] == (.01, 1.5)   # the other one stays for a cycle


@pytest.mark.parametrize('kw', ({'flags': V6_GUARD}, {'flags': V6_GUARD | 0x20}, {'version': 5}, {'version': 7}, {'bus': 0}))
def test_silent_during_the_radars_start_and_for_another_version(drive, kw):
  assert set(texts(drive.run(10., 4, **kw))) == {('', '')}


def test_silent_without_a_status_frame(drive):
  assert set(texts(drive.run(10.))) == {('', '')}
  assert texts(drive.run(2., 4))[-1] == OFF_TEXT
  shown = texts(drive.run(3.))   # the frame stops: 0.5 s, then carstate's radarTempUnavailable takes over
  assert shown.index(('', '')) in range(28, 52) and set(shown[52:]) == {('', '')}


@pytest.mark.parametrize('args', ({'flags': HondaFlags.BOSCH}, {'flags': HondaFlags.BOSCH | HondaFlags.RADAR_RELAY_FW},
                                  {'flags': RELAY | HondaFlags.RADAR_RELAY_V5}, {'olc': False}, {'passive': True}, {'brand': 'toyota'}, {'flags': 0}))
def test_no_monitor_without_the_relay(monkeypatch, args):
  drive = Drive(monkeypatch, **args)
  assert drive.sd.radar_cruise_alert is None
  assert set(texts(drive.run(5., 4) + drive.run(5., 0xA, enabled=False, standstill=False))) == {('', '')}   # the driver's own cruise


# *** builds that end and start the radar's cruise by themselves (91) ***

NONE = ('', '')
MOVES, STANDS = {'enabled': False, 'standstill': False}, {'enabled': False, 'standstill': True}


def test_the_hold_after_a_brake_exit_is_no_alert(drive):
  drive.run(5., 0xD, build=91)
  assert set(texts(drive.run(600., 0xD, build=91, **STANDS))) == {NONE}   # 10 minutes at a red light
  # rolls off: the status frame says "off" a little later, here 0.9 s at full speed
  assert set(texts(drive.run(.9, 0xA, build=91, **MOVES) + drive.run(5., 4, build=91, **MOVES))) == {NONE}
  assert [kw['phase'] for _, kw in drive.logged] == ['end']


def shown_speed(kph):
  """vEgoRaw of the real car state for 0x158 = kph with the wheel speeds still 0, and whether that is a standstill."""
  CP = CarInterface.get_params(CAR.HONDA_ACCORD, {i: {} for i in range(8)}, [], True, False, False)
  CI = CarInterface(CP)
  packer, pt = CANPacker(DBC[CAR.HONDA_ACCORD][Bus.pt]), CanBus(CP).pt
  for i in range(1, 300):
    CI.update([(i * 10_000_000, [packer.make_can_msg('ENGINE_DATA', pt, {'XMISSION_SPEED': kph, 'COUNTER': i % 4}),
                                 packer.make_can_msg('WHEEL_SPEEDS', pt, {})])])
  return CI.CS.out.vEgo, CI.CS.out.standstill


def test_creeping_against_the_hold_is_no_alert(drive):
  """At 0x158 = 1.00 km/h, the first speed the bus shows, the radar holds on. Here 10 minutes of it."""
  v_ego, standstill = shown_speed(1.)
  assert v_ego == pytest.approx(1. / 3.6, abs=.01) and not standstill
  drive.run(5., 0xD, build=91)
  assert set(texts(drive.run(600., 0xD, build=91, enabled=False, standstill=False, v_ego=v_ego))) == {NONE}
  # clearly rolling: as ever
  assert texts(drive.run(4., 0xA, build=91, enabled=False, standstill=False, v_ego=1.)) == [NONE] * 300 + [ON_TEXT] * 100
  # another build: after its second, at any speed
  assert ON_TEXT in texts(drive.run(2., 0xD, build=90, enabled=False, standstill=False, v_ego=v_ego))


@pytest.mark.parametrize('build,version,ends', ((91, 6, True), (90, 6, False), (92, 6, False), (0, 6, False), (91, 7, False)))
def test_the_build_is_known_from_the_first_status_frame(drive, build, version, ends):
  monitor = drive.sd.radar_cruise_alert
  drive.run(1.)
  assert monitor.ends_cruise is False
  drive.run(.2, 4, build=build, version=version)
  drive.run(5.)   # and stays when the frame stops, as in card
  assert monitor.ends_cruise is ends


@pytest.mark.parametrize('state', RUNNING)
@pytest.mark.parametrize('left', (.5, 1.1, 1.9))   # usual; the longest with its frames going on; openpilot silent while braking hard
def test_the_radar_gets_its_time_to_end_it(drive, state, left):
  drive.run(5., state, build=91, standstill=False)
  assert set(texts(drive.run(left + .3, state, build=91, **MOVES) + drive.run(5., 4, build=91, **MOVES))) == {NONE}


def test_left_on_after_all(drive):
  drive.run(5., 0xA, build=91, standstill=False)
  shown = drive.run(10., 0xA, build=91, **MOVES)
  assert texts(shown) == [NONE] * 300 + [ON_TEXT] * 700 and sounds(shown) == [(3., 1.5)]
  assert set(texts(drive.run(60., 0xC, build=91, **STANDS))) == {NONE}   # gone at once at a stop
  shown = drive.run(5., 0xA, build=91, **MOVES)   # and the time begins anew
  assert texts(shown) == [NONE] * 300 + [ON_TEXT] * 200
  assert texts(drive.run(3., 4, build=91)) == [NONE] * 100 + [OFF_TEXT] * 200   # the other alert keeps its own second
  assert [(kw['phase'], kw['duration']) for _, kw in drive.logged] == [
    ('alert', 3.01), ('end', 10.), ('alert', 3.01), ('end', 5.), ('alert', 1.01)]


def test_stop_and_go_never_adds_up(drive):
  drive.run(5., 0xD, build=91)
  for _ in range(20):
    assert set(texts(drive.run(2.9, 0xA, build=91, **MOVES) + drive.run(.1, 0xC, build=91, **STANDS))) == {NONE}


@pytest.mark.parametrize('build', (90, 92, 0, 255))
@pytest.mark.parametrize('standstill', (True, False))
def test_other_builds_as_before(drive, build, standstill):
  drive.run(5., 0xD, build=build)
  shown = drive.run(5., 0xD, build=build, enabled=False, standstill=standstill)
  assert texts(shown) == [NONE] * 100 + [ON_TEXT] * 400 and sounds(shown) == [(1., 1.5)]


@pytest.mark.parametrize('standstill', (True, False))
@pytest.mark.parametrize('entry,shown_for', ((.75, 0.), (2.25, 1.2), (5.25, 4.2)), ids=('first', 'after a warning', 'repeat'))
def test_the_radars_own_entry(drive, standstill, entry, shown_for):
  """"Radar Cruise Is Off" has no rule for these builds: a radar that enters by itself within the first second gets no alert."""
  drive.run(1., 4, enabled=False, build=91)
  shown = texts(drive.run(entry, 4, build=91, standstill=standstill) + drive.run(3., 0xA, build=91, standstill=standstill))
  assert shown.count(OFF_TEXT) == pytest.approx(shown_for * 100, abs=20) and (shown_for or set(shown) == {NONE})


# *** never in the way of a warning ***

def every_warning():
  """(name, alert) of every alert from LOW up, plus the texts for a fault while openpilot is off."""
  out = []
  for event, types in EVENTS.items():
    for event_type, alert in types.items():
      if not isinstance(alert, Alert):
        try:
          alert = alert(MagicMock(), MagicMock(vEgo=20.), MagicMock(), False, 300, 1)
        except TypeError:   # permanent texts with numbers from messages: all LOWER
          assert event_type == ET.PERMANENT
          continue
      if (alert.alert_text_1 or alert.alert_text_2) and alert.priority >= Priority.LOW or EVENT_NAME[event] in FAULTS and event_type == ET.PERMANENT:
        alert = copy(alert)
        alert.alert_type, alert.event_type = f'{EVENT_NAME[event]}/{event_type}', event_type
        out.append((alert.alert_type, alert))
  return out


FAULTS = ('steerUnavailable', 'accFaulted', 'relayMalfunction')
WARNINGS = every_warning()


def seen(sd):
  alert = sd.AM.current_alert
  return alert.alert_type, alert.alert_text_1, alert.alert_text_2, alert.audible_alert, alert.visual_alert, alert.alert_status


def shown_with(monkeypatch, monitor, enabled, warning, start, length=1.5):
  """What is on the screen and heard for 5 s with a warning from `start` on; ours begins at 1.01 s and sounds at once."""
  drive, out = Drive(monkeypatch), []
  drive.run(1., 0xA if enabled else 4, enabled=enabled)
  if not monitor:
    drive.sd.radar_cruise_alert = None
  for i in range(500):
    drive.run(.01, 4 if enabled else 0xA, enabled=enabled, extra=[warning] if start <= i / 100 < start + length else [])
    out.append(seen(drive.sd))
  return out


@pytest.mark.parametrize('enabled', (True, False), ids=('refused', 'leftover'))
@pytest.mark.parametrize('start', (.5, 1.2, 3.), ids=('before', 'during the sound', 'after the sound'))
def test_every_warning_is_shown_and_heard_as_without_this_alert(monkeypatch, enabled, start):
  assert {'steerSaturated/warning', 'manualRestart/warning', 'steerTempUnavailable/softDisable', 'steerUnavailable/immediateDisable',
          'steerUnavailable/permanent', 'belowSteerSpeed/warning', 'driverDistracted1/permanent', 'fcw/permanent'} <= {n for n, _ in WARNINGS}
  for name, warning in WARNINGS:
    if enabled and name.split('/')[0] in FAULTS and name.endswith(ET.PERMANENT):
      assert ET.IMMEDIATE_DISABLE in EVENTS[getattr(log.OnroadEvent.EventName, name.split('/')[0])]   # so openpilot is off by then
      continue
    if enabled and name.endswith(ET.NO_ENTRY):
      continue   # update_alerts clears those while openpilot is on
    reference, both = (shown_with(monkeypatch, monitor, enabled, warning, start) for monitor in (False, True))
    during = [i for i, alert in enumerate(reference) if alert[0] == name]
    # belowSteerSpeed has a rule of its own that can hold it back, with this alert or without
    assert len(during) >= 149 and during[0] == round(start * 100) or name == 'belowSteerSpeed/warning', name
    assert [both[i] for i in during] == [reference[i] for i in during], name   # same frame, text, look and sound, also on the dash
    rest = [i for i in range(130, 500) if i not in during]   # none left for a warning that stays for 4 s
    assert {both[i][0] for i in rest} == ({f"radarCruise/{'refused' if enabled else 'leftover'}"} if rest else set()), name
