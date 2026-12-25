# Crackintosh

Pick a macOS, pick a USB, press Boom. It makes an OpenCore Hackintosh USB for the PC it's running on.

![the cracked apple](crackintosh.png)

For Debian, Ubuntu and anything based on them:

    git clone https://github.com/clrealy/OPCrackintosh && cd OPCrackintosh
    ./build-deb.sh
    sudo apt install ./crackintosh_1.1_all.deb

- **PCs:** 6th to 10th gen Intel Core, laptops and desktops. No AMD CPUs, 11th gen or newer, or N95-type chips
- **macOS:** High Sierra to Tahoe, downloaded from Apple's servers. Only the ones your CPU can run show up
- **Sound:** pick a driver. AppleHDA is Apple's own and the default up to Sequoia. Tahoe doesn't have it anymore, so there the default is [IOAudioHDA](https://github.com/chris1111/IOAudioHDA), which loads from the USB and survives updates. You can still pick AppleHDA on Tahoe, but then you have to run `sudo bash /Volumes/OPENCORE/toejam.command` in macOS. That leaves a daemon that puts it back after every update and tells you to restart (`toejam.command undo` takes it all out). It turns off part of Apple's security, it's experimental, and it hasn't been tried on a real Tahoe yet
- **Different PC, or already have an EFI?** Tick "Use my own EFI folder"
- It only ever shows USB drives, and never the one your system runs from

`lib/hw.py` looks at the PC, `lib/efi.py` makes the EFI, `lib/crackintosh-usb` is the only part that runs as root. Settings come from [Dortania's OpenCore guide](https://dortania.github.io/OpenCore-Install-Guide/). Downloads are pinned to a version and a sha256 in `lib/fetch.py`.

Apple's license only allows macOS on Macs, and Apple doesn't help with Hackintoshes.

It hasn't been tried with a full macOS install yet. If you try it, open an issue and say how it went.

GPL-3.0, see `LICENSE`. OpenCore, the kexts and macOS aren't in this repo, they get downloaded and have their own licenses. Not made by or connected to Apple.
