"""Make a PDF from a Markdown file (default PINOUT.md): Markdown -> HTML (python-markdown) -> PDF (headless Chrome), A4.
Tables whose first heading is a tick box are laid out as checklists.
Usage: python3 tools/make_pinout_pdf.py [--keep-tables] [PINOUT.md [PINOUT.pdf]]
Rows are tinted by their content: "free" grey, "reserved" green, a fault noted in the row red.
"""
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile

import markdown

HERE = os.path.dirname(os.path.abspath(__file__))
KEEP_TABLES = "--keep-tables" in sys.argv      # do not split a table across pages (costs some white space)
if KEEP_TABLES: sys.argv.remove("--keep-tables")
SRC = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "PINOUT.md"))
DST = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(SRC)[0] + ".pdf")

text = open(SRC, encoding="utf-8").read()
title = re.search(r"^# (.+)$", text, re.M).group(1).strip()
body = markdown.markdown(text, extensions=["tables", "sane_lists"])


def classify(m):
    row = m.group(0)
    plain = re.sub(r"<[^>]+>", "", row).lower()
    cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
    last = re.sub(r"<[^>]+>", "", cells[-1]).strip().lower() if cells else ""
    cls = ""
    if "held at ground" in plain or "dropped out" in plain:
        cls = "warn"
    elif last == "reserved":
        cls = "reserved"
    elif last == "free":
        cls = "free"
    return row.replace("<tr>", '<tr class="%s">' % cls, 1) if cls else row


body = re.sub(r"<tr>\s*<td.*?</tr>", classify, body, flags=re.S)

CSS = """
@page { size: A4; margin: 14mm 14mm 16mm 14mm;
        @bottom-left { content: "%s"; font: 7.5pt "DejaVu Sans", sans-serif; color: #6b6b6b; }
        @bottom-right { content: "page " counter(page) " of " counter(pages); font: 7.5pt "DejaVu Sans", sans-serif; color: #6b6b6b; } }
html { font: 9pt/1.4 "DejaVu Sans", "Liberation Sans", Arial, sans-serif; color: #1a1a1a; }
body { margin: 0; }
h1 { font-size: 15pt; line-height: 1.25; margin: 0 0 6pt; }
h2 { font-size: 11pt; margin: 12pt 0 4pt; break-after: avoid; }
p { margin: 0 0 5pt; }
ul { margin: 0 0 6pt; padding-left: 14pt; }
li { margin-bottom: 2pt; }
code { font: 7.6pt "DejaVu Sans Mono", monospace; }
table { border-collapse: collapse; width: 100%%; margin: 0 0 6pt; font-size: 7.9pt; line-height: 1.3; }
h3 { break-after: avoid; }
thead { display: table-header-group; }
th { background: #2f3b4a; color: #fff; text-align: left; font-weight: bold; }
th, td { border: 0.3pt solid #c8c8c8; padding: 2.4pt 4pt; vertical-align: top; }
tr { break-inside: avoid; }
tbody tr:nth-child(even) { background: #f4f5f7; }
td:first-child { font-weight: bold; white-space: nowrap; }
tr.free td { color: #777; }
tr.free td:first-child { font-weight: normal; }
tr.reserved td { background: #e6f1e6; }
tr.warn td { background: #fde8e4; }
table.c4 th:nth-child(1) { width: 7%%; } table.c4 th:nth-child(2) { width: 28%%; } table.c4 th:nth-child(4) { width: 22%%; }
table.chk th:nth-child(1) { width: 4%%; } table.chk th:nth-child(2) { width: 40%%; } table.chk th:nth-child(3) { width: 34%%; }
table.chk5 th:nth-child(2) { width: 36%%; } table.chk5 th:nth-child(3), table.chk5 th:nth-child(4), table.chk5 th:nth-child(5) { width: 20%%; }
table.chk td:first-child { font-weight: normal; font-size: 11pt; line-height: 1; }
table.chk td { padding-top: 3.4pt; padding-bottom: 3.4pt; }
* { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
""" % title.replace('"', "'")

# checklists: tables whose first heading is a tick box get their own widths
body = re.sub(r"<table>(?=\s*<thead>\s*<tr>\s*<th[^>]*>\s*\u2610\s*</th>(?:\s*<th[^>]*>(?:(?!</t[rh]>).)*</th>){4}\s*</tr>)", '<table class="chk chk5">', body, flags=re.S)
body = re.sub(r"<table>(?=\s*<thead>\s*<tr>\s*<th[^>]*>\s*\u2610)", '<table class="chk">', body)
# column widths for the four-column pin tables
body = re.sub(r"<table>(?=\s*<thead>\s*<tr>\s*(?:<th[^>]*>.*?</th>\s*){4}</tr>)", '<table class="c4">', body, flags=re.S)
page = '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body>%s</body></html>' % (
    html.escape(title), CSS + ("\ntable { break-inside: avoid; }" if KEEP_TABLES else ""), body)

chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
if not chrome:
    sys.exit("no Chrome/Chromium found for printing to PDF")
with tempfile.TemporaryDirectory() as tmp:
    src_html = os.path.join(tmp, "pinout.html")
    open(src_html, "w", encoding="utf-8").write(page)
    cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
           "--user-data-dir=" + os.path.join(tmp, "profile"), "--no-pdf-header-footer", "--print-to-pdf=" + DST, "file://" + src_html]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not os.path.exists(DST):
        sys.exit("Chrome failed: " + (r.stderr or r.stdout)[-600:])
print("wrote", DST)
