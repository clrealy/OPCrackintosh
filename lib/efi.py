# SPDX-License-Identifier: GPL-3.0-only
"""Makes the EFI folder: OpenCore, its config, the drivers and the patches for this PC.
Settings are from Dortania's OpenCore guide, plus what really worked on a T480s with Sequoia."""
import os, plistlib, re, shutil, stat, subprocess, tempfile, uuid, zipfile
from fetch import Stop, get
from hw import at_least
H = bytes.fromhex
APPLE_NV = "7C436110-AB2A-4BBB-A880-FE41995C9F82"

def smbios(pc, v):
    """which Mac to say we are: close to this CPU, and still supported by that macOS"""
    u = pc.lowpower
    if pc.laptop:
        if v == "26": return "MacBookPro16,2" if u else "MacBookPro16,1"
        if pc.gen == "SKL" and not at_least(v, "13"): return "MacBookPro13,1" if u else "MacBookPro13,3"
        if pc.gen in ("SKL", "KBL") and not at_least(v, "14"): return "MacBookPro14,1" if u else "MacBookPro14,3"
        return "MacBookPro15,2" if u else "MacBookPro15,1"
    if pc.gen == "CML" or v == "26": return "iMac20,1"
    if pc.gen == "SKL" and not at_least(v, "13"): return "iMac17,1"
    if pc.gen in ("SKL", "KBL") and not at_least(v, "14"): return "iMac18,1" if not amd(pc) else "iMac18,3"
    return "iMac19,1"

def amd(pc): return [p for p in pc.dgpus if p[1] == 0x1002] if not pc.laptop else []
def navi(pc): return any(0x7310 <= p[2] <= 0x73FF for p in amd(pc))

def graphics(pc, v):
    """properties for the Intel graphics"""
    if not pc.igpu: return {}
    g, fake = pc.gen, None
    if g == "SKL" and at_least(v, "13"): g, fake = "KBL", ("16590000" if pc.lowpower else "1B590000") if pc.laptop else "12590000"
    if amd(pc): return {"AAPL,ig-platform-id": H({"SKL": "01001219", "KBL": "03001259", "CFL": "0300913E", "CML": "0300C89B"}.get(g, "0300913E"))}   # the AMD card runs the screen
    if pc.laptop:
        if g == "SKL": plat = "00001619"
        elif g == "KBL": plat = "00001B59"
        elif g == "KBLR": plat, fake = "00001659", "16590000"          # the T480s one. 0000C087 hung on it
        elif g in ("WHL", "CMLU"): plat, fake = "00009B3E", "9B3E0000"
        else:
            plat = "0900A53E"
            if pc.igpu not in (0x3E9B, 0x3EA5, 0x3EA6): fake = "9B3E0000"
    else:
        plat = {"SKL": "00001219", "KBL": "00001259"}.get(g, "07009B3E")
        if g == "CML" and pc.igpu != 0x3E9B: fake = "9B3E0000"
    d = {"AAPL,ig-platform-id": H(plat), "framebuffer-patch-enable": H("01000000"), "framebuffer-stolenmem": H("00003001")}
    if pc.laptop or g == "SKL": d["framebuffer-fbmem"] = H("00009000")
    if fake: d["device-id"] = H(fake)
    return d

def layout(kext, pc):
    """AppleALC has a few sound layouts per chip. Take the one made for this model, else the first"""
    if not pc.codec: return None
    with open(kext + "/Contents/Info.plist", "rb") as f: info = plistlib.load(f)
    rows = [r for r in info["IOKitPersonalities"]["as.vit9696.AppleALC"]["HDAConfigDefault"] if r["CodecID"] & 0xFFFFFFFF == pc.codec]
    if not rows: return None
    words = {w.lower() for w in re.findall(r"[A-Za-z]+\d+[A-Za-z]*", pc.model)}; words |= {re.sub(r"[a-z]+$", "", w) for w in words}
    best = [r for r in rows if words & {w.lower() for w in re.findall(r"[A-Za-z]+\d+[A-Za-z]*", str(r.get("Codec", "")))}]
    return min(r["LayoutID"] for r in best or rows)

def sounds(pc, v):
    """the sound drivers to pick from, best one first"""
    if not pc.codec: return []
    if not at_least(v, "11"): return ["apple"]
    return ["io", "apple"] if v == "26" else ["apple", "io"]         # Tahoe doesn't come with AppleHDA anymore

def kexts(pc, v, sound=None):
    sound = sound or next(iter(sounds(pc, v)), None)
    k = [("Lilu.zip", "Lilu.kext"), ("VirtualSMC.zip", "Kexts/VirtualSMC.kext"), ("VirtualSMC.zip", "Kexts/SMCProcessor.kext")]
    k += [("VirtualSMC.zip", "Kexts/SMCBatteryManager.kext"), ("ECEnabler.zip", "ECEnabler.kext")] if pc.laptop else [("VirtualSMC.zip", "Kexts/SMCSuperIO.kext")]
    k.append(("WhateverGreen.zip", "WhateverGreen.kext"))
    if sound == "apple": k.append(("AppleALC.zip", "AppleALC.kext"))
    if sound == "io": k.append(("IOAudioHDA.zip", "IOAudioHDA-2.0.0/IOAudioHDA.kext"))      # never both, they fight over the chip
    if at_least(v, "10.14") and pc.find("0108"): k.append(("NVMeFix.zip", "NVMeFix.kext"))
    if at_least(v, "14"): k.append(("RestrictEvents.zip", "RestrictEvents.kext"))        # updates don't show up without it
    if at_least(v, "11"): k += [("USBToolBox.zip", "USBToolBox.kext"), ("USBToolBox.zip", "UTBDefault.kext")]
    if pc.laptop: k += [("VoodooPS2.zip", "VoodooPS2Controller.kext"), ("BrightnessKeys.zip", "BrightnessKeys.kext")]
    n = pc.net()
    if "mausi" in n: k.append(("IntelMausi.zip", "IntelMausi.kext"))
    if "rtl" in n and at_least(v, "10.15"): k.append(("RealtekRTL8111.zip", "RealtekRTL8111-V3.0.0/Release/RealtekRTL8111.kext"))
    if "itlwm" in n: k.append(("itlwm.zip", "itlwm.kext"))
    return k

def tables(pc):
    t = ["PLUG-DRTNIA", "EC-USBX-LAPTOP" if pc.laptop else "EC-USBX-DESKTOP"]
    if pc.laptop: t.append("PNLF")
    if pc.gen in ("CFL", "WHL", "CMLU", "CML"): t.append("AWAC")
    if any(0xA303 <= p[2] <= 0xA30E for p in pc.find("0601", 0x8086)): t.append("PMC")
    return [f"SSDT-{x}.aml" for x in t]

def needs(pc, v, sound=None): return list(dict.fromkeys(["OpenCore.zip", "HfsPlus.efi"] + [z for z, _ in kexts(pc, v, sound)] + tables(pc)))

def unzip(path, inside, out):
    """one folder or file out of a zip. Names that try to climb out are refused"""
    inside = inside.rstrip("/"); n = 0
    with zipfile.ZipFile(path) as z:
        for i in z.infolist():
            if i.filename != inside and not i.filename.startswith(inside + "/"): continue
            rel = i.filename[len(inside):].lstrip("/")
            if ".." in rel.split("/") or stat.S_ISLNK(i.external_attr >> 16): raise Stop(f"{os.path.basename(path)} has a weird file in it")
            to = os.path.join(out, rel) if rel else out
            if i.is_dir(): os.makedirs(to, exist_ok=True); continue
            os.makedirs(os.path.dirname(to), exist_ok=True)
            with z.open(i) as a, open(to, "wb") as b: shutil.copyfileobj(a, b)
            n += 1
    if not n: raise Stop(f"{inside} isn't in {os.path.basename(path)}")

def tool(name):
    d = tempfile.mkdtemp(prefix="crackintosh-"); p = os.path.join(d, name)
    unzip(get("OpenCore.zip"), f"Utilities/{name}/{name}.linux", p); os.chmod(p, 0o700); return p

def serials(model):
    t = tool("macserial"); out = subprocess.run([t, "-m", model, "-n", "1"], capture_output=True, text=True).stdout; shutil.rmtree(os.path.dirname(t))
    m = re.search(r"^(\w{12}) \| (\w{17})$", out, re.M)
    if not m: raise Stop("Couldn't make serial numbers")
    return m[1], m[2]

def build(pc, v, out, wifi=None, sound=None):
    """the whole EFI folder, in <out>/EFI. Returns [(what, value)] to show"""
    sound = sound or next(iter(sounds(pc, v)), None); zp = get("OpenCore.zip"); oc = os.path.join(out, "EFI/OC")
    for f in ("EFI/BOOT/BOOTx64.efi", "EFI/OC/OpenCore.efi"): unzip(zp, "X64/" + f, os.path.join(out, f))
    for f in ("OpenRuntime.efi", "ResetNvramEntry.efi"): unzip(zp, "X64/EFI/OC/Drivers/" + f, f"{oc}/Drivers/{f}")
    shutil.copyfile(get("HfsPlus.efi"), f"{oc}/Drivers/HfsPlus.efi")
    for d in ("ACPI", "Kexts", "Resources", "Tools"): os.makedirs(f"{oc}/{d}", exist_ok=True)
    unzip(zp, "Docs/Sample.plist", f"{oc}/config.plist")
    with open(f"{oc}/config.plist", "rb") as f: c = plistlib.load(f)
    for k in [k for k in c if k.startswith("#")]: del c[k]
    model = smbios(pc, v); dell, hp = "dell" in pc.vendor.lower(), pc.vendor.lower().startswith(("hp", "hewlett"))

    c["ACPI"]["Add"] = []; c["ACPI"]["Delete"] = []; c["ACPI"]["Patch"] = []
    for t in tables(pc):
        shutil.copyfile(get(t), f"{oc}/ACPI/{t}"); c["ACPI"]["Add"].append({"Comment": "", "Enabled": True, "Path": t})

    c["Booter"]["MmioWhitelist"] = []; c["Booter"]["Patch"] = []; q = c["Booter"]["Quirks"]
    if pc.gen in ("CFL", "WHL", "CMLU", "CML"): q.update(EnableWriteUnprotector=False, RebuildAppleMemoryMap=True, SyncRuntimePermissions=True)
    if pc.gen in ("WHL", "CMLU", "CML") or (pc.gen == "CFL" and not pc.laptop): q.update(DevirtualiseMmio=True, ProtectUefiServices=True)
    if pc.gen == "CML" and not pc.laptop: q["SetupVirtualMap"] = False

    gfx = graphics(pc, v); c["DeviceProperties"] = {"Add": {"PciRoot(0x0)/Pci(0x2,0x0)": gfx} if gfx else {}, "Delete": {}}

    K = c["Kernel"]; K["Add"] = []
    for k in ("Block", "Force", "Patch"): K[k] = []
    alc = None
    for z, path in kexts(pc, v, sound):
        name = os.path.basename(path); unzip(get(z), path, f"{oc}/Kexts/{name}")
        if name == "AppleALC.kext": alc = layout(f"{oc}/Kexts/{name}", pc)
        if name == "itlwm.kext": set_wifi(f"{oc}/Kexts/{name}", wifi)
        for b in [name] + [f"{name}/Contents/PlugIns/{p}" for p in PLUGS.get(name, ())]: K["Add"].append(entry(f"{oc}/Kexts", b))
    K["Quirks"].update(AppleXcpmCfgLock=True, DisableIoMapper=True, PanicNoKextDump=True, PowerTimeoutKernelPanic=True, XhciPortLimit=not at_least(v, "11"),
                       LapicKernelPanic=hp, CustomSMBIOSGuid=dell)
    K["Scheme"]["KernelArch"] = "x86_64"

    M = c["Misc"]; M["Entries"] = []; M["Tools"] = []; M["BlessOverride"] = []
    M["Boot"].update(HideAuxiliary=False, Timeout=0, PickerMode="Builtin")
    M["Debug"].update(AppleDebug=True, ApplePanic=True, DisableWatchDog=True, Target=67)
    M["Security"].update(AllowSetDefault=True, ScanPolicy=0, SecureBootModel="Disabled", Vault="Optional")

    args = ["-v", "debug=0x100", "keepsyms=1"]
    if alc: args.append(f"alcid={alc}")
    if at_least(v, "14"): args.append("revpatch=sbvmm")
    if navi(pc): args.append("agdpmod=pikera")
    if pc.dgpus and not amd(pc): args.append("-wegnoegpu")
    nv = c["NVRAM"]["Add"][APPLE_NV]
    for k in [k for k in nv if k.startswith("#")]: del nv[k]
    nv.update({"boot-args": " ".join(args), "prev-lang:kbd": b"en-US:0"})
    if v == "26" and sound == "apple":                               # ToeJam has to change the system volume
        nv["csr-active-config"] = H("03080000"); dl = c["NVRAM"]["Delete"][APPLE_NV]
        if "csr-active-config" not in dl: dl.append("csr-active-config")
        shutil.copyfile(os.path.join(os.path.dirname(os.path.realpath(__file__)), "toejam.command"), os.path.join(out, "toejam.command"))

    s, mlb = serials(model); P = c["PlatformInfo"]; P["Generic"].update(SystemProductName=model, SystemSerialNumber=s, MLB=mlb, SystemUUID=str(uuid.uuid4()).upper())
    P["Generic"]["ROM"] = H(pc.mac.replace(":", "")) if re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", pc.mac or "") else os.urandom(6)
    if dell: P["UpdateSMBIOSMode"] = "Custom"

    U = c["UEFI"]; U["ReservedMemory"] = []
    U["Drivers"] = [{"Arguments": "", "Comment": "", "Enabled": True, "HideVerbose": False, "LoadEarly": False, "Path": p} for p in ("HfsPlus.efi", "OpenRuntime.efi", "ResetNvramEntry.efi")]
    U["Quirks"].update(ReleaseUsbOwnership=True, UnblockFsConnect=hp)
    with open(f"{oc}/config.plist", "wb") as f: plistlib.dump(c, f, sort_keys=False)
    check(out)
    return [("Mac model", model), ("Graphics ID", gfx.get("AAPL,ig-platform-id", b"").hex().upper() or "none, AMD card"), ("Sound", "IOAudioHDA" if sound == "io" else f"AppleHDA, layout {alc}" if alc else "none"), ("Drivers", ", ".join(os.path.basename(p)[:-5] for _, p in kexts(pc, v, sound)))]

PLUGS = {"VoodooPS2Controller.kext": ("VoodooInput.kext", "VoodooPS2Keyboard.kext", "VoodooPS2Mouse.kext", "VoodooPS2Trackpad.kext")}

def entry(root, b):
    exe = "Contents/MacOS/" + os.path.basename(b)[:-5]
    if not os.path.exists(f"{root}/{b}/Contents/Info.plist"): raise Stop(f"{b} came out broken")
    return {"Arch": "x86_64", "BundlePath": b, "Comment": "", "Enabled": True, "ExecutablePath": exe if os.path.exists(f"{root}/{b}/{exe}") else "", "MaxKernel": "", "MinKernel": "", "PlistPath": "Contents/Info.plist"}

def set_wifi(kext, wifi):
    """itlwm ships with its developers' own networks in it, so those always go"""
    p = kext + "/Contents/Info.plist"
    with open(p, "rb") as f: d = plistlib.load(f)
    d["IOKitPersonalities"]["itlwm"]["WiFiConfig"] = {"WiFi_1": {"ssid": wifi[0], "password": wifi[1]}} if wifi and wifi[0] else {}
    with open(p, "wb") as f: plistlib.dump(d, f, sort_keys=False)

def check(out):
    """OpenCore's own checker, and every file the config names has to exist"""
    oc = os.path.join(out, "EFI/OC"); cfg = f"{oc}/config.plist"
    if not os.path.exists(cfg): raise Stop("There's no EFI/OC/config.plist in there")
    try:
        with open(cfg, "rb") as f: c = plistlib.load(f)
        want = [f"ACPI/{x['Path']}" for x in c["ACPI"]["Add"] if x["Enabled"]] + [f"Kexts/{x['BundlePath']}" for x in c["Kernel"]["Add"] if x["Enabled"]] + [f"Drivers/{x['Path']}" for x in c["UEFI"]["Drivers"] if x["Enabled"]]
    except Exception as e: raise Stop(f"That config.plist can't be read ({e})")
    gone = [w for w in want if not os.path.exists(f"{oc}/{w}")]
    if gone: raise Stop("The config wants files that aren't there: " + ", ".join(gone))
    t = tool("ocvalidate"); r = subprocess.run([t, cfg], capture_output=True, text=True); shutil.rmtree(os.path.dirname(t))
    if r.returncode: raise Stop("OpenCore's checker doesn't like this config:\n" + r.stdout.strip()[-1500:])
