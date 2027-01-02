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
  node so the system is banded: a few seconds per drive. It is solved by banded Cholesky, with the scales and biases
  handled as a Schur complement (the heading solve too, since 2026-12-24). SuperLU in natural order segfaulted on `12` (43 min, 77k unknowns), and COLAMD did
  not finish within minutes. On `0f` the new solve matches the old trajectory to within 1.5 cm.
  The device is `LEVER` = 1.95 m ahead of the rear axle, which is the point that follows the wheels: in a turn it swings
  out by that much times the turn. Leaving that out bent every turn (GPS residual over 219 turns 0.84 m without, 0.74 m
  with; 14 of 15 drives better). GPS positions lag 0.62 s (`GPS_POS_LAG`; 0.57-0.66 on 20 drives), bearings 0.5 s. Tires grow with speed
  (`geometry.ground_speed`: -0.28 % at 12 m/s, +0.16 % at 32). `odometry.MODEL` is saved with each trajectory: ones of
  another model do not line up in turns, and `cloud/build.py` rebuilds them and solves every drive again.
- `lanes.py`: per camera frame, the ego lane center and width, adjacent lines, road edges, the lane's direction, and
  the ego lane relative to the first lane of its group. Line probabilities collapse for a few seconds while a lane
  change crosses a line, so lane changes are found by relating the tracked runs before and after each gap in the
  world: the sideways shift of the lane center, curvature removed, in lane widths. The longer the gap, the closer to a
  whole number that has to be, and past 200 m it is not tried: there it was no better than chance. The lines can also jump
  a lane from one frame to the next, the model sure of them throughout; that starts a new run too.
- `compare.py`: how two drives of the same road disagree, laterally and along the road.
- `align.py`: aligns drives jointly. Each drive gets a smooth east/north correction field (knots every 50 m of its
  own distance). Wherever two drives, or one drive twice, cover the same road, linear measurements say how their
  corrections differ:
  - same direction: lane centers (a whole number of lanes apart), road edges, and along-road shifts from one joint
    grade-and-curvature cost per window. A cue only joins a window's cost if it has a real minimum of its own, and a
    window where both cues lock but more than 5 m apart is dropped.
  - same direction, unmarked streets: both road edges together (`street`), where a drive has no lane to compare. Held-out
    blocks of such streets went from 0.85 (p90 3.19) to 0.30 (1.16) m on one set and 0.68 (1.91) to 0.28 (1.05) on another.
  - opposite direction: along-road shifts the same way, with one drive's profiles reversed and negated. Matching
    includes heading, so a drive that went out and back is matched to the right pass. These weigh little (10 m against
    2 m): they are wrong by the same metres for every pair of drives past a place, and at equal weight stretched one road
    by 3 m in 700, one direction forward and the other back.
  - opposite direction, undivided roads: the line left of both cars is the same paint (`center`). It is compared per 100 m, once
    each direction is aligned in itself, and only where both drives see at least 2 m of road beyond it. Past a median or a barrier
    they see none, so divided roads are left alone.
  Slope and curvature priors keep each field GPS-like, and a pull to zero (5 m per knot) puts the map at the drives'
  mean GPS.
  Robust least squares, re-matched and re-solved four times; from the second pass, measurements too far from the
  current alignment are gated out (lanes 1 m, edges 3 m, along-road 8 m). Matches where the roads converge faster
  than 20 m/km are rejected (ramps; one road's GPS error reached 15-20), 35 m/km on unmarked streets, and the priors do not connect across data gaps. `--holdout` solves without every
  other 1 km block of each later drive and scores those blocks. `--onto` holds already-aligned drives fixed and solves
  only the new ones against them, so a new drive costs one pass over the map's drives rather than all pairs again.
- Lanes apart per pair of lane groups, and per stretch of them where the edges say that it changes along the way
  (`stretches`): one lane change missed in `0f` had put 1.5 km of highway a lane off. From the road edges on parallel stretches only, accepted when the left and
  right edges agree on the integer and it is at least 3 standard errors from the nearest half lane (edge errors are
  counted as one independent sample per 100 m). Otherwise it comes through a third drive whose integers to both
  groups are known on overlapping road (A to C to B). Failing that, once aligned, from what the alignment leaves.
  That decision is held from then on, and if the alignment later disagrees the pair is marked a conflict and its lane
  measurements are dropped. What is still open then gets the likeliest whole number (`nearest`), by GPS, what the edges hint at,
  the stretch before and after and other drives, the clearest pair first: between two lanes a drive is wrong for sure.
- Curvature is taken from the car's heading `LEVER` further on: the car has the road's heading at its rear axle, and
  positions are the device's. Grade belongs between the axles, and both are measured a little late (`CURV_LAG`,
  `GRADE_BEHIND`, `GRADE_LAG`). That cancels between drives in the same direction and doubles between opposite ones, whose
  locks were 2.0 m (curvature) and 3.3 m (grade) off what the drives of one direction agree on; now 0.6 and 0.5.

Check of a map: each drive against a map of the others, at its aligned position. Over 200 m or so, do its own lines and
edges fit better somewhere else? On 20 drives (273 km on roads of others) 5.5 km did, by more than 1 m, before the lane
stretches, the ramp limits and the opposite directions' weight above; 2.4 km do now.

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
  stayed unresolved (since 2026-12-29 such a pair gets the likeliest number). One (`14:1` / `7b:4`) is held from the
  alignment: its edges were at 2.8 standard errors, just short of 3. The integers depend on the lane groups, which follow the trajectory. Compare them within a run, not
  across odometry versions.
- Route `10` fits a +1.2 % yaw scale; every other drive is within +-0.5 %. Its alignment is unremarkable.
- Opposite-direction along-road is the weakest measurement: held out 2.1 (5.3) m, and 20 % of windows are false locks
  that the gate drops.

Open:
- Lane integers on short stretches still rest on 3-4 standard errors. Two more drives over the `0f:6` merge would
  settle it.
- Opposite directions of a divided road are tied along the road only. A lateral tie needs a feature both see in the same place,
  such as a barrier the model reports reliably. (Undivided roads: the center line, since 2026-12-29.)
- `LEVER` is this car's and this mount's. Another car needs its own; cameraOdometry's sideways speed over its yaw rate
  gives it (1.94 m here).
- Where no edge is seen, how many lanes apart two drives are is only the likeliest number. GPS alone gets it right on 70 % of the
  length; how many lines each drive sees to either side would tell more.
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
dropped.

On an undivided road each direction sees the other's lines too. `drawn_once` keeps the better copy: a line of the lane driven in
before one of a neighbor lane, a right edge before a left one, then the one with more drives. That is for the drawn lines only. The
`road` features, which the car matches against, keep what was seen from their own side.

### Lines drawn twice (2026-12-29)

- **Both directions of a two-way road.** Each direction's lines sit about 0.4 m too far to that car's right, so they never came
  together, however many drives there were. On 26 drives (587 km), 63 km of lines had a copy from the other direction 0.6-2.2 m
  beside them; with the center line as a tie and `drawn_once`, 12 km do. Along the road the opposite direction got a little worse
  (held-out median 2.10 to 2.38 m).
- **A drive half a lane off.** Where nothing settled how many lanes apart two drives were, their lane lines counted for nothing: the
  drive stayed where GPS had it, and drew its own set of lines between the others'. The live map had about 10 km of that. On 31 drives
  (293 km of road) 3.1 km were half a lane off, 0.9 km with `nearest` and the center line; in the `road` features 2.8 and 0.8 km.
- Held out, with both: lanes 0.153 (p90 0.88) to 0.141 (0.82) m, edges 0.467 to 0.447 m. The car's live match on six unseen drives
  (82 km) is the same (valid 88.7 and 88.6 %), and so are its turns within noise. It is the picture that gets better, not the driving.
- Tried without success: matching the whole pattern of lines between directions (it tied divided roads a lane off), and moving live
  GPS 0.4 m left (no effect on the match).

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

- Bends: heading is smoothed over 20 m on straights, 4 m in bends (`bend_smooth`), with a point every 4 m there. At 20 m
  the map had 56 % of the driven curvature at radii of 20-40 m and 76 % at 40-80 m; now 96 % and 102 %.
- A drive off the others' median is turned down in the merge (`geometry.consensus`), from three drives on. On held-out
  drives it is neutral overall (edges 0.391 vs 0.395 m, lines 0.301 vs 0.300 m).

## Turns

A road's axis cannot describe a turn from one road onto another, so `turnpaths.py` gives turns a layer of their own:
`turn` features, the path of the rear axle through the turn every metre, with heading, curvature and both curbs.

- Every stretch of a drive that turns 25 degrees or more tighter than R = 120 m is a pass. Passes that enter and leave by
  the same lanes are one turn. Its path is the weighted median of theirs. A pass the driver steered or corrected counts
  four times one the car drove by itself: otherwise the map learns the car's own understeer.
- That needs `cs_lat_active` and `cs_steer_pressed`, in extracts since 2026-12-24. Passes from older extracts count as
  unknown, and **Turn Assist does not steer by a turn no known driver-steered pass went through**. Extract the rlogs
  again (`extract.py`) or drive the turn once.
- On the 15 RDX drives: 165 turns, 128 of them with a driver-steered pass, 35 with more than one pass (0.9 of 7.9 MB). A pass
  is 0.47 m (p90 1.37) from the path of the others. With `71`-`75`: 218 turns, 179 with a driver-steered pass.
- On the way out, a turn carries the line to the oncoming lane (`o`), where drives came the other way and a line was seen
  between. The car takes it for a curb on its left, and a path over it is moved back by up to 0.5 m. Held out on 20 drives, 30 %
  of the turn paths have one. On straights with a line, 99 % of oncoming drives are beyond it; on unlined streets 53 % of
  right turns with the car steering and 38 % by hand end where others came the other way, so nothing is claimed there. In the closed loop below it
  changed little: 2 of 85 turns kept over 0.1 m further from the line, none closer. The body went over it in 5 of 51 engaged
  turns for the model alone and in 3 with Turn Assist, with or without this. Those 3: over 3 m/s² already, a poor place, and a
  live match lost in the turn.
- In sharp turns the model sees the left curb 5 % of the time and the right one 22 %, so the driven path is most of what
  is known about where the car fits.

## Map matching

`mapmatch.py` aligns a new drive against the roads rather than against the drives behind them (`align.py --onto`),
with the same correction field and `align.solve` (the map is a fixed drive with zero correction). Laterally, the
drive's lines and edges at x = 0 against the map's: lines repeat every lane, so a shift is decided per 200 m, only
where the best shift beats any other more than 1.2 m away by 2x (edges and the outer lines decide), searched over
+-12 m on the first pass and +-1.5 m after. A window that fits two lanes as well takes the likelier on the first pass, by GPS and
by the decided windows within 1 km. Each sample in a decided window then gives its own shift. Along the road,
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

The **Lane Map** page (Driving Controls on the device, its own section in Galaxy) has seven settings, all off by default
(`starpilot/lane_map/settings.py`):

- **Shadow Mode** (`LaneMapShadow`): match each drive to the map and log map against model. Never steers.
- **Show Map Lanes** (`LaneMapOverlay`): draw the map's lines (amber) and edges (orange) on the driving view while matched.
- **Fill Gaps** (`LaneMapFillGaps`): Blendful takes the left or right line from the map when the model is unsure of it.
- **Blend Into Path** (`LaneMapBlend`, **Blend Strength** `LaneMapBlendStrength`, default 30%): the map's lines are mixed
  into the model's for Blendful.
- **Map Turn Assist** (`LaneMapTurnAssist`, **Map Turn Strength** `LaneMapTurnStrength`, default 70%): turns are steered
  toward the path driven through them before (below). Does not need Blendful. The torque page's Turn Assist is another one.
- **Slow for Mapped Turns** (`LaneMapTurnSpeed`): brakes for a mapped turn the blinker is on for (below). Needs openpilot
  longitudinal.
- **Use Navigation Route** (`LaneMapRoute`): with a route set, prefers the mapped turn the route takes and slows for the route's next
  mapped turn ("The navigation route"). Slowing needs openpilot longitudinal; it works without Slow for Mapped Turns.
- **Turn Line Guard** (`LaneMapLineGuard`): after a turn, keeps right of the line the camera sees (below). Uses no map,
  so it alone does not start `lane_map_live`.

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

The correction is across the road, so at a corner it is about another direction than before. What the lines said fades as the
road turns, and `place.py` (below), which knows the car's place along the road too, says what the correction is across the
next one. Without that 15 % of the 60 m past a corner were matched a lane off, against 0.5 % elsewhere. Twenty drives, each
against a map of the others, over the 254 km where the check above vouches for the truth: valid 94 %, a lane off for 0.6 km
(1.4 km before).

Fill Gaps and Blend act only through Blendful (`starpilot/lane_map/assist.py`, called in modeld): they replace or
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

### Turn Assist

On the 15 drives the driver took over in 92 turns, in 68 of them to steer further in. The car had tracked what it was asked
for (yaw 1.00-1.04 of the request): the request was too small. `turn_assist.py` adds what is missing to the model's
curvature in modeld, on top of Blendful's correction. Its docstring has the law and the limits. In short:

- It exists only while the model's own plan makes the same turn. Cars that drove straight past a mapped turn planned at
  most 0.04 of its curvature, ones that took it a median 1.2; it fades in from 0.15 to 0.35. The map never starts a turn.
- At most 2 m/s² and 0.08 1/m of correction, 4 m/s³, and nothing past 3 m/s² in all. Steering out of a turn is held to 60 %
  of that and of the model's own request. controlsd's own limits come after it.
- It stops short of the inside curb by 0.3 m plus the place's uncertainty, the map's curb or the one the model sees.
- A hand against it ends it; a hand with it keeps it from growing.

At a turn, being 2 m late on the way in is being 2 m wide on the way out, so the car's place along the road matters as much
as across it. `place.py` is a Kalman filter for all of it (position, heading, GPS bias, gyro bias, wheel scale) fed by the
kinematics, GPS and the matched lines. A line reading more than 1 m off may be the wrong lane: it moves nothing until four in
a row agree, and until then the filter claims to know less. A GPS bias over 3.5 m widens the claim too. Leave-one-out on 20
drives, in turns: 0.14 m across (p90 0.43) where it claims under 0.25 m, 0.28 (0.82) at 0.25-0.4, 0.48 (1.05) at 0.4-0.6,
0.71 (1.51) at 0.6-0.9. Turn Assist fades out from 0.4 to 0.9. It was more than 1 m off while claiming under 0.5 m for 29 m
of 254 km (467 m before readings had to agree).

Closed loop, held-out turns of 20 drives (simulated: the recorded model request and its own re-planning, 0.38 s of delay, the
live place errors of that pass), median / p90 in m:

| | model alone | 50 % | 70 % | 100 % |
|---|---|---|---|---|
| the driver had steered further in (21): widest outside the driven path | 1.06 / 3.69 | 0.96 / 2.06 | 0.77 / 1.94 | 0.74 / 2.18 |
| the same, rms off the path | 0.99 / 2.36 | 0.77 / 1.34 | 0.72 / 1.18 | 0.64 / 1.20 |
| left alone (53): widest outside | 0.46 / 1.94 | 0.40 / 1.35 | 0.37 / 1.34 | 0.41 / 1.49 |
| the same, rms off the path | 0.40 / 1.46 | 0.40 / 1.27 | 0.31 / 1.28 | 0.32 / 1.30 |

More than 70 % buys nothing: past it the place's error is steered in as well. Over all 135 turns the worst excursion, either
way, is 0.89 m (median) at 100 %, 0.67 with a perfect place; 15 turns get worse than the model alone by over 0.3 m, 4 with a
perfect place. Over the inside edge: 13 of 100 turns for the model alone, 6 at 70 %. What hurts it is a place 0.7 m too
far left while claiming to be sure, which cuts right turns in: 30 of 100 (at 100 %), against 4 for one too far right.
Driving straight past a mapped turn it acted on 58 of 11,700 frames, by at most 0.5 m/s² (1.0 on five frames that were the
start of the turn after all).
What limited it in the 52 turns where the driver steered further in: 29 had no other pass in the map, 5 none by the driver;
5 the place's uncertainty, 5 the distance from the path (mostly after the driver took over). The model's intent never did. Of
engaged frames in turns with a driver-steered path, 8.5 % had lost the live match: 4.5 % uncertain by over 1.2 m, 3.1 % with the
place wrong. Not fading it while the car is wide toward the line changed nothing: the request was at the 3 m/s² limit by then.

**Place in the turn.** Once the car has turned 8 degrees into a mapped turn, how far it has turned says how far along it is
(`Place.turn`, every 2 m). That moves the place and leaves its claimed uncertainty alone: counted as evidence it made more wrong
places look sure. Second half of engaged turns, p90 error 1.90 -> 1.30 m (median unchanged, 0.46). A turn was live in 93.2 % of
the engaged frames, 91.5 % before; by hand 79.8 %, 77.1 % before. Loss from uncertainty is as frequent as it was.

**Slow for Mapped Turns** (`turn_speed.py`). Lowers the set speed to take the turn at 2.5 m/s², braking at 1 m/s², as for a
navigation turn. Needs the blinker, and the turn seen before it begins; gas or brake ends it for that turn. Closed loop as above:

| | model alone | Turn Assist | with the slowdown |
|---|---|---|---|
| engaged (74): widest outside, p90 | 2.95 | 1.86 | 1.54 |
| the same, body over the oncoming line | 5 | 3 | 2 |
| all (135): widest outside, p90 | 4.77 | 3.59 | 2.22 |
| the same, body over the oncoming line | 14 | 12 | 11 |

It slowed 23 % of the engaged turns by over 0.5 m/s, a median 1.2, and cost 0.2 s (p90). Having to see the turn first loses 12
of 77 real slowdowns; without that there were 4 false ones, by up to 10 m/s, in junctions driven straight through, with it none.

**Turn Line Guard** (`line_guard.py`). For turns with no map. Its gain is small: in all 12 left turns that ended over the
line the car was over it before the camera saw it, so it only brings the car back sooner (9.2 -> 7.8 s over the line in all). It
acted 17 times in 6.7 h, by at most 0.83 m/s². After right turns the car was over the line once in 35; since 2026-12-28 it covers
those too (below).

**Turn Hold** (`turn_hold.py`, part of Map Turn Assist). Below the turn desire speed the left blinker alone asks the model for a left
turn. In a turn lane beside a median that is too early: on route 75 (S.O.M. Center Road onto Vine Street) it came 57 m before the turn
with the curb 2.0 m to the left, and the model turned toward it, up to 20 degrees of wheel at 0.7 m/s, until the driver pulled it back.
Now that request waits while the map has a left turn from this lane further off than 10 m (or 1.5 s) and a curb within 3.2 m of the
car's middle for the next 10 m; meanwhile left steering is capped to stay off the curb. For this the live state has a turn from 60 m
before its path begins (`TurnIndex.coming`), without a shape, so nothing steers or slows by it. The driver steering left ends it.
Replayed on 26 drives against the live map of 2026-12-29, which has most of them in it: of 102 left turns made with the blinker below
6.7 m/s it held in 5, for 11.8 and 6.6 s at Vine Street and at most 1.3 s elsewhere, and the car turned by at most 1 degree while it
did. What the model does without the early request is not replayed; on route 75 it went straight once the request had faded. Left
turns only, and only at a turn and a curb the map has: elsewhere nothing changes.

**None of this has been driven yet.** `starpilotBlendfulState.turnAssist*` logs what Turn Assist did; `turnAssistReason` starts
with `line` and the curvature it added while the guard is on.

New in `params_keys.h` and the cereal schema: `libparams_c.so` must be rebuilt for the settings to save on the device,
and loggerd (services.h) for `starpilotLaneMapState` to be logged.

## Next

1. Turn Assist on the road: compare `turnAssistPathCurvature` with what the driver steers, first at a low strength.
2. Matched drives on roads the map does not have yet are tied to each other only by the `--onto` fallback, and a drive
   half on the map is not: run `build.py --joint` once in a while.
3. Planner: the live match and its validity are in place (above) and feed Blendful. Next: Shadow drives on more roads,
   the disagreement tail (lane splits and merges, where the map's line tracking can pick the other branch), and
   showing the shadow statistics in Galaxy.

## Unpainted streets and turn exits (2026-12-28)

Routes 81 and 82, in a development without lane lines.

- The live heading was refined from painted lines only, so on unpainted bends GPS's bearing, which lags, held it: 3-4 degrees
  off, a metre at 20 m. `Localizer._edge_slope` now takes it from the road edges there.
- The builder took the outermost edge where several overlap, even one a single drive saw. It now needs `EDGE_SHARE` of the
  drives behind the best-seen one.
- Map from 19 older drives, edge gap to the camera at 15 m on unpainted streets, p50/p90: route 81 0.35/0.93 -> 0.17/0.42 m,
  route 82 0.31/3.48 -> 0.14/0.37 m. On six older held-out drives the p90 heading error in unpainted bends fell on all six, the
  median on five.
- Turning on after a turn: in the tightest exits the request falls at 200-300 deg/s, but the angle sent is held to about
  145 deg/s (`TARGET_RATE_DEG_S`, 0.9 of the EPS's own 170), so the wheel is still 100-150 degrees in when the request is over.
  Turn Assist adds to it by turning in harder. Limiting it to what the wheel can take back in time was simulated and dropped:
  the tightest turn ended 0.6-0.9 m wider.

## Routes 87 and 88 (2026-12-28)

Six of the turns were taken over by the driver. In four the map had no driver-steered pass (two off the map, two with only the
car's own), so Turn Assist stayed off and the model asked for 0.003-0.025 1/m where the driver steered 0.06-0.10.

- **Swerving after a turn.** Not the model: the Honda angle sender (`angle_mode.py`). A hard pull on the wheel pauses steering; when
  it resumed, the trajectory took over the wheel's speed (415 deg/s) with 15 % of its braking, and ran past the plan: 43 degrees
  right for a plan of 5 left, at 10 m/s. In 14 routes it ran away from the plan by over 3 degrees on 44 of 156 resumes, by up to 63;
  replayed with the fix, on one, by just over 3.
- **Turning on after the exit.** The wheel comes back toward straight at up to 150 deg/s to 8 m/s (was 120 there), as far as 0.9 of
  the EPS's own limit allows. Excess turning at exits falls 12 % (replayed, the wheel as recorded). The rest is the EPS's 170 deg/s.
- **Early turn-in.** Drivers swing wide before a tight right turn, and Turn Assist held a car that was turning in back onto that line
  (0.008 asked, 0.018 by the model). It no longer does, until 4 m into the turn and unless the inside curb is close. Closed loop, 135
  held-out turns: widest outside p90 3.59 -> 3.41 m, over the inside edge 7 of 100 as before; 3 turns changed by over 0.1 m, one
  better (0.46), two worse (up to 0.49). It would have covered the first half of the moment on route 88, not all of it.
- **Turn Line Guard after right turns.** One of 15 engaged right turns with the line in view ended over it (0.19 m, 0.8 s). In 2.5
  engaged hours the guard adds that one activation (0.45 m/s²) and no other. The right edge was never closer than 0.3 m to the body.

None of it has been driven yet.

### Which path is followed

Where mapped paths of one turn overlap, `TurnIndex.near` took the nearest. On route 85 that swapped a path of 23 passes, two of
them the driver's, for a single pass of the car's own in mid-turn: Turn Assist let go and the driver took over. A path nobody
steered must now be better by 1 m (`UNSTEERED`), and the path held is kept until another is better by 0.5 m (`HOLD`). Replayed on
routes 81, 82, 85 and 88, path swaps fall from 73 to 26, and that turn gets 19 degrees of steering from the assist, not 4.

A path's uncertainty is the car's place across the path where the car is. For part of 2026-12-28 it also counted the place along
the road, as it would be across the path at the middle of the turn. That was dropped: in closed loop on the 135 held-out turns it
left 21 turns over 0.1 m worse and 6 better, and no fewer over the inside edge (10 of 100, 9 without it).

Also fixed that day, before it was driven: the certainty of the camera's lines and edges was averaged over all of them, not each its
own. The inside curb the camera was sure of went unseen in 88 % of those frames, and Turn Line Guard kept 5 of 656 frames with a sure
left line. The held-out turns do not show it, their edges being fed in one by one; `test_each_edge_has_its_own_certainty` and
`test_each_line_has_its_own_certainty` do. And what was asked while the driver steered is forgotten again when steering resumes:
kept, it predicted the car's heading over the next 0.3 s worse (1.7 degrees against 1.3, median of 135 resumes in a turn).

A mapped inside curb can be wrong: in map 20261228-214500, 7 of 68 driver-steered turns have one that would be under the car. It
overrules the driven path by `CURB_SHIFT` (0.5 m) at most, also where it limits steering in; without that Turn Assist gave up on
such turns (route 82 at 847 s, replayed: 6 degrees of steering from it, 14 with the limit). A curb the camera is sure of still
stops it.

Those curbs came from the point 10 m ahead: before a turn the model draws the curb of the road being left straight on, across the
corner, and the path then turns over it. `turnpaths.drop_driven_over` leaves out a curb where the path runs over it (nearer than
0.75 m or beyond the path) and the slope down to it. Local build of 20 drives, 135 turns with an inside curb: under the car in 9
before, 3 after (all over 0.75 m), 2 % of the curb length in turns lost. The same rule on the published map changes 24 turns, 6 of
them driver-steered; route 82 at 847 s then gets 18 degrees of steering from Turn Assist, replayed.

## Routes 89 and 8a (2026-12-28)

The first drives with the changes above, and with other models: `spz_polaris_thuban` (89) and `chronos-1-1` (8a), `ch3` before.

- **Turn Assist and Turn Line Guard were off for both drives**, "not steering" in every frame. They had come to ask modeld's
  `sm.all_checks` for `carState` and `carControl`, which modeld reads at 20 Hz: its frequency check wants 40-120 Hz and never passes. The
  tests set `SIMULATION`, which passes it. `turn_assist.inputs_live` asks for alive and valid only. Replayed (open loop, 70 %), Turn
  Assist acts in 7 of 16 engaged turns on 8a and none of 17 on 89, where no mapped turn had a driver-steered pass.
- **Map lines a lane off.** The nearest map line on each side was taken for the lane's. 2.3 % of the map's points with two lines or more
  have two under 2.2 m apart, a false one, and elsewhere a line is missing and the next lane's was taken. `localize.ego_lines` goes by the
  lines the camera is sure of, else by what can be a lane's width. Route 89: map over 1 m off a sure camera line 0.79 -> 0.08 % of
  readings, over 0.5 m 2.09 -> 1.25 %, valid 83.8 -> 82.9 %; with one sure line hidden, the wrong line given for it 1.03 -> 0.28 %.
  Route 8a is unchanged (3.0 % over 0.5 m, mostly in bends). The false lines are still in the map.
- The matching itself is as good as before that day's changes (both drives replayed through both versions).

Not driven yet.

## Paint: turn arrows, turn lanes and line types from the video (`paint.py`, 2026-12-28)

The model reports lines and edges only, so what is painted between them comes from the drive's low-resolution road video
(`fetch.py --video`, about 2.3 MB a minute). `paint.py` lays each frame on the road by the camera calibration, averages them along the
car's path into a strip seen from above, and finds turn arrows by shape. Arrows in a row become a turn lane: left, right, the same
oncoming, or a center lane (left arrows both ways). 36 km take about a minute. All three drives below were at night.

- Route 89: 113 arrows, about 100 of them real, judged by eye. The false ones are mostly crosswalk bars, glare and smudges, below 0.8.
- Route 8a, not used for the template: 60 arrows, about 4 wrong or doubtful among them.
- Against route 82 where the roads are shared, 10 of 11 comparisons find the same arrow, of the same kind, in the other drive.
- Arrows for straight on and a turn together have a template of their own: 6 found on 89 and 8a, all real. A lane with one is shared,
  not turn-only.
- How many arrows it misses is not known. Where a second drive passed an arrow the first was sure of (0.85), it saw it 15 times of 24.
  A lane's start and end are its first and last arrow, not where it opens.

**Line types** (`linetypes.py`, 2026-12-29). The model says where a lane line is, not whether it is dashed or yellow. `paint.py` follows
each of the model's four lines through the strip and reads it every 4 m, over 36 m of road: how much brighter than the road its paint
is, how much of the way is painted, how well that repeats after a dash's 12.2 m, and its color. On the map each drive votes on the
lines it drove beside, and every line gets the likeliest sequence of looks. It is cut where they change: `t` is `d` (dashed) or `s`
(solid), `col` is `y` or `w`, each left out where nothing is known.

- On 31 drives, 29 of them with video (797 km of lines), dashed or solid is known on 92 % and the color on 95 %. The tiles grow 1 %.
- Checked against the stock Honda camera, which sends dashed or solid for four lines (0x241, 0x244, 0x247, 0x24A on bus 2; in rlogs only,
  and nothing else reads it). The map from video says the same on 95 % of the length both know: 96 % for lines of the lane driven in,
  89 % for those further off. Judged by the share of paint alone, without the rhythm, it was 91 %: worn lines pass for dashed.
- A drive left out agrees with what the others say on 97 % (dashed or solid) and 94 % (color).
- Yellow is judged against the drive's own white, the line right of the car, with a limit of its own per drive: white reads 0.6-0.8 by
  night, and some drives by day show a pale yellow that a fixed limit took for white.
- Not done: the device could put the stock camera's flags into its extracts, which would give new drives a type without video.

**Bumps** (2026-12-30). The strip took the camera to be held level, but over bumps, brakes and gas the car pitches by 0.1 degrees (one
sigma), which moves the road 15 m ahead by 0.3 m along and what is beside the car with it. Each frame is now laid down with the pitch
deviceMotion gives, less its average over 2 s (`bump_pitch`), which leaves the grade out. The map server has it from the drives'
uploads.

- Edges in the strip across the road are 9-20 % sharper on routes 82, 89 and 8a (17 of 18 minutes looked at); with the sign turned
  round they are 12-18 % duller, in all 18. Full strength, no delay and 1-4 s of average are the best there is. Roll changes nothing.
- Against the stock camera's dashed or solid, the line of the lane to the left on 8a is right on 99.3 % of readings, 93.6 % before, with
  17 % more of them. Elsewhere, and on 82 and 89, the lines are right as often as before (within 0.5 points), with up to 5 % more
  readings of the lines beyond the car's own lane.
- Turn arrows are no better: on 89 as many over 0.8 went as came (79 and 78 in all), on 8a six went and eight came, by eye two of those
  false. One of 0.93 on 89 is smeared after a hard bump: where the road itself rises the car tilts with it, and the pitch cannot tell.
  Counting the frames of a jolt less did not bring it back.
- Tried and left out: the model's own lines. At the car, pitch and roll move them by under 2 cm; from 10 m on pitch explains a third of
  the 4 cm by which the lane's width wavers, but with that taken out nine drives agree no better (0.18 m). The live overlay takes its
  height from the model's path, which follows the pitch by itself.

**On the map server** (`cloud/video.py`, `turnlanes.py`, `linetypes.py`). Each build fetches the video and qlogs of drives not read yet
from konik (public routes only, about 3 MB a minute), reads them in a temporary directory and keeps what they show as `paint.npz` with
the drive. A drive read by an older `paint.VERSION` is read again. It stops after 40 minutes and goes on in the next build. The arrows
are placed by the drives' alignment and merged: a third of the drives that passed must have seen one, and a single drive's faint one
counts only in a row with another. Five drives (74, 82, 88, 89, 8a):
224 arrows, 136 after merging, 64 lanes; the same arrow in two drives is 0.58 m apart (median, p90 1.7).

They are published as 'turnlane' features and drawn on the web map (blue left, red right, purple center, dashed where the lane goes
straight on too, faint where one drive's word). Line types are drawn there from zoom 15, and on Galaxy's Lane Map page while its own
drives ("This device") are turned off. **Shown only**: the device ignores both and nothing steers by them.

## The navigation route (`starpilot/lane_map/route.py`, 2026-12-30)

`LaneMapRoute`, off by default. `lane_map_live` lays navigationd's route over the mapped turns. One is on the route if it begins and
ends beside it (12 m), facing its way. Two things follow, and neither starts a turn:

- **Which path.** Where paths overlap, `TurnIndex.near` counts 2 m in favor of one on the route, and keeps to that through the turn.
- **How fast.** The next mapped turn on the route is published up to 200 m ahead (`routeTurn*`), and the planner slows for its shape
  (2.5 m/s²) with navigation's braking and its slowdown setting, blinker or not. It only lowers the speed. Navigation must have a
  maneuver to that side there, so bends are not slowed for; the other blinker or a pedal ends it.

Replayed on six drives (4e, 81, 82, 87, 88, 8a), each against a map of the other 25 (aligned together with them). No route was recorded,
so the route is where the car went, 3 m off and simplified as navigationd does:

- 68 of 92 turns were in the map; 56 of those were seen ahead, from 186 m (median). None of 52 announced turns was not then taken, which
  a route made from the drive itself makes easy. With the line 8 m off to one side or 5 m to the other: the same.
- The mapped speed is 0.3 m/s over what was driven at the tightest point (median; p10 -1.2, p90 2.4), and under navigation's 14 mph in 24
  of 58 turns, there 5.8 m/s.
- **The choice of path changed in no frame.** Two of 69 turns had a second path with another way out, and the right one was already
  taken. 5 pairs of the map's 245 turns are like that. It is a safeguard; the speed is what is gained.

Not driven yet, and not tried with a route that is itself wrong.

### Where a turn lane opens (2026-12-30)

A solid white line divides a turn lane from the lane beside it and begins where it is full width. `paint.opening` follows it back from each
arrow, up to 120 m, and stops where more road than paint has gone by, so the dashes before it do not count. Saved per arrow in paint.npz
(`opens`); `turnlanes.opening` settles it between drives, and the web map draws the band from there, with a bar across it. Shown only.

- The arrow's own white is what the line's color is held against: white lines are up to 1.2 times as yellow as it, a center lane's from 1.3.
  Against the road's color, orange street light hid the difference.
- No opening is given for center lanes, lanes that also go straight on, a line that is yellow, faint or begins out of reach.
- Drives 82, 89 and 8a: 107 of 183 arrows have one, right to 1-2 m in the pictures except far from the car. In 19 of 22 lanes with
  several arrows, each arrow of a drive gave the same place within 1 m. Merged, 26 of 34 turn-only lanes have an opening, 1-38 m before the
  first arrow.
- **More than 4 m from the car the line blurs and is often traced 7-10 m short.** Drives nearer to it are believed first. Where only far
  ones saw it and they agree, or there is one, it can still be short.
- `paint.VERSION` went up (3, and 4 with the bumps above): the map server reads every drive's video again after a deploy. Until then a drive has its arrows and no openings.

### Turn lanes: where to go next (measured on 82, 89 and 8a, nothing changed yet)

- **Missed arrows are not a matter of the threshold.** Of 12 arrows one drive was sure of (0.85), a second one saw 58 % at 0.75 and no
  more at 0.60, where the marks taken for arrows are 9-50 times as many. Within 4.5 m of the car it saw 5 of 6, from 4.5-7 m 2 of 6. So an
  arrow not seen from far across the road should not count against it (`turnlanes.REACH`, 7 m).
- **ONLY and straight arrows** are readable in the strip and not looked for. They tell a turn-only lane from a shared one.
- MUTCD (3B.20) asks for two arrows in a turn lane, one where it is full width and one near the stop line: one alone is a sign of a miss.

## Darting in curves (route 91, 2026-12-30)

Blend was at full strength. In three bends (6:05, 9:14, 32:18) the map's lines ran wide of the camera's on the way in, by over a metre
at 22 m ahead, and held the car out; past 0.5 m apart the map was dropped in one frame, the pull was gone and the wheel went in at once.

- Nothing shifts the map in general: over routes 91, 8a and 89 it lags the camera by 0.02-0.07 s, or 0.4-0.9 m along the road. How far
  along it is, the car cannot tell on a straight; the bend shows it.
- `assist.py` now takes the map's share down from 0.2 m apart to none at 0.5, and lets it come in 1 s and go in 0.5 s, never at once.
  Replayed (the lines' certainty ahead is not logged, so Blendful is repeated only roughly, r 0.88), the fastest let-go in those bends
  falls from 1.3-1.4 to 0.5-1.0 m/s³, without the map 0.5-0.6.
- Most of the pull outward is Blendful's own: 0.40 of 0.50 m/s² at 9:14 is there without a map, 0.27 of 0.46 at 32:18, 0.12 of 0.33 at
  6:05. Over all curves the wobble of its correction falls by 8 % only, 0.038 to
  0.035 m/s²; without a map it is 0.034.
- Turn Assist followed the unevenness of a path's curvature (5:47: -0.26 to +0.55 m/s² within 2 s in a steady bend): below.

Not driven yet.

### An even path (2026-12-30)

A turn's path is fused from a few passes and keeps the small corrections of whoever steered. `turns.even` gives each path, as it is
loaded, the most even curvature that stays within 5 cm of it, so maps already on the car have it too. At 5:47 the path asked for 2.0,
1.8 and then 2.6 m/s²; now it goes from 2.0 to 2.45 without the dip. Closed loop, 135 held-out turns at 70 %, medians:

| | model alone | as it was | within 5 cm | 10 cm | 25 cm |
|---|---|---|---|---|---|
| wobble of all that is asked for, m/s² (under 1 s) | 0.092 | 0.119 | 0.099 | 0.099 | 0.098 |
| wobble of Turn Assist's part | | 0.088 | 0.072 | 0.074 | 0.077 |
| off the path, rms, m | 0.72 | 0.57 | 0.57 | 0.57 | 0.56 |
| worst excursion over 0.1 m worse / better | | | 1 / 5 | 3 / 9 | 9 / 17 |

- The tightest point of a path is 4 % gentler (median), 19 % at the 5th percentile. Over the inside curb: 8 turns, as before.
- The rest is the car's place: known perfectly, Turn Assist's part would be at 0.061.
- Tried and left out: correcting over a longer distance (`SETTLE` 1.2: 18 turns worse, 13 better) and a slower `MAX_JERK` (1.5: 11 and 7).
- `~/lane_map_data/eval_turns/smooth_eval.py` is the simulation, with its turns.

Not driven yet.

## The place in turns: curbs (2027-01-01)

Turn Assist fades where the place is uncertain, and did so in two turns of route 96. Scored with 29 drives aligned together, each replayed
through `Localizer` on a map built without it, in the 347 turns that map has with a driver-steered pass:

- The error is brought along, not made in the turn. From the true pose 12 m before, the kinematics alone end a turn 0.17 m off across (p90
  0.52) and 0.12 m along (0.46). What is wrong along the road on the way in is across it on the way out.
- Before turns the camera is sure of a lane line beside the car in 13 % of the frames. The rest had only the road edge beside it.

`Place.curb` matches the road edges the camera sees up to 12 m ahead with the curbs the map has beside the turn's path. Round a corner they
say where the car is along the road too. At the true pose they are 0.14 m apart (p90 0.38) where the model's std is under 0.3 m and 0.20
(0.55) under 0.6; less sure ones are not used. The oncoming lane's line, which steering treats as a curb on the left, is not matched
(`TurnPath.curbs`). Nothing in the map changes. Settings were chosen on 13 drives; the other 16, with `91`, `96` and `97`, were only scored:

| | 13 drives, before | after | other 16, before | after |
|---|---|---|---|---|
| off across, mean (m) | 0.43 | 0.38 | 0.38 | 0.35 (-8 %, 95 % interval 2-14 %) |
| help given with the place within 0.5 m | 0.63 | 0.68 | 0.68 | 0.73 |
| help over half with it over 0.7 m off | 0.104 | 0.100 | 0.093 | 0.087 |
| turns better / worse by over 0.15 m | | 23 / 8 | | 22 / 8 |
| closed loop at 70 %: widest outside, median | 0.63 | 0.61 | 0.72 | 0.56 |
| the same, better / worse by over 0.1 m | | 23 / 9 | | 19 / 6 |

With a perfect place the last but one would be 0.37. The p90 does not move (3.2 m; 2.8 with a perfect place: those turns are too fast or asked too late).

The worst tenth of turns is still 1.2 m off. They come in about 1 m off along the road (0.4 in the others), and in half of them no curb is seen. Tried for that and left out:

- The road's grade against the camera's pitch over the last 160 or 300 m: the roads are too flat, about 5 % of stretches place the car to a metre.
- Every noise setting of the filter, half and double: none gains more than 2-3 %. Edge readings that share an error, less sure curbs at less
  weight, and taking the turn's shape as evidence: nothing.

Not driven yet.

## Jerky turns and turns not taken (route 9d, 2027-01-01)

Four turns with Turn Assist were hands-off (16:09, 16:25, 17:40, 18:19), but its correction went to and fro in them. Two faults in `turn_assist.py`:

- The live state has a path's curbs at whole metres from the car. Beside a gap in the inside curb, or a corner in it, the nearest one went
  from 1.0 to 1.3 m and back once a metre, and the correction with it: 0.031 to 0.006 1/m in one frame at 16:09. Now the nearest over the last
  metre driven counts (`CURB_HOLD`).
- `MAX_RATE` was 0.25 1/m/s, 660 deg/s of an RDX's wheel, which its EPS turns at 170 at most. At 18:33 the request ran 140 degrees ahead
  of the wheel. It is 0.05 now.

The recorded frames of 23 turns on six routes again (what the old code gives matches what was logged), frame-to-frame reversals over 0.001 1/m:
16:09 from 11 to 5, 16:25 from 15 to 6, all 5.1 to 3.8; largest step at 16:09 0.025 to 0.005. Closed loop on 135 held-out turns, the wheel held to
145 deg/s: 5 better and 4 worse by over 0.1 m, rms off the path 0.58 to 0.60 m, 7 over the inside curb as before.

Not taken: 3:58 and 12:39 had no driver-steered pass in the map. At 3:58 the car was also over 15 mph, the turn desire speed, until the driver
steered, so the model was never asked to turn. At 12:49 it was asked 0.3 s before the driver steered, and the place was uncertain (sigma 0.8). At 2:34
the car was off the map.

Not driven yet.
