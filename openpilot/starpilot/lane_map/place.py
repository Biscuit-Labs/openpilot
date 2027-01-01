"""Where the car is on the map, along the road as well as across it: a Kalman filter over its kinematics. Pure numpy.

The localizer's own correction is one number, across the road under the car, which is all a road needs. At a turn, along
becomes across: 2 m late on the way in is 2 m wide on the way out. So this estimates the whole pose, and what is wrong
with the sensors that carry it:

  east, north, heading   the device (geometry.LEVER ahead of the rear axle) on the map
  GPS bias (2)           GPS's own error, which wanders over BIAS_TAU; averaged out while the wheels carry the car
  yaw bias, speed scale  of the gyro and the wheels: small, steady, and metres per minute if left alone

and is told

  GPS fixes      position and bearing, each as late as it is (GPS_POS_LAG, GPS_LAG)
  lane lines     the car's offset across the matched road and its heading relative to it

The heading relative to a road is what places the car along it: in a bend the road's own heading changes by its curvature
every metre, and the gyro knows the car's. A corner does it outright, the next road's lines measuring what was along.
"""
import math
from collections import deque

import numpy as np

from openpilot.starpilot.lane_map.geometry import GPS_POS_LAG, LEVER, SLIP, ground_speed

E, N, PSI, BE, BN, YB, SC = range(7)
STATES = 7

# GPS, from its error on 15 aligned drives: 1.4 m per axis (2.0 on the worst), half of it new after 18 s
BIAS_SIGMA = 1.6                # m
BIAS_TAU = 30.0                 # s
FIX_SIGMA = 0.4                 # m, new with every fix
BIAS_DOUBT = 3.5                # m: past it GPS is having one of its worse moments, or the place is what is wrong. On 20
                                # drives errors over 2 m were twice as common there for the same P, so more is claimed
BEARING_SIGMA = math.radians(1.0)
BEARING_TURN = math.radians(3)  # the bearing lags in turns: not used once the car has turned this much around the fix
BEARING_LAG = 0.5               # s (preview.GPS_LAG)
MIN_BEARING_SPEED = 5.0         # m/s
# the kinematics
Q_P = 0.08                      # m / sqrt(s), sideslip and wheel speed noise, at 10 m/s
Q_PSI = 0.004                   # rad / sqrt(s). At odometry's 0.0015 the filter claimed half the error it had: the map's
                                # and the lines' own errors last tens of metres and are not new with every reading
YAW_BIAS_SIGMA = math.radians(0.06)   # rad/s, 15 drives: 0.01-0.07 deg/s
YAW_BIAS_TAU = 1800.0                 # s, slow random-walk relaxation so P[YB, YB] never freezes at 0
SCALE_SIGMA = 0.0015            # what geometry.ground_speed leaves, between cars and tire pressures ...
SCALE_TAU = 600.0               # s ... and over which it is a different one
# lines
ACROSS_SIGMA = 0.4              # m, one reading, every READ_EVERY m
HEADING_SIGMA = math.radians(3.0)
READ_EVERY = 5.0                # m
GATE = 3.5                      # sigmas past which a reading is not believed ...
# the path of a turn
TURN_HEADING = math.radians(12)  # how far a car in a turn is from facing the way the path does there
TURN_EVERY = 2.0                # m
TURN_CURV = 1.0 / 40            # 1/m, a gentler path says too little of where along it the car is
TURN_BEGUN = math.radians(8)    # turned that way over the last 3 s: it is taking the turn
# the curbs of a turn, seen by the camera. At the true pose, on 13 drives, one is 0.14 m (p90 0.38) from the map's where the
# model's std is under 0.3 m, 0.20 (0.55) under 0.6, and no longer worth much past that
CURB_EVERY = 2.0                # m
CURB_STD = 0.6                  # m, the model's, past which an edge is not used
CURB_SIGMA = 0.4                # m, one edge at one reading, however many of its points are used: they are wrong together
CURB_X = (0.0, 12.0)            # m ahead of the device
CURB_NEAR = 1.2                 # m: farther from the mapped curb it is another one ...
CURB_SIGMAS = 2.5               # ... or this many of what the place may be off by, if that is less (but not under CURB_SURE)
CURB_SURE = 0.6                 # m
CURB_POINTS = 3
REJECTS = 8                     # ... until this many in a row say so: then the place is wrong, not they
JUMP = 1.0                      # m across: a reading this far off may be the wrong lane, so it takes ...
JUMP_READS = 4                  # ... this many in a row, ...
JUMP_AGREE = 0.5                # m, ... each this close to the one before, to move the place there
LOST = 25.0                     # m from GPS, for LOST_FIXES fixes: start over
LOST_FIXES = 3


def wrap(a):
  return (a + math.pi) % (2 * math.pi) - math.pi


class Place:
  def __init__(self):
    self.reset()

  def reset(self):
    self.ref = None
    self.x = None                 # (STATES,)
    self.P = np.zeros((STATES, STATES))
    self.track = deque()          # (t, east, north, heading), back past the oldest usable fix
    self.fix_t = -math.inf
    self.lost = 0
    self.driven = 0.0
    self.read_at = -math.inf
    self.turn_at = -math.inf
    self.curb_at = -math.inf
    self.rejects = 0
    self.jumps: list[float] = []

  @property
  def ready(self) -> bool:
    return self.x is not None

  @property
  def p(self) -> np.ndarray:
    return self.x[:2]

  @property
  def psi(self) -> float:
    return float(self.x[PSI])

  @property
  def sigma(self) -> float:
    """m, in the direction it is known worst."""
    return self._doubt() * math.sqrt(max(float(np.linalg.eigvalsh(self.P[:2, :2])[-1]), 0.0)) if self.ready else math.inf

  def sigma_along(self, u: np.ndarray) -> float:
    return self._doubt() * math.sqrt(max(float(u @ self.P[:2, :2] @ u), 0.0))

  def _doubt(self) -> float:
    return max(1.0, math.hypot(self.x[BE], self.x[BN]) / BIAS_DOUBT)

  def rebase(self, ref: tuple[float, float], shift):
    """Move to the ENU frame of another reference. shift(e, n) -> the same point there."""
    if self.x is not None and self.ref != ref:
      d = np.asarray(shift(self.x[E], self.x[N])) - self.x[:2]
      self.x[:2] += d
      self.track = deque((t, a + d[0], b + d[1], h) for t, a, b, h in self.track)
    self.ref = ref

  def predict(self, t: float, dt: float, v: float, yaw_rate: float):
    if self.x is None or dt <= 0.0:
      return
    if not (math.isfinite(v) and math.isfinite(yaw_rate) and math.isfinite(dt) and np.isfinite(self.x).all() and np.isfinite(self.P).all()):
      ref = self.ref
      self.reset()
      self.ref = ref
      return
    x = self.x
    v = float(ground_speed(v)) * (1.0 + x[SC])
    turn = 0.0 if abs(v) < 0.05 else (yaw_rate + x[YB]) * dt
    mid = x[PSI] + 0.5 * turn
    c, s = math.cos(mid), math.sin(mid)
    step, side = v * dt, (LEVER - SLIP * v * v) * turn
    x[E] += step * c - side * s
    x[N] += step * s + side * c
    x[PSI] += turn
    keep = math.exp(-dt / BIAS_TAU)
    keep_yb = math.exp(-dt / YAW_BIAS_TAU)
    x[BE:BN + 1] *= keep
    x[YB] *= keep_yb
    F = np.eye(STATES)
    F[E, PSI], F[N, PSI] = -step * s - side * c, step * c - side * s
    F[E, SC], F[N, SC] = step * c, step * s
    F[PSI, YB] = 0.0 if abs(v) < 0.05 else dt
    F[BE, BE] = F[BN, BN] = keep
    F[YB, YB] = keep_yb
    F[SC, SC] = math.exp(-dt / SCALE_TAU)
    x[SC] *= F[SC, SC]
    self.P = F @ self.P @ F.T
    q = Q_P ** 2 * dt * min(abs(v) / 10.0, 1.0)
    self.P[E, E] += q
    self.P[N, N] += q
    self.P[PSI, PSI] += Q_PSI ** 2 * dt * min(abs(v), 1.0)    # parked, the car does not turn
    b = (1.0 - keep * keep) * BIAS_SIGMA ** 2
    self.P[BE, BE] += b
    self.P[BN, BN] += b
    self.P[YB, YB] += (1.0 - keep_yb * keep_yb) * YAW_BIAS_SIGMA ** 2
    self.P[SC, SC] += (1.0 - F[SC, SC] ** 2) * SCALE_SIGMA ** 2
    self.driven += step
    self.track.append((t, x[E], x[N], x[PSI]))
    while t - self.track[0][0] > 3.0:
      self.track.popleft()

  def _update(self, H: np.ndarray, r: np.ndarray, R: np.ndarray, gate: float | None, state_mask: slice | None = None) -> bool:
    if not (np.isfinite(r).all() and np.isfinite(H).all()):
      return False
    PH = self.P @ H.T
    S = H @ PH + R
    try:
      maha = float(r @ np.linalg.solve(S, r))
    except np.linalg.LinAlgError:
      return False
    if gate is not None and not (maha <= gate * gate * len(r)):
      return False
    K = np.linalg.solve(S, PH.T).T
    d = K @ r
    if not np.isfinite(d).all():
      return False
    if state_mask is not None:
      d = np.where(np.arange(STATES) < (state_mask.stop or STATES), d, 0.0)
    self.x = self.x + d
    A = np.eye(STATES) - K @ H
    self.P = A @ self.P @ A.T + K @ R @ K.T
    # the past was wrong by as much, or the next late fix would be charged for it again
    self.track = deque((t, a + d[E], b + d[N], h + d[PSI]) for t, a, b, h in self.track)
    return True

  def _then(self, t: float) -> np.ndarray:
    a = np.array(self.track)
    return np.array([np.interp(t, a[:, 0], a[:, k]) for k in (1, 2, 3)])

  def fix(self, t: float, v: float, z: np.ndarray, bearing: float, speed: float, fix_t: float):
    """A GPS fix: position z (m, ENU), bearing (rad, ENU), logged at fix_t."""
    if fix_t == self.fix_t:
      return
    if not (np.isfinite(z).all() and math.isfinite(bearing) and math.isfinite(speed) and math.isfinite(v) and math.isfinite(fix_t)):
      return
    self.fix_t = fix_t
    if self.x is None:
      if speed < MIN_BEARING_SPEED:
        return
      p = z + v * (t - fix_t + GPS_POS_LAG) * np.array([math.cos(bearing), math.sin(bearing)])
      self.x = np.array([p[0], p[1], bearing, 0.0, 0.0, 0.0, 0.0])
      s2 = BIAS_SIGMA ** 2
      self.P = np.diag([s2 + 1.0, s2 + 1.0, math.radians(4) ** 2, s2, s2, YAW_BIAS_SIGMA ** 2, SCALE_SIGMA ** 2])
      self.P[E, BE] = self.P[BE, E] = self.P[N, BN] = self.P[BN, N] = -s2
      self.track = deque([(t, p[0], p[1], bearing)])
      return
    if fix_t - GPS_POS_LAG < self.track[0][0]:
      return
    r = z - self._then(fix_t - GPS_POS_LAG)[:2]
    if not (math.hypot(*r) <= LOST):
      self.lost += 1
      if self.lost >= LOST_FIXES:
        ref = self.ref
        self.reset()
        self.ref = ref
      return
    self.lost = 0
    if speed < 1.0:                # parked, its wander is not worth averaging
      return
    H = np.zeros((2, STATES))
    H[0, E] = H[1, N] = H[0, BE] = H[1, BN] = 1.0
    self._update(H, r - self.x[BE:BN + 1], np.eye(2) * FIX_SIGMA ** 2, 4.0)
    turned = [h for a, _, _, h in self.track if a >= fix_t - BEARING_LAG - 1.0]
    if speed > MIN_BEARING_SPEED and turned and max(turned) - min(turned) < BEARING_TURN:
      H = np.zeros((1, STATES))
      H[0, PSI] = 1.0
      self._update(H, np.array([wrap(bearing - self._then(fix_t - BEARING_LAG)[2])]), np.array([[BEARING_SIGMA ** 2]]), GATE)

  def turn(self, curvature: float, heading_error: float) -> bool:
    """The car is in a mapped turn, facing heading_error left of its path where that has this curvature (1/m, left-positive).

    How far it has turned is how far along the path it is: 1 m is 6 degrees at R = 10. It moves the place, but does not
    make it any surer, for the same car says the same wrong thing at every reading. On 20 drives, in the second half of
    turns, the place was 1.3 m off at p90 with this and 1.9 without; taken as evidence, more places were wrong yet sure."""
    if (self.x is None or not self.track or self.driven - self.turn_at < TURN_EVERY or abs(curvature) < TURN_CURV or
        (self.x[PSI] - self.track[0][3]) * math.copysign(1.0, curvature) < TURN_BEGUN):
      return False
    self.turn_at = self.driven
    h = self.x[PSI] - heading_error
    H = np.zeros((1, STATES))
    H[0, PSI] = 1.0
    H[0, E], H[0, N] = -curvature * math.cos(h), -curvature * math.sin(h)
    before = self.P
    # Restrict update to [E, N, PSI] so repeated turn updates with frozen P do not compound into bias states
    ok = self._update(H, np.array([-heading_error]), np.array([[TURN_HEADING ** 2]]), 3.0, state_mask=slice(0, 3))
    self.P = before
    return ok

  def curb(self, path, x: np.ndarray, edges: np.ndarray, stds: np.ndarray) -> bool:
    """The model's road edges, (2, n) m right of the device at x ahead of it, against the curbs beside a turn's path.

    Round a corner a curb says where the car is along the road too, and before one it is often all there is to see: 87 % of
    the frames before turns have no sure lane line, and road() goes by what is beside the car only."""
    if self.x is None or path.curbs is None or self.driven - self.curb_at < CURB_EVERY:
      return False
    c, s = math.cos(self.x[PSI]), math.sin(self.x[PSI])
    fwd, right = np.array([c, s]), np.array([s, -c])
    use = (x >= CURB_X[0]) & (x <= CURB_X[1])
    done = False
    for side in (0, 1):
      if not stds[side] < CURB_STD:
        continue
      have = np.isfinite(path.curbs[:, side])
      if have.sum() < CURB_POINTS:
        continue
      normal = np.c_[np.sin(path.heading), -np.cos(path.heading)]
      mapped = path.xy + path.curbs[:, side, None] * normal
      ok = use & np.isfinite(edges[side])
      xs, ys = x[ok], edges[side][ok]
      if len(xs) < CURB_POINTS:
        continue
      arm = xs[:, None] * fwd + ys[:, None] * right
      seen = self.x[:2] + arm
      d2 = np.sum((seen[:, None] - np.where(have[:, None], mapped, np.inf)[None]) ** 2, axis=2)
      k = np.argmin(d2, axis=1)
      inner = (k > 0) & (k < len(have) - 1)
      inner &= have[np.maximum(k - 1, 0)] & have[np.minimum(k + 1, len(have) - 1)]     # past its end, nearest is not beside
      n = normal[k]
      miss = np.sum((seen - mapped[k]) * n, axis=1)
      limit = np.clip(CURB_SIGMAS * np.sqrt(np.einsum('ij,jk,ik->i', n, self.P[:2, :2], n) + CURB_SIGMA ** 2), CURB_SURE, CURB_NEAR)
      inner &= (np.abs(miss) < limit) & (d2[np.arange(len(k)), k] < CURB_NEAR ** 2)
      if inner.sum() < CURB_POINTS:
        continue
      n, arm, miss = n[inner], arm[inner], miss[inner]
      H = np.zeros((len(n), STATES))
      H[:, E:N + 1] = n
      H[:, PSI] = n[:, 1] * arm[:, 0] - n[:, 0] * arm[:, 1]      # turning left swings what is ahead to the left
      done = self._update(H, -miss, np.eye(len(n)) * CURB_SIGMA ** 2 * len(n), GATE) or done
    if done:
      self.curb_at = self.driven
    return done

  def road(self, road, project, offset: float, heading_error: float | None):
    """The lines put the device `offset` right of the matched road's axis, turned heading_error left of it.
    project(p) -> (station, offset, heading) of a point on the road, or None off its ends."""
    if self.x is None or self.driven - self.read_at < READ_EVERY:
      return
    at = project(self.x[:2])
    if at is None:
      return
    self.read_at = self.driven
    s, d, h = at
    t, n = np.array([math.cos(h), math.sin(h)]), np.array([math.sin(h), -math.cos(h)])
    miss = offset - d
    if abs(miss) > JUMP:
      # the lines and this disagree by enough to be a lane: neither is to be trusted until one gives in
      agree = bool(self.jumps) and abs(miss - self.jumps[-1]) < JUMP_AGREE
      self.jumps = [*self.jumps, miss] if agree else [miss]
      sure = len(self.jumps) >= JUMP_READS
      doubt = (miss if sure else 0.5 * miss) ** 2 - float(n @ self.P[:2, :2] @ n)
      if doubt > 0.0:
        self.P[:2, :2] += doubt * np.outer(n, n)
      if not sure:
        return
    self.jumps = []
    H = np.zeros((1, STATES))
    H[0, E:N + 1] = n
    ok = self._update(H, np.array([miss]), np.array([[ACROSS_SIGMA ** 2]]), GATE)
    if heading_error is not None:
      k = float(np.interp(s, road.s, road.curv))
      H = np.zeros((1, STATES))
      H[0, PSI] = 1.0
      H[0, E:N + 1] = -k * t       # further along a bend, the road itself has turned
      ok = self._update(H, np.array([wrap(h + heading_error - self.x[PSI])]), np.array([[HEADING_SIGMA ** 2]]), GATE) and ok
    self.rejects = 0 if ok else self.rejects + 1
    if self.rejects >= REJECTS:    # sure of the wrong place: be unsure instead, and let the lines and GPS place it again
      self.rejects = 0
      self.P[:3, :3] += np.diag([BIAS_SIGMA ** 2, BIAS_SIGMA ** 2, math.radians(3) ** 2])
      self.P[BE, BE] += 0.25 * BIAS_SIGMA ** 2
      self.P[BN, BN] += 0.25 * BIAS_SIGMA ** 2
      self.P[YB, YB] += 0.25 * YAW_BIAS_SIGMA ** 2
