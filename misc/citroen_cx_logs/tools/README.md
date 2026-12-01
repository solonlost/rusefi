# Tools used with these logs

Small Python scripts (standard library plus numpy for the `.mlg` reader). They were written for this car and are kept here as they are.

| Script | What it does |
|---|---|
| `teeth_read.py` | Reads a CSV `.teeth` log: revolutions, teeth between studs, where the stud falls between ring teeth, cam angle, coil switching angles. |
| `teeth_trim.py` | Copies only the real rows of a CSV `.teeth` file taken from the card (the firmware reserves 32 MB per file). |
| `composite_to_teeth.py` | Turns a TunerStudio Composite Logger save into a CSV `.teeth` file, or checks a CSV `.teeth` file for gaps. |
| `mlg_read.py`, `mlg_trim.py` | Read a TunerStudio or SD-card `.mlg` log; trim a card file to its real records. |
| `ecu_text.py` | Reads the rusEFI console text over USB and sends console commands (TunerStudio protocol). |
| `tune_vs_ecu.py` | Compares every setting of a `.msq` tune with the ECU, and can write the differing ones. Expects the firmware's `.ini` at `../projectCfg/mainController.ini`. |

| `tdc_from_cranking.py` | Estimates the TDC position from the cranking-speed dips in a log. |
| `standstill_check.py` | Looks for trigger edges with the engine standing. |
| `crash_phase.py`, `cam_to_crash.py` | Place each ECU reboot in the engine cycle and relative to the last cam pulse, from `.mlg` logs. |
| `config_history.py` | Keeps every version of the tunes and logs which settings changed. |
| `fetch_sd_logs.sh` | Copies the logs from the ECU's SD card over USB. |
| `make_pinout_pdf.py` | Builds the PDFs in `../project_notes/` from their Markdown. |

None of them reads the binary `.teeth` format yet.
