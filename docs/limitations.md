**English** · [Italiano](limitazioni.md)

# Known limitations

This document lists frankly what HackMate-Live does **not** do, what could
not be verified and where care is advisable.

## What was verified and what was not

The project was developed and tested in an environment without physical
hardware: all tests were run in **QEMU with software emulation** (no KVM).

Verified in a virtual machine:

- complete, repeatable build of the ISO (about 580 MB);
- **UEFI** boot (OVMF) from CD: graphical GRUB menu, initramfs, copy to
  RAM, OpenRC, graphical session (cage + foot on `simpledrm`), step-by-step
  guide, hardware probe, HackMate start and return to the guide;
- **Legacy BIOS** boot (SeaBIOS): kernel, initramfs, OpenRC, automatic
  fallback to the text console when there is no framebuffer;
- automatic fallback from graphics to text when the graphical session does
  not start (really exercised: the first build lacked `seatd`);
- hardware probe: more than 200 automated tests on simulated `/sys` and
  `/proc` trees of five reference machines, plus the real run in the VM;
- recommended macOS version and kext check: automated tests on the
  simulated machines; a comparison, combination by combination, between the
  list of versions computed by the probe and HackMate's own; and a run with
  real kexts, extracted by HackMate's code from the original archives
  (Lilu, VirtualSMC, WhateverGreen, AppleALC, IntelMausi and others): the
  guide recognised the ones that were there and reported the ones whose
  download had failed. In the virtual machine, from the ISO: the box with
  the recommended version, the row named in the cheat sheet and the final
  screen with a test stick prepared by hand (same layout as HackMate's,
  empty kext folders), once complete and once without the kext of the
  network card;
- macOS 27 route: the expected-speed estimate (automated tests on the
  simulated machines; also seen in the ISO, by giving the probe the data of
  a simulated laptop) and the check of Stambha's requirements (automated tests on
  the simulated machines), the screens of the guide in the virtual machine
  (requirements box, choice of the route, stick, cheat sheet, message when
  the download fails), and – on an Alpine
  system identical to the one in the ISO, connected to the Internet – the
  download of the latest Stambha version, the SHA-256 checksum
  verification and the start of its tool (`stambha --version`, `--help`);
- reusing the boot stick as Stambha's target: virtual machine booted from
  a 16 GB virtual USB stick, system in memory. The guide offered that
  stick, Stambha 0.6.5 (downloaded and verified by the guide) accepted it
  and asked "Erase sda?"; after the yes it went looking for the list of
  macOS releases. The stick was then erased, repartitioned and formatted
  by hand while the system kept running from memory, and the guide came
  back normally.

**Not** verified, because it was not possible here:

- **booting on real computers** (graphics cards, keyboards, sticks,
  vendor UEFI firmware): choosing `nomodeset` + `simpledrm` is as
  conservative as it gets, but only real use can confirm it;
- **real Wi-Fi**: the code that drives `wpa_supplicant` was tested only in
  its logic (parsing of results, key derivation), not with a real adapter;
- **HackMate's download and write step** (OpenCore, kexts, macOS Recovery,
  formatting the stick): the test virtual machine had no Internet access.
  HackMate was started up to its first screens;
- **real boot times**: under software emulation the boot takes about
  2 minutes; on real hardware the estimate is 20-40 seconds (the kernel and
  the 390 MB copy to RAM from a USB 3 stick take a few seconds, OpenRC has
  its dependencies precomputed), but it is an **estimate, not a
  measurement**;
- **low-level reads on real hardware** (MSR 0xE2 for CFG Lock, EFI
  variables, audio codecs behind SOF drivers): verified only with simulated
  files;
- **creating Stambha's stick and booting macOS 27**: neither a real stick
  nor a suitable computer was available here, and Stambha's tool has to
  download the list of releases (api.ipsw.me) and files from Apple, which
  could not be reached from the test environment: Stambha downloads before
  it erases, so it stopped there, with the stick untouched. That Stambha,
  started from HackMate-Live,
  writes a working stick therefore **remains to be confirmed in the
  field**. The same holds for recognising its boot files on the finished
  stick (`EFI/stela/...`): that comes from the code of Stambha 0.6.5, not
  from a real stick.

## Limits of HackMate-Live

- **x86_64 only.** No ARM, no 32-bit.
- **Memory**: below 3 GB of RAM the system is not copied to memory and the
  boot stick must stay plugged in (a second stick is needed as the target).
  Below 2 GB the macOS download (700 MB, kept in RAM) may not fit.
- **No persistence**: everything lives in RAM. At power-off everything is
  lost except what was written to the target stick (and the copies of the EFI
  partition on the complete stick). This is a choice: no
  state to corrupt, no data left behind.
- **Secure Boot**: the ISO is not signed. It must be turned off in the BIOS
  (for macOS it has to be off anyway).
- **Ventoy and the like**: not guaranteed. The initramfs looks for media
  labelled `HACKMATE_LIVE`; write the ISO directly to the stick (Rufus in
  DD mode, balenaEtcher, `dd`).
- **SD cards in built-in readers**: cannot be used as the target, because
  HackMate only lists devices with USB transport.
- **Wi-Fi**:
  - adapters without a free driver (some Broadcom ones) or whose firmware
    is not included do not work: use a cable or the USB tethering of an
    Android phone;
  - company/university networks with a user name (802.1X/EAP, eduroam) and
    networks with a sign-in page (hotels) are not supported;
  - iPhone USB tethering is not supported (it would need `usbmuxd`).
- **Included firmware**: only that of the most common network adapters
  (Intel, Realtek, Atheros, MediaTek, wired Broadcom). Native AMD/NVIDIA
  video drivers were removed to keep the size down: the screen uses the
  firmware framebuffer, which is enough for a character interface. The
  "Native video drivers" entry is therefore useful almost only for Intel
  graphics.
- **Language**: the guide is in Italian and English (chosen at startup);
  HackMate is in English (it also has Spanish, Portuguese and Chinese, but
  the bundled font does not contain the ideographs). The guide provides a
  cheat sheet screen by screen. The English translation was checked with
  the automated tests and in a virtual machine, not by a native speaker.
- **Size**: about 580 MB. More than the 150-200 MB of a minimal Alpine
  because the graphical terminal brings in Mesa and LLVM (wlroots
  dependencies even when rendering is software-only), because Wi-Fi
  firmware is included and, since 1.10, the kexts and OpenCore ready for
  HackMate (about 150 MB). It stays under the 600-700 MB limit of the
  specification.

## Limits that come from HackMate

HackMate-Live starts HackMate; it does not replace it.

- **Hardware compatibility with macOS**: it is what it is. Recent NVIDIA
  cards, many Wi-Fi adapters, some SSDs (Samsung PM981/PM991, Micron 2200S)
  and quite a few laptops do not work or only half work. The guide says so
  before you start, when it can recognise it.
- **macOS versions**: with HackMate the newest one is **macOS Tahoe
  (26)**, the last version Apple released for Intel processors. macOS 27
  and later exist only for Macs with Apple Silicon: they cannot be
  installed with HackMate or with any other OpenCore-based method. For
  macOS 27 there is the experimental route with Stambha (see below). The
  available versions and the requirements of each are in
  [How to use](how-to-use.md#which-macos-version).
- **Automatic update**: at startup HackMate is updated from GitHub to the
  latest version of the `main` branch. This is what HackMate does by itself
  as well, and it lets an old ISO run a recent HackMate; but it means
  running code newer than what was in the ISO at build time. If the new
  version does not start, the guide offers to go back to the bundled one;
  with `hml.noupdate` no update takes place.
- **Kexts already on the stick**: the kexts and OpenCore that HackMate
  downloads from GitHub are already in its cache, taken at build time.
  HackMate still tries the latest versions; if the network drops or GitHub
  answers "rate limit" (60 requests an hour without an account), it uses the
  bundled ones, which may be a few weeks older.
- **Legacy kexts (`kext-extra` folder)**: some kexts HackMate knows can no
  longer be downloaded anywhere (for example RehabMan's, deleted from
  Bitbucket). Recovered and checked copies are in the stick's `kext-extra`
  folder, with a `README.txt`. HackMate does not use them by itself: if the
  guide's final check reports one is missing, it tells you which zip to copy
  by hand.
- **Automatic fixes**: tried on an EFI prepared by HackMate. On the Dell
  Latitude 5285, with the same settings put in by hand, the Sequoia installer
  opens; an installed macOS, Wi-Fi, keyboard, touch, USB ports and graphics
  acceleration are still to be verified.
- **Screens that are not always linear**: HackMate's stick list does not
  refresh by itself (that is why the guide makes you choose the stick
  *beforehand*), and the final confirmation requires typing a phrase
  containing `/`, awkward on some keyboards (the guide reminds you how to
  type it).
- **Data sent**: HackMate contacts GitHub (updates, public project
  statistics) and Apple's servers (Recovery download). At startup it asks
  whether to share a hardware summary with its public database: you can
  answer no without losing anything. HackMate-Live itself sends nothing: it
  only makes a test connection to GitHub and to Apple to check that the
  Internet works.
- **Fallback DNS**: besides the router's DNS servers, the live system uses
  the public ones of Cloudflare (1.1.1.1), Quad9 (9.9.9.9) and Google
  (8.8.8.8) as a fallback, up to three servers in all. This way a router that
  answers intermittently does not make downloads fail ("[Errno -3] Try
  again"). The same name lookups may therefore also reach these services.

## Limits of the macOS 27 route (Stambha)

HackMate-Live downloads and runs [Stambha](https://github.com/garvitsurana271/stambha);
it neither replaces nor modifies it.

- **It is experimental, by its authors' own statement**: "It may not boot
  on your hardware, and it's slower than a real Mac". HackMate-Live makes
  it neither faster nor more compatible.
- **Not tested end to end here** (see above): creating the stick and
  booting macOS 27 remain to be confirmed on real hardware.
- **The requirements check is a snapshot of Stambha 0.6.7** (December
  2026), taken from its documentation and from the tables in its code:
  NVIDIA and AMD cards by PCI ID, "experimental" built-in graphics, supported
  Wi-Fi. Stambha changes fast: a later version may support hardware that
  shows up here as "not suitable", or the other way round. The outcome is
  an indication, not a guarantee: "requirements met" does not promise that
  macOS 27 will boot. The guide lets you go on even with a "not suitable"
  outcome, after a confirmation.
- **The expected speed is an estimate, not a measurement.** No speed test
  was run: the indication comes from what Stambha itself states (it uses
  AVX2 when present, recommends 16 GB, built-in graphics borrow RAM) and
  from general rules (few cores, mechanical disk). The thresholds are a
  choice of HackMate-Live, not of Stambha. It takes into account neither
  the processor's frequency nor the exact graphics card model: two
  computers with the same indication can perform differently.
- **Unallocated space**: the probe computes the largest free gap between
  the partitions of each disk by reading `/sys/block`. It does not see
  free space *inside* a partition (that has to be freed by shrinking it)
  and it was not tested with real disks.
- **The Internet is needed twice**: to download Stambha (about 35 MB, from
  GitHub) and then because Stambha downloads the macOS files from Apple.
  Without a network this route does not start.
- **Tool built for glibc**: it runs on Alpine thanks to `gcompat`,
  `libgcc` and a one-function library (`config/glibc-shim.c`). Tested with
  versions 0.6.5, 0.6.6, 0.6.7-beta.3 and 0.6.7; if a future version needed other glibc functions it would
  not start, and HackMate-Live says so instead of going on ("This Stambha
  version does not start"). In that case `hml.stambha=0.6.5` goes back to
  a version that works.
- **"Online" installer only**: the "Offline" one copies about 18 GB of
  macOS to the stick by way of the user's folder, which on the live system
  is RAM. The guide preselects "Online".
- **No bundled copy**: if GitHub cannot be reached there is no fallback
  version in the ISO.
- **Wi-Fi for the installation**: the guide does not set it up. With a
  cable nothing else is needed; to install over Wi-Fi you pick the network
  in Stambha's boot menu (W key).
- **Support**: problems booting or installing macOS 27 should be reported
  to Stambha, not to HackMate or HackMate-Live.

## Limits of the version advice and of the kext check

- **The recommended version is advice, not a guarantee.** It names the
  newest version with no *known* limit for the detected hardware; it cannot
  know whether that particular laptop model or motherboard has other
  problems. The limits applied are those documented by the Dortania guides
  as of this release: if the community finds a remedy (for audio in Tahoe,
  for example) the advice stays cautious until it is updated.
- The advice says which version **adds no limits**, not that everything
  works: a part macOS supports in no version (an audio codec with no ready
  configuration, for example) is still reported separately in the checks. A
  version newer than the recommended one can still be installed: it will
  work with the limit shown.
- The list of versions comes from HackMate. When HackMate cannot be
  imported the probe uses a copy of its rules, which a test keeps aligned;
  between an update of HackMate and the next one of HackMate-Live the two
  may differ.
- **The kext check says whether a file is there, not whether it works.** It
  checks that the stick holds the kext folder with its `Info.plist`; it
  does not verify that it is the right build for the chosen macOS, nor that
  `config.plist` loads it correctly.
- It covers the parts the probe recognises (wired network, Intel and
  Broadcom Wi-Fi and Bluetooth, audio, graphics card, laptop keyboard and
  touchpad, battery, NVMe, USB). For what it does not recognise it reports
  nothing: no notice does not prove that everything is there.
- The guide **downloads no kexts and does not change the stick**: when one
  is missing, the remedy is to run the preparation with HackMate again.
- The macOS version you chose is read from the history HackMate keeps in
  `~/.hackmate/history`: if HackMate changes that format, the guide simply
  stops showing that comparison.
- Not tried with a stick really written by HackMate on a real PC.

## Limits of the experimental Tahoe audio (IOAudioHDA)

- **IOAudioHDA is new and little tried.** Published on 13 December 2026,
  tried by its author on four computers (three with Tahoe). On a chip it
  does not know the audio may not work, and a kernel driver can even stop
  the boot: that is why "Put AppleALC back" is always there.
- **Fixed version.** HackMate-Live downloads 1.0.3 and checks its checksum;
  a later version comes with an update of HackMate-Live, not on its own.
- **It is the only case in which the guide changes the stick**, and only
  after a confirmation. HackMate's original configuration stays saved on
  the stick until you put it back.
- **If HackMate runs the preparation again**, the new configuration uses
  AppleALC again: the offer comes back.
- Verified with automated tests (also on the configuration generated by
  HackMate's real code) and in a virtual machine on a test stick; **not
  tried on a real PC with Tahoe**: real audio cannot be heard here.

## Limits of the graphical interface and of the graphical installer (from 1.14)

- **Never tried on a real PC.** The graphical interface, the automatic
  installation and the graphical installer were tried only in a virtual machine
  (QEMU), in the real live system but with a fake computer and a fake disk write.
  Installing next to the other systems was tried up to the macOS 27 desktop, again
  in QEMU, on fake Windows, macOS and Linux disks.
- **The page is drawn without acceleration** (WebKitGTK, also with `nomodeset`):
  on an old PC it can be slow. If it does not start, you stay in the text guide,
  which does everything the graphical one does.
- **Some things stay in the text guide**: building macOS 27 on the disk (when it
  is not already ready on the stick), preparing a new EFI partition and the full
  check of remote assistance.
- **Metal on by default** where the desktop with Metal was seen, even only in the
  simulator (for example the UHD 630 `3E92`): it is turned off in "Installation
  settings".
- **Next to the other systems**: GPT disks only; with BitLocker Windows may ask
  for the recovery key; no RAID/RST and no 4K-sector disks. An Anathema update
  that rewrites `\EFI\BOOT\BOOTX64.EFI` would not find the loader in
  `\anathema\`.
- **Terminal**: it is a root shell, commands can delete data. **"Open the macOS
  disk"** uses apfs-fuse read-only: never tried with a macOS installed on a real
  PC (sealed volume); a disk encrypted with FileVault does not open. Writing (with
  the word SCRIVI) changes one file at a time and only in volumes the tool
  accepts.
- **The boot menu entry** is called "macOS 27 Golden Gate" for disks installed
  with 1.14; those installed before keep "macOS 27 (Anathema)".
- **The ISO is bigger** (about 665 MB instead of 610) for the graphical page's
  engine and for apfs-fuse.

## Limits of building Anathema on the hard disk

- **It is research.** Anathema itself states that on real PCs it has reached
  the desktop only in a few cases; the USB disk the live system writes is a
  boot test, not a system to use.
- **The USB disk holds the system already installed**, booted from there:
  there is no installation onto the internal disk, because Anathema's
  installer app is still built on a Mac.
- **Anathema's drivers are compiled on Linux** (`M27_KEXT_LINUX` option):
  the project says they are not yet shown equivalent to the Mac-built ones.
- **Two fixes of ours to the official code**, until they take them: m27src's
  `Cargo.lock` (left behind after their update #80) and chunked reading of
  Apple's image (without it, extraction runs out of memory even with 15 GB).
  They are in the `anathema/` folder and explained there.
- **Intel graphics drivers: two real PCs so far** (see Metal below). The NUC8 with
  the Iris Plus 655 and laptop HD 620 only in a simulator we wrote, with 32 MB of reserved memory
  too; desktop HD 630 and Skylake laptops not even there, and the screen may stay
  black. On laptops the external HDMI outputs are not adapted.
  Metal (graphics acceleration) is a trial: in the simulator it composes the
  desktop on the Iris Plus 655, the HD 530 and the HD 620 (with 32 MB too), on
  the other cards it was never tried. On a real BE-series NUC8
  with the UHD 620 (`3EA9`) the desktop and Metal work. On a real desktop PC (HD 530, Z270) macOS 27 starts with the Intel
  driver, recognises the monitor and reports Metal 3; whether the desktop is
  really composed with Metal is still to be confirmed.
- **Kaby Lake laptops (Latitude 5285): simulator only.** HD 620 with Metal,
  ALC225 sound, Intel Wi-Fi with itlwm, USB network adapters and the laptop
  drivers (`M27_LAPTOP`) were tried only in our simulator, which imitates the
  Latitude: the real Latitude is missing. Not tried yet: the internal panel
  (eDP), battery and lid (QEMU has neither), I2C keyboard and touchpad, a real
  Wi-Fi 8265 card (in the simulator itlwm loads with no card) and a real USB-C
  port with its adapter. The microphone of the combo jack is not declared by the
  BIOS and is not there.
- **BE-series NUC8 with the UHD 620 (`3EA9`): tried on a real PC, one only.**
  Desktop, Metal (the card shows up as a UHD 630, `3E9B`), wired network (I219-V),
  sound (ALC233/235 with IOAudioHDA) and all the processors work, for over 15
  minutes of use. Not tried: Wi-Fi (the 9560 with Anathema's driver only in the
  simulator, with an emulated card), HDMI sound, sleep, OpenGL, 4K monitors. A USB
  stick in Mac OS Extended format could not be read: the cause is not known
  yet (see "USB sticks and disks" below). Anathema's Wi-Fi driver runs at 54 Mb/s, only with WPA2 or open
  networks, no Bluetooth, and does **not** make USB network adapters work (those
  only work with the itlwm choice). The memory reserved by the BIOS (DVMT) must
  be at least 64 MB.
- **UHD 630 of Coffee Lake desktop PCs (`3E92`, `3E98`, `3E91`): only in the simulator.**
  Never tried on a real PC; in the simulator Metal composes the desktop only with the
  `3E92` and a DisplayPort monitor. The drivers do not turn on the motherboard's HDMI
  sockets: the monitor goes on a DisplayPort. **An HDMI monitor attached to a
  DisplayPort through an adapter is at risk**: in the simulator, with the data of an
  HDMI monitor (YCbCr colours), the driver rejects it on DisplayPort and WindowServer
  stops. The memory reserved by the BIOS (DVMT) must be at least 64 MB.
- **One processor: WindowServer sometimes stops.** With the Anathema
  version used up to 1.12 (`d7a1104`) and one processor WindowServer sometimes stops
  shortly after startup and the screen freezes: about one time in two in the
  simulator. From 1.13 the guide proposes installing with all the processors; on
  a disk already installed there is the "Processors" button → "Try with all the
  processors" (one start only; if it goes well, make it permanent).
- **All the processors: tried on few computers.** On a real PC, so far, on a
  desktop with an i5-6600 and on a NUC8 with an i7-8560U (over 15 minutes of use).
  Anathema's authors get there on other Intel PCs and on a Ryzen. On a computer never tried macOS 27 may hang, stay with a black screen
  or restart: go back to one processor with F9 → "macOS 27 does not start? Go
  back to one processor". If the problem was something else, that is not enough.
- **With more than one processor and Intel graphics the screen can stop.** The picture
  stays still while the computer keeps working. We have seen it several times in our
  simulator, under load or while opening the first programs, with and without our
  fix for the 10-second pauses; the cause is not known, and on a real PC we have not
  confirmed it. Wait a minute; if it does not recover, switch off by holding the power
  button: anything not saved is lost. If it happens again, start from the stick and use
  F9 → "macOS 27 does not start? Go back to one processor": in the simulator, with one
  processor, the screen never stopped in an hour of load, but the computer gets slower,
  and on one real PC it was not enough (see "One processor" below). After that you can try F9 →
  "macOS 27: does the screen stop? Remove or put back the fix for the pauses": it may
  not be enough, and the 10-second pauses return.
- **Safari with Intel graphics.** In the simulator the computer restarted by itself once
  while Safari was being used (an error in the graphics driver). Also in the simulator, 3D
  graphics in web pages (WebGL) runs but is not proven right: one colour read back was wrong.
- **One processor is for getting macOS to start, not for using it at length.** On
  that NUC8, with a single processor, the desktop was very slow and the screen went
  down after about 10 minutes.
- **Damaged boot partition (EFI): repaired only if it is certain how it was.** The
  copy of the state before goes on the complete stick (`copie-efi` folder):
  without that stick connected, or without room, nothing is repaired. With little
  room the copy holds only boot sectors, FATs and root folder. [How to put it
  back](how-to-use.md#putting-the-boot-partition-back-as-it-was).
- **USB sticks and disks in macOS 27.** To exchange files use **FAT32 or exFAT**.
  Tried so far:
  - **in the simulator, with the Anathema version of 1.13**: FAT32, exFAT and plain Mac
    OS Extended (HFS+) open by themselves and can be read and written. A FAT32 stick
    already plugged in at power-on, though, did not open 2 times out of 50: it shows up
    in Disk Utility but not in the Finder, and the cause is not known. Better to plug it
    in with macOS running and the screen unlocked; if it was already in, restart. Do not
    press "Initialize": it erases everything;
  - **on a real PC**: not yet with 1.13. With the previous version a stick was seen but
    did not open by itself (by hand it did), and an HFS+ one could not be read. The
    causes were not found, so it may still happen;
  - **they do not open** (the driver is missing): Windows' NTFS, old-style encrypted
    Mac disks (CoreStorage) and Linux partitions, including the one on the
    HackMate-Live stick, which is why it does not show up on the Desktop. In the
    simulator an NTFS stick blocks nothing and macOS does not modify it.
- **USB sockets that do not work in macOS 27.** macOS uses at most 15 ports for each USB
  controller, and the computer often does not say which ones lead to a socket. From 1.13
  the loader remembers the sockets that were used: if one does not work, power off, plug
  the device in there and power on with it already plugged in. Once is enough. If more
  than 15 sockets are used on the same controller, the last ones learned take the place of
  others. On computers with an Intel 7 or 8 series chipset the ports that the BIOS leaves
  to the old USB 2.0 controller (EHCI) are not learned. Tried in the simulator, never on a
  real PC.
- **`.dmg` files: they open in the simulator, not yet tried on a real PC.** This holds
  for a macOS 27 installed with 1.13: one installed earlier needs a new installation.
- **macOS 27 does not tell you when a disk is not readable.** Anathema turns that
  message off: the stick seems not to be there. Look in Disk Utility → View → "Show
  All Devices". **Never press "Initialize"**: it erases everything. Copy the data from
  another computer.
- **Trash in macOS 27.** With Anathema the Finder offers to delete files at once, without
  the Trash. A macOS 27 installed with 1.13 already has the fix: in the simulator the
  Desktop, Documents, Downloads, Applications and the home folder use the Trash from the
  first start, with two accounts too. **Not tried on a real PC yet.** The top folder of the
  disk is left out: a file there is deleted at once, without the Trash. After a restart
  "Put Back" does not return what was already in the Trash, not even if it came from a
  stick: the file is still there, drag it out (seen in the simulator, cause not known).
- **Spotlight on the first start of macOS 27.** In the simulator a file just created is not
  found in the first minutes; later it is, sometimes only on a following start.
- **While the screen is locked macOS 27 refuses new sticks**: it ejects them a second
  after seeing them. It is an Apple rule, not a fault (seen in the simulator). Unlock the
  screen before plugging them in. If yours was already in, unplug it and plug it in again.
- **Disks in a BIOS RAID (Intel RST and the like): unplug them before starting
  macOS 27.** macOS sees each disk on its own and may write to it, so the two halves of
  a RAID are no longer the same. Anathema's own installer has a driver that prevents
  this (AnathemaDriveGuard); the copy made by HackMate-Live does not have it.
- **Accelerated Intel OpenGL: simulator only.** Not yet tried again with
  the Anathema version of 1.13. The rebuilt Tahoe OpenGL driver
  creates contexts in the simulator, which does not really draw: whether the
  drawing is right will only show on a real PC.
- **New Anathema (0.1.5) in 1.13: still to be tried on a real PC.** The trials on real
  computers described here were made with the version before (`d7a1104`). Apps now run
  in their sandbox, and programs signed by nobody that ask for reserved macOS
  permissions do not start: it is safer, but some program that used to start may not.
- **Updating a macOS 27 already installed: not yet.** To move to the new version you
  reinstall, and the disk is erased: save your files first. 1.13 writes a record on the
  disk (`anathema/hackmate-installato.json`, no passwords or personal data) that future
  updates will use.
- **Fixed version.** The live system always builds the version of the code
  the CI tried; a new version comes with an update of HackMate-Live.
- **Tried:** on GitHub (Alpine in a container, 4 CPUs, 15 GB) the tools, the
  SDK headers, the kernel kit and the macOS 27.3 download; here, with real
  commands, the work area on a fake ext4 partition, Alpine inside the area,
  the source and the tools. **Not yet tried** to the end: the complete build,
  writing the USB disk and booting on a real PC.

## Limits of the report for Anathema

- **The verdicts are Anathema's, not ours.** They come from its database,
  which is based on which Apple driver claims a device and on the few
  results really tried. "There is a driver" does not mean it works: they
  say so themselves.
- **The included copy ages.** The compatibility file is not on the main
  branch of their database yet (December 2026): HackMate-Live includes the
  copy of 13 December 2026 (commit `248655e`) and tries to download the
  updated one from the address their installers will use. Until it is
  published there, the included copy is used.
- **HackMate-Live does not send the report.** The live system has no
  browser: it is saved to a stick and sent from another computer, with
  one's own GitHub account.
- **The same device classes as their installer are checked** (disks,
  network, graphics, audio, USB controllers) plus USB Bluetooth and network
  adapters. The full list of PCI devices is in the separate file.
- Verified with automated tests and in a virtual machine; the issue follows
  their template, but no real issue was sent from here.

## Limits of assisted mode

- **The live system's assisted mode works only while the live system is running.** When the
  computer restarts into macOS or its installer the connection drops; from the macOS 27
  installed with Anathema use HackMate Assistenza, which must be opened by hand. Boot the live system again and
  the "boot logs" check looks in the EFI partitions for those left by OpenCore, if
  "OC file logging" was on in HackMate.
- **Inside HackMate and Stambha the "assisted mode on" notice is not shown**, and F10
  does not stop it: go back to the guide to stop. At those times the helper can only
  watch. The screen is visible if assisted mode was already on when the tool started.
- **Data removal recognises known forms** (serial numbers, addresses, the Wi-Fi
  name...). Personal data written differently, in a disk label for example, gets
  through.
- **Full control gives administrator powers.** The safeguards (a panel that is always
  visible, a second question for dangerous commands, F10) help against mistakes, but do
  not stop someone who wants to do harm: a command can be written so that it is not
  recognised, and a program can escape being stopped or change what the guide shows. Once
  it was turned on, the only safe way to stop is to power off the computer or unplug the
  network. It works only inside the guide:
  not in the BIOS, not in HackMate or Stambha, not in macOS.
- **The portal cannot read the messages**, which are encrypted end to end, but whoever
  runs it sees the Internet addresses and times of the connections.

## Limits of the hardware probe (`hwprobe`)

The probe reads CPUID, PCI configuration space, SMBIOS and ACPI tables, HDA
codecs, EFI variables and MSRs directly, and corrects some systematic
errors of HackMate's detection on Linux (see the README). It is more
precise than reading the output of `lspci`/`dmesg`, but:

- **it has not been tested on real hardware** (see above);
- some tables were compiled from memory out of public sources and may
  contain errors or be incomplete: the *stepping* distinction of Intel
  06_8E/06_9E CPUs, the mapping of some Ethernet controllers (Killer
  E2600/E3000, 82579, 82574L) to kexts, the Realtek codec exceptions, the
  list of problematic NVMe SSDs;
- on laptops with SOF audio the HDA codec is visible only if the classic
  HDA driver manages to load (the ISO forces it with
  `snd_intel_dspcfg dsp_driver=1`, not verified on real hardware);
- the monitor cable on NVIDIA Turing cards (GTX 16, RTX 20, line "Monitor on the
  NVIDIA card") is read from the registers left by the card's firmware or from its
  VBIOS: never tried on a real PC; when it is not certain it says so. It is
  detection only: the ISO has no NVIDIA driver for macOS 27;
- CFG Lock can be read only on real Intel CPUs, not in a virtual machine;
- when the probe and HackMate disagree but the data is not certain, the
  probe does **not** correct: it notes it in the report. The corrections
  applied are listed in the guide and in the report saved on the stick
  (`HackMate-Live-Report/`), so they can always be checked;
- the report does not contain the PC's Windows key (ACPI tables MSDM and
  SLIC) nor the raw SMBIOS table with the serial number and UUID: those
  tables are not copied. `facts.json` and the text report contain no
  serial numbers or MAC addresses.

## Warnings

- Installing macOS on non-Apple hardware may violate the macOS license.
  HackMate-Live is a technical tool: how you use it is your responsibility.
- With Stambha, macOS 27 is installed into the **unallocated space** of
  the disk, next to the other systems: Stambha states that it does not
  touch existing partitions, but it is experimental software. Back up your
  data first.
- The target stick is **erased**. The guide does all it can to prevent
  mistakes (it shows brand, size and contents, warns if other USB disks
  are plugged in, disconnects the boot stick), but the final confirmation
  in HackMate is yours: read the device name before typing `WRITE`.
- Installing macOS (later, from the stick you created) erases the disk you
  choose in Disk Utility. Back up your data first.
