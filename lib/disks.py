# SPDX-License-Identifier: GPL-3.0-only
"""USB drives, and only USB drives."""
import json, subprocess
def tree():
    r = subprocess.run(["lsblk", "-Jbo", "PATH,TYPE,TRAN,SIZE,MODEL,VENDOR,SERIAL,RO,MOUNTPOINTS,LABEL"], capture_output=True, text=True)
    return json.loads(r.stdout or "{}").get("blockdevices", [])
def mounts(d): return [m for x in [d] + d.get("children", []) for m in x.get("mountpoints") or [] if m] + [m for c in d.get("children", []) for g in c.get("children", []) for m in g.get("mountpoints") or [] if m]
def usable(d):
    """never the disk this system runs from, even if that's a USB"""
    if d["type"] != "disk" or d.get("tran") != "usb" or d.get("ro") or not 2 * 10**9 <= int(d["size"] or 0) <= 2 * 2**40: return False
    return not any(m == "[SWAP]" or not m.startswith(("/run/media/", "/media/", "/mnt/")) for m in mounts(d))
def ident(d): return f"{d['size']}:{(d.get('serial') or '').strip()}:{(d.get('model') or '').strip()}"
def usbs(): return [d for d in tree() if usable(d)]
def name(d):
    n = " ".join(f"{d.get('vendor') or ''} {d.get('model') or ''}".split()) or "USB drive"
    has = ", ".join(c["label"] for c in d.get("children", []) if c.get("label"))
    return f"{n}, {int(d['size']) / 1e9:.0f} GB ({d['path']}" + (f", has {has})" if has else ")")
