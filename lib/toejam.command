#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# ToeJam: puts Apple's sound driver (AppleHDA) back into macOS Tahoe. EXPERIMENTAL.
#   sudo bash toejam.command          put it in, and keep a daemon that does it again after every macOS update
#   sudo bash toejam.command undo     back to Apple's own sealed system, and the daemon goes too
#   toejam auto                       what the daemon runs
# Nothing is used until the very last step, so if it stops halfway the Mac still boots like before.
set -euo pipefail
PATH=/usr/bin:/bin:/usr/sbin:/sbin; export PATH
MNT=/System/Volumes/Update/mnt1; KEEP="/Library/Application Support/ToeJam"; TMP=""
LABEL=io.github.clrealy.toejam; PLIST=/Library/LaunchDaemons/$LABEL.plist; MODE=${1:-}; MOUNTED=""; DMG=""
KITS=https://dortania.github.io/KdkSupportPkg/manifest.json
# Tahoe's own kits don't have AppleHDA in them, so it comes out of Sequoia 15.6's
HDA_URL=https://github.com/dortania/KdkSupportPkg/releases/download/24G84/Kernel_Debug_Kit_15.6_build_24G84.dmg
HDA_SUM=3bb6e83abbd5514c2b0ff3be56915ab6c7b18ed358a0db00063581c192b86d4d

die() { echo; echo "ToeJam stopped: $*" >&2; exit 1; }
skip() { [ "$MODE" = auto ] || die "$*"; echo "$(date '+%F %T') nothing to do: $*"; exit 0; }     # not a problem when it's the daemon asking
tell() {   # a notification for whoever's logged in
  local u; u=$(stat -f %Su /dev/console 2>/dev/null || true); case $u in ""|root|loginwindow|_*) return 0;; esac
  launchctl asuser "$(id -u "$u")" sudo -u "$u" osascript -e 'on run a' -e 'display notification (item 1 of a) with title "ToeJam"' -e 'end run' "$1" >/dev/null 2>&1 || true
}
daemon_off() { rm -f "$PLIST"; launchctl bootout "system/$LABEL" 2>/dev/null || true; }
daemon_on() {   # its own copy, that only root can change
  mkdir -p "$KEEP"; chown root:wheel "$KEEP"; chmod 755 "$KEEP"
  [ "$0" -ef "$KEEP/toejam" ] || install -o root -g wheel -m 755 "$0" "$KEEP/toejam"
  launchctl bootout "system/$LABEL" 2>/dev/null || true
  cat >"$PLIST" <<X
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$LABEL</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$KEEP/toejam</string><string>auto</string></array>
<key>RunAtLoad</key><true/>
<key>StartInterval</key><integer>21600</integer>
<key>ProcessType</key><string>Background</string>
<key>StandardOutPath</key><string>$KEEP/toejam.log</string>
<key>StandardErrorPath</key><string>$KEEP/toejam.log</string>
</dict></plist>
X
  chown root:wheel "$PLIST"; chmod 644 "$PLIST"; launchctl bootstrap system "$PLIST" || die "the sound driver's in, but the daemon wouldn't start"
}
clean() { [ -z "$DMG" ] || hdiutil detach -quiet "$DMG" || true; [ -z "$MOUNTED" ] || umount "$MNT" || true; [ -z "$TMP" ] || rm -rf "$TMP"; }
trap clean EXIT

root_disk() {   # the real system volume, not the snapshot it booted from
  local d; d=$(diskutil info -plist / | plutil -extract DeviceIdentifier raw -)
  if [ "$(diskutil info -plist / | plutil -extract APFSSnapshot raw - 2>/dev/null || echo false)" = true ]; then d=${d%s*}; fi
  [[ $d =~ ^disk[0-9]+s[0-9]+$ ]] || die "couldn't work out which disk macOS is on ($d)"
  echo "$d"
}
mount_root() { local d m; d=$(root_disk); m=$(mount); ! grep -q " on $MNT " <<<"$m" || die "macOS is in the middle of an update. Let it finish first"; mount -o nobrowse -t apfs "/dev/$d" "$MNT" || die "couldn't open the system volume"; MOUNTED=1; }

get() {   # url sha256 file
  echo "Downloading $(basename "$1") (about 1 GB)"
  local bar=--progress-bar; [ "$MODE" != auto ] || bar=-sS
  curl -fL --retry 3 "$bar" -o "$3" "$1" || die "the download didn't work"
  [ "$(shasum -a 256 "$3" | cut -d' ' -f1)" = "$2" ] || die "that download isn't the file it's supposed to be, so it wasn't used"
}
open_kit() { mkdir -p "$TMP/dmg"; hdiutil attach -quiet -nobrowse -readonly -mountpoint "$TMP/dmg" "$1" || die "couldn't open the download"; DMG="$TMP/dmg"; apple_signed "$DMG/KernelDebugKit.pkg" || die "Apple didn't sign that kit"; }
apple_signed() { local s; s=$(pkgutil --check-signature "$1") && grep -q "Apple Root CA" <<<"$s" && ! grep -q "Developer ID" <<<"$s"; }
close_kit() { hdiutil detach -quiet "$DMG"; DMG=""; }

pick_kit() {   # manifest version build -> "url sha256 build"
  osascript -l JavaScript - "$@" <<'JS'
ObjC.import("Foundation");
//pick
function parts(b) { const m = /^(\d+)([A-Z])(\d+)([a-z]?)$/.exec(b); return m && [+m[1], m[2].charCodeAt(0), +m[3], m[4]]; }
function pick(kits, version, build) {
  const same = kits.find(k => k.build === build); if (same) return same;
  const me = parts(build), v = version.split(".").slice(0, 2).join(".");
  if (!me) return null;
  const older = (a, b) => { for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i] < b[i]; return false; };
  return kits.filter(k => { const p = parts(k.build); return p && !p[3] && k.version.split(".").slice(0, 2).join(".") === v && older(p, me); })
             .sort((a, b) => older(parts(a.build), parts(b.build)) ? 1 : -1)[0] || null;
}
//end
function run(a) {
  const kits = JSON.parse($.NSString.stringWithContentsOfFileEncodingError(a[0], $.NSUTF8StringEncoding, null).js), k = pick(kits, a[1], a[2]);
  return k ? [k.url, k.sha256sum, k.build].join(" ") : "";
}
JS
}

[ "$(uname -s)" = Darwin ] || die "this is for macOS"
[ "$(uname -m)" = x86_64 ] || die "this is for Intel PCs"
[ "$(id -u)" = 0 ] || die "run it with sudo: sudo bash \"$0\""
VER=$(sw_vers -productVersion); BUILD=$(sw_vers -buildVersion)

if [ "${1:-}" = undo ]; then
  daemon_off; mount_root; bless --mount "$MNT" --bootefi --last-sealed-snapshot || die "couldn't switch back"
  rm -f "$KEEP/tried" "$KEEP/done"; echo "Done. Restart, and macOS is Apple's own sealed version again (with no sound from this driver)."; exit 0
fi
case $MODE in ""|auto) ;; *) die "the only option is: undo";; esac
[ "${VER%%.*}" = 26 ] || skip "this is only for Tahoe, and this is macOS $VER"
[ ! -d /System/Library/Extensions/AppleHDA.kext ] || { [ "$MODE" = auto ] || { daemon_on; echo "AppleHDA's already in there. The daemon's on."; }; exit 0; }
if [ "$MODE" = auto ] && [ "$(cat "$KEEP/tried" 2>/dev/null)" = "$BUILD" ]; then     # one go per macOS version, so it can never get stuck in a loop
  boot=$(sysctl -n kern.boottime | sed -E 's/^[^0-9]*([0-9]+).*/\1/')
  if [ -f "$KEEP/done" ] && [ "$(cat "$KEEP/done")" -lt "$boot" ]; then
    echo "$(date '+%F %T') somebody went back to Apple's version, so the daemon's turning itself off"; rm -f "$KEEP/done"; daemon_off
  fi
  exit 0
fi
s=$(csrutil status || true); grep -qE "status: disabled|Filesystem Protections: disabled" <<<"$s" || skip "SIP is still on. Boot from the USB you made with the AppleHDA choice"
s=$(csrutil authenticated-root status || true); grep -q disabled <<<"$s" || skip "the seal check is still on. Boot from the USB you made with the AppleHDA choice"
s=$(fdesetup status || true); ! grep -q "is On" <<<"$s" || skip "FileVault is on. Turn it off first"
free=$(df -g /System/Volumes/Data | awk 'NR==2 {print $4}'); [ "$free" -ge 15 ] || skip "it needs 15 GB free, and there's $free"

if [ "$MODE" != auto ]; then
cat <<T

ToeJam puts Apple's old sound driver back into macOS $VER ($BUILD).

  * EXPERIMENTAL: back up anything you care about first
  * it breaks Apple's seal on the system, so macOS can't notice if something messes with it
  * every macOS update takes the driver out again. A daemon sees that, downloads about 1 GB,
    puts it back, and tells you to restart. It never restarts by itself
  * if macOS doesn't boot after, boot the USB, pick (dmg), open Utilities > Terminal, and type:
      bless --mount "/Volumes/YOUR DISK" --bootefi --last-sealed-snapshot

T
read -r -p "Type yes to do it: " a; [ "$a" = yes ] || die "ok, nothing was changed"
else
  for _ in $(seq 30); do curl -fsI -m 10 "$KITS" >/dev/null 2>&1 && break; sleep 20; done       # WiFi takes a bit after a boot
fi
caffeinate -i -w $$ &

TMP=$(mktemp -d /private/tmp/toejam.XXXXXX); mkdir -p "$KEEP"
curl -fsSL -o "$TMP/kits.json" "$KITS" || skip "couldn't get the list of kits. Is the internet working?"
read -r url sum kit <<<"$(pick_kit "$TMP/kits.json" "$VER" "$BUILD")" || true
[ -n "${kit:-}" ] || skip "there's no kit for macOS $VER ($BUILD) yet. They usually show up a few days after an update, so try again then"
[ "$kit" = "$BUILD" ] || echo "No kit for $BUILD yet, using the one before it ($kit)"

if [ ! -d "$KEEP/AppleHDA.kext" ]; then
  get "$HDA_URL" "$HDA_SUM" "$TMP/hda.dmg"; open_kit "$TMP/hda.dmg"; echo "Taking AppleHDA out of it"
  pkgutil --expand-full "$DMG/KernelDebugKit.pkg" "$TMP/hda" || die "couldn't unpack it"
  k="$TMP/hda/KDK.pkg/Payload/System/Library/Extensions/AppleHDA.kext"; [ -f "$k/Contents/MacOS/AppleHDA" ] || die "AppleHDA wasn't in there"
  ditto "$k" "$KEEP/AppleHDA.part"; mv "$KEEP/AppleHDA.part" "$KEEP/AppleHDA.kext"; close_kit; rm -rf "$TMP/hda" "$TMP/hda.dmg"
fi
get "$url" "$sum" "$TMP/kit.dmg"; open_kit "$TMP/kit.dmg"; echo "Unpacking the kit"
pkgutil --expand-full "$DMG/KernelDebugKit.pkg" "$TMP/kit" || die "couldn't unpack it"; close_kit; rm "$TMP/kit.dmg"
ext="$TMP/kit/KDK.pkg/Payload/System/Library/Extensions"; [ -d "$ext/System.kext" ] || die "the kit looks wrong"

echo "Putting it together"
mount_root; echo "$BUILD" >"$KEEP/tried"; rm -f "$KEEP/done"; to="$MNT/System/Library/Extensions"
chown -R root:wheel "$ext"; rsync -a "$ext/" "$to" || die "couldn't copy the kit"
rm -rf "$to/AppleHDA.kext"; ditto "$KEEP/AppleHDA.kext" "$to/AppleHDA.kext"; chown -R root:wheel "$to/AppleHDA.kext"; chmod -R 755 "$to/AppleHDA.kext"
echo "Rebuilding the kernel files (this one's slow)"
kmutil create --allow-missing-kdk --volume-root "$MNT" --update-all --variant-suffix release >"$KEEP/kmutil.log" 2>&1 || { tail -20 "$KEEP/kmutil.log"; [ "$MODE" != auto ] || tell "Couldn't put the sound driver back after that update. macOS is fine, there's just no sound."; die "macOS wouldn't take the driver. It still boots like before"; }
bless --folder "$MNT/System/Library/CoreServices" --bootefi --create-snapshot || die "couldn't save it. It still boots like before"
date +%s >"$KEEP/done"
if [ "$MODE" = auto ]; then echo "$(date '+%F %T') put it back for $BUILD"; tell "The sound driver's back in. Restart to get your sound."
else daemon_on; echo; echo "Done. Restart, then check System Settings > Sound. The daemon does it again after updates."; fi
