#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# makes crackintosh_<version>_all.deb
set -e; cd "$(dirname "$(readlink -f "$0")")"; V=1.1; D=$(mktemp -d); chmod 755 "$D"
install -d "$D"/{DEBIAN,usr/bin,usr/lib/crackintosh,usr/share/{applications,polkit-1/actions,icons/hicolor/256x256/apps,doc/crackintosh}}
install -m644 lib/*.py "$D/usr/lib/crackintosh/"; install -m644 lib/toejam.command "$D/usr/lib/crackintosh/"; install -m755 lib/crackintosh.py lib/crackintosh-usb "$D/usr/lib/crackintosh/"; ln -s ../lib/crackintosh/crackintosh.py "$D/usr/bin/crackintosh"
install -m644 crackintosh.png "$D/usr/share/icons/hicolor/256x256/apps/"; install -m644 README.md "$D/usr/share/doc/crackintosh/"
cat >"$D/usr/share/applications/crackintosh.desktop" <<X
[Desktop Entry]
Type=Application
Name=Crackintosh
Comment=Make an OpenCore Hackintosh USB
Exec=crackintosh
Icon=crackintosh
Categories=System;Utility;
X
cat >"$D/usr/share/polkit-1/actions/io.github.clrealy.crackintosh.policy" <<X
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN" "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
<policyconfig><action id="io.github.clrealy.crackintosh.usb">
<description>Erase a USB and make it a Hackintosh USB</description><message>Crackintosh needs your password to erase the USB</message>
<defaults><allow_any>auth_admin</allow_any><allow_inactive>auth_admin</allow_inactive><allow_active>auth_admin</allow_active></defaults>
<annotate key="org.freedesktop.policykit.exec.path">/usr/lib/crackintosh/crackintosh-usb</annotate>
</action></policyconfig>
X
cat >"$D/DEBIAN/control" <<X
Package: crackintosh
Version: $V
Architecture: all
Maintainer: clearly124 <clrealy@users.noreply.github.com>
Depends: python3 (>= 3.9), python3-pyqt6, pkexec | policykit-1, dosfstools, fdisk, util-linux, udev, ca-certificates
Section: utils
Priority: optional
Description: Make an OpenCore Hackintosh USB
 Pick a macOS, pick a USB, and it makes an EFI for this PC and puts
 Apple's installer on the USB.
X
dpkg-deb --root-owner-group -Zxz -b "$D" "crackintosh_${V}_all.deb" >/dev/null; rm -r "$D"; ls -l crackintosh_*.deb
