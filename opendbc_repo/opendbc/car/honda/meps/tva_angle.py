"""TVA (2018-22 Accord, V850E2 EPS) build 0x15 behind the Accord's CAN gateway: the rack-linear angle from 0x14A.

The Accord's gateway forwards only the EPS's stock 0x14A / 0x18F / 0x1AB, so build 0x15's 0x6A2 EPS_LINEAR_ANGLE never
reaches openpilot or panda. 0x14A STEER_ANGLE is a pure integer function of the same motor position 0x6A2 is made from
(traced in the stock A160 code, identical in A16C; rwd-xray lab/tva_0x15_whitelist/inverse_14a/RESULT_20261205.md):

  d      = motor counts from the EEPROM neutral
  0x14A  = -(S * F(d) + lin(d)),   lin(d) = S * ((((d >> 3) * K1) >> 8) * K2 >> 14),   S = -1
  F(d)   = sign(d) * interp(|d| * 45 >> 9, X, Y)   (C truncating division)
  0x6A2  = (d * NQ) >> 14

One 0x14A count spans 28-32 motor counts and one 0x6A2 count 28.7, so the inverse cannot be bit-exact: each 0x14A value
maps to the 0x6A2 value that covers most of the motor counts a binary search gives for it (no table: about 40 forward
evaluations per frame). On the 15 emulator replay windows of the 0x15 image that is
within one count (0.1 deg) of the true linear angle on 99.99 % of updates, never more than 2, and the 0x14A sample is
2.3 ms fresher than 0x6A2's. Panda (safety/modes/honda.h honda_tva_linear_of) evaluates the same forward map.

Only valid while the three 0x14A STEER_SENSOR_STATUS bits read 1 (status 7): before the EEPROM neutral is restored the
firmware publishes 0 / -1 (status 5) whatever the wheel angle, the frame on which 0x6A2 REF_LATCHED rises is the frame
status turns 7. 0x7FFF is the invalid angle.
"""
from collections.abc import Iterable
from typing import NamedTuple

K2, NQ, S = 900, 571, -1   # A160 tp+0x7432 (the same in A150 / A340), 0x6A2 scale, gp-0x6752


class TvaMap(NamedTuple):
  """one EPS calibration's published-angle map"""
  X: tuple[int, ...]
  Y: tuple[int, ...]   # 0.1 deg
  K1: int


MAP_A160 = TvaMap((0, 784, 1162, 1503, 1858, 2284, 4340, 11513), (0, 43, 59, 69, 73, 72, 45, -52), 1159)   # cal tp+0x7892, tp+0x78A2, tp+0x713A
# read from both images: A150 tp+0x7882 / 0x7892 / 0x7132, A340 tp+0x78E2 / 0x78F2 / 0x7142
MAP_A150_A340 = TvaMap((0, 784, 1162, 1503, 1858, 2284, 4340, 12160), (0, 44, 60, 70, 75, 74, 49, -52), 1157)


def map_for_fw(versions: Iterable[bytes]) -> TvaMap:
  """The map of the EPS that answered the firmware query: part 39990 TVA A15x / A34x (any separator: stock '-', modified ','
  or '+') has its own, everything else and an unread EPS keep A160's. Panda always evaluates A160's: the two differ by at
  most 0.2 deg below 90 deg and 0.3 deg beyond, and panda only bounds the first target after not steering with it, within
  one step (test_tva_maps_within_panda_step)."""
  versions = [v for v in versions if v[:5] == b'39990']   # a second unit can answer on the EPS address without a 39990 part number
  if versions and all(v[6:9] == b'TVA' and v[10:13] in (b'A15', b'A34') for v in versions):
    return MAP_A150_A340
  return MAP_A160


D_MAX = 160000          # motor counts past lock (~153000); the table's last knot is at ~131000
INVALID = 0x7FFF
RAW_PER_DEG = -10.0     # 0x14A / 0x6A2 factor -0.1 deg


def _cdiv(a: int, b: int) -> int:
  q = abs(a) // abs(b)
  return q if (a >= 0) == (b > 0) else -q


def _f(d: int, m: TvaMap = MAP_A160) -> int:
  X, Y = m.X, m.Y
  x = (abs(d) * 45) >> 9
  if x >= X[-1]:
    y = Y[-1]
  else:
    i = 1
    while x > X[i]:
      i += 1
    y = _cdiv((Y[i] - Y[i - 1]) * (x - X[i - 1]), X[i] - X[i - 1]) + Y[i - 1]
  return y if d >= 0 else -y


def wire_of_d(d: int, m: TvaMap = MAP_A160) -> int:
  """0x14A STEER_ANGLE raw (s16) for motor counts d"""
  lin = ((((d >> 3) * m.K1) >> 8) * K2 >> 14) * S
  return -(S * _f(d, m) + lin)


def theta_of_d(d: int) -> int:
  """0x6A2 LINEAR_ANGLE raw for motor counts d"""
  return max(-32767, min(32767, (d * NQ) >> 14))


def _search(wire: int, upper: bool, m: TvaMap = MAP_A160) -> int:
  """binary search over motor counts: the first d with wire_of_d(d) >= wire, or (upper) the last d with <= wire. The map
  rises with d apart from 77 one-count backsteps, so this is a fixed integer procedure, not an exact preimage; panda runs
  the same one (honda.h honda_tva_search)."""
  lo, hi = -D_MAX, D_MAX
  while lo < hi:
    if upper:
      mid = (lo + hi + 1) >> 1
      if wire_of_d(mid, m) <= wire:
        lo = mid
      else:
        hi = mid - 1
    else:
      mid = (lo + hi) >> 1
      if wire_of_d(mid, m) >= wire:
        hi = mid
      else:
        lo = mid + 1
  return lo


def _theta_start(t: int) -> int:
  """the first d with theta_of_d(d) == t (unsaturated)"""
  return -((-t << 14) // NQ)


def linear_raw(wire: int, m: TvaMap = MAP_A160) -> int | None:
  """0x14A STEER_ANGLE raw -> the 0x6A2-equivalent raw angle: of the motor counts [d_lo, d_hi] the search gives for this
  value, the 0x6A2 value that covers the most (a tie goes to the smaller |theta|). Past lock the ends hold. None for the
  invalid angle."""
  if wire == INVALID:
    return None
  d_lo = _search(wire, False, m)
  d_hi = max(_search(wire, True, m), d_lo)
  best_t, best_n = 0, -1
  t = (d_lo * NQ) >> 14
  while True:
    s = max(d_lo, _theta_start(t))
    e = min(d_hi, _theta_start(t + 1) - 1)
    n = e - s + 1
    if n > best_n or (n == best_n and abs(t) < abs(best_t)):
      best_t, best_n = t, n
    if e >= d_hi:
      break
    t += 1
  return max(-32767, min(32767, best_t))


def linear_deg(published_deg: float, m: TvaMap = MAP_A160) -> float | None:
  """carState units: the 0x14A angle (deg, DBC-scaled) -> the rack-linear angle (deg)"""
  raw = linear_raw(int(round(published_deg * RAW_PER_DEG)), m)
  return None if raw is None else raw / RAW_PER_DEG
