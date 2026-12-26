from opendbc.car.honda.stock_aol import qualified
from opendbc.car.honda.values import HondaFlags
from openpilot.cereal import log
from openpilot.selfdrive.selfdrived.events import EVENTS, ET, NoEntryAlert, soft_disable_alert


def event_rules(cp) -> dict:
  rules = {}
  if cp.flags & HondaFlags.RADAR_RELAY:
    # the patched radar carries out openpilot's speed requests: without its answer nobody brakes
    rules[log.OnroadEvent.EventName.radarTempUnavailable] = {
      ET.SOFT_DISABLE: soft_disable_alert("Radar Stopped Responding: Use the Pedals"),
      ET.NO_ENTRY: NoEntryAlert("Radar Not Ready: Wait a Few Seconds"),
    }
  if qualified(cp, marked_only=True):
    names = (log.OnroadEvent.EventName.cruiseDisabled, log.OnroadEvent.EventName.speedTooLow)
    rules |= {name: {ET.USER_DISABLE: EVENTS[name][ET.IMMEDIATE_DISABLE]} for name in names}
  return rules
