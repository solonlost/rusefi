# Citroen CX 2.5 (M25/659), uaEFI Pro: running state of 1 Dec 2026

The engine starts, idles and passes its idle CO check on this firmware. This folder holds the trigger log of one run, the tune as it was on the unit at the end of the day, and the firmware build it ran on.

## Hardware and software

- **Engine:** Citroen CX 2.5 petrol, M25/659, naturally aspirated, four cylinders, 93 x 92 mm.
- **ECU:** uaEFI Pro, board revision e, spare unit 3 (UID 330038).
- **Firmware:** this branch, `cx-p1-isr-hardening`, commit `18b7498cd7`, build of 13 Nov 2026, signature `rusEFI cx-p1-isr-hardening.2026.11.13.uaefi_pro.2239111524`.
- **Trigger:** "Citroen CX 145P1": 145-tooth ring gear (VR, C16/C17), one stud on the flywheel (VR, C18/C19), cam Hall once per 720 deg (C5). Trigger angle 463, strobed on 20 Nov.
- **Ignition:** four coil-on-plug coils with built-in output stage, fired in pairs (wasted spark, two-wire).
- **Injection:** four 660 cc/min injectors, sequential.
- **Lambda:** Bosch LSU 4.9 on the board's own controller.

## Files

| File | What it is |
|---|---|
| `re_125_binary.teeth` | SD trigger log of the run of 1 Dec, 14:44 to 14:57 ("SD logger mode" = Trigger, format = Binary). 5,182,504 bytes. |
| `CX_M25-659_unit3_2026-12-01_normal_running.msq` | The tune on the unit at the end of 1 Dec (TunerStudio format, for the `.ini` below). |
| `firmware_build_2026-11-13/` | `rusefi.bin`, `rusefi.srec` (application image from 0x08008000), `rusefi_uaefi_pro.ini`, their MD5 sums, and the commit they were built from. |

Not here: the TunerStudio logs of the day (`.mlg`, 75 to 265 MB each).

## The trigger log

- **The run:** engine at 63 C. Two start attempts in which the engine fires, reaches 820 to 920 rpm and dies within 1.5 s (the idle valve stood too far closed while cranking; a tune matter, since corrected). A third start with some throttle, then 13 minutes of idle at 700 to 900 rpm up to 92 C, with throttle openings to about 3500 rpm.
- **ECU time covered:** 79.0 to 851.6 s after boot.
- **Layout, as far as worked out:** 647,813 records of 8 bytes. Bytes 4 to 7 look like a time in microseconds, big-endian. Bytes 2 and 3 carry level flags; bit 0 changes 620,437 times and follows the ring gear. Bytes 0 and 1 carry four more bits that change about 2,300 times each.
- **Caution:** this reading of the layout is not verified. A run of this length at these speeds has about 2.8 million ring-gear edges, so the file holds roughly a quarter of them, and read this way the time steps backwards 1,536 times. Either the log has gaps, as the CSV logs had (see `../2026-11-16_unit1/`), or the layout is read wrongly. It has not been checked against the firmware source.

## What the day showed about the firmware

- **Trigger:** about 44 minutes of running in eight TunerStudio logs, cold start at 10 C to 93 C, unloaded revs to about 4000 rpm. Sync was held whenever the engine ran. The count-correction channel read 0 in seven logs and 2 in one. No reboot.
- **Instant RPM is never set with this trigger.** The output channel "sync: instant RPM" reads 0 in every log. rusEFI's idle controller takes its engine speed from it, so with closed-loop idle switched on the controller behaves as if the engine stood still:
  - "Idle: coasting" is never set and "Idle: idling" always is, also at over 1700 rpm with the throttle closed;
  - the closed-loop correction climbs to its upper limit within 0.65 s of every return to idle, at a rate of P x target speed, whatever the real speed, and stays there (the engine then idles at 1300 rpm on a 10-point limit).
  - So closed-loop idle control (valve and ignition) cannot be used until the 145P1 code supplies instant RPM or the idle controller is given the normal RPM. The tune here runs open-loop idle for that reason.
- **Throttle acceleration enrichment:** not a fault, but worth knowing when setting it up. The firmware compares consecutive throttle samples 50 ms apart and uses the largest step within the look-back time; with the look-back at 0 it is off.

## The tune in short

- Fuel: speed-density, closed-loop correction on (idle may remove 15 % and add 10 %), target lambda 0.976 at idle. Measured hot idle: lambda 0.98, CO 1.77 %.
- Ignition: cranking 10 deg; 26.5 deg at 500 to 1000 rpm up to 70 kPa, falling to 10 deg at full manifold pressure (the factory curve); the rest of the map carried over from the car's previous ECU.
- Idle: open loop, two-wire rotary valve on B18.
- Not yet set from data: fuel away from idle and at full load, acceleration enrichment under load.
