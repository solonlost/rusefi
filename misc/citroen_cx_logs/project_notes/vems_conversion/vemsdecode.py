"""Decode a VEMS .vemscfg using VemsTune's own ini definitions.

MegaTune convention: user = (raw + translate) * scale.
"""
import os, re, sys

VT = os.path.expanduser("~/.wine/drive_c/Program Files/VemsTune-2016-06-06/config")
FLAGS = {"HIGHBOOST": True, "CELSIUS": True, "USE_RAW_LAMBDA_TABLE": True}


def read_ini(path, out):
    """Flatten an ini with #include and #if/#else/#endif."""
    stack = []
    for line in open(path, encoding="latin-1"):
        s = line.strip()
        m = re.match(r'#if\s+(\w+)', s)
        if m:
            stack.append(FLAGS.get(m.group(1), False)); continue
        if s.startswith('#else'):
            stack[-1] = not stack[-1]; continue
        if s.startswith('#endif'):
            stack.pop(); continue
        if not all(stack):
            continue
        m = re.match(r'#include\s+"([^"]+)"', s)
        if m:
            read_ini(os.path.join(VT, m.group(1)), out); continue
        out.append(line.rstrip('\n'))
    return out


def parse_defs(lines):
    """name -> dict(kind, type, offset, shape, units, scale, translate, page, opts)."""
    defs, section, page = {}, None, None
    for line in lines:
        s = line.split(';', 1)[0].strip()
        if not s:
            continue
        if s.startswith('['):
            section = s; continue
        if section != '[Constants]':
            continue
        m = re.match(r'page\s*=\s*(\d+)', s)
        if m:
            page = int(m.group(1)); continue
        m = re.match(r'(\w+)\s*=\s*(scalar|array|bits)\s*,(.*)', s)
        if not m:
            continue
        name, kind, rest = m.groups()
        parts = [p.strip() for p in re.findall(r'"[^"]*"|\{[^}]*\}|\[[^\]]*\]|[^,]+', rest)]
        d = dict(kind=kind, type=parts[0], offset=parts[1], page=page)
        i = 2
        if kind in ('array', 'bits'):
            d['shape'] = parts[2]; i = 3
        if kind == 'bits':
            d['opts'] = [p.strip('"') for p in parts[i:]]
        else:
            d['units'] = parts[i].strip('"') if i < len(parts) else ''
            try:
                d['scale'] = float(parts[i + 1]); d['translate'] = float(parts[i + 2])
            except (IndexError, ValueError):
                d['scale'], d['translate'] = None, None
        defs.setdefault(name, d)  # first definition wins, as in TS
    return defs


def read_cfg(path):
    vals, header = {}, {}
    for line in open(path, encoding="latin-1"):
        line = line.strip()
        if line.startswith('#'):
            k, _, v = line[1:].partition(':'); header[k.strip()] = v.strip(); continue
        if '=' in line:
            k, v = line.split('=', 1)
            vals[k.strip()] = [int(x, 16) for x in v.split()]
    return header, vals


def conv(d, raw):
    if d.get('scale') is None:
        return raw
    return (raw + d['translate']) * d['scale']


def lambda_raw(x):
    return (65535 / 256) / (x + 200)


if __name__ == '__main__':
    ini = sys.argv[2] if len(sys.argv) > 2 else os.path.join(VT, 'vemsTune-v3-1.1.96.ini')
    defs = parse_defs(read_ini(ini, []))
    header, vals = read_cfg(sys.argv[1])
    for k, raw in vals.items():
        base = re.sub(r'\[.*', '', k)
        d = defs.get(base)
        if d and d['kind'] == 'bits':
            print(f"{k:28s} raw={' '.join('%02X' % r for r in raw):24s} bits {d['shape']} {d['opts'][:8]}")
        elif d:
            print(f"{k:28s} raw={' '.join('%02X' % r for r in raw):24s} -> {[round(conv(d, r), 3) for r in raw]} {d.get('units')}")
        else:
            print(f"{k:28s} raw={' '.join('%02X' % r for r in raw)[:60]:24s} (no def)")
