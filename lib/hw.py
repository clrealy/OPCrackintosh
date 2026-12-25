# SPDX-License-Identifier: GPL-3.0-only
"""What's in this computer, and which macOS it can run."""
import glob, os, re

# version, name, (board to ask Apple for, MLB, os-type). From OpenCorePkg's recovery_urls.txt
MACOS = [
    ("26", "Tahoe", ("Mac-CFF7D910A743CAAF", "0" * 17, "latest")),
    ("15", "Sequoia", ("Mac-7BA5B2D9E42DDD94", "0" * 17, "default")),
    ("14", "Sonoma", ("Mac-827FAC58A8FDFA22", "0" * 17, "default")),
    ("13", "Ventura", ("Mac-B4831CEBD52A0C4C", "0" * 17, "default")),
    ("12", "Monterey", ("Mac-E43C1C25D4880AD6", "0" * 17, "default")),
    ("11", "Big Sur", ("Mac-2BD1B31983FE1663", "0" * 17, "default")),
    ("10.15", "Catalina", ("Mac-00BE6ED71E35EB86", "0" * 17, "default")),
    ("10.14", "Mojave", ("Mac-7BA5B2DFE22DDD8C", "00000000000KXPG00", "default")),
    ("10.13", "High Sierra", ("Mac-7BA5B2D9E42DDD94", "00000000000J80300", "default")),
]
ORDER = [m[0] for m in reversed(MACOS)]
def at_least(v, w): return ORDER.index(v) >= ORDER.index(w)

GENS = {  # name, oldest macOS we set up on it
    "SKL": ("Skylake (6th gen)", "10.13"), "KBL": ("Kaby Lake (7th gen)", "10.13"), "KBLR": ("Kaby Lake-R (8th gen)", "10.14"),
    "WHL": ("Whiskey Lake (8th gen)", "10.15"), "CFL": ("Coffee Lake (8th/9th gen)", "10.14"),
    "CMLU": ("Comet Lake-U (10th gen)", "10.15"), "CML": ("Comet Lake (10th gen)", "10.15"),
}

def read(p, default=""):
    try:
        with open(p, errors="replace") as f: return f.read().strip()
    except OSError: return default

def generation(family, model, stepping):
    if family != 6: return None
    if model in (78, 94): return "SKL"
    if model == 142: return "KBL" if stepping <= 9 else "KBLR" if stepping == 10 else "WHL" if stepping == 11 else "CMLU"
    if model == 158: return "KBL" if stepping <= 9 else "CFL"
    return {165: "CML", 166: "CMLU"}.get(model)

def refine(gen, name):
    """stepping 12 of model 142 is both Whiskey Lake (i5-8265U) and Comet Lake-U (i5-10210U)"""
    if gen == "CMLU" and re.search(r"i[3579]-8\d{3}", name): return "WHL"
    return gen

class PC:
    """Everything the EFI maker needs to know"""
    def __init__(self):
        cpu = dict(l.split(":", 1) for l in read("/proc/cpuinfo").split("\n\n")[0].splitlines() if ":" in l)
        cpu = {k.strip(): v.strip() for k, v in cpu.items()}
        num = lambda k: int(cpu.get(k, "0") or 0)
        self.cpu = re.sub(r"\((R|TM)\)|CPU|@.*", "", cpu.get("model name", "unknown CPU")); self.cpu = " ".join(self.cpu.split())
        self.intel = cpu.get("vendor_id") == "GenuineIntel"
        self.gen = refine(generation(num("cpu family"), num("model"), num("stepping")), self.cpu) if self.intel else None
        d = "/sys/class/dmi/id/"
        self.vendor = read(d + "sys_vendor"); ver, prod = read(d + "product_version"), read(d + "product_name")
        self.model = ver if self.vendor == "LENOVO" and len(ver) > 3 else prod     # Lenovo puts "20L7..." in the name
        self.laptop = read(d + "chassis_type") in ("8", "9", "10", "14", "31", "32")
        self.lowpower = bool(re.search(r"\d(U|Y|G\d)\b|m\d-", self.cpu))
        self.efi = os.path.isdir("/sys/firmware/efi")
        self.pci = []
        for p in sorted(glob.glob("/sys/bus/pci/devices/*")):
            self.pci.append((os.path.basename(p), int(read(p + "/vendor", "0"), 16), int(read(p + "/device", "0"), 16), read(p + "/class", "0x0")[2:6]))
        self.codec = None; self.codec_name = ""
        for c in sorted(glob.glob("/proc/asound/card*/codec#*")):
            t = read(c); m = re.search(r"^Vendor Id: 0x([0-9a-f]+)", t, re.M); n = re.search(r"^Codec: (.*)", t, re.M)
            if m and not m[1].startswith(("8086", "10de", "1002")): self.codec = int(m[1], 16); self.codec_name = n[1] if n else ""; break
        self.i2c_pad = any(b in read(p + "/uevent") for p in glob.glob("/sys/bus/i2c/devices/*") for b in ("i2c_hid", "PNP0C50"))
        self.mac = None
        for n in sorted(glob.glob("/sys/class/net/e*")):
            if "/usb" not in os.path.realpath(n) and os.path.exists(n + "/device"): self.mac = read(n + "/address"); break
    def find(self, cls, vendor=None): return [p for p in self.pci if p[3].startswith(cls) and vendor in (None, p[1])]
    @property
    def igpu(self): return next((p[2] for p in self.pci if p[0].endswith("00:02.0") and p[1] == 0x8086 and p[3].startswith("03")), None)
    @property
    def dgpus(self): return [p for p in self.find("03") if not p[0].endswith("00:02.0")]

    def problem(self):
        """why this PC can't do it at all, or None"""
        if not self.intel: return "This one has an AMD or other non-Intel CPU. macOS needs special patches for those, and this app doesn't do them."
        if not self.gen: return f"The {self.cpu} isn't one this app can set up. It does 6th to 10th gen Intel Core. (macOS has no graphics drivers for 11th gen and newer, or for N95-type chips.)"
        if not self.igpu and not any(p[1] == 0x1002 for p in self.dgpus): return "No graphics here that macOS has drivers for."
        return None
    def can_run(self, v): return self.gen is not None and at_least(v, GENS[self.gen][1])
    def warnings(self, v, wifi=True, sound=None):
        w = []
        if not self.efi: w.append("This PC booted in old BIOS mode. Turn on UEFI in the BIOS before you boot the USB.")
        if v == "26" and sound == "apple": w.append("Tahoe took out AppleHDA, so there's no sound until you run toejam.command (it goes on the USB) in macOS. After that, a daemon puts it back after every update. It also turns off part of Apple's security. It's experimental, so IOAudioHDA is the safer pick.")
        elif sound == "io": w.append("IOAudioHDA is a new driver, so sound might not work on every PC." + ("" if v == "26" else " AppleHDA is the safer pick here."))
        if self.gen == "SKL" and at_least(v, "13"): w.append("Apple dropped 6th gen graphics after Monterey. This makes yours act like 7th gen, which usually works.")
        if self.laptop and self.dgpus: w.append("macOS can't use the extra graphics chip in here, so it gets turned off.")
        if not self.laptop and any(p[1] == 0x10DE for p in self.dgpus): w.append("macOS can't use the NVIDIA card. Plug the monitor into the motherboard.")
        if self.i2c_pad: w.append("This trackpad is a kind the USB doesn't have a driver for. Have a USB mouse ready.")
        wired = any(k in ("mausi", "rtl") for k in self.net()); radio = "itlwm" in self.net()
        if not wired and not radio: w.append("No wired port or WiFi here that macOS can use. The installer needs internet, so get a USB ethernet adapter.")
        elif not wired and radio and not wifi: w.append("The installer needs internet. Put your WiFi in, or it can't download macOS.")
        if any(p[3] == "0104" for p in self.pci): w.append("The drive's in RAID/RST mode, and macOS can't see it like that. Switch it to AHCI in the BIOS. Windows won't boot after that without a fix first.")
        return w
    def net(self):
        n = []
        if any(p[2] in MAUSI for p in self.find("0200", 0x8086)): n.append("mausi")
        if any(p[2] in (0x8168, 0x8161, 0x8162) for p in self.find("0200", 0x10EC)): n.append("rtl")
        if self.find("0280", 0x8086): n.append("itlwm")
        return n

MAUSI = {int(x, 16) for x in """10EA 10EB 10EF 10F0 1502 1503 153A 153B 155A 1559 15A0 15A1 15A2 15A3 156F 1570 15B7 15B8 15D7 15D8 15E3 15D6 15BD 15BE
15BB 15BC 15DF 15E0 15E1 15E2 15B9 0D4E 0D4F 0D4C 0D4D 0D53 0D55 15FB 15FC 15F9 15FA 15F4 15F5""".split()}
