"""Keep every version of the CX configuration and log what changed.

Watched (relative to the TS project): CurrentTune.msq, *.msq in the project root,
restorePoints/*.msq, vems_conversion/*.msq, projectCfg/mainController.ini, projectCfg/project.properties.
Each new content (by hash) is copied to config_history/<YYYY-MM-DD_HH.MM.SS>__<path with / as ~>,
and config_history/CHANGES.md gets one entry: for .msq files the settings that changed against
the previous version of the same file (restore points count as one stream: "ECU via TunerStudio"),
for the .ini its firmware signature.

Usage:
    python3 tools/config_history.py watch            poll every 2 s (runs as the user service
                                                     cx-config-history.service)
    python3 tools/config_history.py snapshot         one pass, then exit
    python3 tools/config_history.py seed FILE LABEL  add an existing file with its own mtime
    python3 tools/config_history.py ignore FILE      mark an old file as known (not copied or logged)
    python3 tools/config_history.py diff A.msq B.msq print the setting differences
"""
import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import time

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIST = os.path.join(PROJECT, "config_history")
CHANGES = os.path.join(HIST, "CHANGES.md")
STATE = os.path.join(HIST, ".state.json")
PATTERNS = ["CurrentTune.msq", "*.msq", "restorePoints/*.msq", "vems_conversion/*.msq",
            "projectCfg/mainController.ini", "projectCfg/project.properties"]
SKIP = ("device_uid", "ltft_table")        # change with every board / every run


def consts(path):
    s = open(path, encoding="ISO-8859-1").read()
    return {m.group(1): " ".join(m.group(2).split())
            for m in re.finditer(r'<constant[^>]*name="([^"]+)"[^>]*>(.*?)</constant>', s, re.S)}


def signature(path):
    s = open(path, encoding="ISO-8859-1").read()
    m = re.search(r'signature\s*=\s*"([^"]*)"', s) or re.search(r'signature="([^"]*)"', s)
    return m.group(1) if m else "?"


def norm(v):
    if v is None:
        return None
    try:
        return tuple(round(float(x), 4) for x in v.split())
    except ValueError:
        return v


def short(v, n=40):
    if v is None:
        return "-"
    parts = v.split()
    if len(parts) > 6:
        return f"[{len(parts)} values]"
    return v if len(v) <= n else v[:n] + "..."


def diff(a_path, b_path):
    a, b = consts(a_path), consts(b_path)
    out = []
    for k in sorted(set(a) | set(b)):
        if k.startswith(SKIP) or norm(a.get(k)) == norm(b.get(k)):
            continue
        av, bv = a.get(k), b.get(k)
        if av and bv and len(av.split()) > 6 and len(av.split()) == len(bv.split()):
            n = sum(1 for x, y in zip(av.split(), bv.split()) if norm(x) != norm(y))
            out.append(f"{k}: {n} of {len(av.split())} values changed")
        else:
            out.append(f"{k}: {short(av)} -> {short(bv)}")
    return out


def stream_of(rel):
    return "ECU via TunerStudio (restore points)" if rel.startswith("restorePoints/") else rel


def load_state():
    try:
        return json.load(open(STATE))
    except (OSError, ValueError):
        return {"hashes": [], "last": {}}


def save_state(st):
    json.dump(st, open(STATE, "w"), indent=1)


def record(path, rel, st, when=None, label=None):
    data = open(path, "rb").read()
    h = hashlib.sha1(data).hexdigest()
    key = f"{rel}:{h}"
    if key in st["hashes"]:
        return False
    when = when or datetime.datetime.now()
    stamp = when.strftime("%Y-%m-%d_%H.%M.%S")
    dest = os.path.join(HIST, f"{stamp}__{rel.replace('/', '~')}")
    shutil.copy2(path, dest)
    stream = label or stream_of(rel)
    prev = st["last"].get(stream)
    lines = []
    if rel.endswith(".msq"):
        lines.append(f"signature `{signature(path)}`")
        if prev and os.path.exists(prev):
            d = diff(prev, dest)
            lines += d if d else ["no setting changes (only device id / LTFT or formatting)"]
        else:
            lines.append("first version of this stream")
    elif rel.endswith(".ini"):
        lines.append(f"firmware signature `{signature(path)}`")
    else:
        lines.append("changed")
    with open(CHANGES, "a", encoding="utf-8") as f:
        f.write(f"\n### {when.strftime('%Y-%m-%d %H:%M:%S')} - {stream}\n`{os.path.basename(dest)}`\n")
        f.writelines(f"- {l}\n" for l in lines)
    st["hashes"].append(key)
    st["last"][stream] = dest
    return True


def snapshot(st):
    changed = False
    seen = set()
    for pat in PATTERNS:
        for p in sorted(glob.glob(os.path.join(PROJECT, pat)), key=os.path.getmtime):
            rel = os.path.relpath(p, PROJECT)
            if rel in seen:
                continue
            seen.add(rel)
            try:
                changed |= record(p, rel, st)
            except OSError:
                pass        # file being written; next pass picks it up
    return changed


def main():
    os.makedirs(HIST, exist_ok=True)
    if not os.path.exists(CHANGES):
        open(CHANGES, "w").write("# CX configuration history\nOne entry per new version; settings compared with the previous version of the same file.\n")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "snapshot"
    st = load_state()
    if cmd == "diff":
        print("\n".join(diff(sys.argv[2], sys.argv[3])) or "no setting differences")
        return
    if cmd == "ignore":
        path = sys.argv[2]
        rel = os.path.relpath(path, PROJECT)
        st["hashes"].append(f"{rel}:{hashlib.sha1(open(path, 'rb').read()).hexdigest()}")
        save_state(st)
        return
    if cmd == "seed":
        path, label = sys.argv[2], sys.argv[3]
        when = datetime.datetime.fromtimestamp(os.path.getmtime(path))
        rel = os.path.relpath(path, PROJECT) if path.startswith(PROJECT) else "seeded/" + os.path.basename(path)
        record(path, rel, st, when=when, label=label)
        save_state(st)
        return
    if cmd == "snapshot":
        snapshot(st)
        save_state(st)
        return
    if cmd == "watch":
        while True:
            if snapshot(st):
                save_state(st)
            time.sleep(2)


if __name__ == "__main__":
    main()
