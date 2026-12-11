import pytest

from openpilot.starpilot.software.update_status import network_failure


@pytest.mark.parametrize("error", [
  # what the comma stored on 2026-12-11 after 81 offline checks
  "command failed: ['git', 'ls-remote', '--heads', 'origin']\nb\"fatal: unable to access " +
  "'https://github.com/Biscuit-Labs/openpilot.git/': Could not resolve host: github.com\\n\"",
  b"fatal: unable to access 'https://github.com/x.git/': Failed to connect to github.com port 443",
  "Temporary failure in name resolution",
  "Network is unreachable",
])
def test_offline_errors_read_as_no_internet(error):
  assert network_failure(error)


@pytest.mark.parametrize("error", [
  None, "", 3, "Update requires a different or unverified operating system",
  "Tracked source has local changes", "command failed: git checkout\nb'error: pathspec'",
])
def test_other_errors_stay_update_failures(error):
  assert not network_failure(error)
