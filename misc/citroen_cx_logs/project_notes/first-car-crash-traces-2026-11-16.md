# First car crash traces on the crash-trace build (16 Nov 2026): firmware reading

Analysis only.
- **Firmware:** crash-trace ELF on the build machine, `~/cx-p1-firmware-2026-11-13-crash-trace/rusefi.elf` (same md5 as `~/src/rusefi-cx-p1-isr/firmware/build/rusefi.elf`).
- **Reports:** `DataLogs/teeth/2026-11-16_1308__00001_fail_HardFault.txt` and `00002_fail_OSpanic.txt`.

## Short answer

**Neither crash can be produced by the code as compiled when the CPU executes it correctly.** Both need a state to change with no instruction writing it:
- **Crash 1:** the return from the scheduler interrupt (TIM5) read its return frame from 0x30 bytes above where ChibiOS had just put it. 0x20000218 vs 0x20000248 is two bits.
- **Crash 2:** ChibiOS's interrupt-state counters were correct when the fast-ADC timer interrupt (TIM6) entered. They were wrong 1–3 µs later at TIM6's first lock, with no code touching them in between.

**Taken with the old crashes, the corruption takes a different form each time.** That points to random corruption at a fixed delay after the coil switch-off, not to one software defect in TIM5's exit path:
- 00005: a bad GPIO value read in `shaft_callback`, i.e. inside the hand-over, not at TIM5's exit;
- 00007: SP inside the edge queue;
- 00001/00003: garbage exception returns;
- now: a stale-stack return, and an impossible counter value.

**The ~19–20 µs delay fits both readings:**
- it is the length of the spark-off TIM5 call;
- it is also a plausible time for a coil-on-plug secondary to reach breakdown (typically 10–30 µs; not measured on these coils).

So the timing alone does not separate them. A build that adds 20 µs to the end of the spark-off call does.

## Crash 1 (HardFault, IACCVIOL at 0x55555554)

**The stack is the CAN RX thread's.** SP 0x20000248 is in object `canRead` (0x20000000, DTCM):
- working area 0x20000008–0x20000348 (832 bytes);
- `thread_t` at 0x20000348: name "CAN RX", prio 134, state 1 = CURRENT, saved `ctx.sp` 0x2000025c;
- not the idle thread.

**Sequence:**
1. The CAN1 interrupt (−11.25..−8.0 µs) woke CAN RX and switched to it from the idle thread.
2. CAN RX was running `CanRead::ThreadTask`, passing a received frame along the listener chain: r3 = vtable of `CanListenerTailSentinel`, 0x2003b758 = `tailSentinel`.
3. TIM5 interrupted it at −3.5 µs and stacked an extended frame at **0x20000280**: pc 0x002672ca, lr 0x002672d1, xpsr 0x21000000, both pc and lr in `ThreadTask`.
   - That frame was written after CAN RX's last switch-in: it overwrites the s25..s31 area of the context save CAN RX made when it went to sleep (at `ctx.sp` 0x2000025c).
4. ChibiOS's IRQ epilogue (`__port_irq_epilogue`, 0x0021b204) computes PSP − 0x68 → **0x20000218** for its fake return frame.
   - It writes xpsr, fpscr and pc there with the same register r3, sets PSP, then `bx lr`.
5. **The fault frame shows the hardware returned from PSP = 0x20000248.**
   - The returned registers are the stale contents there: r0 9, r1 3, r2 0xa0009, r3 0x13, r12 0x55555555 (stack fill).
   - lr 0x002116df = CAN RX's s16 save slot, at 0x2000025c.
   - pc 0x55555555 = CAN RX's s17 save slot (fill; the thread never uses s17).
   - The same 0x002116df sits in the s24 slot at 0x2000027c.
6. **That return was TIM5's own.** TIM6 was due at +7.75 µs (period 100 µs: −192.25, −92.25) and was pending. After the SVC handler unlocks, the return would tail-chain into TIM6, and TIM6's entry would be recorded; it isn't.
7. **Correct execution can't produce it.** Between `msr PSP, r3` and `bx lr` there is only `ldr`/`cmp`/`str [r3,#24]`, and the pc store uses the same r3. So PSP ≠ the value just written: 0x20000218 → 0x20000248, bits 4 and 6.

**Addresses:**
- `0x002116df`: inside libgcc `__gnu_unwind_execute`. Not a live return address; it is a value CAN RX keeps in FP registers. GCC spills integers to s16–s31 under hard-float.
- `0x002672d1` / `0x002672ca` / `0x00267269`: `CanRead::ThreadTask`.
- `0x00279f35`: `chibios_rt::_thd_start`. `0x002117b7`: `__port_thread_start`.
- `0x00273a8f`: `__idle_thread` entry | 1. This is the idle thread's r4, set by `__port_thread_start`; here it is a stale FP-register value in CAN RX's frame.
- `0x0808bf58`: vtable for `CanListenerTailSentinel`. `0x200003b8`: inside `canRead`.

## Crash 2 (ChibiOS panic SV#6, chsys.c:220 = chSysHalt)

**Call chain on the main stack** (`.mstack` 0x20020010–0x20021010):
- `Vector118` (TIM6; EXC_RETURN 0xffffffed at 0x2002100c, i.e. entered from thread mode, extended frame);
- `fastAdcStartTrigger` (pushed r3 = callback 0x00248609, r4 = 0x00273a8f, lr = 0x0021b473);
- `chSysLockFromISR` (lr 0x0024860f) → `__dbg_check_lock_from_isr` → `chSysHalt` (lr 0x00219379).
- **The interrupted thread was the idle thread:** r4 = 0x00273a8f is the idle entry pointer that `__port_thread_start` leaves in r4.

**The check:** SV#6 = `isr_cnt <= 0 || lock_cnt != 0` (`ch0.dbg` at 0x20022514/0x20022518).

**TIM6's own prologue ran SV#8 just before** (`isr_cnt < 0 || lock_cnt != 0`, then `isr_cnt++`) and passed.
- Between the two checks run only `gpt_lld_serve_interrupt` (SR read/clear, state check, callback load), then `push {r3,r4,r5,lr}` and `bl chSysLockFromISR`. `fastAdcStartTrigger` locks first thing.
- Nothing there writes `ch0.dbg`, and no interrupt preempted TIM6 (the trace shows none).
- **My hooks** run before SV#8 and after SV#9. They write only backup SRAM and `isrTraceCursor` (0x2003cb7b), far from `ch0` (0x20022480–0x2002251f).
- **TIM5's exit path:**
  - SV#9 passed, so `isr_cnt` went 1→0;
  - the epilogue and SVC handler touch only BASEPRI and PSP;
  - the preemption path's lock and unlock checks are balanced.
- So nothing can leave a counter wrong for TIM6 that SV#8 would not have caught.

**Which counter was wrong is unknown:** the report doesn't dump `ch0.dbg`.

**The same signature existed before the trace hooks:** the 10 Nov build had four hard faults 18–19 µs after coil-off, and 30 Oct had SV#9.

## Idle thread stack

- `ch_c0_idle_thread_wa` is 552 bytes at 0x20025428. About 432 bytes remain after the 120-byte `thread_t`.
- **Worst case:**
  - TIM5's extended frame: 104;
  - `__port_switch_from_isr` and `chSchDoPreemption` frames: about 24;
  - `__port_switch` context save: 100;
  - one EXTI extended frame on top: 104;
  - total about 332, so it fits with about 100 bytes spare.
- The fake frame is popped before this and reused by the SVC frame.
- **An overflow would hit `acPressureSensor`** (0x20025400), not kernel state.
- `threadsinfo` on the console shows the real headroom.

## Why the spark-off TIM5 call is 19–20 µs

**Timing:**
- The coil switch is 3.25–3.5 µs into the call: interrupt entry, scheduler dispatch, breadcrumb.
- **After the pins** (`fireSparkAndPrepareNextSchedule`):
  - tooth-log entry (SD trigger log on);
  - dwell ratio (float);
  - `prepareCylinderIgnitionSchedule` (timing, dwell and angle math for the next cycle);
  - `onSparkFireKnockSense` → `scheduleByAngle` (a sorted insert into the scheduler queue; it runs whether knock is enabled or not);
  - then the scheduler re-arms TIM5.
- Coil-on and injector actions only set a pin and schedule one event. So 16–17 µs after the coil switch is plausible; my earlier 4–10 µs estimate was wrong.

**`max_scheduler_callback_us` 59 is wall time** for the whole TIM5 callback (as far as I know). It includes preemption by the hand-over (priority 3, up to 35 µs here) and several actions due at once. It is not the spark-off's own work.

## Cheapest separating test

**A build that adds a fixed 20 µs busy-wait at the end of `fireSparkAndPrepareNextSchedule`,** after everything else and after the coil switch.

**Predictions:**
- **Firmware exit path:** faults follow TIM5's end to about 38–40 µs after the coil switch, still after `coil_event_isr ... t_out`.
- **Spark upset:** faults stay at about 19–20 µs and now fall inside the TIM5 call (`coil_event_isr t_out=open`).

**Side effects:** events due in those 20 µs run up to 20 µs late (0.12° at 1000 rpm). The hand-over and EXTI still preempt. Two crashes decide.

**No tune setting separates them:**
- the knock window is scheduled regardless of the knock setting;
- SD trigger log off shortens the call by about 1 µs only.

**Two more things worth doing:**
- **Optional in the same build:** dump `ch0.dbg`, PSP/MSP/CONTROL, FPCCR and FPCAR in the panic and hard-fault report.
- **Without a build:** scope the coil's control line together with an HT pickup to measure the breakdown delay.

**Errata:** 838869 (store-immediate before exception return), which matches the epilogue's last two instructions, is listed for Cortex-M4 per Arm/ST/NXP secondary sources, not M7. I found no Cortex-M7 r1p0 erratum that fits.
