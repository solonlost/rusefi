# Can the 1+4 reboot be tied to cam sync? (firmware reading, 16 Nov 2026)

Analysis only, no build. Code read on the build machine:
- 16 Oct firmware: `cx-p1-first-start` 7d28c09b23.
- 13 Nov firmware: `cx-p1-isr-hardening` 18b7498cd7. The crash-trace build (6b45ca3d6b) has the same decoder.

Files:
- `trigger_citroen_cx.cpp/.h`;
- `trigger_central.cpp` (`handleVvtCamSignal`, `onCitroenCxCamPulse`, `mirrorCitroenCxState`, `handleShaftSignal`);
- `rpm_calculator.cpp`, `main_trigger_callback.cpp`, `spark_logic.cpp`;
- `limp_manager.cpp`, `engine.cpp` (`getCurrentInjectionMode`), `engine_math.cpp` (`getCurrentIgnitionMode`).

## Short answer

- **The cam edge's own handling is out as a direct cause.** In both builds, a cam edge only updates the decoder's cam bookkeeping and some log values. It doesn't touch:
  - the scheduler;
  - the ignition events;
  - the angle-based spark queue (TriggerScheduler);
  - the RPM;
  - `prevRevolutionStart`.

  The only exception is a parity flip, and "cam re anchors" = 0 shows none happened while running.
- **Tooth 0 after the cam edge does do once-per-cycle work.** It runs about 71° before the spark (6–22 ms), finishes there, and leaves nothing pending for that spark:
  - the RPM update;
  - cam counter check, revolution counters.
- **The stray cam edge at 432° was ignored by the decoder,** in both builds. Only two wrong-revolution edges in a row move the cycle.
  - The edge itself is evidence of interference: an edge on the cam input about 1.2° after a 1+4 spark.
- **A cam edge is always handled by `cam_callback`, never by `shaft_callback`.** 00005 faulted in `shaft_callback`, so it was handling a ring or stud edge.
- **Cam-off running works in the 13 Nov and crash-trace builds** with **`camInputs1` = NONE**. `vvtMode1` = Inactive does **not** take the cam out: the CX hook runs whatever vvtMode is. The tune must keep "Require cam/VVT sync for ignition" = no (firststart has no).
- **The first-revolution bias doesn't change the ranking.** In the cam frame, the first-revolution 1+4 spark is always cylinder 4's compression spark, and it always follows the cam edge and tooth 0. So this log can't separate "cam/once-per-cycle handling" from "cylinder 4 compression". The firmware side has no state that would carry from the cam edge or tooth 0 to the fault 18–19 µs after a spark 7–26 ms later. The electrical reading predicted exactly this bias: the 10 Nov review already had coil 4 as first suspect.

## a. What a cam edge does, and the tooth 0 after it

**Path:**
1. The EXTI fast ISR (priority 0) timestamps the edge and queues it.
2. The hand-over (I2C1_EV, priority 3) pops it and calls `cam_callback`.
3. `cam_callback` → `hwHandleVvtCamSignal` → `handleVvtCamSignal` → (rising edge, cam index 0) `onCitroenCxCamPulse`.

**Decoder `handleCamSync145P1`** (synced, phase known, stud present):

- **13 Nov:**
  - resets `ringTeethSinceCam`, sets `ringTeethBeforeLastCam`, `camMissing = false`;
  - takes the cam position (count + fraction of a tooth) and compares it with the learned position;
  - within half a revolution: sets `lastCamDisagreementTeeth`, nudges the learned position by 1/4 of the error, clears `wrongParityStreak`, sets `lastCamAngle`;
  - returns "no flip".
- **16 Oct:** the same, except that the disagreement is in whole teeth against the previous pulse (see b).

**Then:**
- `mirrorCitroenCxState`: output channels only. The phase flag doesn't change, so no `syncEnginePhase` and no injection rebuild.
- `reportCitroenCxBackup` (13 Nov): warnings only when the stud or cam is missing.
- The generic VVT code in `handleVvtCamSignal`:
  - counters and the tooth-logger entry;
  - `getCurrentEnginePhase` (read only) and the VVT position arithmetic;
  - on 13 Nov, `crankOffset` is forced to 0 for CX.
  - On 16 Oct, `adjustCrankPhase` ran on every cam edge: Single Tooth → `syncEnginePhaseAndReport(2, 0)`. The CX path never increments the trigger synchronisation counter (it stays 0), so nothing shifted. "sync: Phase Re Sync Counter" = 0 in the log confirms it.

**Only a parity flip does more:**
- RPM period restarted at `prevRevolutionStart` (`lastTdcTimer.reset`);
- `m_lastToothPhaseFromSyncPoint` and `expectedNextPhase` moved by 360°;
- `injectionEvents.resetOverlapping()`.

A flip happens in two cases:
- **The first cam pulse after stud sync, when the stud's parity guess was wrong.** This flip isn't counted.
- **Two wrong-revolution cam edges in a row.** This one is counted in "CX: cam re anchors/parity flips", which stays 0.

**Tooth 0 (720-cycle index 0), about 6 teeth (15°) after the 705° edge:**
- **In the decoder:** the same as every revolution start. `prevRevolutionStart`/`lastRevolutionStart` update at both revolutions, at positions 0 and 145.
- **Outside the decoder, once per cycle** (`rpmShaftPositionCallback`, index 0):
  - `validateCamVvtCounters` (a warning when cam edges are missing);
  - RPM from the 720° period. On 16 Oct and 10 Nov this is the only RPM update of the cycle; from 13 Nov it is skipped once ring-tooth speed exists.
  - `setRpmValue` state machine. The injection rebuild happens only when the cranking and running injection modes differ; both tunes have Sequential/Sequential, so never.
  - `onNewEngineCycle` (counters).
- **`mainTriggerCallback` index 0:** a rebuild only if the trigger configuration changed.

All of this runs in the hand-over at tooth 0 and is finished there. The 71° spark's dwell and spark are then scheduled from later teeth, by the same code as the 431° spark's. The only thing the 71° spark inherits on 16 Oct and 10 Nov is a freshly updated RPM, which changes its dwell length; that can't produce a hard fault. The 13 Nov speed fix removes even that.

**Pin order in the breadcrumb doesn't help here.** In wasted spark, both 1+4 events have outputs[0] = coil 1 and outputs[1] = coil 4 (`getIgnitionPinForIndex`: cylinderIndex % 2). So both print "(B13+B10)".

**Use the cam edge time in the crash-trace report instead** (`edge ... input=cam1 ... t=`):
- about −86° → the first-revolution spark (71°);
- about −446° → the second-revolution spark (431°).
- At 1000 rpm: −14.3 ms or −74.3 ms.

## b. "CX: cam disagreement"; a cam edge at 432°

**What it counts:**
- **16 Oct:** whole teeth between this cam pulse's count position (integer, no fraction) and the previous accepted pulse's.
  - ±1 when the edge flutters across a ring tooth edge. The run's 703.45–711.23° spread is 3.1 teeth, so this is routine.
  - The value is rewritten only at a cam pulse. "Changed in the last sample" means a cam pulse came in that sample and landed on a different tooth than the previous one.
  - Compare with the base rate: how often it changes from one cam pulse to the next over the whole run.
- **13 Nov:** the rounded error, in teeth, between the cam edge and its learned position.

**An edge at 432.21° instead of 705** (both builds):
- It is 110 teeth (273°) away, more than half a revolution, so it is a parity error: `wrongParityStreak` = 1 and `lastCamAngle` = 432.21. That is why it shows in the log.
- Disagreement, learned position and cycle are untouched.
- The next good edge (704) clears the streak.
- No flip, no RPM or scheduler change.

**Timing:** 432.21° = tooth 174 + 0.085 of a tooth. A 10° spark at 431.0° is 0.597 of a tooth after tooth 173. So the edge came about 0.49 tooth after the spark command, about 180 µs at 1100 rpm. That is inside the spark's burn, not at breakdown. Check the logged RPM and timing at 127.216 s.

## c. A cam edge just after the 1+4 spark

- **Path:** EXTI (priority 0) → queue → hand-over (priority 3, preempts TIM5 at 4) → `cam_callback` (reads `camLines[]`) → `handleVvtCamSignal`.
- **`shaft_callback`** (reads `shaftLines[]`) handles only trigger input 1 (ring) and 2 (stud). 00005's BusFault was `shaftLines[index]` returning a non-GPIO address inside `shaft_callback`, so that hand-over run was handling a ring or stud edge.
- **00001, 00003, 00007** (exception return at the end of TIM5; SP in the EXTI queue): a cam edge goes through exactly the same EXTI and hand-over path as a ring tooth. Ring teeth do it 290 times as often. Its decoder work is shorter: no `mainTriggerCallback`, no scheduling.
- So a cam edge is no more able to produce these states than a ring tooth, and nothing cam-specific explains them.

## d. Cam-off running (13 Nov / crash-trace)

**Setting: `camInputs1` = NONE.**
- The cam pin isn't enabled, and `handleVvtCamSignal` never runs.
- `HAVE_CAM_INPUT()` is false, so there is no "No Camshaft Position Sensor signals" warning.
- The "Selected engine sync input not configured" check sits inside `handleVvtCamSignal`, so it is never reached.
- `vvtMode1` doesn't matter then.

**`vvtMode1` = Inactive with C5 still set is NOT cam-off.**
- The CX hook (`front == RISE && index == 0`) runs whatever vvtMode is, so the cam still sets phase.
- It also adds a "VVT: event on 0 but no mode" warning per edge.
- The same holds for the 16 Oct code. The 6 Nov "cam-off" test was not cam-off.

**What happens then:**
- **Sync:** the first stud anchors the count. `revolutionFromPreSyncCam` gives −1, so parity is unknown and phase is never known. Stud corrections continue as now.
- **Cam-missing flag:** set after 590 ring teeth (2 cycles). It gives the warning "CX: cam missing, running on ring + stud" (P0341), warning only.
- **Spark:** the tune is already Wasted Spark, so nothing changes: 1+4 at 71/431, 3+2 at 251/611. Individual coils would also drop to wasted.
- **Fuel:** Sequential becomes batch (the CX rule in `getCurrentInjectionMode`). Every injector fires every revolution with half the pulse (`getInjectionModeDurationMultiplier` 0.5).
- **Limp manager:** fuel and spark are allowed without phase only with `isPhaseSyncRequiredForIgnition` = no. The firmware default is yes; firststart has no. The operation mode (FOUR_STROKE_CRANK_SENSOR) isn't one of the "symmetrical" modes that need the cam.
- **RPM:** unchanged (stud and ring).
- **The 720° frame's parity is a coin toss each start.** So the once-per-cycle work at index 0 lands before the cylinder-4 compression spark in some starts and before cylinder 1's in others.

**The 6 Nov 15:40 "no stud edges" on 16 Oct firmware: not caused by vvtMode in code.**
- The stud is accepted because the trigger type is 145P1 (`needSecondTriggerInput`).
- It is counted (`hwEventCounters`, the triggerSecondaryRise channel) before any CX code.
- The stud decoder never looks at the cam.
- 0 stud edges that day was the VR1 input/wiring; the stud came back in the 16:39 log.
- On 16 Oct, `camInputs1` = NONE would also run: stud anchor, phase unknown, wasted/batch. Not tried there.

**What a cam-off run can show:**
- **Reboots keep coming at a 1+4 spark:** the cam signal and its handling are not needed for the crash. Which revolution it was can't be seen without a cam reference.
- **No reboots over a running time comparable to before** (the old ECU once ran 95–97 s between reboots): the cam input or its wire is involved, as a firmware path or as an interference path into the ECU.

## e. Ranking

Unchanged:
1. Electrical upset at the 1+4 spark.
2. Corrupted TIM5 exception return.
3. Falling-edge clash.

Cam handling is not a fourth candidate on the firmware side.

**Physics of the first revolution:** in the cam frame, the first-revolution 1+4 spark (71°) is cylinder 4's compression spark (TDC 1 compression at 441°, from the user's 228 cam-degree measurement). That holds whatever the tune's angle (81 or 441), because wasted spark fires 1+4 at both 71° and 431°. So:
- at 71°, coil 4 fires at compression breakdown voltage and coil 1 at exhaust;
- at 431°, the other way round.

A fault in coil 4's high-voltage path (plug, boot, coil, its ground) would show only at 71°.

**What would change the ranking:**
- **The bias holds on logs with tune angle 81 and with 441:** it follows the physical revolution, not one firmware ignition event object.
- **A crash-trace report whose cam edge is near the fault** (the `edge ... input=cam1` line within about 100 µs of t0): would point to cam-input interference.
- **A cam-off run with no reboots.**
- **A first-revolution reboot on the 13 Nov or crash-trace build:** rules out the once-per-cycle RPM step.

## Addendum (parent's 19-reboot scan)

Scan result: 16 of 19 reboots at the first-revolution 1+4 spark, 3 at the second-revolution one, none at 3+2.

**"Cam disagreement" is rewritten at every cam edge in the normal half revolution,** which was every edge but the 432° one. The log shows a change only when the new value differs:
- **16 Oct:** it differs whenever the edge lands on a different ring tooth than the previous edge.
- **13 Nov:** it differs when the rounded error changes.

So its change before the reboots is no sign.

**The 3 second-revolution reboots (28 Oct 50 rpm, 6 Nov 219 rpm, 30 Oct 852 rpm) argue against a cam- or tooth-0-specific firmware cause.** No cam edge or index 0 comes 86°/71° before those sparks.

They fit the electrical reading:
- coil 4 at compression most of the time (71°);
- coil 1 at compression sometimes (431°);
- both coils fire at every 1+4 event.

Ranking unchanged.

## Bench report: the lone stud edge

`edge line=0 input=trigger2 pin=C18 t=-203808079.5` is a real EXTI interrupt on the stud line, not an unset entry:
- `isrTraceClear` zeroes `ExtiLastNt` at boot;
- only `isrTraceExtiEnter` (the EXTI handler) writes it;
- the report skips lines whose time is 0.

Its time is about the boot time. Most likely the VR1 comparator gave one edge at power-up or when the pin was enabled; it is harmless. To check: after a fresh power-up, `isr_trace` should show one trigger2 edge at about minus the uptime.
