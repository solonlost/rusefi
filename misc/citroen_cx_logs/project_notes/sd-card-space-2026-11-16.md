# SD card: 32 MB lost per unclosed log file (firmware reading, 16 Nov 2026)

Code: the build machine `~/src/rusefi-cx-p1-isr` (13 Nov build 18b7498cd7 and crash-trace 6b45ca3d6b; the SD code is the same in both).
- `firmware/hw_layer/mmc_card.cpp`
- `firmware/controllers/system/file_writer.h`
- `firmware/console/binary/tooth_logger.cpp`
- `firmware/ext/FatFS/ff.c`

## Yes: every log file is preallocated to 32 MB

- **Where:**
  - `mmc_card.cpp:27`: `LOGGER_MAX_FILE_SIZE (32 * 1024 * 1024)`.
  - `sdLoggerCreateFile` (:373–394): `f_open(CREATE_ALWAYS)` then `f_expand(fd, 32 MB, 1)`.
- **Which files:** all of them, `.teeth` and `.mlg` alike.
- **Contiguous only:** `f_expand` needs one contiguous free 32 MB block. If there is none, it prints "pre-allocate" (not critical) and the file grows normally.
- **Normal close:** `sdLoggerCloseFile` (:403–411) does `f_truncate` (frees the unused tail), then `f_close`.

**How the space gets lost:**
1. `f_open` writes a 0-byte directory entry.
2. `f_expand` writes a 32 MB cluster chain into the FAT, and records the start cluster and a size of 32 MB only in the open file object (`ff.c` 5799–5800).
3. Only `f_sync` or `f_close` copies those into the directory entry (`ff.c` f_sync).

A reset or power-off before that leaves a 0-byte file and a 32 MB chain that belongs to no file. That matches the card: 24 zero-byte `.teeth` files and about 17 × 32 MB unallocated. The others probably lost power before the FAT sectors reached the card.

## The 100 ms sync (13 Nov and later): it stops the loss once it has run

**After the first sync, nothing is lost.**
- The first `f_sync` writes the start cluster and size (32 MB) into the directory entry.
- A reset after that leaves a 32 MB file: the log, then whatever the clusters held before (old deleted data or zeros).
- The space belongs to that file, and deleting the file frees it.
- Tools reading `.teeth` files must stop at the end of the CSV text.

**When the first sync runs** (`sdLoggerTooth`, mmc_card.cpp:640–700):
- only after a full tooth-log buffer (250 entries) has been written (`ret > 0`);
- after that, at most every 100 ms.

With the engine turning, a buffer fills in under one revolution: 145 ring teeth, both edges, plus stud and coil events.

**So 32 MB is still lost with a 0-byte file when:**
- the reset comes before the first buffer is full (the first fraction of a revolution);
- a short burst of edges never fills a buffer. Pump switch-off phantoms or a lone edge are examples. The writer closes such a file only 3 s after the last edge (`ToothLoggerWriter` 3 s timeout), so a key-off or reset inside those 3 s loses it.

`re_46.teeth` (0 bytes, 32 MB gone, on builds that have the sync) is one of these. Most likely the pump phantom edges at key-off; moving the pump wire may stop it. Since Friday no 32 MB-sized `.teeth` file has appeared, so no reset came after a sync.

## A full card

**The engine is unaffected.** The SD logger is its own low-priority thread ("SD Card Logger"). Its errors are only console prints, `sd_error`, or warning "SD: file open failed". There is no criticalError or firmwareError path in mmc_card.cpp or file_writer.h.

**Logging:**
- **No contiguous 32 MB:** no preallocation, and the file grows cluster by cluster. A reset then loses only clusters added since the last sync.
- **No space at all:**
  1. `f_write` writes less than asked, which prints "file_writer partitial write".
  2. The writer is marked `failed`. `init()` never clears the flag, so it stays failed until the next power-up.
  3. Trigger-log files after that are opened and closed empty. MLG logging stops (`sdLoggerFailed`).

**Crash reports:** the `NNNNN_fail_*.txt` file is written at the next boot (`errorHandlerWriteReportFile`, `f_open`/`f_printf`). A full card truncates or loses it. The boot text and console `isr_trace_last` read backup SRAM, so they still work.

## Format and reclaim

**No console command formats.** Console SD commands:
- `sdmode pc|ecu|off|auto`;
- `del <file>` (ECU mode only);
- `delreports`;
- `sdinfo`;
- `sdsuppresslogging`.

**TunerStudio has a Format button:** Controller → SD Card Logger → "SD commands" → Format (`cmd_format` = TS command 0x14/0x1A → `SD_MODE_FORMAT`).
- **What it does:** the ECU stops logging (or detaches the USB drive), runs FatFs `f_mkfs` on the whole card, and sets the volume label.
- **While it runs:** the "SD formating" indicator is lit.
- **After:** it returns to the normal mode choice.
- **It erases everything,** including our `.teeth` files and fail reports, so fetch first.
- **Format the ECU makes:** `f_mkfs` with default options on a 1.9 GB card gives **FAT16 with 32 KB clusters and a fixed 512-entry root directory**.
  - exFAT only from 32 GB; FAT32 only if FAT16 can't fit.
  - Names like `re_46.teeth` need a long-name entry, so 2 entries each: about **250 files fit in the root**.
  - After that `f_open` fails ("directory full"), and logging and crash-report files stop.
  - So delete old files after each fetch. Or format FAT32 on the laptop instead (needs root: `mkfs.vfat -F 32`); FAT32's root directory grows.

**Reclaiming only the lost chains**, keeping the files: needs a FAT checker with raw-device write access, e.g. `fsck.fat -a` (root) or gnome-disks "Repair filesystem" (may ask for an admin password). Deleting files never frees orphaned chains.

**Since the user agreed to remove the old files: back up, fetch our files, then TS Format.** That needs no root and gives about 1.9 GB free.
