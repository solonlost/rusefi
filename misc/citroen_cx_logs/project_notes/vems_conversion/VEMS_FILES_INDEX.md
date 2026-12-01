# VEMS files on this laptop: index

Made 1 Dec 2026 from the files themselves. Everything is under `~/Documents/VEMS_Files` (62 files, 50 of them configurations). A search of the whole laptop found no other VEMS tunes: the only other `.vemscfg` files are the 40 stock defaults that came with VemsTune, in its program folder.

**Two tunes survived, on two VEMS units:**

| | 659 naturally aspirated tune | 340 hp tune ("250kW") |
|---|---|---|
| Car | the CX with the M25/659 engine, now the Untitled Prestige | your own car at the time, the 340 hp car |
| VEMS unit and firmware | u004347 (1.1.96) and, in an earlier state, n001692 (1.2.0) | n001692 (1.2.0) |
| Injector size set | 249 cc | 660 cc |
| Required fuel | 10.0 ms | 4.0 ms |
| Fuel and ignition tables reach | 110 kPa | 280 kPa |
| Ignition table | 10 to 39.5° | 0 to 41.5° |
| Richest lambda target | 0.90 | 0.79 |
| Overboost fuel cut | 236 kPa | 260 kPa |
| Rev limit | 5500 rpm | 5500 rpm |
| Distinct versions on the laptop | 27 (small steps, see below) | 1 |
| Configuration files | 45 | 5 (identical) |

**Not on this laptop:** the dual-fuel tunes and any other car's tune. No file here has a second fuel table set or a third injector size.

**Dates:** the file names and headers say 5 to 8 November 2007. That is the clock of the PC that saved them. The VemsTune versions named in the headers were built in June 2016 and January 2018, so the real dates are 2018 or later. The order of the files is reliable; the dates are not.

## What the conversions use

| rusEFI project | VEMS file |
|---|---|
| `CX_Prestige_Untitled` (and its unit projects) | `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.30.06.vemscfg`, the last save of the 659 tune |
| `CX_CAR2` | `250kW-1692/250kW_II_v3.3_n001692-A-2007.11.08-00.29.51.vemscfg`, the 340 hp tune |

The folder names do not match their content: the 659 tune's files for unit u004347 sit inside the `250kW-1692` folder, and the `untitled-1692` folder holds unit n001692's files, among them one copy of the 340 hp tune.

## Every distinct configuration, in order

"Change" is against the previous configuration read from the same unit. Times are the saving PC's clock.

| # | Time (PC clock) | Unit | Tune | Change | Saves |
|---|---|---|---|---|---|
| 1 | 11-05 00:04 to 00:18 | n001692 | 659 NA | first configuration read from this unit | 3 |
| 2 | 11-05 00:04 | n001692 | 659 NA | cranking enrichment, cranking temperature points, cranking rpm threshold | 1 |
| 3 | 11-05 00:05 to 00:08 | n001692 | 659 NA | cranking enrichment, cranking temperature points | 2 |
| 4 | 11-05 00:08 | n001692 | 659 NA | ignition output setting | 2 |
| 5 | 11-05 00:17 | n001692 | 659 NA | cranking advance, ignition output setting | 3 |
| 6 | 11-05 00:17 | n001692 | 659 NA | cranking advance | 2 |
| 7 | 11-05 00:19 to 11-08 00:24 | u004347 | 659 NA | first configuration read from this unit | 6 |
| 8 | 11-05 01:29 | u004347 | 659 NA | dwell at 14 V | 1 |
| 9 | 11-07 01:59 | u004347 | 659 NA | cranking rpm threshold, cranking advance, dwell at 14 V | 1 |
| 10 | 11-08 00:28 to 00:30 | n001692 | 340 hp | whole tune replaced (172 entries differ) | 5 |
| 11 | 11-08 00:32 | n001692 | 659 NA | whole tune replaced (172 entries differ) | 1 |
| 12 | 11-08 01:51 | n001692 | 659 NA | cranking enrichment, cranking temperature points, cranking rpm threshold, output assignment table, dwell at 14 V | 1 |
| 13 | 11-08 21:59 | u004347 | 659 NA | temperature points, cranking enrichment, cranking VE, cranking rpm threshold, output assignment table, cranking advance, dwell at 14 V, warm-up enrichment | 1 |
| 14 | 11-08 22:15 | u004347 | 659 NA | cranking VE, output assignment table, cranking advance, dwell at 14 V, ignition output setting | 1 |
| 15 | 11-08 22:15 | u004347 | 659 NA | cranking advance | 1 |
| 16 | 11-08 22:16 | u004347 | 659 NA | dwell at 14 V | 1 |
| 17 | 11-08 22:19 to 22:22 | u004347 | 659 NA | cranking advance | 2 |
| 18 | 11-08 22:21 | u004347 | 659 NA | TDC delay (trigger angle) | 3 |
| 19 | 11-08 22:21 | u004347 | 659 NA | TDC delay (trigger angle) | 1 |
| 20 | 11-08 22:24 | u004347 | 659 NA | table b, dwell map, TDC delay (trigger angle) | 1 |
| 21 | 11-08 22:24 | u004347 | 659 NA | dwell map | 1 |
| 22 | 11-08 22:24 | u004347 | 659 NA | dwell at 14 V | 1 |
| 23 | 11-08 22:25 | u004347 | 659 NA | dwell at 14 V | 1 |
| 24 | 11-08 22:25 to 22:26 | u004347 | 659 NA | dwell at 14 V | 2 |
| 25 | 11-08 22:26 to 22:29 | u004347 | 659 NA | cranking rpm threshold | 3 |
| 26 | 11-08 22:29 | u004347 | 659 NA | cranking VE | 1 |
| 27 | 11-08 22:29 | u004347 | 659 NA | cranking VE, cranking advance | 1 |
| 28 | 11-08 22:30 | u004347 | 659 NA | cranking rpm threshold | 1 |

Reading the order: unit n001692 first held the 659 tune (rows 1 to 6). Unit u004347 held the same tune with small differences and was worked on (rows 7 to 9). Then n001692 was read holding the 340 hp tune (row 10) and had the 659 tune put back within four minutes (rows 11 and 12). The last evening's work was all on u004347 (rows 13 to 28): cranking settings, dwell, trigger angle, ignition outputs.

## Files for each configuration

**1.** `untitled-1692/backup/startup-v3.3_n001692-2007.11.05-00.04.03.vemscfg`; `untitled-1692/v3.3_n001692-A-2007.11.05-00.04.39.vemscfg`; `untitled-1692/backup/v3.3_n001692-A-2007.11.05-00.18.38.vemscfg`

**2.** `untitled-1692/backup/startup-v3.3_n001692-2007.11.05-00.04.44.vemscfg`

**3.** `untitled-1692/backup/v3.3_n001692-A-2007.11.05-00.05.54.vemscfg`; `untitled-1692/backup/v3.3_n001692-A-2007.11.05-00.08.15.vemscfg`

**4.** `untitled-1692/backup/v3.3_n001692-A-2007.11.05-00.08.02.vemscfg`; `untitled-1692/backup/v3.3_n001692-A-2007.11.05-00.08.03.vemscfg`

**5.** `untitled-1692/backup/v3.3_n001692-A-2007.11.05-00.17.32.vemscfg`; `untitled-1692/backup/v3.3_n001692-A-2007.11.05-00.17.33.vemscfg`; `untitled-1692/backup/v3.3_n001692-A-2007.11.05-00.17.37.vemscfg`

**6.** `untitled-1692/backup/v3.3_n001692-A-2007.11.05-00.17.53.vemscfg`; `untitled-1692/backup/v3.3_n001692-A-2007.11.05-00.17.55.vemscfg`

**7.** `250kW-1692/untitled-4347/backup/startup-v3.3_u004347-2007.11.05-00.19.13.vemscfg`; `250kW-1692/untitled-4347/untitled_v3.3_u004347-A-2007.11.05-01.05.49.vemscfg`; `250kW-1692/untitled-4347/untitled_v3.3_u004347-A-2007.11.05-01.06.28.vemscfg`; `250kW-1692/untitled-4347/backup/startup-v3.3_u004347-A-2007.11.05-01.27.22.vemscfg`; `250kW-1692/untitled-4347/v3.3_u004347-A-2007.11.05-01.27.28.vemscfg`; `250kW-1692/untitled-4347/backup/startup-v3.3_u004347-2007.11.08-00.24.55.vemscfg`

**8.** `250kW-1692/untitled-4347/backup/startup-v3.3_u004347-2007.11.05-01.29.33.vemscfg`

**9.** `250kW-1692/untitled-4347/backup/startup-v3.3_u004347-2007.11.07-01.59.56.vemscfg`

**10.** `250kW-1692/backup/startup-v3.3_n001692-A-2007.11.08-00.28.58.vemscfg`; `untitled-1692/backup/startup-v3.3_n001692-A-2007.11.08-00.29.22.vemscfg`; `250kW-1692/250Kw_v3.3_n001692-A-2007.11.08-00.29.11.vemscfg`; `untitled-1692/v3.3_n001692-A-2007.11.08-00.29.29.vemscfg`; `250kW-1692/250kW_II_v3.3_n001692-A-2007.11.08-00.29.51.vemscfg`

**11.** `untitled-1692/backup/v3.3_n001692-A-2007.11.08-00.32.26.vemscfg`

**12.** `250kW-1692/untitled-4347/v3.3_n001692-A-2007.11.08-01.51.38.vemscfg`

**13.** `250kW-1692/untitled-4347/backup/startup-v3.3_u004347-A-2007.11.08-21.59.44.vemscfg`

**14.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.15.29.vemscfg`

**15.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.15.38.vemscfg`

**16.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.16.43.vemscfg`

**17.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.19.19.vemscfg`; `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.22.10.vemscfg`

**18.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.21.08.vemscfg`; `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.21.39.vemscfg`; `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.21.48.vemscfg`

**19.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.21.54.vemscfg`

**20.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.24.25.vemscfg`

**21.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.24.40.vemscfg`

**22.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.24.55.vemscfg`

**23.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.25.16.vemscfg`

**24.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.25.32.vemscfg`; `250kW-1692/untitled-4347/backup/startup-v3.3_u004347-2007.11.08-22.26.20.vemscfg`

**25.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.26.49.vemscfg`; `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.28.48.vemscfg`; `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.29.44.vemscfg`

**26.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.29.14.vemscfg`

**27.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.29.59.vemscfg`

**28.** `250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.30.06.vemscfg`

A name starting with `startup-` is what VemsTune read from the unit when it connected. The others were saved by hand or automatically after a change.

## Logs and other files

| File | What it is |
|---|---|
| `250kW-1692/untitled-4347/v3.3_u004347-2007.11.05-01.43.20.vemslog` (2.1 MB), `…01.45.47` (0.4 MB), `…01.46.08` (2.5 MB), `…01.48.21` (0.1 MB) | VemsTune data logs from unit u004347, the 659 engine's unit, firmware 1.1.96. Not decoded: no reader for this format here yet |
| `250kW-1692/untitled-4347/v3.3_u004347-2007-11-07-23.18.28.triggerlog`, `…11-08-00.21.25`, `…11-08-22.09.21`, `…11-08-22.17.58` | four short trigger logs from u004347 (1.2 to 1.5 kB each) |
| `250kW-1692/untitled-4347/triggerlog01.png` | picture of a trigger log |
| `250kW-1692/untitled-4347/vemsdetails.db`, `errorreports/reports.db`, `errorreports/reports (2).db` | VemsTune's own small databases |
| `~/vemstune_procedure.txt` | note on installing VemsTune under Wine on this laptop |

## Notes for use

- The 659 tune was made on the original injectors. It describes that engine's fuel needs, but its pulse widths cannot be carried over to the 660 cc injectors fitted now.
- The 340 hp tune is the only boost map here. It was made on another engine, with 660 cc injectors.
- The injector opening-time settings are the same numbers in both tunes, and several of them sit at their maximum value. They look unset, so neither tune tells the opening time of either injector type.
- The four data logs are from the 659 engine running on VEMS. Decoded, they would show what that engine actually used at idle on its original injectors.
