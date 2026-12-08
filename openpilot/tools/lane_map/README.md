# Lane map

Build a lane-level map of roads from repeated drives, so that the planner can eventually use it. GPS only
decides which road; within the road, a drive is placed by the car's own odometry and the camera's lane lines and edges,
and drives are aligned to each other by what they saw, not by where GPS put them.

Offline and in Python for now, from full rlogs (modelV2 is not in qlogs).

```
fetch.py    https://stable.konik.ai/<dongle>/<route> ...   # rlogs to ~/lane_map_data/<route>/
extract.py  ~/lane_map_data/<route>                          # -> lane_map_inputs.npz
odometry.py ~/lane_map_data/<route>/lane_map_inputs.npz      # -> trajectory.npz
compare.py  ~/lane_map_data/<route A> ~/lane_map_data/<route B> -o compare.png
align.py    ~/lane_map_data/<route> ~/lane_map_data/<route> ... [--holdout] [--plot align.png]  # -> alignment.npz each
align.py    ~/lane_map_data/<new route> --onto ~/lane_map_data/<aligned route> ...   # only the new drive is solved
```

Run with the repo root and `opendbc_repo` on `PYTHONPATH`; the tools need numpy, scipy, matplotlib, pycapnp,
zstandard and pyproj.

```
export.py   ~/lane_map_data/<route> ... -o <out>               # aligned drives -> map tiles (index.json, tiles/*.json)
cloud/build.py                                                # uploads from devices -> aligned map, published
```

## On the device and in Galaxy

`starpilot/lane_map` runs `lane_mapd` while parked: each closed segment's rlog becomes a packed extract (the same
keys as `extract.py`, quantized: about 100 KB per minute) and a preview of its lane lines placed by dead reckoning
held to GPS (`preview.py`; within a minute the GPS residual is typically 0.3 to 1 m). Two toggles on the Data Uploads
settings page, both on by default: **Lane Map Plotting** (`LaneMapEnabled`) and **Upload Lane Maps**
(`LaneMapUpload`, unmetered networks unless Always Allow Uploads is on). Galaxy's **Lane Map** page draws where
lanes were plotted, the lane lines and road edges from zoom 15, and the shared aligned map downloaded from the host.
Hosting, deployment and the map build are in [cloud/README.md](cloud/README.md).

## Pieces

- `odometry.py`: 10 Hz trajectory per drive. Heading from the calibrated VSA yaw rate held to GPS bearing; position
  from wheel speed along that heading held to GPS position. GPS is weighted only on the long scale (robust, 3 m and
  2 deg); the fit also solves the GPS lag, yaw bias, yaw scale and speed scale. Positions are UTM metres.
- `lanes.py`: per camera frame, the ego lane center and width, adjacent lines, road edges, the lane's direction, and
  the ego lane relative to the first lane of its group. Line probabilities collapse for a few seconds while a lane
  change crosses a line, so lane changes are found by relating the tracked runs before and after each gap in the
  world: the sideways shift of the lane center, curvature removed, in lane widths.
- `compare.py`: how two drives of the same road disagree, laterally and along the road.
- `align.py`: aligns drives jointly. Each drive gets a smooth east/north correction field (knots every 50 m of its
  own distance). Wherever two drives, or one drive twice, cover the same road, linear measurements say how their
  corrections differ:
  - same direction: lane centers (a whole number of lanes apart), road edges, and along-road shifts from one joint
    grade-and-curvature cost per window. A cue only joins a window's cost if it has a real minimum of its own, and a
    window where both cues lock but more than 5 m apart is dropped.
  - opposite direction: along-road shifts the same way, with one drive's profiles reversed and negated. Matching
    includes heading, so a drive that went out and back is matched to the right pass.
  Slope and curvature priors keep each field GPS-like, and a weak pull to zero puts the map at the drives' mean GPS.
  Robust least squares, re-matched and re-solved four times; from the second pass, measurements too far from the
  current alignment are gated out (lanes 1 m, edges 3 m, along-road 8 m). Matches where the roads converge faster
  than 10 m/km are rejected (ramps), and the priors do not connect across data gaps. `--holdout` solves without every
  other 1 km block of each later drive and scores those blocks. `--onto` holds already-aligned drives fixed and solves
  only the new ones against them, so a new drive costs one pass over the map's drives rather than all pairs again.
- Lanes apart per pair of lane groups: from the road edges on parallel stretches only, accepted when the left and
  right edges agree on the integer and it is at least 3 standard errors from the nearest half lane (edge errors are
  counted as one independent sample per 100 m). Otherwise it comes through a third drive whose integers to both
  groups are known on overlapping road (A to C to B). Failing that, once aligned, from what the alignment leaves.
  That decision is held from then on, and if the alignment later disagrees the pair is marked a conflict and its lane
  measurements are dropped.
- Curvature is taken from the car's heading 0.1 s later (`PATH_LAG`). The car follows the road's curves that late
  (driver and sideslip; the VSA yaw rate is within 30 ms of the phone IMU). The delay cancels between drives in the
  same direction and doubles between opposite ones: uncorrected, opposite-direction curvature locks were 2.6 m off,
  and with the shift 0.2 m.

Truncated rlog segments are common: 9 of route `0f`'s 40 segments end early, losing 60 s in all. `odometry.py`
finds the holes in carState and leaves the trajectory unconstrained across them; interpolating through them made a
12 s hole on a highway curve look like a 15 m GPS error.

## First results: 2019 RDX, two drives `0f` and `11` (a day apart), ~14 km shared

- Odometry: GPS lag 0.5 s, yaw scale -0.1 / +0.3 %, yaw bias +0.03 / +0.05 deg/s, speed scale 0.0 %.
  The VSA yaw calibration and `vEgoRaw` need no correction. The reported GPS horizontal accuracy is a constant
  2.5 m and is useless for weighting.
- Lane changes: 15 found; each follows a blinker in the same direction by 100 to 180 m, and only one (a likely
  merge or exit) had no blinker.
- Lateral: with each drive's lane changes removed, B's lane center relative to A's is one smooth curve over 10 km,
  wandering from -15 to +6 m. Both road edges follow the same curve (lane-center minus edges +0.04 and -0.05 lane
  widths), so the drives were in the same lane and **the whole wander is GPS disagreement between the days**.
  Camera features align drives to decimetres; GPS does not.
- Along the road: road grade (pitch less acceleration squat) locks sharply in 25 of 42 windows of 500 m, curvature
  only on curvy stretches, where they agree. The along-road GPS disagreement is mostly within -10..+7 m.

## Alignment: the same two drives plus a third, `14`

Residuals, median (p90), across drive pairs:

| measurement                 | GPS only         | aligned            | held-out 1 km blocks |
|-----------------------------|------------------|--------------------|----------------------|
| lane center                 | 1.7-3.8 (3-5.5) m | 0.03-0.09 (0.15) m | 0.61 (2.1) m        |
| road edge                   | 2.7-3.8 (4-7) m  | 0.32-0.69 (1.1-1.3) m | 0.64 (3.9) m      |
| along road, same direction  | 1.0-1.7 (2-6) m  | 0.33-0.69 (1-2.7) m | 0.84 (2.3) m        |
| along road, opposite        | 1.9-27 (6-32) m  | 0.8-1.6 (2.5-5.6) m | 2.0 (5.5) m         |

Before this round, grade and curvature were matched separately. Held out, they scored 1.4 (4.1) and 1.4 (5.6) m along
the road. The joint cost scores 1.0 (2.6) m, and adding the opposite direction brings it to 0.84 (2.3) m. Held-out
lanes are unchanged on the same samples (p90 2.1 m). The opposite-direction false locks (10-20 % of windows, mostly near
the ends of the +-40 m search) are what the 8 m gate removes. Held-out scoring counts them separately.

Corrections are at most 7.7 m (`0f` around km 31, the same place as before), mostly under 1.5 m. Held-out blocks in
ordinary stretches are within 0.5-0.6 m. The large held-out errors are a block right after a 12 s data gap and the
interchange where `0f` joins from a cloverleaf ramp: there nothing but GPS constrains the drive, as expected.

- The `0f:7` / `11:4` pair (32 samples, a ramp merging into the road) was left to the alignment before and was not
  stable. Judged on the parallel part only, the edges now give -1 lanes at 6-7 standard errors in every run. That
  agrees with the camera: at the end both drives see the same four lines at the same offsets.
- Opposite directions, laterally: both drives' left (median) edges were tried as a tie, with an unknown separation per
  1 km. The separation varied by about 1 m within a stretch, and at every weight tried it made held-out lanes worse
  (median 0.68 to 0.75-1.0 m). The lanes and along-road measurements already predict it to 0.6 m. It is reported as a
  cross-check (`opp_edge`) and not solved for.
- `--onto`: `0f` + `11` aligned, then `14` onto them. Against the three-drive joint solve, `14`'s position relative to
  `0f` agrees to decimetres where lanes tie them. Elsewhere it differs by a median 0.5 m (p90 1.9 m) laterally and
  0.3 m (p90 0.9 m) along the road in the same direction, and 0.7 (3.0) / 0.5 (1.0) m in the opposite direction.
  That is the price of not letting a new drive move the map. Re-run the joint solve once in a while.

Open:
- More drives are still the real confirmation of lane integers. With them, third-drive resolution and its conflict
  check start to work; on these three drives no group pair needed it.
- Opposite directions are tied along the road only. A lateral tie needs a feature both directions see in the same
  place: a painted center line on undivided roads, or a barrier the model reports reliably.
- `PATH_LAG` is one value from about 100 opposite-direction windows below 20 m/s per car. Check it at highway speed and
  on other drivers.
- `--onto` still compares the new drive with every map drive that overlaps it. Past tens of drives, compare it with
  the map itself (below).

## Next

1. Map: per road and direction, a 1 m reference line with heading, curvature, grade, lane count, lane widths and
   edges, and how many drives support each point, built from the aligned drives.
2. Align new drives against that map rather than against its drives.
3. Planner: on the device, match the live drive to the map the same way, and publish the map ahead with a validity
   that the planner must check before using it.
