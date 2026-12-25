#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# ToeJam: puts Apple's sound driver (AppleHDA) back into macOS Tahoe. EXPERIMENTAL.
#   sudo bash toejam.command          put it in (again, after every macOS update)
#   sudo bash toejam.command undo     back to Apple's own sealed system
# Nothing is used until the very last step, so if it stops halfway the Mac still boots like before.
set -euo pipefail
PATH=/usr/bin:/bin:/usr/sbin:/sbin; export PATH
MNT=/System/Volumes/Update/mnt1; KEEP="/Library/Application Support/ToeJam"; TMP=""; MOUNTED=""; DMG=""
KITS=https://dortania.github.io/KdkSupportPkg/manifest.json
# Tahoe's own kits don't have AppleHDA in them, so it comes out of Sequoia 15.6's
HDA_URL=https://github.com/dortania/KdkSupportPkg/releases/download/24G84/Kernel_Debug_Kit_15.6_build_24G84.dmg
HDA_SUM=3bb6e83abbd5514c2b0ff3be56915ab6c7b18ed358a0db00063581c192b86d4d

die() { echo; echo "ToeJam stopped: $*" >&2; exit 1; }
clean() { [ -z "$DMG" ] || hdiutil detach -quiet "$DMG" || true; [ -z "$MOUNTED" ] || umount "$MNT" || true; [ -z "$TMP" ] || rm -rf "$TMP"; }
trap clean EXIT

root_disk() {   # the real system volume, not the snapshot it booted from
  local d; d=$(diskutil info -plist / | plutil -extract DeviceIdentifier raw -)
  if [ "$(diskutil info -plist / | plutil -extract APFSSnapshot raw - 2>/dev/null || echo false)" = true ]; then d=${d%s*}; fi
  [[ $d =~ ^disk[0-9]+s[0-9]+$ ]] || die "couldn't work out which disk macOS is on ($d)"
  echo "$d"
}
mount_root() { local d; d=$(root_disk); mount -o nobrowse -t apfs "/dev/$d" "$MNT" || die "couldn't open the system volume"; MOUNTED=1; }

get() {   # url sha256 file
  echo "Downloading $(basename "$1") (about 1 GB)"
  curl -fL --retry 3 --progress-bar -o "$3" "$1" || die "the download didn't work"
  [ "$(shasum -a 256 "$3" | cut -d' ' -f1)" = "$2" ] || die "that download isn't the file it's supposed to be, so it wasn't used"
}
open_kit() { mkdir -p "$TMP/dmg"; hdiutil attach -quiet -nobrowse -readonly -mountpoint "$TMP/dmg" "$1" || die "couldn't open the download"; DMG="$TMP/dmg"; pkgutil --check-signature "$DMG/KernelDebugKit.pkg" >/dev/null || die "the kit's signature is bad"; }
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
  mount_root; bless --mount "$MNT" --bootefi --last-sealed-snapshot || die "couldn't switch back"
  echo "Done. Restart, and macOS is Apple's own sealed version again (with no sound from this driver)."; exit 0
fi
[ -z "${1:-}" ] || die "the only option is: undo"
[ "${VER%%.*}" = 26 ] || die "this is only for Tahoe, and this is macOS $VER"
[ ! -d /System/Library/Extensions/AppleHDA.kext ] || { echo "AppleHDA's already in there, nothing to do."; exit 0; }
s=$(csrutil status || true); grep -qE "status: disabled|Filesystem Protections: disabled" <<<"$s" || die "SIP is still on. Boot from the USB you made with the AppleHDA choice"
s=$(csrutil authenticated-root status || true); grep -q disabled <<<"$s" || die "the seal check is still on. Boot from the USB you made with the AppleHDA choice"
s=$(fdesetup status || true); ! grep -q "is On" <<<"$s" || die "FileVault is on. Turn it off first"
free=$(df -g /System/Volumes/Data | awk 'NR==2 {print $4}'); [ "$free" -ge 15 ] || die "it needs 15 GB free, and there's $free"

cat <<T

ToeJam puts Apple's old sound driver back into macOS $VER ($BUILD).

  * EXPERIMENTAL: back up anything you care about first
  * it breaks Apple's seal on the system, so macOS can't notice if something messes with it
  * every macOS update takes the driver out again, and you run this again
  * if macOS doesn't boot after, boot the USB, pick (dmg), open Utilities > Terminal, and type:
      bless --mount "/Volumes/YOUR DISK" --bootefi --last-sealed-snapshot

T
read -r -p "Type yes to do it: " a; [ "$a" = yes ] || die "ok, nothing was changed"

TMP=$(mktemp -d /private/tmp/toejam.XXXXXX); mkdir -p "$KEEP"
curl -fsSL -o "$TMP/kits.json" "$KITS" || die "couldn't get the list of kits. Is the internet working?"
read -r url sum kit <<<"$(pick_kit "$TMP/kits.json" "$VER" "$BUILD")" || true
[ -n "${kit:-}" ] || die "there's no kit for macOS $VER ($BUILD) yet. They usually show up a few days after an update, so try again then"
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
mount_root; to="$MNT/System/Library/Extensions"
chown -R root:wheel "$ext"; rsync -a "$ext/" "$to" || die "couldn't copy the kit"
rm -rf "$to/AppleHDA.kext"; ditto "$KEEP/AppleHDA.kext" "$to/AppleHDA.kext"; chown -R root:wheel "$to/AppleHDA.kext"; chmod -R 755 "$to/AppleHDA.kext"
echo "Rebuilding the kernel files (this one's slow)"
kmutil create --allow-missing-kdk --volume-root "$MNT" --update-all --variant-suffix release >"$KEEP/kmutil.log" 2>&1 || { tail -20 "$KEEP/kmutil.log"; die "macOS wouldn't take the driver. It still boots like before"; }
bless --folder "$MNT/System/Library/CoreServices" --bootefi --create-snapshot || die "couldn't save it. It still boots like before"
echo; echo "Done. Restart, then check System Settings > Sound."
