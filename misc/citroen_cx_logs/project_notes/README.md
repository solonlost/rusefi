# Citroen CX 2.5 on rusEFI uaEFI Pro: project notes

The working notes, wiring documents and tune-conversion scripts of this project, as they stood at the end of 1 Dec 2026. They are copies made for publication.

## What was changed in these copies

- The previous owner's name is replaced by "Untitled", also inside file names quoted in the text and written by the scripts. The files on the working machine keep their own names.
- Registration numbers are removed. The second car is called "car 2" (`CAR2`, `car2` in project and setting names).
- The folder name of the second VEMS tune is shortened to `250kW`.
- Home-directory paths read `~`; the build machine is not named.
- One side passage about another owner's car is left out, as are listings of private files that were on a memory card.

Nothing else is edited. The notes are a running record, written day by day, and they contain the wrong turns as well as the results; later entries correct earlier ones.

## Files

| File | What it is |
|---|---|
| `STATUS.md` | The running record: what was measured, changed, found and left open, newest at the bottom. |
| `PINOUT.md`, `PINOUT.pdf` | Every ECU pin on this car, with how each entry is known. |
| `LOOM_GUIDE.md`, `LOOM_GUIDE.pdf` | Draft of a universal loom for the uaEFI Pro on a CX. A plan; no loom has been built to it. |
| `CAR_CHECKLIST.md`, `CAR_CHECKLIST.pdf` | Checks on the car's loom before fitting an ECU. |
| `ignition-reboot-analysis-2026-11-13.md`, `first-car-crash-traces-2026-11-16.md`, `cam-sync-question-2026-11-16.md`, `sd-card-space-2026-11-16.md` | Write-ups of single questions. |
| `firmware/FLASH_CHECKLIST.md` | Steps for flashing a build. |
| `vems_conversion/vems_to_rusefi.py` | Generates every rusEFI tune of the project from the car's old VEMS configuration, with the reason for each setting in the comments. |
| `vems_conversion/vemsdecode.py` | Reads a VEMS `.vemscfg` file. |
| `vems_conversion/ignition_*.py`, `*.png` | Factory ignition curves against the VEMS map. |
| `vems_conversion/README.md`, `P1_TEST_PLAN.md`, `VEMS_FILES_INDEX.md` | Notes on the conversion, the first-start plan, and an index of the VEMS files. |

## Not included

- The VEMS configuration files and the base tune the converter starts from, so the converter cannot be run from this folder as it is.
- The generated tunes, except the one in `../2026-12-01_unit3/`.
- TunerStudio logs.
