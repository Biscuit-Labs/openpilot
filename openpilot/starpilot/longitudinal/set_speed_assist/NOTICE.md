# Set Speed Assist: provenance and license

Set Speed Assist (SSA) is ported from zoompilot's `e2e_set_speed` package
(`openpilot/sunnypilot/selfdrive/controls/lib/e2e_set_speed/`), commits `e6baf0b50`
(Set Speed Assist, lift-only toward chill's answer) and `2e9506a87` (approach pace and plan fade).
The algorithm and every constant are unchanged, except the two changes below that follow zoompilot's later `e2e_set_speed/controller.py`
(candidate rise limit, `lead_launch`). Copyright (c) 2026-, Zeph Leggett (zoompilot).

zoompilot's `LICENSE.md` is the sunnypilot Custom MIT License (Copyright (c) 2024, Haibin Wen, SUNNYPILOT LLC),
which requires permission for commercial, for-profit or closed-source use and requires these acknowledgments:

- This software is licensed under a custom license requiring permission for use.
- This project uses software from Haibin Wen and SUNNYPILOT LLC and is licensed under a custom license requiring permission for use.

Contact sunnypilot Support for permission requests.

## Differences from the zoompilot source

- `op_long_cruise_jerk` is a local copy of zoompilot's `smart_cruise_control/limits.py` table
  (`[0, 10, 25, 40] m/s -> [1.6, 1.2, 0.8, 0.6] m/s^3`), the same numbers as this tree's `J_CRUISE_VALS`.
- The `LongitudinalPlanZP` telemetry struct and its `fill()` are dropped (no cereal change).
- The enable flag is the param `SetSpeedAssist` (default off), re-read every second by the controller itself.
- `hook.py` is new: one helper both longitudinal planners call at the Accel Boost site.

## Later changes from zoompilot's `e2e_set_speed/controller.py` (reference copy: later than `2e9506a87`)

- Candidate rise limit: the lifted candidate (`a_model + lift`) rises at most `RISE_JERK` = 0.2 m/s^3 (`LAUNCH_RISE_JERK` = 0.6 behind a
  launching lead), replacing our `REENGAGE_JERK` limit on an `authority` state and the cruise-jerk limit on the lift. The lift still
  eases off at `LIFT_FALL` and drops in one frame when the model brakes. `authority` and `REENGAGE_JERK` are gone; `op_long_cruise_jerk`
  is kept only for its test of the planner's jerk table.
- `lead_launch` and its constants (`LAUNCH_*`): below `MIN_SPEED` the gain may come on behind a lead that is driving off. Held by
  `modelV2.action.shouldStop` and either blinker.
- 
### Where we differ from zoompilot in `lead_launch`

zoompilot trusts `lead.radar` (a Mazda radar). On Honda Bosch-A that flag only says the lead came from the 0x280-0x2FF object list, which is the
camera's (docs/BOSCH_A_OBJECT_LIST_IS_CAMERA.md). Our "confirmed" lead is `leadOne.present and leadOne.radar` AND comma vision agreeing: `modelV2.leadsV3[0]` has prob >= `CONFIRM_MODEL_PROB` and its range
(x - `RADAR_TO_CAMERA`) is within max(`CONFIRM_DIST_TOL_M`, `CONFIRM_DIST_TOL_FRAC` x dRel) of `leadOne.dRel`. A lead the XCP bridge carries over a list
dropout also counts. There is no XCP-pairing flag on this base yet; porting the `xcpLeadAccel` publisher is a later change.
The lead's acceleration is `aLeadK`. `lead_launch` also needs the Honda lead gate (`lead_gate`) and never runs while `lead_slowing` holds. See
`lead_confirmed` in controller.py.
