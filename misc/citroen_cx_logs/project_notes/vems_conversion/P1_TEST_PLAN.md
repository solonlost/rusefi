# 145P1 first on-car test

**Firmware:** branch `cx-p1-first-start` on the build machine (`~/src/rusefi-cx-p1`, commit `7d28c09b23`, on top of `cx-variants`). The build is in `../firmware/2026-10-16_cx-p1-first-start/`: `rusefi.bin`/`.srec`/`.hex` plus the matching `rusefi_uaefi_pro.ini`, with the same signature `cx-p1-first-start.2026.10.16.uaefi_pro.1762137480`. It is built, not flashed.

This build also runs 145M1 with that variant's two logged bugs fixed: the RPM dropout when the cam lands just after tooth 0 (10 July log, t = 13.28 s), and teeth lost at speed. That makes it a better choice than the 2 July build even for the M1 first start.

## What changed for P1
- **Crank sync** comes from the first flywheel tooth. **RPM** appears after two cycle starts, with or without the cam. **Spark** fires before the cam pulse (the coil-on-plugs fire in pairs, 1 + 4 and 3 + 2, until phase is known), as long as *Require cam/VVT sync for ignition* = **no**.
- **Fuel:** sequential now falls back to batch on CX until the cam gives phase, and switches to sequential on the cam pulse. Sequential cranking injection is therefore fine; Batch is no longer required. (The README's "no sequential-to-batch fallback" was true for `cx-variants` and is no longer true for this build.)
- **Jitter:** jitter between the flywheel tooth and a nearby ring tooth no longer moves timing. Lost ring teeth are filled in. A single noise pulse on the flywheel or cam input is ignored.
- **New log channels:**
  - "CX: ring teeth per sync"
  - "CX: flywheel phase in ring gap"
  - "CX: cam angle after tooth 0"
  - "CX: count error at last sync"
  - "CX: count corrections"
  - "CX: missed ring teeth filled in"
  - "CX: cam re-anchors/parity flips"
  - "CX: cam disagreement"
- **Composite tooth log:** the flywheel tooth shows up there as **"Cam 2"**.

## 0. Before
- Work through steps 1–4 of the README checklist first (sensors, key-on, bench test, ignition).
- Flash the build. TunerStudio will report a new signature. Use the `.ini` from the firmware folder, or the copy on the ECU's USB drive.
- Load **`CX_Untitled_from_VEMS_P1_logcrank.msq`** (File → Open Tune → accept the differences → Burn). It is the converted VEMS tune with the P1 settings below already applied, and with **injection and ignition disabled**, so the step-3 crank can't fire or wet the plugs.

## 1. Wire the flywheel sensor
- **Flywheel sensor:** it's an E.A. VR sensor (factory docs: the ring-gear and reference-mark sensors are the same make). Connect it to **C18** (VR1+ discrete, for low tooth counts) and **C19** (VR1−).
- **Trigger dialog:** set *Secondary channel* = "C18 VR1+ Discrete for low count wheel", then power-cycle the ECU.
- **Leave as is:** ring gear on C16/C17 (VR2, max9924), and cam Hall on C5 (*Cam mode (intake)* = Single Tooth).

## 2. Settings (already set in `CX_Untitled_from_VEMS_P1_logcrank.msq`)
- *Trigger type* = **Citroen CX 145P1**, *Secondary channel* = C18
- *Require cam/VVT sync for ignition* = **no**. If it's **yes**, fuel and spark are both held until the first cam pulse, which still works but starts later.
- Injection: Sequential or Batch, as you prefer.
- *Trigger Angle Advance*: comes from step 4. For step 3 it's a placeholder (0); the logcrank tune has *Injection* and *Spark* = disabled, so nothing fires.

## 3. Crank without firing, and log
Start the **Composite Logger** and a datalog, then crank for 3–4 s. Check each of these:
- **Teeth in the log:** about 145 ring teeth (Pri) between consecutive "Cam 2" (flywheel) pulses, and one "Cam 1" (cam) pulse per two flywheel pulses.
- **"CX: ring teeth per sync":** 145 on every revolution.
- **Sync:** "We have sync" = 1 after the first flywheel tooth, and "We Know Engine Phase" = 1 after the first cam pulse.
- **RPM:** about 185, steady, with no drops to 0.
- **"CX: flywheel phase in ring gap"** (in ring teeth): ideally between 0.1 and 0.9. Near 0 or 1 means the flywheel tooth sits on a ring tooth edge. The firmware copes with that (the count settles after 6 revolutions), but report the value.
- **"CX: cam angle after tooth 0" = A.** It must stay between **380 and 700**, i.e. more than 20° from both flywheel teeth (360 and 720). Note the minimum and maximum, because the cam drive flutters. If A comes within 20° of 360 or 720, stop and report it: P1's parity rule needs a firmware change for that cam position.
- **If "Cam 2" is missing:** check the wiring and *Secondary channel*.
- **If the flywheel pulse wanders against the ring teeth** by more than about ⅓ of a tooth from one revolution to the next, swap the two flywheel sensor wires (VR polarity) and log again.

## 4. Trigger angle
Let B = A rounded **up** to the next multiple of 2.483°. That's M1's tooth 0, the first ring tooth after the cam edge.

**offset_P1 = (offset_M1 + B) mod 720**

This is the same as `offset_M1 − 2.483 × N` with N = 290 − B/2.483, where N is the number of ring teeth from the first tooth after the cam edge to the first tooth after the next flywheel tooth. You can also count N directly in the composite log: from the first Pri tooth after the "Cam 1" rise to the first Pri tooth after the next "Cam 2".

Worked example: offset_M1 = 227 and A = 545.3 give 545.3 / 2.483 = 219.6, rounded up to 220. Then B = 546.2 and offset_P1 = 773.2 − 720 = **53.2**.

offset_M1 = 227 is still the pulley measurement and hasn't been strobed, so offset_P1 carries the same error. Step 5 removes it.

**Factory stud angle:** offset_P1 is also the factory stud ("nok") position before TDC, to within one ring tooth (the stud sits just before tooth 0). Once step 5 has strobed it, it's the exact figure the Vraagbaak doesn't give. Independent check: lock the engine at cylinder 1 TDC with the locating peg, count the ring teeth between the stud and its sensor, and multiply by 2.483°.

Then enter offset_P1 as *Trigger Angle Advance*, set *Injection* = enabled and *Spark* = enabled, and Burn.

## 5. Start and strobe
- Set *Timing Mode* = fixed and *Fixed Timing* = 10°, then start the engine. It should fire within about 1–2 s of cranking.
- Strobe cylinder 1 and adjust (a coil-on-plug has no HT lead to clamp: clamp the coil's +12 V wire, or use a coil-on-plug extension lead; see the strobe crank's step 2) *Trigger Angle Advance* until the light shows 10°. Then set *Timing Mode* back to dynamic.

## 6. Running log, idle to about 3000 rpm
These are what the channels should show, and the reading that means trouble:

| Channel | Expected | Problem when |
|---|---|---|
| CX: ring teeth per sync | 145 at all speeds. The 288-per-cycle loss in the June logs fits the VR threshold dropping the lowered tooth of an M1 flywheel, which a P1 flywheel (145 equal teeth) doesn't have. | 144 or lower at speed: teeth are being dropped. The firmware fills them in, but report it. |
| CX: missed ring teeth filled in | 0 on a P1 flywheel | climbing |
| CX: count error at last sync | 0 | not 0 |
| CX: count corrections | 0, or 1 (one settle at start if the flywheel tooth is on an edge) | keeps climbing (flywheel or ring signal problem) |
| CX: cam re-anchors/parity flips | 0 | above 0 |
| CX: cam disagreement | a tooth or two either way (cam drive wind-up, a chain wear gauge) | — |
| RPM | smooth, no dropouts | dropouts |
| Fuel/spark cut reason | none | any |

If anything looks wrong, send the datalog and the composite log.

**Fallback:** set *Trigger type* back to **Citroen CX 145M1** on the same firmware and *Trigger Angle Advance* back to offset_M1. With M1 the Secondary channel isn't used.

## Strobe crank: stud-to-TDC angle without the cam
This finds the trigger angle with a timing light, so it doesn't depend on the cam. The cam bolt was moved on 23 Oct, so the 228° cam-edge-to-TDC measurement behind step 4 may no longer hold.

**Tune:** `CX_Untitled_from_VEMS_P1_strobe.msq` is the log-crank tune plus three settings:
- *Spark* = enabled. *Injection* stays disabled, so the engine can't start.
- *Timing Mode* = fixed, *Fixed Timing* = 10°. Fixed mode also applies while cranking.
- *Trigger Angle Advance* = **441**, like all P1 tunes now (75 in the version burned at 13:12 on 23 Oct, 81 at 14:15).

**Where 441 comes from:** two independent methods.
- **16 Oct, all plugs in:** TDC at 61–100° after tooth 0, modulo 180°. The physics model gives about 88°; a calibration on the 10 July log against the 228° measurement gives about 64°.
- **23 Oct, 13:27 and 13:31, plugs 2+3 out:** one dip per revolution in both cranks, so **TDC 1/4 = 81°** (model range 75–89°). This settles 1/4 versus 2/3.
- **Cam (23 Oct, 15:23):** the cam edge is at A = 705.4° after tooth 0, steady to 0.1°. The pulley measurement of 228° to compression TDC #1 was in **cam** degrees, i.e. 456 crank degrees (pressure test with plug 1 out; bolt refitted within a few degrees). So compression TDC #1 is at 705.4 + 456 = **441.4°** in the 720° cycle, and 441 − 360 = 81 matches the speed dips. The decoder always puts the cam in the second revolution, so this frame is the same after every power-up. Strobe to fine-tune.

**Before: mark TDC.** AEI/I.E.I. cars have no timing marks. The workshop manual (op. 210.0/2, "Checking the ignition advance of the I.E.I. system") says to make them as follows:
- Draw a mark on the crankcase, **in the opening next to the flywheel pick-up sensor**. That opening is also where you strobe.
- Remove the plug of cylinder 1 or 4. Jack up one front wheel (on stands) and engage a gear, so turning the wheel turns the engine.
- Find TDC with the locating peg. Turn the wheel one way and mark the flywheel ring where the peg enters. Turn it the other way with the peg still engaged and mark again. **TDC is the average of the two marks.** Paint a white mark on the flywheel ring, opposite the crankcase mark. Refit the plug.
- **No peg or peg hole?** A piston stop in the plug hole (an old plug with a bolt through it) does the same job: touch the stop in both directions and take the midpoint.
- **Degree marks:** count ring-gear teeth from the TDC mark (1 tooth = 2.483°). 4 teeth = 9.9° and 8 teeth = 19.9°. BTDC marks go **ahead** of the TDC mark in the direction of rotation, because they pass the crankcase mark first.

**Steps**
1. Burn the strobe tune: File → Open Tune → accept the differences → Burn.
2. **Timing light pickup.** There's no HT lead, so use one of these. Cylinder 4 works as well as cylinder 1 (its coil fires at the same moment), so take whichever coil is easier to reach.
   - **Spare plug (most reliable, cranking only).** Pull the coil out of its plug well, leaving it on its connector. Push a spare spark plug into its boot and lay the plug on a non-metal surface. Earth the plug body to the block through **one** jumper wire, and clamp the inductive pickup on that wire: the spark current returns through it. If the light doesn't trigger, turn the clamp around (pickups have a direction arrow). The cylinder's own plug stays in, so compression and the speed log are unaffected, and with no fuel nothing is lost by sparking outside. **Never crank with a coil disconnected from a plug:** an open secondary can destroy it.
   - **Quick try, coil left in place.** Clamp the pickup around that coil's own +12 V wire, or failing that its power ground wire, close to the coil. The primary current, a few amps, collapses at the spark, and many inductive lights trigger on that. If it triggers on all four coils (a shared feed), you'll see the mark only on the right pair, which is fine.
   - **For the running strobe** (first start, step 5) use the quick try, or a bought coil-on-plug extension/test lead. With the spare-plug method that cylinder doesn't fire.
3. Start a datalog, then crank for 3–5 s while strobing the TDC mark. Read the angle R, in degrees BTDC (after TDC counts as negative).
4. **New Trigger Angle Advance = old + (R − 10).** With 441, R = 25° BTDC gives 456 and R = 5° after TDC gives 426. Enter it, Burn, and crank again until the light shows 10°.
5. If the mark never shows up near the pointer, check the pickup and the marks first. The plugs-out cranks rule out a 180° error. If the timing scale is short, put a strip of degree marks on the pulley or flywheel so any reading can be taken in one go.
6. The final value is the **stud angle before TDC**, the figure the Vraagbaak doesn't give. Write it into `vems_to_rusefi.py` for the P1 tunes and into STATUS.md.

**Cam check:** if the Hall works now, the same log gives "CX: cam angle after tooth 0" = A. Then **cam edge → TDC = (strobed angle − B) mod 720**, with B being A rounded up to a ring tooth. That is the new value to use instead of the 228° measurement, for example as the 145M1 fallback angle. Check again that A stays between 380 and 700 (see step 3).

**Then the first start:** keep the strobed angle and Fixed Timing 10°, set *Injection* = enabled, and start. Strobe once more while running (step 5), then set *Timing Mode* back to dynamic.

## First start on the cranking estimate (strobe afterwards, on the hoist)
Use this when there's no TDC mark yet. Get it running on the estimate, then strobe from underneath where the flywheel is visible.

**Before**
- **CLT working.** With CLT open the firmware cranks as if at 20 °C, but after the start the warm-up correction drops to 1.0, as if warm (`getCltFuelCorrection`). A cold engine then runs about 20 % lean and is likely to stall.
- **TPS calibrated** (closed and wide open). Flood clear (wide open while cranking cuts fuel) relies on it.
- **The key feed stays up while cranking:** VBatt and "Has IGN voltage" in the log. On 16 Oct it did.
- **Settle 1/4 versus 2/3 first: done 23 Oct (TDC 1/4 = 81° mod 360, confirmed by the cam: 441 in the 720° cycle).** To repeat it:
  - Remove the plugs of cylinders 2 and 3, and unplug the connectors of coils 2 and 3 so they can't fire into the air.
  - Use the strobe tune: spark only, no fuel.
  - Crank for 5 s with a datalog, then run `python3 tools/tdc_from_cranking.py <log> --offset <angle in the tune> --pair14 --fit`.
  - Refit the plugs and coils.

**Tune:** `CX_Untitled_from_VEMS_P1_firststart.msq` is the strobe tune with *Injection* = enabled (sequential once the cam gives phase) at **441**.

**If it doesn't start.** Real advance = 10 + (TDC − angle). Two methods agree within 0.5°, so the angle is unlikely to be the problem: check spark, fuel and plugs first. Only then sweep in 10° steps:

| Try | Trigger Angle Advance | Real advance if TDC is really at 441 |
|---|---|---|
| 1 | 441 | 10° BTDC |
| 2 | 431 | 20° BTDC (only if 441 cranks freely without firing) |
| 3 | 451 | 0° (only if 441 kicks back) |

- The table is now centred on the measured angle; the 1/4-versus-2/3 alternatives are no longer needed.
- **Kickback** (the starter labours or clunks): stop and **raise** the angle by 10–15. Raising it retards the timing.
- **Smells of fuel or the plugs are wet** after several tries: crank with the throttle wide open (flood clear), or dry or change the plugs.
- **When it runs:** hold a fast idle with the throttle (no idle valve yet), don't rev it, and check oil pressure. On the hoist, strobe the 10° mark at the flywheel and correct with the strobe crank's rule: new = old + (reading − 10). Then put the final angle into the converter.
