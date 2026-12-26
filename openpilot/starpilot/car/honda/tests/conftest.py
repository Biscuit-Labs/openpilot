import pytest

from openpilot.starpilot.car.honda import xcp_auto_setup, xcp_radar_logger


def cp_with_radar_fw(cp, fw=None):
  """`cp` with a fwdRadar carFw entry (default: the table FW the autouse fixture below puts in the state file). Runtime gates compare it
  with the state file's FW, so a CP without one is "no radar connected" and stays off."""
  from opendbc.car import structs
  from opendbc.car.honda.values import HondaFlags, has_radar_relay_fw
  fw = next(iter(xcp_radar_logger._ARRAY_B_LAYOUT_BY_FW)) if fw is None else fw
  cp.carFw = [structs.CarParams.CarFw(ecu=structs.CarParams.Ecu.fwdRadar, fwVersion=fw.encode())]
  if has_radar_relay_fw(cp.carFw):   # as interface._get_params does from the same carFw
    cp.flags |= int(HondaFlags.RADAR_RELAY_FW)
  return cp


@pytest.fixture(autouse=True)
def xcp_unlocked_state(tmp_path_factory, monkeypatch):
  """XCP Radar Assist (incl. its lead policy) is gated on the automatic-unlock state file. Tests of their own logic run with it present;
  The FW is a table FW so the derived-layout gate passes; the gate itself is tested in test_xcp_auto_setup.py with explicit directories."""
  directory = tmp_path_factory.mktemp("xcp_state")
  xcp_auto_setup.write_state(directory, fw=next(iter(xcp_radar_logger._ARRAY_B_LAYOUT_BY_FW)), unlocked=True, survey="not_needed")
  monkeypatch.setattr(xcp_auto_setup, "DIR", directory)
  return directory
