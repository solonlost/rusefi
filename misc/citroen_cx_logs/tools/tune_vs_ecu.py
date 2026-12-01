"""Is this tune on the ECU? Reads the ECU's settings page over USB and compares every constant of
a .msq tune file with it, using the project's .ini for offsets, types and scales.

Usage: python3 tools/tune_vs_ecu.py <tune.msq> [port]            compare only (read-only)
       python3 tools/tune_vs_ecu.py --write <tune.msq> [port]    write the differing constants to
                                                                 the ECU, burn, and compare again
TunerStudio must be closed. --write never touches device_uid* (the unit's own identity) and refuses
constants it cannot encode unambiguously (strings, unit-switchable fields); those are listed.
"""
import html
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ecu_text

HERE = os.path.dirname(os.path.abspath(__file__))
INI = os.path.join(HERE, "..", "projectCfg", "mainController.ini")
FMT = {"U08": "B", "S08": "b", "U16": "H", "S16": "h", "U32": "I", "S32": "i", "F32": "f"}


def split(s):
    """Split an ini value list at commas that are outside quotes, braces and brackets."""
    out, cur, q, depth = [], "", False, 0
    for ch in s:
        if ch == '"': q = not q
        elif not q and ch in "{([": depth += 1
        elif not q and ch in "})]": depth -= 1
        if ch == "," and not q and depth == 0: out.append(cur.strip()); cur = ""
        else: cur += ch
    out.append(cur.strip()); return out


def cands(expr):
    """Possible values of an ini scale/translate field: a number, or both arms of {flag ? a : b}
    (units switchable in TunerStudio: metric/imperial, lambda/AFR). None if it is something else."""
    expr = expr.strip()
    try:
        return [float(expr)]
    except ValueError:
        pass
    m = re.match(r"^\{[^?{}]*\?\s*([-+*/.\d\s()]+?)\s*:\s*([-+*/.\d\s()]+?)\s*\}$", expr)
    if not m:
        return None
    return [float(eval(m.group(1), {"__builtins__": {}})), float(eval(m.group(2), {"__builtins__": {}}))]


def parse_ini(path):
    defines, consts, page, section, page_size = {}, {}, None, "", None
    for raw in open(path, encoding="ISO-8859-1"):
        line = raw.split(";")[0].rstrip() if '"' not in raw else raw.rstrip("\n")
        s = line.strip()
        if s.startswith("#define"):
            m = re.match(r"#define\s+(\w+)\s*=\s*(.*)", s)
            if m: defines[m.group(1)] = split(m.group(2))
            continue
        if s.startswith("["): section = s; continue
        if section != "[Constants]": continue
        m = re.match(r"page\s*=\s*(\d+)", s)
        if m: page = int(m.group(1)); continue
        m = re.match(r"pageSize\s*=\s*(.*)", s)
        if m: page_size = int(split(m.group(1))[0]); continue
        m = re.match(r"(\w+)\s*=\s*(scalar|array|bits|string)\s*,(.*)", s)
        if not m or page != 1: continue
        name, kind = m.group(1), m.group(2)
        f = split(m.group(3) if kind == "bits" else m.group(3).split(";")[0])
        try:
            if kind == "scalar": d = dict(kind=kind, type=f[0], off=int(f[1]), scale=cands(f[3]), trans=cands(f[4]), n=1)
            elif kind == "array":
                dims = [int(x) for x in re.findall(r"\d+", f[2])]
                d = dict(kind=kind, type=f[0], off=int(f[1]), scale=cands(f[4]), trans=cands(f[5]), n=dims[0] * (dims[1] if len(dims) > 1 else 1))
            elif kind == "bits":
                lo, hi = [int(x) for x in re.findall(r"\d+", f[2])]
                raw_opts = []
                for o in f[3:]:
                    o = o.strip()
                    raw_opts += defines.get(o[1:], [o]) if o.startswith("$") else [o]
                opts = {}                                  # index -> text; entries are "text" or N="text"
                for o in raw_opts:
                    mm = re.match(r'(\d+)\s*=\s*"(.*)"', o)
                    if mm: opts[int(mm.group(1))] = mm.group(2)
                    else: opts[len(opts)] = o.split(";")[0].strip().strip('"')
                d = dict(kind=kind, type=f[0], off=int(f[1]), lo=lo, hi=hi, opts=opts)
            else: d = dict(kind=kind, off=int(f[1]), n=int(f[2]))
        except (ValueError, IndexError):
            continue
        if d["kind"] in ("scalar", "array") and (d["scale"] is None or d["trans"] is None):
            continue
        consts.setdefault(name, []).append(d)          # #if / #else variants: keep all, accept any match
    return consts, page_size


def encode(d, text, page):
    """Bytes for constant definition d holding the tune value text, or None if not encodable."""
    if d["kind"] == "bits":
        want = text.strip('"')
        idx = [i for i, o in d["opts"].items() if o == want]
        if len(idx) != 1:
            return None
        fmt = "<" + FMT[d["type"]]
        raw = struct.unpack_from(fmt, page, d["off"])[0]
        mask = ((1 << (d["hi"] - d["lo"] + 1)) - 1) << d["lo"]
        return struct.pack(fmt, (raw & ~mask) | (idx[0] << d["lo"]))
    if d["kind"] in ("scalar", "array") and len(d["scale"]) == 1 and len(d["trans"]) == 1:
        want = [float(x) for x in text.split()]
        if len(want) != d["n"]:
            return None
        sc, tr = d["scale"][0], d["trans"][0]
        raw = [w / sc - tr for w in want]
        if d["type"] != "F32":
            raw = [int(round(r)) for r in raw]
        return struct.pack("<%d%s" % (d["n"], FMT[d["type"]]), *raw)
    return None


def main():
    write = "--write" in sys.argv
    if write: sys.argv.remove("--write")
    msq_path = sys.argv[1]
    msq = open(msq_path, encoding="ISO-8859-1").read()
    tune = {}
    for m in re.finditer(r'<constant\b([^>]*?)(?:/>|>(.*?)</constant>)', msq, re.S):
        nm = re.search(r'name="([^"]+)"', m.group(1))
        if nm: tune[nm.group(1)] = html.unescape(m.group(2) or "").strip()
    consts, page_size = parse_ini(INI)
    fd = ecu_text.open_port(ecu_text.find_port(sys.argv[2:]))
    sig = ecu_text.request(fd, b"S").decode(errors="replace").strip("\x00 ")
    page = b""
    while len(page) < page_size:
        k = min(512, page_size - len(page)); page += ecu_text.request(fd, b"R" + struct.pack("<HHH", 0, len(page), k))
    tsig = re.search(r'signature="([^"]*)"', msq).group(1)
    print("ECU :", sig); print("tune:", tsig, "(" + os.path.basename(msq_path) + ")")
    same = diff = skipped = 0; diffs = []; todo = []
    for name, text in sorted(tune.items()):
        if name not in consts: skipped += 1; continue
        ok, shown = False, ""
        for d in consts[name]:
            if d["kind"] == "bits":
                raw = struct.unpack_from("<" + FMT[d["type"]], page, d["off"])[0]
                idx = (raw >> d["lo"]) & ((1 << (d["hi"] - d["lo"] + 1)) - 1)
                ecu = d["opts"].get(idx, f"#{idx}")
                ok = ecu == text.strip('"'); shown = f'ECU "{ecu}", tune {text}'
            elif d["kind"] == "string":
                ecu = page[d["off"]:d["off"] + d["n"]].split(b"\0")[0].decode(errors="replace")
                norm = lambda x: " ".join(x.strip().strip('"').split())
                ok = norm(ecu) == norm(text); shown = f'ECU "{ecu[:40]}", tune "{text[:40]}"'
            else:
                fmt = FMT[d["type"]]; raw = struct.unpack_from("<%d%s" % (d["n"], fmt), page, d["off"])
                try: want = [float(x) for x in text.split()]
                except ValueError: continue
                if len(want) != len(raw): continue
                for sc in d["scale"]:                      # every unit variant the ini allows
                    for tr in d["trans"]:
                        ecu = [(r + tr) * sc for r in raw]
                        # Integer storage: half a storage step. F32 storage: half of the last digit the
                        # tune file prints. (Until 20 Nov 2026 F32 used the integer rule, i.e. 0.51 at
                        # scale 1, so displacement 2.0 against 2.5 and whole warm-up tables passed as equal.)
                        if d["type"] == "F32":
                            toks = text.split()
                            step = [10.0 ** -len(t.split(".")[1]) if "." in t and "e" not in t.lower() else
                                    (1.0 if "e" not in t.lower() else abs(float(t)) * 1e-6) for t in toks]
                            tol = [max(0.51 * st, abs(w) * 2e-6) for st, w in zip(step, want)]
                        else:
                            tol = [max(abs(sc) * 0.51, abs(w) * 2e-6, 0.0051) for w in want]
                        bad = [i for i in range(len(want)) if abs(want[i] - ecu[i]) > tol[i]]
                        if not bad or not shown:
                            shown = (f"ECU {ecu[0]:g}, tune {want[0]:g}" if len(want) == 1 else
                                     f"{len(bad)} of {len(want)} cells differ, first at {bad[0]}: ECU {ecu[bad[0]]:g}, tune {want[bad[0]]:g}" if bad else "")
                        ok = ok or not bad
            if ok: break
        if ok: same += 1
        else: diff += 1; diffs.append(f"  {name}: {shown}"); todo.append(name)
    print(f"{same} constants identical, {diff} different, {skipped} not on this page (other pages or not in the ini)")
    for d in diffs[:60]: print(d)
    if not write or not todo:
        return
    print("\nwriting:")
    left = []
    for name in todo:
        if name.startswith("device_uid"):
            print(f"  {name}: left alone (the unit's own identity)"); continue
        d = consts[name][0]
        data = encode(d, tune[name], page) if len(consts[name]) == 1 else None
        if data is None:
            left.append(name); print(f"  {name}: NOT written (cannot encode unambiguously)"); continue
        for o in range(0, len(data), 256):
            chunk = data[o:o + 256]
            ecu_text.request(fd, b"C" + struct.pack("<HHH", 0, d["off"] + o, len(chunk)) + chunk)
        page = page[:d["off"]] + data + page[d["off"] + len(data):]
        print(f"  {name}: {len(data)} bytes at offset {d['off']}")
    try:
        ecu_text.request(fd, b"B" + struct.pack("<H", 0))
        answer = 0
    except IOError as e:                     # the ECU answers a burn with status 4 = "burn OK"
        answer = int(str(e).rsplit(" ", 1)[-1]) if "status" in str(e) else -1
        if answer != 4:
            raise
    print(f"burn sent, ECU answered {answer} ({'burn OK' if answer == 4 else 'OK'})" + (f"; NOT written: {left}" if left else ""))
    print("Run the compare again after an ECU restart to prove the settings are in flash.")


if __name__ == "__main__":
    main()
