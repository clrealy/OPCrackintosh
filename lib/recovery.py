# SPDX-License-Identifier: GPL-3.0-only
"""Gets the macOS installer straight from Apple, with OpenCore's macrecovery."""
import os, re, shutil, subprocess, sys, time
from efi import unzip
from fetch import CACHE, Stop, get
from hw import MACOS

def download(v, tell):
    board, mlb, kind = next(m[2] for m in MACOS if m[0] == v)
    d = os.path.join(CACHE, "macos-" + v); ok = os.path.join(d, ".done")
    if os.path.exists(ok) and time.time() - os.path.getmtime(ok) < 14 * 86400 and found(d): return d
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    t = os.path.join(CACHE, "macrecovery"); shutil.rmtree(t, ignore_errors=True); unzip(get("OpenCore.zip"), "Utilities/macrecovery", t)
    cmd = [sys.executable, "-u", "macrecovery.py", "-b", board, "-m", mlb, "-os", kind, "-o", d, "download"]
    p = subprocess.Popen(cmd, cwd=t, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    buf, last = b"", ""
    while b := os.read(p.stdout.fileno(), 4096):
        buf += b; *lines, buf = re.split(rb"[\r\n]", buf)
        for l in lines:
            l = l.decode(errors="replace").strip()
            if not l: continue
            if m := re.search(r"([\d.]+)/([\d.]+) MB", l): tell(int(float(m[1]) * 100 / max(float(m[2]), 1)))
            else: last = l
    if p.wait() or not found(d):
        shutil.rmtree(d, ignore_errors=True); raise Stop("Apple's server didn't give us macOS. Try again in a minute.\n" + last[-300:])
    open(ok, "w").close(); return d

def found(d):
    n = os.listdir(d); return any(x.endswith(".dmg") for x in n) and any(x.endswith(".chunklist") for x in n)
