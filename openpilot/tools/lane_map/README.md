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
export.py   ~/lane_map_data/<route> ... -o <out> [--per-drive]  # aligned drives merged -> map tiles (index.json, tiles/*.json)
                                                              #   and <out>/roads_<epsg>.npz
mapmatch.py ~/lane_map_data/<new route> ... --map <out>/roads_<epsg>.npz [--holdout] [--dry-run]  # -> alignment.npz
cloud/build.py                                                # uploads from devices -> aligned map, published
```

## On the device and in Galaxy

`starpilot/lane_map` runs `lane_mapd` while parked: each closed segment's rlog becomes a packed extract (the same
keys as `extract.py`, quantized: about 100 KB per minute) and a preview of its lane lines placed by dead reckoning
held to GPS (`preview.py`: per segment a heading, a yaw-rate bias and a linearly drifting offset; the GPS lag is fixed
at 0.5 s). Against the eight drives' aligned odometry, cut into minutes: 0.7 m lateral (p90 1.9 m), 0.4 m of that is
shape within the segment, and consecutive segments step by 1.9 m (p90 5.4 m). Fitting the lag per segment had slid
segments 10-20 m along the road. Two toggles on the Data Uploads
settings page, both on by default: **Lane Map Plotting** (`LaneMapEnabled`) and **Upload Lane Maps**
(`LaneMapUpload`, unmetered networks unless Always Allow Uploads is on). Galaxy's **Lane Map** page draws where
lanes were plotted, the lane lines and road edges from zoom 15, and the shared aligned map downloaded from the host.
Hosting, deployment and the map build are in [cloud/README.md](cloud/README.md).

Lines and edges are drawn the same way in the preview and in `export.py` (`geometry.polylines`). Every frame's
samples at 0, 10, 20 and 40 m ahead are projected onto the car's own path as (station, sideways offset). Per 4 m of path
they are clustered by offset, so a line is known by where it is on the road and not by the model's index, which shifts
at every lane change. They are linked bin to bin and averaged, weighted 1 / (std² + (0.01 x)² + 0.05²), then smoothed
over 6 m. The earlier drawing took each frame's x=0 offset alone. On the eight aligned drives, lines and edges of
different drives of the same road agree as before: lines 0.19 (p90 0.49) m vs 0.18 (0.44) m, edges 0.37 (1.10) m vs
0.40 (1.10) m, and 0.21 vs 0.20 m for lines on the stretches both methods draw. Jitter, the sideways second difference
at 4 m, fell from 0.10 to 0.04 m on lines and from 0.43 to 0.06 m on edges. Lines cover 11 % more road (440 vs
397 km) in half as many pieces (1.7 vs 3.5 per km). Far samples mostly fill gaps. On curves they disagree with the
x=0 ones by up to 0.25 m at 40 m. The sign of that differs between drives, so a single camera-to-pose lag does not
explain it.

## Pieces

- `odometry.py`: 10 Hz trajectory per drive. Heading from the calibrated VSA yaw rate held to GPS bearing; position
  from wheel speed along that heading held to GPS position. GPS is weighted only on the long scale (robust, 3 m and
  2 deg); the fit also solves the GPS lag, yaw bias, yaw scale and speed scale. Positions are UTM metres. The
  position solve also carries a correction to the heading (same process noise and bearings), so GPS positions steer
  the heading too. Without it, heading came from bearings alone: right after a 1 s logging gap a 1 deg error put `0f`
  17-29 m off its own GPS for over a kilometre, and the alignment had to repair it. The unknowns are interleaved per
  node so the system is banded: one to three minutes per drive. It is solved by banded Cholesky, with the speed scale
  handled as a Schur complement. SuperLU in natural order segfaulted on `12` (43 min, 77k unknowns), and COLAMD did
  not finish within minutes. On `0f` the new solve matches the old trajectory to within 1.5 cm.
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
  Slope and curvature priors keep each field GPS-like, and a pull to zero (5 m per knot) puts the map at the drives'
  mean GPS.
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

## Eight drives: adding `10`, `77`, `79`, `7b`, `7c`

36 drive pairs. Several stretches now have three to four drives in the same direction, and `0f`, `14`, `77`, `79`
each cover some road both ways. Held-out 1 km blocks, median (p90):

| step                                       | lane center   | road edge     | along road    | largest correction |
|--------------------------------------------|---------------|---------------|---------------|--------------------|
| as above, eight drives                     | 0.55 (2.06) m | 0.58 (2.26) m | 1.22 (3.69) m | 16.5 m (`0f`)      |
| odometry: positions steer the heading      | 0.35 (1.29) m | 0.53 (1.59) m | 0.93 (3.30) m | 9.3 m (`10`)       |
| pull to GPS 15 m -> 5 m per knot           | 0.36 (1.32) m | 0.54 (1.61) m | 0.81 (2.66) m | 4.7 m (`10`)       |

- The 16.5 m was the odometry fault above (`0f` after its gap at km 23.4); the lanes against `10` had found it. With
  odometry fixed, GPS residuals halved on every drive (2.1-3.1 m to 1.0-1.4 m).
- The 9.3 m was `10` on a ramp (its km 3.5-5): nothing ties it sideways to another drive there, and a 15 m pull let it
  drift. At 5 m the held-out scores are as good or better. At 3 m lanes got worse (0.43 m).
- Lane integers now close around loops. `0f` to `11` is -1, `0f` to `7c` is -1, so `11` to `7c` is 0: the
  third-drive rule supplies it, and their own edges say +0.23. One pair (`0f:3` / `10:3`, 37 samples, no usable edges)
  stays unresolved rather than guessed. One (`14:1` / `7b:4`) is held from the alignment: its edges were at 2.8 standard errors,
  just short of 3. The integers depend on the lane groups, which follow the trajectory. Compare them within a run, not
  across odometry versions.
- Route `10` fits a +1.2 % yaw scale; every other drive is within +-0.5 %. Its alignment is unremarkable.
- Opposite-direction along-road is the weakest measurement: held out 2.1 (5.3) m, and 20 % of windows are false locks
  that the gate drops.

Open:
- Lane integers on short stretches still rest on 3-4 standard errors. Two more drives over the `0f:6` merge would
  settle it.
- Opposite directions are tied along the road only. A lateral tie needs a feature both directions see in the same
  place: a painted center line on undivided roads, or a barrier the model reports reliably.
- `PATH_LAG` is one value from about 100 opposite-direction windows below 20 m/s per car. Check it at highway speed and
  on other drivers.
- Unresolved pairs (no edges) need a cue besides the edges, e.g. how many lines each drive sees to either side.
- `--onto` still compares the new drive with every map drive that overlaps it. Past tens of drives, compare it with
  the map itself (below).

## Merged map (`merge.py`)

`export.py` merges the aligned drives into one line per lane line and road edge. Each road and direction gets a
reference path: drives are taken longest first, and any stretch no earlier drive covered (within 12 m, same direction)
becomes a new reference. Every drive's lookahead samples go to the nearest reference facing their way and are fused
there exactly as one drive's are. Samples are also weighted by the metres their frame covers, so a slow drive does not
dominate. Each line carries `n`, the drives behind it, and Galaxy draws one-drive lines fainter. `--per-drive` exports
the old side-by-side copies.

On nine drives (the eight above plus `12`, aligned `--onto` them; 48 references, 4.1 s):

| | per-drive copies | merged |
|---|---|---|
| line points with a same-direction copy within 0.6 m | 22 % | 0 % |
| line km / pieces | 540 / 909 | 339 / 705 |
| a held-out drive's lines vs the map merged without it, median (p90) | 0.178 (0.333) m vs one other drive | 0.170 (0.288) m |
| same, edges | 0.299 (1.007) m | 0.288 (0.983) m |

With eight drives the held-out lines were 0.193 (0.479) m against one other drive and 0.170 (0.295) m against the
merge. `12` agrees closely with the others (lane residuals 0.02-0.03 m, p90 0.06-0.16 m), which tightens the pairwise
baseline more than the merge. 56 % of merged line length rests on one drive, 32 % on two and 12 % on three or more.
Each drive's own lines are within 1 m of a merged line for 99 % of their length, except `14` and `7b` (96 %) and `7c`
(92 %). Where `7c` is not, it sits 0.7-1.5 m from the four other drives over a kilometre (its km 7.4-8.4). That is an
alignment disagreement, not a lane: the merge follows the four, and `7c`'s line there is either averaged in or
dropped. A shared center line on an
undivided road is drawn once per direction, because opposite directions are not tied laterally (above).

## Roads

`roadmap.py` turns each merged reference (one road and direction) into a road: an axis every 4 m with heading,
curvature (left-positive), grade, the lane lines and road edges from the axis, lane count and lane widths. `export.py`
writes them into the tiles as `road` features (every 8 m: `h` heading in degrees from north, `c`, `g`, `nl`, `w`, `y`,
`e`; about 12 KB per km, 1.6 of 5.4 MB on the nine RDX drives; Galaxy does not draw them), and saves them in metres as
`roads_<epsg>.npz` for map matching.

- Axis: the reference is one drive's path, with its lane changes. The median sideways step of the lines and edges from
  bin to bin is the reference's movement against the road; summed, it gives the axis's shape. The sum drifts (11.6 m
  at worst on the nine drives), so on scales over 200 m the axis is pulled to the middle of the road (between the
  edges, else the outermost lines): at most 5.0 m from its reference, at a ramp merging in. Heading is the reference's
  odometry heading less the axis's slope against it. Taken from the axis's points instead, the alignment's 50 m kinks
  show: opposite directions' curvature at the same place correlates 0.77 that way, 0.86 this way.
- Grade: each drive's absolute grade (`align.road_profiles` `slope`) is the device pitch on scales under 1 km and the
  GPS altitude's slope above. Over 1 km they agree (route 11: r 0.96, pitch = 1.05 x altitude slope - 0.043 rad, the
  mount offset). Averaged per bin over the drives. Opposite directions at the same place: r 0.93 (as -g), rms
  difference 0.6 % of grade against 1.6 % rms grade.
- Lanes: neighbouring lines 2.4-4.6 m apart inside the edges, median-filtered over 36 m. Only lanes whose two lines
  some drive saw count. On the nine drives: 0 lanes on 17 % of the road (no lines seen), 1 on 19 %, 2 on 47 %, 3 on
  16 %; widths median 3.16 m (p10 2.76, p90 3.39).

## Map matching

`mapmatch.py` aligns a new drive against the roads rather than against the drives behind them (`align.py --onto`),
with the same correction field and `align.solve` (the map is a fixed drive with zero correction). Laterally, the
drive's lines and edges at x = 0 against the map's: lines repeat every lane, so a shift is decided per 200 m, only
where the best shift beats any other more than 1.2 m away by 2x (edges and the outer lines decide), searched over
+-12 m on the first pass and +-1.5 m after. Each sample in a decided window then gives its own shift. Along the road,
grade (window mean removed) and curvature against the map's road, as between drives. `cloud/build.py` matches new
drives this way and falls back to `--onto` for a drive the map hardly covers (under 20 measurements).

Leave-one-out on four drives (the other seven aligned jointly without it, the map from those seven), every other 1 km
block of the drive held out, scored by `align.py`'s own drive-to-drive measurements (lane counts from the edges or a
third drive only), median |residual| in m:

| drive | method    | lane | edge | along | opposite along | time |
|-------|-----------|------|------|-------|----------------|------|
| 14    | GPS only  | 0.83 | 0.33 | 0.87  | 1.94           |      |
|       | map match | 0.96 | 0.38 | 0.67  | 1.88           | 0.5 s |
|       | --onto 7  | 0.39 | 0.46 | 0.87  | 2.21           | 3.6 s |
| 7c    | GPS only  | 2.36 | 1.84 | 1.08  | 2.06           |      |
|       | map match | 0.09 | 0.67 | 0.36  | 0.70           | 0.3 s |
|       | --onto 7  | 0.06 | 0.61 | 0.50  | 1.14           | 1.8 s |
| 10    | GPS only  | 1.76 | 1.47 | 1.71  | 2.21           |      |
|       | map match | 0.37 | 0.53 | 0.84  | 1.40           | 0.6 s |
|       | --onto 7  | 0.32 | 0.43 | 2.03  | 2.91           | 3.3 s |
| 0f    | GPS only  | 1.19 | 1.12 | 1.28  | 1.47           |      |
|       | map match | 0.35 | 0.53 | 1.36  | 0.78           |      |
|       | --onto 7  | 0.37 | 0.52 | 1.17  | 1.10           |      |

Even with drive-to-drive scoring, which favours `--onto`, the two tie on lanes and edges, and map matching is better
along the road in the opposite direction on all four. Measured against the map, map matching leaves 0.3-0.6 m
(p90 0.9-1.2 m) on held-out lanes and `--onto` 0.3-1.1 m (p90 0.9-2.8 m): between its measurements `--onto` swings
(+-5 m on 14 at km 3.5-5), and the map's lines, several drives' average, hold. Drive 14's lanes are the exception,
and the cause is one held-out block (km 1-2) where the drive-to-drive lanes and the map disagree by about 1 m. On
km 8-11 of 14, where the map is drive 7b alone, the joint solve leaves 14 0.2-0.6 m right of 7b's lane; map matching
puts it on 7b's lines. Along the road, the map's curvature is the road's while a drive's includes its lane changes
and its wander in the lane, so along-road residuals against the map stay around 1 m even for a drive in the map.

## Live: the map attached to the model

The **Lane Map** page (Driving Controls on the device, its own section in Galaxy) has five settings, all off by default
(`starpilot/lane_map/settings.py`):

- **Shadow Mode** (`LaneMapShadow`): match each drive to the map and log map against model. Never steers.
- **Show Map Lanes** (`LaneMapOverlay`): draw the map's lines (amber) and edges (orange) on the driving view while matched.
- **Fill Gaps** (`LaneMapFillGaps`): Blendful takes the left or right line from the map when the model is unsure of it.
- **Blend Into Path** (`LaneMapBlend`, **Blend Strength** `LaneMapBlendStrength`, default 30%): the map's lines are mixed
  into the model's for Blendful.

Any of them starts `lane_map_live` onroad (`starpilot/lane_map/live.py`, matching in `localize.py`). It publishes
`starpilotLaneMapState` at 20 Hz: the map's lines and edges ahead at the model's `X_IDXS`, `valid`, `confidence`, the
GPS correction, and the map-minus-model disagreement at 10-30 m with running shadow statistics (also saved every
minute to `<lane map root>/shadow/<start time>.json` while Shadow is on). The car is carried by wheel speed and yaw rate
(`localize.Pose`); each GPS fix only trims the position (10 %) and heading (15 %, less while turning, where the GPS
bearing lags by up to 30 degrees), let in over a second, and the kinematics carry on for 10 s without GPS. The heading is
then corrected by the slope between the model's confident lines and the map's. Across the road the drive is placed as `mapmatch.py` places
whole drives:
the model's lines and edges at the car against the map's at every correction within 12 m, summed over the last 200 m
with the correction allowed to drift (GPS's moves ~0.2 m/s), decided only when it fits and no other minimum more than
1.2 m away fits nearly as well. Within the decided basin each frame's own lines set the exact place.

The two steering modes act only through Blendful (`starpilot/lane_map/assist.py`, called in modeld): they replace or
blend the lane lines Blendful reads, never modelV2. The map is used only while valid, confident (>= 0.3) and under
300 ms old, and is dropped for 2 s whenever a confident model line disagrees with the map's by more than 0.5 m.
`starpilotBlendfulState.laneMapUsed / laneMapFilled / laneMapReason` log what it did.

Replay of route `12` against a map built from the other eight drives (leave-one-out, `export.py` on eight dirs):

| | |
|---|---|
| valid | 24.7 of 39.1 km moving (63%); most of the rest is road the other drives never covered (`offMap`) |
| map minus model, 10-30 m | median 0.08 m, p90 0.28 m, 4.7% over 0.5 m (mostly 0.5-2 m: splits, merges, intersections) |
| at 40 m, model line p > 0.7 | median 0.11 m, p90 0.37 m |
| confidence | median 0.72 |
| update | 0.4 ms median on a laptop |

Before the drift allowance and per-frame placement it was valid on 20% with a p90 of 0.79 m: GPS's error across the
road moves 0.4 m in 5 s, so a fixed correction over 200 m smeared it.

Until 2026-12-23 the car was placed at its latest GPS fix instead of being carried by its kinematics. Fixes come at 1 Hz
and step 0.2 m (p95 0.6-0.8 m) against the wheels, so the drawn lines jumped once a second and slid back. Four drives
replayed against map 20261218-143222, before and after (70 and 72 were not used for tuning):

| route | line step on a new fix, median / p95 (m) | map minus model over 0.5 m | valid | dropouts |
|---|---|---|---|---|
| 70 | 0.179 / 0.666 -> 0.005 / 0.020 | 6.0 -> 1.0 % | 56 -> 61 % | 82 -> 27 |
| 72 | 0.239 / 0.777 -> 0.006 / 0.021 | 7.7 -> 0.8 % | 69 -> 72 % | 83 -> 20 |
| 75 | 0.194 / 0.715 -> 0.006 / 0.022 | 11.1 -> 2.0 % | 33 -> 41 % | 106 -> 28 |
| 76 | 0.167 / 0.607 -> 0.005 / 0.021 | 2.4 -> 1.1 % | 33 -> 37 % | 62 -> 23 |

A decided lane is now also kept through ambiguous stretches for 200 m, at a confidence too low for Fill Gaps and Blend.

New in `params_keys.h` and the cereal schema: `libparams_c.so` must be rebuilt for the settings to save on the device,
and loggerd (services.h) for `starpilotLaneMapState` to be logged.

## Next

1. The merge should reject a drive whose line is 0.5-1 m off the others rather than average it in (a weighted median
   per cluster, or a gate against the consensus). Drive 14's km 1-2 above is probably one.
2. Matched drives on roads the map does not have yet are tied to each other only by the `--onto` fallback, and a drive
   half on the map is not: run `build.py --joint` once in a while.
3. Planner: the live match and its validity are in place (above) and feed Blendful. Next: Shadow drives on more roads,
   the disagreement tail (lane splits and merges, where the map's line tracking can pick the other branch), and
   showing the shadow statistics in Galaxy.
