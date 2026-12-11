"""What the Software page's Download row says while the updater is idle (no UI imports, so every case is testable)."""
from enum import StrEnum

# Messages git and curl print when the device cannot reach the update source at all.
_NETWORK_ERRORS = (
  "could not resolve host",
  "temporary failure in name resolution",
  "failed to connect to",
  "could not connect to server",
  "connection timed out",
  "operation timed out",
  "network is unreachable",
)


class DownloadRow(StrEnum):
  FAILED = "failed"          # "failed to check for update", CHECK
  OFFLINE = "offline"        # "no internet connection", CHECK
  STAGED = "staged"          # "downloaded, ready to install", DOWNLOAD
  AVAILABLE = "available"    # "update available", DOWNLOAD
  UP_TO_DATE = "up_to_date"  # "up to date, last checked ...", CHECK


def network_failure(last_exception) -> bool:
  """True when the stored updater error says the device was offline, not that the update itself failed."""
  if isinstance(last_exception, bytes):
    last_exception = last_exception.decode("utf-8", "replace")
  if not isinstance(last_exception, str):
    return False
  text = last_exception.lower()
  return any(message in text for message in _NETWORK_ERRORS)


def download_row(failed_count, fetch_available: bool, update_available: bool, last_exception=None) -> DownloadRow:
  """Same order as upstream: a failure count wins, then a newer version on the source, then up to date.

  failed_count is the UpdateFailedCount param; last_exception is LastUpdateException, only read when the count is set.
  """
  try:
    failed = int(failed_count or 0)
  except (TypeError, ValueError):
    failed = 1  # unreadable count: keep upstream's "something failed" rather than hide it
  if failed > 0:
    return DownloadRow.OFFLINE if network_failure(last_exception) else DownloadRow.FAILED
  if fetch_available:
    return DownloadRow.STAGED if update_available else DownloadRow.AVAILABLE
  return DownloadRow.UP_TO_DATE
