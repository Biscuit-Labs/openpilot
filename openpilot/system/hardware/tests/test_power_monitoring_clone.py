"""MR.ONE comma 3 clone (tici, constant 5120 mV car voltage): power down stays off unless DisablePowerDown is set."""
import pytest

import openpilot.system.hardware.power_monitoring as pmod
from openpilot.system.hardware.power_monitoring import NO_VOLTAGE_SENSE_MV, PowerMonitoring


class _Params:
  def __init__(self, values=None):
    self.values = dict(values or {})

  def get(self, key):
    return self.values.get(key)

  def get_bool(self, key):
    return bool(self.values.get(key))

  def put(self, key, value):
    self.values[key] = value


def _pm(mocker, device, voltage, saved=None):
  mocker.patch.object(pmod, "Params", return_value=_Params({} if saved is None else {"DisablePowerDown": saved}))
  mocker.patch.object(pmod.HARDWARE, "get_device_type", return_value=device)
  pm = PowerMonitoring()
  pm.car_voltage_instant_mV = voltage
  return pm


def test_a_clone_reading_no_car_voltage_keeps_power_down_off(mocker):
  assert _pm(mocker, "tici", NO_VOLTAGE_SENSE_MV).power_down_disabled()


@pytest.mark.parametrize("device,voltage", [("tici", 12400), ("tici", 11000), ("tizi", NO_VOLTAGE_SENSE_MV), ("mici", NO_VOLTAGE_SENSE_MV)])
def test_every_other_device_keeps_its_power_down(mocker, device, voltage):
  assert not _pm(mocker, device, voltage).power_down_disabled()


@pytest.mark.parametrize("saved", [True, False])
def test_a_saved_setting_wins(mocker, saved):
  assert _pm(mocker, "tici", NO_VOLTAGE_SENSE_MV, saved).power_down_disabled() == saved
  assert _pm(mocker, "tizi", 12400, saved).power_down_disabled() == saved
