#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Crackintosh: pick a macOS, pick a USB, get an OpenCore Hackintosh USB."""
import os, shutil, subprocess, sys, tempfile, traceback
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget)
import disks, efi, fetch, hw, recovery
HELPER = os.path.join(os.path.dirname(os.path.realpath(__file__)), "crackintosh-usb")

SOUND = {"apple": "AppleHDA (Apple's own)", "io": "IOAudioHDA (new, survives updates)"}

class Work(QThread):
    step = pyqtSignal(int, str); done = pyqtSignal(str, list)
    def __init__(self, pc, v, usb, wifi, own, sound): super().__init__(); self.a = (pc, v, usb, wifi, own, sound)
    def run(self):
        stage = None
        try:
            pc, v, usb, wifi, own, sound = self.a; info = []
            stage = tempfile.mkdtemp(prefix="stage-", dir=os.makedirs(fetch.CACHE, exist_ok=True) or fetch.CACHE)
            need = ["OpenCore.zip"] if own else efi.needs(pc, v, sound)
            for i, n in enumerate(need):
                self.step.emit(20 * i // len(need), "Getting OpenCore" if n == "OpenCore.zip" else "Getting " + n.rsplit(".", 1)[0]); fetch.get(n)
            self.step.emit(20, "Setting up OpenCore for this PC")
            if own: shutil.copytree(own, os.path.join(stage, "EFI")); efi.check(stage)
            else: info = efi.build(pc, v, stage, wifi, sound)
            mac = next(m[1] for m in hw.MACOS if m[0] == v)
            self.step.emit(22, f"Getting {mac} from Apple"); r = recovery.download(v, lambda p: self.step.emit(22 + p * 38 // 100, f"Getting {mac} from Apple"))
            to = os.path.join(stage, "com.apple.recovery.boot"); os.mkdir(to)
            for f in os.listdir(r):
                if f.endswith((".dmg", ".chunklist")): os.link(os.path.join(r, f), os.path.join(to, f))
            self.step.emit(60, "Waiting for your password")
            p = subprocess.Popen(["pkexec", HELPER, usb["path"], disks.ident(usb), stage], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); err = ""
            for l in p.stdout:
                k, _, rest = l.strip().partition(" ")
                if k == "P": pct, _, msg = rest.partition(" "); self.step.emit(60 + int(pct) * 40 // 100, msg)
                elif k == "E": err = rest
            if p.wait() in (126, 127) and not err: raise fetch.Stop("No password, no boom. The USB wasn't touched.")
            if p.returncode: raise fetch.Stop(err or "The USB part crashed:\n" + p.stderr.read()[-600:])
            self.done.emit("", info)
        except fetch.Stop as e: self.done.emit(str(e), [])
        except Exception: self.done.emit("That wasn't supposed to happen:\n" + traceback.format_exc()[-900:], [])
        finally:
            if stage: shutil.rmtree(stage, ignore_errors=True)

class Win(QWidget):
    def __init__(self, pc):
        super().__init__(); self.pc = pc; self.own = None; self.work = None; self.seen = None
        self.setWindowTitle("Crackintosh"); self.resize(560, 0); v = QVBoxLayout(self); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(12)
        t = QLabel("Make a Hackintosh USB"); f = t.font(); f.setPointSizeF(f.pointSizeF() * 1.5); f.setBold(True); t.setFont(f); v.addWidget(t)
        self.about = self.text(); v.addWidget(self.about)
        form = QFormLayout(); form.setVerticalSpacing(10); v.addLayout(form)
        self.mac = QComboBox(); form.addRow("macOS", self.mac); self.mac.currentIndexChanged.connect(self.pick_mac)
        self.sound = QComboBox(); form.addRow("Sound", self.sound); self.sound.currentIndexChanged.connect(self.refresh)
        self.usb = QComboBox(); form.addRow("USB", self.usb); self.usb.currentIndexChanged.connect(self.refresh)
        self.ssid = QLineEdit(placeholderText="WiFi name"); self.pw = QLineEdit(placeholderText="Password", echoMode=QLineEdit.EchoMode.Password)
        self.ssid.textChanged.connect(self.refresh); self.pw.textChanged.connect(self.refresh)
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.addWidget(self.ssid); h.addWidget(self.pw); self.wifi = w
        form.addRow("WiFi", w); self.hint = self.text("So the installer can get online. It's saved on the USB in plain text, so don't share the USB."); form.addRow("", self.hint); self.form = form
        self.mine = QCheckBox("Use my own EFI folder (for a different PC)"); self.mine.clicked.connect(self.pick); v.addWidget(self.mine)
        self.warn = self.text(); v.addWidget(self.warn)
        self.go = QPushButton("Boom"); f = self.go.font(); f.setPointSizeF(f.pointSizeF() * 1.3); f.setBold(True); self.go.setFont(f); self.go.setMinimumHeight(48); self.go.clicked.connect(self.start); v.addWidget(self.go)
        self.bar = QProgressBar(); self.now = self.text(); self.bar.hide(); self.now.hide(); v.addWidget(self.bar); v.addWidget(self.now); v.addStretch()
        self.macs(); self.scan(); self.timer = QTimer(self, interval=2000); self.timer.timeout.connect(self.scan); self.timer.start()
        self.ssid.setText(current_wifi() if "itlwm" in pc.net() else "")
    def text(self, t=""): l = QLabel(t); l.setWordWrap(True); l.setTextFormat(Qt.TextFormat.PlainText); return l
    def macs(self):
        old = self.mac.currentData(); self.mac.blockSignals(True); self.mac.clear()
        for ver, name, _ in hw.MACOS:
            if self.own or self.pc.can_run(ver): self.mac.addItem(f"{name} ({ver})", ver)
        i = self.mac.findData(old or "15"); self.mac.setCurrentIndex(max(i, 0)); self.mac.blockSignals(False); self.pick_mac()
    def pick_mac(self, *_):
        """the sound drivers that macOS can use, with the best one picked"""
        v = self.mac.currentData(); self.sound.blockSignals(True); self.sound.clear()
        for s in efi.sounds(self.pc, v) if v and not self.own else []: self.sound.addItem(SOUND[s], s)
        self.sound.blockSignals(False); self.refresh()
    def scan(self):
        if self.work: return
        now = {disks.ident(d) + d["path"]: d for d in disks.usbs()}; key = [disks.name(d) for d in now.values()]
        if key == self.seen: return
        self.seen = key; old = self.usb.currentText(); self.usb.clear()
        for d in now.values(): self.usb.addItem(disks.name(d), d)
        if not now: self.usb.addItem("Plug in a USB (2 GB or bigger)", None)
        self.usb.setCurrentIndex(max(self.usb.findText(old), 0)); self.refresh()
    def pick(self, on):
        self.own = None
        if on:
            p = QFileDialog.getExistingDirectory(self, "Pick the EFI folder")
            if p and os.path.isdir(os.path.join(p, "EFI", "OC")): p = os.path.join(p, "EFI")
            if p and os.path.isfile(os.path.join(p, "OC", "config.plist")): self.own = p
            elif p: QMessageBox.warning(self, "Crackintosh", "That's not an OpenCore EFI folder. It should have OC/config.plist in it.")
        self.mine.setChecked(bool(self.own)); self.macs()
    def refresh(self, *_):
        bad = None if self.own else self.pc.problem(); v = self.mac.currentData(); wifi = not self.own and "itlwm" in self.pc.net()
        self.about.setText(f"Using {self.own}" if self.own else f"{self.pc.model or 'This PC'}, {self.pc.cpu}" + (f"\n{hw.GENS[self.pc.gen][0]}" if self.pc.gen else ""))
        self.form.setRowVisible(self.wifi, wifi); self.form.setRowVisible(self.hint, wifi); self.form.setRowVisible(self.sound, self.sound.count() > 1)
        n = len(self.pw.text()); badpw = wifi and self.ssid.text() and n and not 8 <= n <= 63
        w = [bad] if bad else (["WiFi passwords are 8 to 63 characters."] if badpw else []) + ([] if self.own or not v else self.pc.warnings(v, bool(self.ssid.text() and n), self.sound.currentData()))
        self.warn.setText("\n\n".join(w)); self.warn.setVisible(bool(w))
        self.go.setEnabled(bool(not bad and not badpw and v and self.usb.currentData() and not self.work))
    def start(self):
        d, v = self.usb.currentData(), self.mac.currentData()
        b = QMessageBox(QMessageBox.Icon.Warning, "Crackintosh", f"Everything on this USB gets erased:\n\n{disks.name(d)}", parent=self)
        yes = b.addButton("Erase it", QMessageBox.ButtonRole.AcceptRole); no = b.addButton("Never mind", QMessageBox.ButtonRole.RejectRole); b.setDefaultButton(no); b.exec()
        if b.clickedButton() is not yes: return
        self.work = Work(self.pc, v, d, (self.ssid.text(), self.pw.text()) if self.ssid.text() else None, self.own, self.sound.currentData())
        self.work.step.connect(lambda p, m: (self.bar.setValue(p), self.now.setText(m))); self.work.done.connect(self.finish)
        for x in (self.mac, self.sound, self.usb, self.wifi, self.mine, self.go): x.setEnabled(False)
        self.bar.setValue(0); self.bar.show(); self.now.show(); self.work.start()
    def finish(self, err, info):
        self.work.wait(); self.work = None; self.seen = None
        for x in (self.mac, self.sound, self.usb, self.wifi, self.mine): x.setEnabled(True)
        self.bar.hide(); self.now.hide(); self.scan(); self.refresh(); self.adjustSize()
        if err: QMessageBox.critical(self, "Crackintosh", err); return
        QMessageBox.information(self, "Crackintosh", "Boom. Your USB is ready.\n\n1. In the BIOS, turn off Secure Boot\n2. Boot the USB and pick the one that says (dmg)\n3. Disk Utility erases the drive you install macOS on, so back it up first\n4. Leave the USB in until macOS is all the way installed. It boots off of it\n" + ("\nWhat it made:\n" + "\n".join(f"{a}: {b}" for a, b in info) if info else "") + "\n\nDon't share this EFI folder, the serial numbers in it are yours.")
    def closeEvent(self, e):
        if self.work: QMessageBox.information(self, "Crackintosh", "It's still working on the USB. Let it finish."); e.ignore()

def current_wifi():
    try: r = subprocess.run(["nmcli", "-t", "-e", "no", "-f", "ACTIVE,SSID", "dev", "wifi", "list", "--rescan", "no"], capture_output=True, text=True, timeout=5, env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.TimeoutExpired): return ""
    return next((l[4:] for l in r.splitlines() if l.startswith("yes:")), "")

def main():
    a = QApplication(sys.argv); a.setApplicationName("crackintosh"); a.setDesktopFileName("crackintosh"); a.setWindowIcon(QIcon.fromTheme("crackintosh")); w = Win(hw.PC()); w.show(); sys.exit(a.exec())
if __name__ == "__main__": main()
