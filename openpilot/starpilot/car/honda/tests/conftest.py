import pytest

from openpilot.starpilot.car.honda import xcp_auto_setup, xcp_radar_logger


@pytest.fixture(autouse=True)
def xcp_unlocked_state(tmp_path_factory, monkeypatch):
  """XCP Radar Assist (incl. its lead policy) is gated on the automatic-unlock state file. Tests of their own logic run with it present;
  The FW is a table FW so the derived-layout gate passes; the gate itself is tested in test_xcp_auto_setup.py with explicit directories."""
  directory = tmp_path_factory.mktemp("xcp_state")
  xcp_auto_setup.write_state(directory, fw=next(iter(xcp_radar_logger._ARRAY_B_LAYOUT_BY_FW)), unlocked=True, survey="not_needed")
  monkeypatch.setattr(xcp_auto_setup, "DIR", directory)
  return directory
