import itertools

import pytest

from openpilot.starpilot.software.update_status import DownloadRow, download_row, network_failure

# what the comma stored on 2026-12-11 after 81 offline checks
OFFLINE = ("command failed: ['git', 'ls-remote', '--heads', 'origin']\nb\"fatal: unable to access " +
           "'https://github.com/Biscuit-Labs/openpilot.git/': Could not resolve host: github.com\\n\"")
REFUSED = "Update requires a different or unverified operating system; use Download for a full update"


@pytest.mark.parametrize("error", [
  OFFLINE,
  OFFLINE.encode(),
  b"fatal: unable to access 'https://github.com/x.git/': Failed to connect to github.com port 443: Connection refused",
  "Temporary failure in name resolution",
  "Network is unreachable",
  "fatal: unable to access 'https://github.com/x.git/': Operation timed out after 30000 milliseconds",
])
def test_offline_errors_read_as_no_internet(error):
  assert network_failure(error)


@pytest.mark.parametrize("error", [
  None, "", 3, b"", REFUSED, "Tracked source has local changes", "command failed: git checkout\nb'error: pathspec'",
  "Installed revision changed; refresh and try again", "Connection refused",  # a local socket, not the internet
])
def test_other_errors_stay_update_failures(error):
  assert not network_failure(error)


@pytest.mark.parametrize("failed,fetch,staged,error", itertools.product(
  [0, 1, 82, None, "", "3", "junk", -1], [False, True], [False, True], [None, OFFLINE, REFUSED]))
def test_download_row_matches_upstream_order_for_every_case(failed, fetch, staged, error):
  row = download_row(failed, fetch, staged, error)
  if failed in ("junk",) or (isinstance(failed, int) and failed > 0) or failed == "3":
    expected = DownloadRow.OFFLINE if error is OFFLINE else DownloadRow.FAILED
  elif fetch:
    expected = DownloadRow.STAGED if staged else DownloadRow.AVAILABLE
  else:
    expected = DownloadRow.UP_TO_DATE
  assert row == expected


def test_old_wording_is_unchanged_where_nothing_new_applies():
  # upstream's three outcomes when no network error and nothing staged
  assert download_row(82, True, False, "Tracked source has local changes") == DownloadRow.FAILED
  assert download_row(0, True, False) == DownloadRow.AVAILABLE
  assert download_row(0, False, False) == DownloadRow.UP_TO_DATE
