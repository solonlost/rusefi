# Citroen CX 2.5 (M25/659), uaEFI Pro: SD trigger logs, 16 Nov 2026

Real-engine trigger logs (`.teeth`, CSV) and crash reports from the ECU's SD card. Same engine and wiring as `../2026-11-13_unit1/`; that folder's README describes the columns.

- **ECU:** spare unit 1 (UID 1B0038).
- **Firmware:** builds of 13 Nov 2026. The morning runs (`re_54`, `re_60` and the crash reports, which carry interrupt traces) are from branch `cx-p1-crash-trace`. Which of the two 13 Nov builds the afternoon runs used is not recorded here.
- **Tune:** trigger 145P1, trigger angle 441 (later found 22 deg early: the true angle is 463), fixed timing 10 deg, wasted spark.

## These logs have gaps

The card could not keep up with the CSV format (about 55 bytes per edge, 3500 edges a second at idle). The files hold bursts of 30 to 70 ms with 120 to 200 ms missing between them. They show what the signals look like; they are not continuous records.

## Files

| File | What it is |
|---|---|
| `re_54.teeth` | Run that ended in a crash. ECU time 35.0 to 48.6 s, about 900 rpm, 47 gaps of 130 to 200 ms. The last 0.2 s before the crash are not in it. |
| `re_60.teeth` | The boot after a second crash, engine coasting down (0.3 s). |
| `re_61.teeth` | A start, 4 s. |
| `re_62.teeth.gz` | 237 s: idle at about 720 rpm, revs to 2375. Covers about 35 % of the time. 16.9 MB unpacked. |
| `re_63.teeth.gz` | 64 s around 1860 rpm, to 2500. Covers about 11 % of the time. 2.2 MB unpacked. |
| `re_64.teeth`, `re_65.teeth` | Cranking, 3 s each. `re_65` was cut short by a read error on the card. |
| `re_66.teeth.gz` | 179 s: about 890 rpm, revs to 2330. Covers about 16 % of the time. 7.0 MB unpacked. |
| `crash_reports/` | The ECU's crash reports fetched from the card that day. |

No sync loss shows in `re_61` to `re_66`.
