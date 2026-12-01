"""Convert a TunerStudio Composite Logger save into a rusEFI .teeth file.
Usage: python3 composite_to_teeth.py <composite_log.csv> [out.teeth]
       python3 composite_to_teeth.py <file.teeth>    (only check an SD-card .teeth file, CSV format, for gaps)

Capture: TunerStudio high-speed loggers, pick "Composite Logger" (not "Primary Tooth Time Logger", which only
keeps ring-gear rising edges), Start, crank or run, Stop, Save. One Start/Stop per capture.
The ECU stops logging above engineSnifferRpmThreshold (2500 rpm in the CX tune).

The ECU sends TunerStudio the same 8-byte composite records that it writes to SD card as .teeth,
so this only changes the file layout: output is the CSV .teeth format the rusEFI unit tests read
(see unit_tests/tests/trigger/test_teeth_to_logicdata.cpp):
    Time[s], Primary, Cam 1, Cam 2, Cam 3, Cam 4, Sync, TDC, Coils, Injectors
Coils/Injectors are bitmasks (bit 0 = coil/injector 1), as the firmware writes them.

CX 145P1 column meaning (fork firmware cx-p1-first-start and later):
    Primary = 145-tooth ring gear (VR, MAX9924), Cam 1 = cam Hall, Cam 2 = flywheel stud (P1 secondary trigger).

Prints a summary and flags time gaps: a gap usually means TunerStudio did not read the logger
fast enough and the ECU dropped a 250-record buffer, so that stretch is not a continuous capture.
"""
import re
import sys

TS_WRAP_MS = 2 ** 32 / 1000.0  # refTime is a 32-bit microsecond counter
TEETH_HEADER = 'Time[s], Primary, Cam 1, Cam 2, Cam 3, Cam 4, Sync, TDC, Coils, Injectors'


def split(line):
    return [c.strip() for c in re.split(r'[,\t;]', line.rstrip('\r\n'))]


def is_number(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


def read_composite(path):
    """Return (column names, list of row dicts) from a TunerStudio composite logger save."""
    names, rows = None, []
    for line in open(path, encoding='latin-1'):
        if not line.strip() or line.startswith('#') or line.upper().startswith('MARK'):
            continue
        cols = split(line)
        if names is None:
            if any(c.lower() in ('prilevel', 'primary') for c in cols):
                names = cols
            continue
        if not all(is_number(c) for c in cols if c):
            continue  # units row ("Flag", "ms") or other text
        if len(cols) < len(names):
            continue  # truncated last line
        rows.append(dict(zip(names, (float(c) if c else 0.0 for c in cols))))
    if names is None:
        sys.exit(f'{path}: no header line with a "PriLevel" or "Primary" column. Is this a Composite Logger save, '
                 f'or a binary .teeth file? (Set "Trigger logger format" to CSV.)')
    return names, rows


def column(names, *candidates):
    lower = {n.lower(): n for n in names}
    for c in candidates:
        if c.lower() in lower:
            return lower[c.lower()]
    return None


def convert(path, out_path):
    names, rows = read_composite(path)
    if column(names, 'PriLevel') is None:
        # Already a .teeth file from the SD card: check it, write nothing.
        times = [row[names[0]] for row in rows]
        cams = [column(names, f'Cam {i}') for i in range(1, 5)]
        summarize(path, None, names, rows, times, column(names, 'Primary'), cams)
        return
    time_col = column(names, 'Time', 'RefTime')
    if time_col is None:
        sys.exit(f'{path}: no "Time" or "RefTime" column in {names}')
    pri = column(names, 'PriLevel')
    cams = [column(names, 'Cam 1', 'SecLevel'), column(names, 'Cam 2'), column(names, 'Cam 3'), column(names, 'Cam 4')]
    sync, tdc = column(names, 'Sync'), column(names, 'TDC')
    coils = [column(names, f'Coil {i}') for i in range(1, 9)]
    injs = [column(names, f'Inj {i}') for i in range(1, 9)]

    def flag(row, col):
        return 1 if col is not None and row[col] >= 0.5 else 0

    def mask(row, cols):
        return sum(flag(row, c) << i for i, c in enumerate(cols))

    out, times, wrap = [TEETH_HEADER], [], 0.0
    prev_ms = None
    for row in rows:
        ms = row[time_col] + wrap
        if prev_ms is not None and ms < prev_ms - TS_WRAP_MS / 2:
            wrap += TS_WRAP_MS
            ms += TS_WRAP_MS
        prev_ms = ms
        times.append(ms / 1000.0)
        out.append(f'{ms / 1000.0:.6f}, {flag(row, pri)}, '
                   + ', '.join(str(flag(row, c)) for c in cams)
                   + f', {flag(row, sync)}, {flag(row, tdc)}, {mask(row, coils)}, {mask(row, injs)}')
    with open(out_path, 'w') as f:
        f.write('\n'.join(out) + '\n')

    summarize(path, out_path, names, rows, times, pri, cams)


def rises(rows, times, col):
    if col is None:
        return []
    result, last = [], None
    for row, t in zip(rows, times):
        level = row[col] >= 0.5
        if last is not None and level and not last:
            result.append(t)
        last = level
    return result


def summarize(path, out_path, names, rows, times, pri, cams):
    print(f'{path}: {len(rows)} records, {times[-1] - times[0]:.3f} s' if rows else f'{path}: no records')
    if out_path:
        print(f'wrote {out_path}')
    backwards = sum(1 for a, b in zip(times, times[1:]) if b < a)
    if backwards:
        print(f'WARNING: time goes backwards {backwards} times (file joined from several captures?)')
    pri_rises = rises(rows, times, pri)
    print(f'Primary rises: {len(pri_rises)}', end='')
    for label, col in zip(('Cam 1', 'Cam 2', 'Cam 3', 'Cam 4'), cams):
        n = len(rises(rows, times, col))
        if n:
            print(f', {label} rises: {n}', end='')
    print()

    # A dropped buffer shows as a primary period far longer than the ones around it.
    gaps = []
    periods = [b - a for a, b in zip(pri_rises, pri_rises[1:])]
    for i in range(8, len(periods)):
        recent = sorted(periods[i - 8:i])
        median = recent[len(recent) // 2]
        if median < 0.05 and periods[i] > 3 * median:
            gaps.append((pri_rises[i], periods[i], periods[i] / median))
    if gaps:
        # The CX ring gear has no missing teeth, so on CX every gap is dropped log data or lost teeth.
        print(f'{len(gaps)} gaps in the primary signal (more than 3x the previous teeth):')
        for t, p, ratio in gaps[:20]:
            print(f'  at {t:.6f} s: {p * 1000:.2f} ms = {ratio:.1f} teeth')
        if len(gaps) > 20:
            print(f'  ... and {len(gaps) - 20} more')
    else:
        print('No gaps in the primary signal while the engine was turning.')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else re.sub(r'\.[^./]*$', '', src) + '.teeth'
    convert(src, dst)
