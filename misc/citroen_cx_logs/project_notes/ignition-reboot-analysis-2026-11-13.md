# Reboot at the 1+4 spark: ignition-path analysis (2026-11-13)

**Analysis only.** No code changed, nothing built, flashed or pushed.

- **Scope:** the 10 Nov build (`a69f6c0f2a`, signature …2026.11.10…2239111524), which ran on the car for every crash analysed here.
- **References:** `file:line` is that commit, in the build machine `~/src/rusefi-cx-p1-isr`. Addresses are from the build machine `~/cx-p1-firmware-2026-11-10-isr-hardening/rusefi.elf`.

## Short answer

- **Most likely: an electrical upset at the spark breakdown of cylinder 1 or 4.** The CPU notices it at its next exception return.
- **Firmware cause not excluded:** a corrupted exception return at the end of the TIM5 interrupt is still possible. I found no code path that produces any of the four fault states.
- **Falling-edge clash: unlikely.** At the two crash speeds we know, the ring falling edge comes 10–35 µs *before* the 1+4 spark. It is handled and gone long before +18 µs.
- **Biggest unknown:** whether the TIM5 interrupt is normally still running 18 µs after the breadcrumb. My estimate is that it has ended by about +4…10 µs (not measured). If so, all four faults fall after it, yet three show TIM5 or exception-return context.
  - A small instrumented build would settle this at the next crash (see "Tests").
  - A scope on coil 1 would show whether the spark breaks down at about +18 µs.

## Corrections to earlier statements

1. **00007 was not at cranking speed.** In commit `1a39c4d718`'s logs README and in my 13 Nov note, I said the queued timestamps "step by about 0x570 ticks = 348 µs, a ring tooth at cranking speed". That is wrong.
   - The entries alternate rising and falling ring edges: +≈1365 ticks (0.45 of a tooth), then +≈1650 (0.55). That matches the ring duty measured in re_24, with the falling edge at 0.551.
   - The timer runs at 4 MHz (`port_mpu_util.h:26`). One tooth is ≈3015 ticks = 754 µs, so **≈550 rpm, steady**.
   - The README needs a one-line fix (local commit; offered in the wrap-up).
2. **The 13 Nov 13:42 TunerStudio log** has one reboot.
   - **Where:** at a 1+4 event, during a fast run-up (411 → 1700 rpm in 0.7 s, last sample 1866 rpm), 0.77 s after sync. Cranking flag 0. `tools/crash_phase.py` gives this.
   - **"Last warning 9351"** (coil 1 overcharge) was already set when the log started. "Overcharge canceled" did not move during the run-up, so the overdwell path did not run before this crash.
3. **So the known crash speeds are about 550 rpm and about 1850 rpm**, not cranking. The speeds of 00001, 00003 and 00005 are unknown.

## Tooth-phase arithmetic: your figures stand, with one caveat

- **Tooth 0** is the first ring tooth after the stud. The decoder emits ring rising edges only, positions 0..289 per 720°.
- **How the spark is timed:** `TriggerScheduler::scheduleOrQueue` (spark_logic.cpp:478) queues the spark on the tooth whose window contains the spark angle. It fires that tooth's *rising* edge + (spark angle − tooth angle) × oneDegreeUs.
- **Steady speed:** trigger angle 441, fixed 10° BTDC.
  - 1+4 at 71° and 431° = tooth 28 + **0.597** of a pitch.
  - 3+2 at 251° and 611° = tooth 101 + **0.097**.
  - Fixed 10.86° puts them at 0.25/0.75; 11.24° at 0.097/0.597. Both correct.
- **Caveat: the phase drifts.** In the 10 Nov build oneDegreeUs comes from the 720° period, so the phase scales with the speed error.
  - Accelerating, the spark lands later in the tooth: about 0.64 at the 13:42 run-up rate.
  - Decelerating, it lands earlier. re_24 shows 0.47–0.50 cranking and 0.12–0.98 in its run-up.
  - In the 13 Nov build (per-tooth speed) the phase holds within about ±0.1 of 0.597.
- **Gap from the falling edge (0.551) to the 1+4 spark at 0.597:** 0.046 of a pitch.
  - About 35 µs at 550 rpm, about 10 µs at 1850 rpm. With the run-up drift at 1850 rpm, about 20 µs.
  - The next rising edge is 0.40 of a pitch later: 300 µs or 90 µs.
- **Nothing else is near the 1+4 spark.** In re_24 no cam or stud edge falls within 150 µs of any spark, 1+4 or 3+2. The stud sits at tooth 0, 71° away.
- **Firmware differences between the pairs:** only the phase (0.597 against 0.097) and the cylinder and coil indices.

## 1. Timeline from the breadcrumb to +25 µs

**The call chain at the spark:**
1. TIM5 compare → `Vector108` (0x21b408, GPT on TIM5, priority 4).
2. `hwTimerCallback` (microsecond_timer_gpt.cpp:23) → `portMicrosecondTimerCallback` (microsecond_timer.cpp:98) → `globalTimerCallback` (single_timer_executor.cpp:36).
3. `SingleTimerExecutor::onTimerCallback` (:83). It **takes the kernel lock at :86**, so BASEPRI masks priorities 3..15 from here.
4. `executeAllPendingActions` (:95), whose loop at :116–125 calls `EventQueue::executeOne` (:118).
5. `fireSparkAndPrepareNextSchedule` (spark_logic.cpp:212).

**Inside the spark-off handler:**

| t after breadcrumb | What runs | Where |
|---|---|---|
| 0 | breadcrumb: four stores plus `getTimeNowLowerNt` | spark_logic.cpp:220, backup_ram.h |
| < 1 µs | coil 1 and coil 4 pins low | :223–229 → `fireSparkBySettingPinLow` :30 → `setLow` :52 |
| | `getTimeNowNt` | :231 |
| | composite tooth logger entry (SD trigger log on) | `LogTriggerCoilState` :234 |
| | dwell ratio and counters | :236–247 |
| | re-prepare this event for the next cycle (outputs, coilMask, sparkAngle, dwellAngle) | `prepareCylinderIgnitionSchedule` :287, defined :86 |
| | queue the knock window 20° later | `onSparkFireKnockSense` :290 → knock_controller.cpp:248. Knock is disabled in the tune, so the action later returns without sampling. `reentrantFlag` stops inline execution. |

**After the handler:**
1. The executor loop runs anything else already due (an injector event, for example).
2. `scheduleTimerCallback` (:139) → `setHardwareSchedulerTimer` (microsecond_timer.cpp:50; at least 2 µs ahead).
3. The lock is released. A pending hand-over (priority 3) runs **nested here**.
4. `OSAL_IRQ_EPILOGUE` → `__port_irq_epilogue` (0x21b200, 92 B). When returning to a thread that must be rescheduled, it builds a fake exception frame on PSP whose pc is `__port_exit_from_isr` (0x2117ca).

**How long it takes (not measured):**
- **Code sizes on the path:**
  - fireSpark: 584 B
  - prepareCylinderIgnitionSchedule: 544 B
  - executeAllPendingActions: 268 B
  - scheduleTimerCallback: 252 B
  - schedule: 264 B
  - epilogue: 92 B
- **The executor's own figure:** "8us is roughly the cost of the interrupt + overhead of a single timer event" (single_timer_executor.cpp:43).
- **My estimate:** TIM5 returns about **4–10 µs after the breadcrumb** when only the spark is due.
- **The firmware does measure it:** `maxPrecisionCallbackDuration` (microsecond_timer.cpp:34, updated at :105–106). But it is in no output channel and no crash report.

**Normally at +18 µs:**
- TIM5 has already returned and the CPU is back in a thread.
- Exceptions:
  - another action was due within about 10 µs of the spark, so the same loop runs it;
  - the timer was re-armed for something 2–10 µs later, giving a second TIM5 entry;
  - a ring edge's hand-over is running.

**Where the four faults were at +18–19 µs:**
- **00001 and 00003:** an exception return at the end of TIM5.
  - r2 = `__port_exit_from_isr`, lr = EXC_RETURN 0xFFFFFFED (thread, PSP, FP frame).
  - The stacked xPSR word reads IPSR 0x42 = TIM5. The ctx copy says 0x40.
- **00005:** inside the hand-over (`shaft_callback`).
- **00007:** an exception return with SP inside the EXTI queue.

So either TIM5 ran about twice my estimate every time, or the fault is detected at the first exception return after something went wrong. This is the main open point.

## 2. Interrupts active in that window

Priorities come from `hw_layer/ports/stm32/interrupt_priority.h`. The kernel lock masks priorities 3..15 (CORTEX_FAST_PRIORITIES 2: SVCALL 2, MAX_KERNEL 3).

| Interrupt | Priority | Kernel range? | Kernel API | FPU |
|---|---|---|---|---|
| EXTI lines (ring C17, stud C18, cam C5), `CH_FAST_IRQ_HANDLER` (digital_input_exti.cpp:245–273) | 0 (`CORTEX_MAXIMUM_PRIORITY`, :11) | above it: never masked | none. `handleExtiIsr` (:232) takes a timestamp, pushes the queue, sets `NVIC->STIR` (:110) | none (integer; WrapAround62 is lock-free) |
| Hand-over, I2C1_EV (`VectorBC`, :194) | 3 (:25) | yes | yes (trigger code takes locks) | yes (trigger maths) |
| TIM5 scheduler (`Vector108`) | 4 (:28) | yes; runs actions under the lock | yes | yes |
| ADC / TIM6 fast ADC | 5 (:31) | yes | I-class calls | yes |
| UART | 6 (:34) | yes | yes | no |
| SysTick | 8 (:36) | yes | yes | no |
| SDMMC / SPI | 10 (:39–40) | yes | yes | no |
| CAN | 11 (:42) | yes | yes | no |
| USB | 14 (:44) | yes | yes | no |

**Lazy FP stacking:**
- FPCCR has ASPEN|LSPEN set (crt0_v7m.S:162).
- Every kernel-range ISR that uses the FPU reserves the FP frame on entry and fills it on the first FP instruction.
- The priority-0 EXTI handler uses no FP, so it never triggers lazy preservation.

**Core erratum 837070** (a raised BASEPRI takes effect one instruction late):
- ChibiOS applies the workaround only `#if __CM7_REV <= 1` (chcore.h:826). The header says 0x0100 = r1p0 (stm32f767xx.h:178), so the workaround is off.
- **That is the header, not the chip.** The console prints only the device ID ("MCU rev=451"). Reading SCB->CPUID (0xE000ED00) on the car's ECU would settle it.
- **Even if it applied,** the worst case equals a preemption just before the lock is taken. That is harmless here.

## 3. A ring FALLING edge, and TIM5 3–40 µs later

**The path:**
- **EXTI fast ISR (priority 0):** timestamp, push `{Timestamp, Channel}` (16-byte entries, `ExtiQueue<…,32>` at 0x20024328), set I2C1_EV pending. Well under 1 µs.
- **Hand-over (priority 3):**
  - It pops under `__disable_irq` (:200–202) and calls `channels[Channel].Callback` (:216) = `shaft_callback` (trigger_input_exti.cpp:31).
  - `shaft_callback` runs `palReadLine(shaftLines[index])` → `hwHandleShaftSignal` → `handleShaftSignal`.
  - There it runs the tooth logger entry and the noise check. For a CX falling edge, the decoder only mirrors state; there is no scheduling and no angle work.
  - Estimated 2–5 µs (not measured).

**What it shares with TIM5:**
- **Composite tooth logger:** TIM5 writes it from `LogTriggerCoilState`. Both writers are serialised by priority: TIM5 holds the lock, and the hand-over is the higher priority. No interleaving is possible.
- **Scheduler queue:** not touched on falling edges.

**The four nesting orders:**
- **A. Hand-over finishes before TIM5 fires.** No overlap. This is the case at both known crash speeds, with a gap of 10–35 µs.
- **B. TIM5 becomes due while the hand-over runs.** TIM5 waits (4 is below 3 in priority) and tail-chains. The spark is late by the remainder, a few µs.
- **C. The edge arrives while TIM5 holds the lock.** EXTI preempts anyway (priority 0) and pends I2C1_EV. The hand-over runs nested at TIM5's unlock, before TIM5's epilogue. This is the only order where an ISR runs inside TIM5's tail.
- **D. The edge arrives after TIM5 unlocks.** The hand-over preempts immediately, or tail-chains if TIM5 is already returning.

All four are ordinary ChibiOS nesting. Only the outermost ISR builds the fake frame on PSP.

**Against a falling-edge clash:**
- For a clash, a falling edge would have to sit at a fixed small offset from the spark. In fact the gap differs about 3× between the two crash speeds, while the fault delay stays 18–19 µs.
- At +18 µs the hand-over for that falling edge has long finished. The next rising edge is 90–300 µs away.

## 4. shaftLines out of range; SP inside the edge queue

**00005:**
- The BusFault at 0x48271030 is `ldr r6,[r3,#16]` at 0x246aa0 in `shaft_callback`, with r3 = `shaftLines[index] & ~15` = 0x48271020. That is not a GPIO port.
- **Normal path:**
  - `index` is `CallbackData`, stored in `channels[]` when the pin is enabled at init.
  - `shaftLines[]` is written only in `extiTriggerTurnOnInputPin`, also at init.
  - `entry.Channel` comes from the fast ISR's own line number.
- **How it could go wrong:**
  - A bad `Channel` would read beyond `channels[16]` and call a garbage Callback. It would not land in `shaft_callback` with a plausible index.
  - A bad `index` would need `channels[]` corrupted.
  - The value read differs from any GPIO port base in 4 or more bits, so it is not a single bit flip either.
- **Conclusion: no code path.**

**00007:**
- SP = 0x20024330: entry 0's Channel field, inside the queue.
- The popped "frame" is queue data: r0 = 1 (Channel), r2 = 0x00f0de0b (a timestamp), r12 = 1, pc = 0x00f0e36c (the next timestamp), xpsr = 0.
- **What sets SP:** only exception entry and return, function prologues and epilogues, and ChibiOS context switches (the saved `ctx.sp` in `thread_t`).
- **No code stores a queue element's address** anywhere but in a register. A misaligned unstack (wrong FP-frame bit) moves SP by 0x20–0x68 bytes, not into a static object about 13 kB above the stack in 00001 (0x20020fa8).
- **Conclusion: no code path.** It needs a corrupted register or `thread_t`.

**Also, inside the HardFault handler itself:**
- The xPSR copied at entry and the same stack word read moments later differ by one bit: 00001 0x…40 / 0x…42, 00005 0x…2e / 0x…2f.
- The handler runs at priority −1 and nothing preempts it.
- Code does not write a single-bit change into a stacked frame. It points to corruption in the memory or the bus, or to a DMA write.

## 5. Why dwell starts and injector events don't crash at the same rate

**Electrical view: the asymmetry is expected.**
- **Dwell start:** switches the coil on with no current to interrupt, so there is no HV.
- **Injectors:** ≈1 A solenoids with a clamp; far less energy and dI/dt than a spark.
- **Spark:** interrupts about 7 A in the primary, then the secondary breaks down at kV level some µs later.
  - For a coil-on-plug with an integrated igniter, IGBT turn-off plus the secondary rise to breakdown typically takes on the order of 10–30 µs.
  - That is not measured on these ZSE030 coils, but **+18 µs fits.**
- **Why 1+4:**
  - Neither firmware nor trigger inputs single out 1+4 (see the phase section).
  - The physical side can: the coils at the ends of the engine, their loom route after the repair, plugs and leads, and grounds.

**Firmware view:**
- Coil on, coil off and injectors all go through the same TIM5 path, lock and epilogue.
- **What only the spark-off handler does:**
  - logger entry (:234);
  - `prepareCylinderIgnitionSchedule` rewrites `outputs[]`, `coilMask`, `sparkAngle` and `dwellAngle` in the ISR (:287);
  - one extra queue insert for the knock window (:290);
  - the overdwell variant (:189), which cancels through `TriggerScheduler::cancel` and shares `sparkEvent.eventScheduling` with the tooth-scheduled spark (:478–510). That cancel was the site of the 30 Oct null-head bug, fixed in `50702af092`.
- **These are the weak spots.** None of them differs between 1+4 and 3+2, and the overdwell path did not run before the 13:42 crash.

## 6. Bench reproduction (design only; build on the user's go-ahead)

**Rig:**
- A spare uaEFI Pro with the exact crash build (10 Nov) and the car tune, on a 12 V bench supply.
- No coils: LED + resistor loads on B15/B14/B12/B11.
- **Stimulus:** a small MCU board (Nucleo, Pico) generating 145P1:
  - ring square wave at 0.551 duty into C17 (differential into the MAX9924, 1–2 V);
  - stud pulse at gap position 0.35 into C18;
  - cam Hall (open collector) into C5, once per 720°.
- The stim watches coil 1 through the LED load and can inject one extra ring or stud edge at a programmable 0–40 µs after coil 1 switches off (0.5 µs steps).

**Runs:**
1. **Car profiles:**
   - steady 550, 1000 and 1850 rpm;
   - the 13:42 run-up (411 → 1700 rpm in 0.7 s);
   - cranking with ±25% ripple.
2. **Fixed-timing sweep:** 9.0…11.5° in 0.05° steps at 550 and 1850 rpm. This moves the 1+4 spark from before to after the falling edge (−50…+50 µs).
3. **Injected-edge sweep:** 0–40 µs after the 1+4 spark, both polarities.

About 2,000 1+4 sparks per step. The car crashed within a few hundred 1+4 sparks per start, so a clean step is a firm no at the car's rate.

**What to record:**
- reboots, with the breadcrumb and crash report;
- EXTI overflow, `maxTriggerReentrant`;
- fast ADC errors and restarts.

**Reading it:**
- **Crash at a specific delay or phase:** firmware, and that delay names the nesting.
- **Clean across the whole sweep:** a firmware timing clash is very unlikely, and the car's crashes are electrical.

**Cheaper firmware-only variant (needs a test build):** from the spark action, arm a timer that sets `EXTI->SWIER` for the ring line at a swept delay. It tests the same nesting without a stim board, but not the real input path.

## Candidate mechanisms, ranked

| # | Mechanism | For | Against | Confirms | Kills |
|---|---|---|---|---|---|
| 1 | **Electrical upset at the cyl 1/4 spark breakdown** (radiated or conducted into the ECU supply, ground or a signal), noticed at the next exception return | fixed 18–19 µs after coil-off at 550 and 1850 rpm, while the trigger gaps change about 3×; only 1+4, and nothing in firmware or trigger timing singles them out; fault states no code can produce (SP in queue, `shaftLines` value, single-bit xPSR differences inside the HardFault handler); 6 Nov fast-ADC freeze at a 1+4 event; same firmware and tune ran before the loom damage | three of four faults sit at TIM5 or exception returns rather than at random places (they could be where corruption is first noticed) | scope: coil 1 input fall → HT breakdown at ≈+17–19 µs, and a 5 V or GND excursion at breakdown; crashes follow coils 1/4 or their loom when moved to B13/B10; crashes stop with plug or ground changes | no breakdown near +18 µs; crashes stay with the logical event when the coils are moved; bench rig without HV crashes |
| 2 | **Corrupted exception return at the TIM5 epilogue** (ChibiOS fake frame plus lazy FP; wrong frame type or PSP on a nesting at the wrong instant) | 00001 and the 30 Oct crash: same r0–r3 and lr, nearly the same garbage pc, on two ECUs and two builds; faults at exception returns | no path found; doesn't explain 1+4 only, since 3+2 run the same path; doesn't explain SP in the queue or differences inside the HardFault handler | bench crash at an injected-edge delay or a fixed-timing step; the instrumented build shows TIM5 still in its epilogue at +18 µs | bench clean; the instrumented build shows TIM5 ended well before +18 µs and nothing nested |
| 3 | **Falling-edge hand-over clashing with the spark** | the falling edge does come just before the 1+4 spark (10–35 µs), and 3+2 is far from any edge | gap changes 3× while the delay stays fixed; all four nesting orders benign; at +18 µs the hand-over is long done | crashes stop at fixed 10.86° (both pairs 0.25 pitch from both edges), or move to 3+2 at 11.24° | crashes persist at 10.86°, or stay on 1+4 at 11.24° |
| 4 | **Erratum 837070 on older silicon** | the workaround is compiled off from the header, not the chip | worst case equals preemption before the lock | SCB->CPUID reads r0p1 *and* the bench crashes | CPUID reads r1p0 |

## Tests in order of cost

1. **Read the next crash with the 13 Nov build.** The SD `.teeth` now syncs every buffer at cranking (≤100 ms otherwise). It gives the fatal spark's phase, the rpm, and what edges were near it.
2. **On the car, no firmware change:**
   - fixed 10.86° and 11.24° (kills or confirms 3);
   - coils 1/4 moved to B13/B10 (the breadcrumb records logical coils, so a move shows whether the crash follows hardware or the event);
   - scope coil 1 input plus an HT pickup plus ECU GND/5 V against battery minus, triggered on coil-1 fall (confirms or kills 1).
3. **Instrumented build** (diagnostic only; on the user's go-ahead): keep the last about 16 ISR entry and exit times (TIM5, hand-over, EXTI, ADC) in backup SRAM next to the breadcrumb, plus `maxPrecisionCallbackDuration`. The next crash then shows what ran between the spark and the fault. A few stores per ISR.
4. **Bench rig** (above), if 1–3 leave firmware open.
