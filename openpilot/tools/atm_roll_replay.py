#!/usr/bin/env python3
"""Read-only diagnostic. No vehicle connection or command generation.

From the checkout root with pycapnp and zstd installed:
  python3 openpilot/tools/atm_roll_replay.py ROUTE_DIRECTORY > roll.csv

Use a single route containing numbered --N/rlog.zst folders. Times are
monotonic seconds. Analyze active rows with pressed=0 separately. The
filtered device tilt includes suspension and mounting effects. It is NOT
a validated road bank. Residuals use a fixed 3.0 m/s² reference on both
sides, before any hypothetical control feedback. No safety verdict.
"""
import argparse
import csv
import hashlib
import math
from pathlib import Path
import subprocess
import sys

G = 9.81
LIMIT = 3.0


def residual(acceleration, roll):
  return abs(acceleration - G * roll) - LIMIT


def observe(previous, dt, pose):
  r = pose.orientationNED
  if not (pose.sensorsOK and pose.inputsOK and pose.posenetOK and r.valid
          and abs(r.x) < math.radians(10) and 0 <= r.xStd < math.radians(1.5)):
    return None
  if previous is None or not 0 < dt <= .15:
    return r.x
  # Causal diagnostic smoother. A 0.5 s time constant is experimental.
  return previous + (1 - math.exp(-dt / .5)) * (r.x - previous)


def events(root, schema):
  import capnp
  log = capnp.load(str(schema.resolve()))
  files = sorted(root.rglob('rlog.zst'), key=lambda p: int(p.parent.name.split('--')[-1]))
  if not files or len({p.parent.name.rsplit('--', 1)[0] for p in files}) != 1:
    raise ValueError('Expected one numbered route with rlog.zst segments')
  previous = None
  for path in files:
    segment = int(path.parent.name.split('--')[-1])
    if previous is not None and segment != previous + 1:
      raise ValueError('Duplicate or missing segment')
    previous = segment
    raw = path.read_bytes()
    print(segment, hashlib.sha256(raw).hexdigest(), file=sys.stderr)
    data = subprocess.run(['zstd', '-dc'], input=raw, stdout=subprocess.PIPE, check=True).stdout
    for event in log.Event.read_multiple_bytes(data):
      try:
        kind = event.which()
      except capnp.KjException:
        continue  # unknown union member on older schemas
      if kind in ('deviceMotion', 'livePose', 'vehicleParameters', 'liveParameters', 'carState', 'carControl', 'modelV2'):
        yield event.logMonoTime / 1e9, kind, getattr(event, kind), event.valid


def replay(messages):
  state = {}
  tilt = None
  start = last = 0.
  for t, kind, msg, valid in messages:
    if kind in ('deviceMotion', 'livePose'):
      dt = t - last
      if tilt is None or not 0 < dt <= .15:
        start = t
      tilt = observe(tilt, dt, msg) if valid else None
      last = t
    elif kind == 'carState':
      state['car'] = (t, valid, msg.vEgo, msg.steeringAngleDeg, msg.steeringPressed)
    elif kind in ('vehicleParameters', 'liveParameters'):
      state['params'] = (t, valid and msg.valid, msg.roll)
    elif kind == 'modelV2':
      state['model'] = (t, valid, msg.action.desiredCurvature)
    elif kind == 'carControl' and valid and msg.latActive:
      if any(k not in state or not state[k][1] or not 0 <= t-state[k][0] <= gap
             for k, gap in [('car', .05), ('params', .15), ('model', .15)]):
        continue
      _, _, speed, angle, pressed = state['car']
      roll = state['params'][2]
      demand = speed**2 * state['model'][2]
      command = speed**2 * msg.actuators.curvature
      if not all(map(math.isfinite, (speed, angle, roll, demand, command))) or speed < 1:
        continue
      ready = tilt is not None and 0 <= t-last <= .15 and last-start >= 1.5
      yield [t, speed, angle, int(pressed), math.degrees(roll), demand, command,
             residual(command, roll), residual(demand, roll),
             math.degrees(tilt) if ready else '', residual(demand, tilt) if ready else '']


if __name__ == '__main__':
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('route', type=Path)
  parser.add_argument('--schema', type=Path, default=Path(__file__).resolve().parents[1] / 'cereal/log.capnp')
  args = parser.parse_args()
  out = csv.writer(sys.stdout)
  out.writerow('time_s speed_mps wheel_deg pressed parameter_deg demand command command_excess demand_excess tilt_deg tilt_demand_excess'.split())
  count = 0
  for count, row in enumerate(replay(events(args.route, args.schema)), 1):
    out.writerow(row)
  if not count:
    raise SystemExit('No usable lateral-active rows. Check schema, validity and route.')
  print(count, 'active rows. Blank tilt means invalid, stale or warming up. Positive excess is above reference.', file=sys.stderr)
