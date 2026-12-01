# Flash checklist: uaEFI PRO, custom rusEFI build

The uaEFI has the OpenBLT **bootloader at 0x08000000** and the **app at 0x08008000** (CRC at 0x0800801C). Only ever flash a build's **`rusefi.srec`** through OpenBLT. **Never** DFU a custom `rusefi.bin` to 0x08000000: it wipes the bootloader.

## Before (laptop, TunerStudio closed)
- [ ] Build folder `firmware/<date>_<branch>/` contains `rusefi.srec` + `rusefi_uaefi_pro.ini` (from the build machine `~/src/<repo>/firmware/build/` and the generated `.ini`).
- [ ] Run `./prepare_flash.sh <date>_<branch>`. It checks the `.srec` (0x08008000 and up), builds a clean `flash/` folder, puts both `.ini` files where the console and TunerStudio need them, and checks auto-update is off.
- [ ] TunerStudio: File → Save Tune As… (backup), then **close TunerStudio**.

## Flash
- [ ] USB in, **ignition on**, engine off. ECU on **normal firmware** (`ls /dev/serial/by-id/` ends in **`-if01`**; `-if00` means it's stuck in the bootloader, so switch the ignition off and on).
- [ ] Start the console from `firmware/<build>/flash/console/`: `java -jar rusefi_console.jar`
- [ ] **Start window only:** "Auto-update bundle" off, "Migrate Settings" on, press **Update Firmware**. **Don't** press Connect or open gauges first.
- [ ] Wait for **"Update completed successfully!"** without touching USB or ignition. The log should show "first address: 0x8008000".
- [ ] Close the console.

## After
- [ ] Open TunerStudio. The signature should match the new build (the `.ini` is already in `projectCfg/`).
- [ ] File → Open Tune → the tune for this build → accept → **Burn**.
- [ ] Check: ECU reports the new signature, no error codes, sensors read sensibly at key-on.

## If it goes wrong
| Symptom | Fix |
|---|---|
| "controller does not look right to program it with 'unknown'" | `release.txt` missing next to the jar; rerun `prepare_flash.sh` |
| ECU "detection: not found" | its `.ini` isn't in `~/.rusEFI/ini_database/<sig number>.ini`; rerun `prepare_flash.sh` |
| "No live LinkManager available" | ECU is in the bootloader or the console isn't connected; cycle the ignition, restart the console, press Update Firmware from the start window |
| "still responding as ECU firmware" | another window (gauges/TunerStudio) holds the port; close everything, restart the console |
| Stuck in bootloader (`-if00`) | nothing was erased if the update never started: cycle the ignition |

Full background on today's flash: `2026-10-16_cx-p1-first-start/FLASH_PROCEDURE.md`.
