"""Patched v6 Honda radar: tell the driver when the radar's own cruise is not in the state openpilot is in.

The radar carries out openpilot's gas and brake, but keeps a cruise state of its own, which the dash shows. It can refuse the
button press that engaged openpilot and does not try again, and after openpilot was ended with the brake it can stay on by itself
for minutes, also while driving. Builds in V6_ENDS_CRUISE_BUILDS end it by themselves, but not at a standstill: after a brake exit
they go on holding the car there, which is wanted, and the main switch would let the brake go.

The radar announces the state five times a second in its status frame (opendbc radar_relay.py, RADAR_RELAY_STATUS). selfdrived reads
that frame from the CAN stream itself: carState has no field for it. This only shows alerts and writes log lines. It adds no event,
so it cannot end or block anything, and an error in here switches it off for the drive instead of ending selfdrived.
"""
import math

from opendbc.can import CANParser
from opendbc.car import Bus
from opendbc.car.honda.hondacan import CanBus
from opendbc.car.honda.radar_relay import V6, V6_CRUISE_RUNNING, V6_ENDS_CRUISE_BUILDS, V6_GUARD
from opendbc.car.honda.values import DBC, HondaFlags
from openpilot.cereal import messaging
from openpilot.common.realtime import DT_CTRL
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.selfdrived.events import Alert, AlertSize, AlertStatus, AudibleAlert, Priority, VisualAlert

EVENT_TYPE = 'radarCruise'
STATUS = 'RADAR_RELAY_STATUS'
REFUSED = 'refused'
LEFTOVER = 'leftover'
FAILED = "honda radar cruise alert failed, off for this drive"

STALE_TICKS = round(0.5 / DT_CTRL)   # as carstate RADAR_STATUS_TIMEOUT_NS
ALERT_TICKS = round(1.0 / DT_CTRL)   # after an engagement the radar's cruise is on within 0.2 s, plus one 0.2 s status period
# Left on, on a build that ends it by itself: counted while the car moves, from openpilot's end or from rolling off, whichever is
# later. In simulation CRUISE_STATE leaves the running states 0.5 s after openpilot's end, at the latest after 1.9 s (openpilot fell
# silent while braking hard), and up to 0.8 s after rolling off. Plus a status period of 0.2 s and under 0.1 s on the way: 2.2 s, and
# some margin.
ENDS_TICKS = round(3.0 / DT_CTRL)
# "Moves" is clearly more than the first step the bus shows, 1.00 km/h = 0.28 m/s: with that the radar still holds in simulation, and
# the main switch would let the brake go.
MOVES = 0.5   # m/s
LOG_TICKS = round(0.5 / DT_CTRL)
SOUND_TICKS = round(1.5 / DT_CTRL)   # two passes of the prompt
REPEAT_TICKS = round(10.0 / DT_CTRL)

# kind: alert texts, priority, ticks from one sound to the next (None = only once)
# Of two alerts with the same priority the later one is shown, so both stay below LOW, where the steering and "take control"
# warnings begin. The one for openpilot off also stays below the permanent texts for a fault, which are LOWER.
ALERTS = {
  REFUSED: ("Radar Cruise Is Off", "Be Ready to Brake. Press + Again", Priority.LOWER, REPEAT_TICKS),
  LEFTOVER: ("Radar Cruise Still On", "Main Switch Off and On to Clear It", Priority.LOWEST, None),
}


def create(CP):
  """None unless this car runs the relay with v6 frames. Without the status frame of a v6 radar the monitor stays silent. Also None
  when openpilot does not do the gas and brakes: then the radar's cruise is the driver's own (passive = openpilot switched off)."""
  if (CP.brand != 'honda' or not CP.openpilotLongitudinalControl or CP.passive or
      not CP.flags & HondaFlags.RADAR_RELAY or CP.flags & HondaFlags.RADAR_RELAY_V5):
    return None
  try:
    return RadarCruiseMonitor(CP, messaging.sub_sock('can', conflate=False))
  except Exception:
    cloudlog.exception(FAILED)
    return None


class RadarCruiseMonitor:
  def __init__(self, CP, sock):
    self.sock = sock
    self.failed = False
    self.parser = CANParser(DBC[CP.carFingerprint][Bus.pt], [(STATUS, math.nan)], CanBus(CP).pt)
    self.address = self.parser.dbc.name_to_msg[STATUS].address
    self.address_bytes = self.address.to_bytes(4, 'little')
    self.age = STALE_TICKS + 1   # ticks since the last status frame
    self.kind = None
    self.state = 0
    self.ends_cruise = False   # the radar's build is one of V6_ENDS_CRUISE_BUILDS
    self.ticks = 0
    self.wait = ALERT_TICKS   # ticks until the alert
    self.sound = self.pause = 0   # ticks of sound still to play; ticks until the next sound

  def _receive(self):
    self.age += 1
    # Only every 20th CAN message has the frame: decode no other. The newest frame is enough, also after a stall.
    for dat in reversed(messaging.drain_sock_raw(self.sock)):
      if self.address_bytes in dat:
        event = messaging.log_from_bytes(dat)
        if self.parser.update([(event.logMonoTime, [(c.address, c.dat, c.src) for c in event.can if c.address == self.address])]):
          self.age = 0
          status = self.parser.vl[STATUS]
          self.ends_cruise = status["VERSION"] == V6 and int(status["BUILD"]) in V6_ENDS_CRUISE_BUILDS
          break

  def _mismatch(self, enabled, v_ego):
    status = self.parser.vl[STATUS]
    if self.age > STALE_TICKS or status["VERSION"] != V6 or int(status["FLAGS"]) & V6_GUARD:
      return None
    self.state = int(status["CRUISE_STATE"])
    self.wait = ALERT_TICKS
    if enabled and self.state not in V6_CRUISE_RUNNING:
      return REFUSED
    if not enabled and self.state in V6_CRUISE_RUNNING:
      if self.ends_cruise:
        if v_ego < MOVES:
          return None
        self.wait = ENDS_TICKS
      return LEFTOVER
    return None

  def _log(self, phase):
    cloudlog.event('honda_radar_cruise', kind=self.kind, phase=phase, state=self.state, duration=round(self.ticks * DT_CTRL, 2))

  def _fail(self):
    self.failed = True
    cloudlog.exception(FAILED)

  def update(self, enabled, v_ego):
    """Once per selfdrived cycle: the alert to show, or None."""
    if self.failed:
      return None
    try:
      return self._update(enabled, v_ego)
    except Exception:
      self._fail()
      return None

  def shown(self, current):
    """The alert on the screen. A sound counts only while it is this one, so one that another alert hid is made up for."""
    if self.failed:
      return
    try:
      self._shown(current)
    except Exception:
      self._fail()

  def _update(self, enabled, v_ego):
    self._receive()
    kind = self._mismatch(enabled, v_ego)
    if kind != self.kind:
      if self.kind is not None and self.ticks >= LOG_TICKS:
        self._log('end')
      self.kind, self.ticks, self.sound, self.pause = kind, 0, SOUND_TICKS, 0
    if kind is None:
      return None
    self.ticks += 1
    if self.ticks <= self.wait:
      return None
    if self.ticks == self.wait + 1:
      self._log('alert')
    return self._alert(kind)

  def _alert(self, kind):
    text_1, text_2, priority, repeat = ALERTS[kind]
    if self.pause > 0:
      self.pause -= 1
      if self.pause == 0 and repeat is not None:
        self.sound = SOUND_TICKS
    # No visual alert: that one goes out on CAN to the dash. Orange lights a dark screen (ui_state _alert_lit).
    alert = Alert(text_1, text_2, AlertStatus.userPrompt, AlertSize.mid, priority, VisualAlert.none,
                  AudibleAlert.promptRepeat if self.sound > 0 else AudibleAlert.none, 0.)
    alert.alert_type, alert.event_type = f'radarCruise/{kind}', EVENT_TYPE
    return alert

  def _shown(self, current):
    if self.kind is not None and self.sound > 0 and current.event_type == EVENT_TYPE:
      self.sound -= 1
      if self.sound == 0:
        self.pause = REPEAT_TICKS - SOUND_TICKS + 1
