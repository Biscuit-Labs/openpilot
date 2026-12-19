import pytest

from openpilot.starpilot.car.honda import xcp_auto_setup


@pytest.fixture(autouse=True)
def xcp_unlocked_state(tmp_path_factory, monkeypatch):
  """XCP Radar Assist / Lead Policy are gated on the automatic-unlock state file. Tests of their own logic run with it present;
  the gate itself is tested in test_xcp_auto_setup.py with explicit directories."""
  directory = tmp_path_factory.mktemp("xcp_state")
  xcp_auto_setup.write_state(directory, fw="test", unlocked=True, survey="not_needed")
  monkeypatch.setattr(xcp_auto_setup, "DIR", directory)
  return directory
