import pytest

from openpilot.starpilot.car.honda import insight


@pytest.mark.parametrize("stored, wanted", [(True, True), (False, False), (KeyError("unregistered"), False)])
def test_signed_gas_toggle(stored, wanted):
  class Params:
    def get(self, key, return_default=False):
      assert key == "HondaInsightGasOffset" and return_default
      if isinstance(stored, Exception):
        raise stored
      return stored
  assert insight.requested(Params()) is wanted
