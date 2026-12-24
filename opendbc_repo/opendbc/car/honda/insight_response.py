"""Insight low-speed response correction, ported from ZakariaSaad/ZakariaSaad PR 25 (opendbc 348445ad5a, author ZakariaSaad).

The Insight delivers less deceleration than requested below about 2.65 m/s, so it rolls on before a stop. This asks for
more brake there, and for slightly less launch acceleration below 0.65 m/s. Every number is Zakaria's fit.
OFFLINE REPLAY evidence only (154 approaches, 10 drives, reused data); no road test. The curve is extrapolated near zero.
"""
from collections import deque

import numpy as np

RESPONSE_MAX_SPEED = 2.65  # m/s; native response from here up


class InsightResponse:
  """SI units, one update per 50 Hz ACC send."""
  def __init__(self):
    self.history: deque[float] = deque(maxlen=19)  # 19 sends = 380 ms
    self.bias = 0.

  def reset(self):
    self.history.clear()
    self.bias = 0.

  def update(self, request: float, native: float, speed: float, accel: float) -> float:
    if request >= 0.:
      self.reset()
      # Reduce only positive propulsion, retaining any existing brake release ramp.
      trim = .20 * max(0., 1. - speed / .65)
      return min(native, max(.6 * request, request - trim))

    # Align filtered aEgo with the earlier request. Bound and leak the residual.
    if len(self.history) == self.history.maxlen:
      error = accel - self.history[0]
      self.bias = max(-.25, min(.30, .99 * self.bias + .02 * .7 * error))
    self.history.append(request)

    # Moving brake command shortfall. Taper through light demand and back to native.
    loss = float(np.interp(speed, [.33, .60, .83, 1.23, 1.55, 2.05, RESPONSE_MAX_SPEED], [.62, .42, .22, .19, .16, .09, .06]))
    extra = min(1., -request / .30) * max(0., loss + self.bias)
    weight = min(1., (RESPONSE_MAX_SPEED - speed) / .60)
    return native + weight * (request - extra - native)
