"""Plain-language reading of the updater's last error for the Software page (no UI imports, so it is testable)."""

# Messages git and curl print when the device cannot reach the update source at all.
_NETWORK_ERRORS = (
  "could not resolve host",
  "temporary failure in name resolution",
  "failed to connect to",
  "could not connect to server",
  "connection timed out",
  "operation timed out",
  "network is unreachable",
  "connection refused",
)


def network_failure(last_exception) -> bool:
  """True when the stored updater error says the device was offline, not that the update itself failed."""
  if isinstance(last_exception, bytes):
    last_exception = last_exception.decode("utf-8", "replace")
  if not isinstance(last_exception, str):
    return False
  text = last_exception.lower()
  return any(message in text for message in _NETWORK_ERRORS)
