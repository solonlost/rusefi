# VEMS "Untitled" tune → rusEFI (UAEFI Pro)

`CX_Untitled_from_VEMS.msq` = `CurrentTune.msq` with 41 settings changed (full list and the converted VE table in `conversion_output.txt`). Regenerate with `python3 vems_to_rusefi.py`; `CurrentTune.msq` is only read.

Source: latest Untitled config, unit u004347 fw 1.1.96 (`.../untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.30.06.vemscfg`). Both VEMS units had the same VE table.

## Load it
Flash the `cx-p1-first-start` build first. Then in TunerStudio, connected to the ECU: File → Open Tune → the P1 logcrank file (or this M1 file as fallback) → review the differences → accept → Burn.

## Before the next start attempt
1. **Sensors.** In the 10 July log MAP read 10 kPa, CLT and IAT were open circuit (−49 °C) and TPS was in error. At key-on with the engine off, check: MAP ≈ 100 kPa, CLT and IAT ≈ ambient, TPS 0 → 100 %. If the vacuum hose goes to the UAEFI box, set the MAP input to "On-board MAP" (the tune currently uses D9).
2. **Key-on.** VIgn / "Has IGN voltage" = 1, the main relay (B9) clicks, no fuel-cut code. This tune sets `ignKeyAdcChannel = NONE`. With C3 AUX2 and divider 0 the ECU saw the key as off, which cut fuel and spark in every logged attempt.
3. **Bench test.** Each injector clicks, and each coil-on-plug fires on its own output: B15 = cylinder 1, B14 = 2, B12 = 3, B11 = 4.
4. **Ignition.** Four BERU ZSE030 coil-on-plugs (VAG short coil with built-in amplifier). The tune sets **wasted spark with `twoWireBatchIgnition`**, so pairs 1 + 4 and 3 + 2 fire together and a 360° trigger-angle error can't stop the first start. Dwell is 2.5 ms at 14 V (MaxxECU's VAG figure), voltage-corrected, and 3.5 ms while cranking; the old tune had 4 ms and 6 ms. In the 2025 COP note, pin 4 was left unconnected; check it against the coil's pinout.
5. **Later, fully sequential.** Once it runs, confirm the 228° was measured at cylinder 1's *compression* TDC, then set `ignitionMode` = Individual Coils. If it then won't run, the trigger angle is 360° out: add or subtract 360.
6. **Crank.** You should see about 185 rpm, sync, no cut code, and first fire within about 1–2 s.
7. **Once it runs.** Set Timing Mode to fixed (Fixed Timing = 10°), strobe cylinder 1, and adjust Trigger Angle Advance (227) by the difference. Then set it back to dynamic.
8. **Log.** Record cut code, injection and spark counters, VVT position, and the revolution counter.

## Assumptions to confirm
- **Injectors.** Delphi 660 cc/min, assumed rated at 3 bar and run on a 2.5 bar manifold-referenced regulator, which gives `injector_flow` 600. If the regulator is 3 bar, use 660. The lag table is rusEFI's generic default (at 250 kPa, both rows); replace it with Delphi data when you have it.
- **VE scale factor.** K = 0.591 assumes the injectors fitted during the VEMS era flowed 249 cc/min (VEMS `inj_size`).
- **Trigger Angle Advance 227.** This assumes the 228° was measured from the Hall edge the ECU uses (the rising edge).
- **Charge temperature = IAT** (all tCharge coefficients 1.0), which is how VEMS worked.

## Left out on purpose
- **Not converted:** acceleration enrichment (needs a working TPS; rusEFI's TPS acceleration is off), the VEMS MAT/TPS retard table, idle ignition control, and overrun fuel cut.
- **Software knock is disabled** (it was uncalibrated, with up to 20° retard).
- **No boost cells.** The engine is naturally aspirated for now; the tables stop at 110 kPa.

## Moving to the three-sensor trigger (145P1)
**This is the chosen path:** flash the new build and go straight to three sensors. Follow **[P1_TEST_PLAN.md](P1_TEST_PLAN.md)** with **`CX_Untitled_from_VEMS_P1_logcrank.msq`** (P1 settings, injection and ignition off for the first logging crank). The firmware is built but not flashed: branch `cx-p1-first-start`, in `../firmware/2026-10-16_cx-p1-first-start/`. `CX_Untitled_from_VEMS.msq` is the 145M1 fallback for the same firmware. Both tune files carry the new build's signature; its `.ini` has the same settings at the same offsets as the 2 July one.
- **On the 2 July firmware**, 145P1 is only a stub. Don't select it there.
- **The new build** fixes both 145M1 bugs, so it's also the better firmware for the M1 first start.
- **The P1 trigger angle** comes from the composite tooth log, measured against the strobed 145M1 angle.
- **Before the cam pulse**, P1 fires the coil-on-plugs in pairs and injects in batch, then switches to sequential once the cam gives phase. Keep *Require cam/VVT sync for ignition* = no.

## Firmware issues found in the logs (2 July build; fixed in cx-p1-first-start)
- **RPM dropout.** When a cam edge lands just after a crank tooth, tooth 0 is emitted twice and RPM drops to 0 for one cycle (10 July log, t ≈ 13.28 s).
- **Tooth count at speed.** At 550–1000 rpm the VR input counted 288 teeth per 720°, not 290; the short tooth appears to be lost. Timing drifts up to about 5° within a cycle, and events at 488–493° engine phase can be dropped.
