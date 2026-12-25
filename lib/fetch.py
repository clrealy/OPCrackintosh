# SPDX-License-Identifier: GPL-3.0-only
"""Downloads. Every file is pinned to an exact version and its sha256, so nobody can swap one out."""
import hashlib, os, urllib.request
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "crackintosh")
GH, RAW = "https://github.com/", "https://raw.githubusercontent.com/"
ACPI = RAW + "dortania/Getting-Started-With-ACPI/60029d4fff6d56e210e5f682f6dd6508c4bb3343/extra-files/compiled/"
FILES = {
    "OpenCore.zip": (GH + "acidanthera/OpenCorePkg/releases/download/1.0.8/OpenCore-1.0.8-RELEASE.zip", "2011e8b7216ecb2645d97ea710df965947edd406846e92050b9bc4190be6d27b"),
    "HfsPlus.efi": (RAW + "acidanthera/OcBinaryData/c97da35bc2e0f3905c70a99c9e0ff22435cbf0a7/Drivers/HfsPlus.efi", "a55b5fff36578864ba6792c4c6369c71f6f35b61dd5a853ddf8583cd36c31d8f"),
    "Lilu.zip": (GH + "acidanthera/Lilu/releases/download/1.7.2/Lilu-1.7.2-RELEASE.zip", "53967d7dcfaab01023a33df2e969a89522f13d6654a6a56ac4711b62dabf3ab8"),
    "VirtualSMC.zip": (GH + "acidanthera/VirtualSMC/releases/download/1.3.8/VirtualSMC-1.3.8-RELEASE.zip", "2e29a8aaf91b4eb0bcdf5913ed17e70f5cf76531122acd4132eff7813a54de8b"),
    "WhateverGreen.zip": (GH + "acidanthera/WhateverGreen/releases/download/1.7.1/WhateverGreen-1.7.1-RELEASE.zip", "1bfdd2d40290ecce237606db121cbc01d7041179f03394bd59660a2ed52e5c95"),
    "AppleALC.zip": (GH + "acidanthera/AppleALC/releases/download/1.9.8/AppleALC-1.9.8-RELEASE.zip", "d4d36cd2da7863cf7cbfcb0892d45c08457f4f4ddd065a073dd010e46bd63bcb"),
    "IOAudioHDA.zip": (GH + "chris1111/IOAudioHDA/releases/download/v2.0.0/IOAudioHDA-2.0.0.zip", "8b131a9c53f44f063df39ca77e2dd34bb199a40d3241b40b8627eea9a309647c"),
    "IntelMausi.zip": (GH + "acidanthera/IntelMausi/releases/download/1.0.8/IntelMausi-1.0.8-RELEASE.zip", "cc02ea7e972ead536a51e5f6725e79f121026dbf36a766e97044ef2483fd29bc"),
    "NVMeFix.zip": (GH + "acidanthera/NVMeFix/releases/download/1.1.3/NVMeFix-1.1.3-RELEASE.zip", "e1d5657ab7ac31f69771708f7b80bf218ab9aa0b8e4c4fe6ff943983037e3dfb"),
    "ECEnabler.zip": (GH + "1Revenger1/ECEnabler/releases/download/1.0.6/ECEnabler-1.0.6-RELEASE.zip", "e21149519856308c6c4c06e0917aef9e3423ff3e23b6ea77989099f4f2cf0f0a"),
    "BrightnessKeys.zip": (GH + "acidanthera/BrightnessKeys/releases/download/1.0.3/BrightnessKeys-1.0.3-RELEASE.zip", "c9a80f6275e39c18886087a70ba0fe615ce45f83b7afa254b74335f7a92b8544"),
    "RestrictEvents.zip": (GH + "acidanthera/RestrictEvents/releases/download/1.1.6/RestrictEvents-1.1.6-RELEASE.zip", "98170dfae195ddd28b5d95e3f040125a13ca783bcb9bd1e5b8c588e217b14ee6"),
    "VoodooPS2.zip": (GH + "acidanthera/VoodooPS2/releases/download/2.3.7/VoodooPS2Controller-2.3.7-RELEASE.zip", "d5483298736ba4b3b82c7203d9a46968c668fb7af732b8b22c2096deb0acf83f"),
    "USBToolBox.zip": (GH + "USBToolBox/kext/releases/download/1.2.0/USBToolBox-1.2.0-RELEASE.zip", "c315a3a5acfd496dd97d0d19b4fbd1d487103d2fd541c5651583d4c9cebcfe07"),
    "RealtekRTL8111.zip": (GH + "Mieze/RTL8111_driver_for_OS_X/releases/download/v3.0.0/RealtekRTL8111-V3.0.0.zip", "a0f2e64ac3c76e2d416ff88f35a197ce229e74ea78e968631a736a43b4d8231c"),
    "itlwm.zip": (GH + "OpenIntelWireless/itlwm/releases/download/v2.3.0/itlwm_v2.3.0_stable.kext.zip", "31ed2e5b4bca92645bfab0a397a1f50212c72a04ea15591c061fe74233e4f82b"),
    "SSDT-PLUG-DRTNIA.aml": (ACPI + "SSDT-PLUG-DRTNIA.aml", "514aa0614ec36a532ddb2676d599607dedd3f6d49bd250ae1df450402377ba56"),
    "SSDT-EC-USBX-LAPTOP.aml": (ACPI + "SSDT-EC-USBX-LAPTOP.aml", "dbe6692a8b3747fb18f26b1f12e9fe3e96d0d0964bea71edf0f9d5cb37fba29e"),
    "SSDT-EC-USBX-DESKTOP.aml": (ACPI + "SSDT-EC-USBX-DESKTOP.aml", "1cf941a6767fc95d2aa5c265e82fc0c94f05885a67ba6f9a34fe643b2f12dd2e"),
    "SSDT-PNLF.aml": (ACPI + "SSDT-PNLF.aml", "a8aada737d48f7d069285be458d4da0797723add5b56a13c902faa73ae369ef6"),
    "SSDT-AWAC.aml": (ACPI + "SSDT-AWAC.aml", "13e6e56fc0ec9f97a3b69169d5b2a91684221610d248f0d4cc0bac27418d3eb3"),
    "SSDT-PMC.aml": (ACPI + "SSDT-PMC.aml", "8dcee5b817b8d35a9f5989674bebe2a34af9c2a0d8560932a31be866d2f9ed66"),
}
class Stop(Exception): pass

def get(name, tell=lambda pct: None):
    url, want = FILES[name]; os.makedirs(CACHE, exist_ok=True); path = os.path.join(CACHE, want[:12] + "-" + name)
    if os.path.exists(path) and sha(path) == want: return path
    try:
        h = hashlib.sha256(); req = urllib.request.Request(url, headers={"User-Agent": "crackintosh"})
        with urllib.request.urlopen(req, timeout=60) as r, open(path + ".part", "wb") as f:
            total, got = int(r.headers.get("Content-Length") or 0), 0
            while b := r.read(1 << 18):
                f.write(b); h.update(b); got += len(b)
                if total: tell(got * 100 // total)
    except OSError as e: raise Stop(f"Couldn't download {name}. Is the internet working? ({e})")
    if h.hexdigest() != want:
        os.remove(path + ".part"); raise Stop(f"{name} isn't the file it's supposed to be, so it wasn't used. Nothing was changed.")
    os.replace(path + ".part", path); return path

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20): h.update(b)
    return h.hexdigest()
