**English** · [Italiano](README.md)

# HackMate-Live

A tiny bootable USB stick that powers the computer on and takes you straight
into [HackMate](https://github.com/hackmatelabs/hackmate) – the tool that
prepares a macOS (OpenCore) install stick tailored to a PC – with nothing to
install, no login and no commands.

- **Base**: Alpine Linux (current stable branch), `linux-lts` kernel, OpenRC.
- **Lives in RAM**: squashfs + overlay on tmpfs; with 3 GB of RAM or more the
  boot stick can be unplugged (or reused as the target).
- **Boot**: UEFI and Legacy BIOS from the same ISO, from a USB stick or a CD.
- **Network**: automatic DHCP over cable; Wi-Fi can be set up from the guide.
- **Interface**: a step-by-step guide **in Italian or English** (chosen on
  the very first screen) that tells you right away what you need, checks the
  Internet connection, detects the hardware, makes you pick the right stick
  and only then launches HackMate.
- **Low-level hardware detection**: a probe (`hwprobe`) reads CPUID, PCI,
  SMBIOS, ACPI, audio codecs, EFI variables and MSRs directly, corrects the
  mistakes of the standard detection and warns *beforehand* about what will
  not work.
- **macOS 27, experimentally**: after the detection the guide says whether
  the computer meets the requirements of
  [Stambha](https://github.com/garvitsurana271/stambha) and, if you want,
  prepares its stick instead of HackMate's.
- **Size**: an ISO of about 580 MB (with the kexts and OpenCore ready for
  HackMate).

```
 power on ─► boot menu ─► [1 Welcome] ─► [2 Internet] ─► [3 Your computer]
                                                                │
 power off/reboot ◄─ [What to do next] ◄─ HackMate ◄─ [5 Ready] ◄─ [4 USB stick]
                                     (or Stambha, for macOS 27)
```

> **Testing status.** Everything was tested in a virtual machine (QEMU, UEFI
> and BIOS). It could not be tested on real computers, nor could HackMate's
> final download/write step be tested (the test VM had no Internet access).
> Of the macOS 27 route, the requirements check, the guide and the verified
> download of Stambha were tested; creating its stick and booting macOS 27
> were **not**. The details, with no sugar-coating, are in
> [docs/limitations.md](docs/limitations.md).

## What's new in 1.14

Before installing macOS 27 read [the limitations](docs/limitations.md): the new
interface has not been tried on a real PC yet.

- **New graphical interface for the whole live system, with automatic
  installation.** After language and keyboard you choose **Automatic** or **For
  experts**. With the automatic one the live system looks at the computer and
  proposes the right choices; you only confirm the disk and the password. Network
  and Wi-Fi, hardware report, remote assistance and tools are in the same
  interface, light or dark, in Italian or English. The text guide is always one
  click away.
- **"Your computer".** A page shows each part of the computer (processor,
  graphics, network, Wi-Fi, sound, disks) and what it gets: drivers, and whether
  it works or not. Then you choose the system: **macOS 27 Golden Gate (Anatema)**
  or **macOS Tahoe 26**.
- **"Installation settings".** The switches are already on as recommended (Intel
  drivers, Metal where it was seen working, network, sound, processors); each one
  has "More information". Apple's licences are accepted with one click and before
  a disk is erased you type its name.
- **Graphical installer for macOS 27.** The whole disk, **the free space** of a
  disk or an existing **partition**: Windows, Linux or another macOS stay and you
  choose at power-on (dual boot). The previous partition table is saved. In the
  PC's boot menu the entry is called **"macOS 27 Golden Gate"**.
- **Disks that did not show up.** Empty disks, freshly formatted ones, Mac disks or
  disks with an open partition now show up, or say why they cannot be used. USB
  sticks plugged in after startup are seen too, to save the report.
- **Terminal and the macOS disk.** Tools has a **terminal** (up to 4 tabs). The
  **"Open the macOS disk"** button opens the installed macOS **read-only**, to take
  files or look at logs without starting it; writing needs an explicit
  confirmation.
- **UHD 630 of Coffee Lake desktop PCs (`3E92`, `3E98`, `3E91`)**, for example
  office mini PCs like the HP EliteDesk 800 G4 Mini: Intel graphics drivers and a
  ready loader on the complete stick. Metal composes the desktop in the simulator
  (`3E92`), never tried on a real PC. Connect the monitor to a **DisplayPort**
  socket: these drivers do not turn on the motherboard's HDMI sockets, and the
  guide reminds you.
- **Monitor cable on NVIDIA cards (GTX 16, RTX 20).** The hardware report says
  whether the monitor is connected to the NVIDIA card with an HDMI or a
  DisplayPort cable (line "Monitor on the NVIDIA card"). It is detection only: the
  ISO has no NVIDIA driver for macOS 27.
- **Fixes.** The automatic choices show the right "Stays as it is" next to Windows;
  if the graphical page does not start, the text guide stays. All the 1.13 fixes stay: shorter graphics wait,
  all the processors, remembered USB sockets, USB sticks and `.dmg` files, Trash,
  macOS on the whole disk, Safari, IOAudioHDA sound, Realtek network (AnathemaRE
  1.0.1), driver warnings.
- **Complete sticks to be redone.** The ready loaders of a stick made with 1.13 are
  no longer valid (there are the new UHD 630 ones): the complete stick has to be
  made again with this version.

## What's new in 1.13

As for 1.12, everything belongs to the experimental route with Anathema and is
a **trial**: read [docs/limitations.md](docs/limitations.md) before using it.

- **All the processors from the first start.** When you install macOS 27 the
  guide proposes starting it with all the processors, tells you when that was
  never tried on that model and warns you that it may hang. It proposes only one where a
  hang was already seen, or where the processor's time counter is not constant.
- **"macOS 27 does not start? Go back to one processor".** New entry in the F9
  menu: it sets the disk back to a single processor without reinstalling and
  without Internet. If the hang damaged that disk's boot partition (EFI), it tells
  you, saves a copy of it on the stick and repairs it; if it is not certain how it
  was, it stops and explains. It works on disks installed with 1.12 too.
- **BE-series NUC8 with the UHD 620 (`3EA9`): tried on a real PC.** Desktop, Metal,
  wired network, sound and all the processors work, for over 15 minutes of use.
  Not tried yet: Wi-Fi, HDMI sound, sleep and OpenGL. A USB stick in Mac OS
  Extended format, with the Anathema version of 1.12, could not be read: the cause is not
  known yet.
- **Anathema 0.1.5.** macOS 27 is built with the version that has just come out,
  which fixes several security problems: apps in their sandbox, checked downloads,
  Wi-Fi. Not tried on a real PC yet. If you already installed macOS 27 you can go on
  using it; to move to the new version you reinstall.
- **USB sticks, USB sockets and `.dmg` files in macOS 27: only in the simulator so
  far.** FAT32, exFAT and Mac OS Extended sticks open by themselves and `.dmg` files
  open. A USB socket that does not work can be remembered: power on once with the device
  already plugged in there. Still to be tried on a real PC:
  [the limits](docs/limitations.md).
- **Desktop PCs without Intel graphics** (with an AMD card, for example). The
  guide adds networking and sound without turning on the Intel graphics drivers.
  The desktop works, but without acceleration: no Metal.
- **Realtek network.** Fixed driver (AnathemaRE 1.0.1): so far tried only with
  the automatic tests.
- **Drivers never forgotten in silence.** Before installing, the guide always
  says what will be missing (Metal, networking, sound) and at the end what is
  really on the disk. If the stick was prepared for another computer, it says so.
- **Why the drivers cannot be added.** Too little memory reserved for the
  graphics by the BIOS, or too little space to prepare them: the guide explains it
  before asking you to accept the licenses, and says what to change.
- **Safer disks.** Before erasing a disk the guide warns if Windows (with
  BitLocker too) or OpenCore starts from it, and right before writing it checks
  again that it is still the disk you chose.
- **HackMate Assistenza: remote help from macOS 27 too.** If something is wrong
  after the installation, your helper can look for the cause without you starting
  from the stick again. The guide puts it in Applications: it is **off until you
  open it**, gives a new code every time and at first only allows reading. It can
  also be added to a macOS 27 that is already installed:
  [how to use it](docs/how-to-use.md#hackmate-assistenza-remote-help-from-macos-27).
- **Complete sticks to be made again.** The ready loaders of a stick made with
  1.12 are no longer valid: the complete stick must be made again with this
  version.

## What's new in 1.12

As for 1.11, everything belongs to the experimental route with Anathema and is
a **trial**: read [docs/limitations.md](docs/limitations.md) before using it.

- **Kaby Lake laptops (like the Latitude 5285).** The live system prepares the
  Intel drivers for laptops with the HD 620 (`5916`) too, with Metal and with the
  32 MB reserved-memory fix; the Latitude loader is also on the complete stick and
  is added without Internet.
- **Laptop sound.** The Realtek ALC225 (Dell calls it ALC3253) works with
  IOAudioHDA, fixed like the NUC8's ALC235: it plays from the internal speakers.
- **Intel Wi-Fi (experimental).** With an Intel Wi-Fi card between the 7260 and
  the 8265 the guide can add [itlwm](https://github.com/OpenIntelWireless/itlwm):
  it asks for the network name and password before installing and
  writes them, in plain text, only to the macOS 27 disk.
- **USB network adapters.** The same choice covers USB (USB-C too) to Ethernet
  adapters with Realtek RTL8153 or RTL8156 or ASIX AX88179 chips: useful on
  laptops without a network socket.
- **Laptop drivers.** On Kaby Lake laptops the live system turns on Anathema's
  laptop drivers by itself (`M27_LAPTOP`): keyboard and touchpad, battery, power
  adapter and lid.
- **NUC8 with the UHD 620 (`3EA9`).** BE-series NUC8s with the UHD 620 use the
  same Intel drivers as the NUC8 with the Iris Plus 655: the card shows up as a
  UHD 630 (`3E9B`). Metal tried in the simulator: it composes the desktop. The
  loader is already on the complete stick.
- **Intel Wi-Fi 9560 with Anathema's driver (experimental).** With an Intel
  9260, 9560 (the NUC8's), AX200, AX201, AX210 or AX211 Wi-Fi card the guide adds
  Anathema's Wi-Fi driver together with the Intel wired network; name and
  password are chosen before installing. In the simulator it joins a WPA2 network
  and browses. This loader (NUC8 with Wi-Fi) is on the complete stick too.
- **ALC233 sound.** The IOAudioHDA fix for the ALC235 also covers the ALC233
  (Linux calls the ALC235 "ALC233" as well).
- **Known problem (still there from 1.11).** With one processor WindowServer
  sometimes stops shortly after startup; the way out is "Processors" → "Try with
  all the processors".
- **Tried only in the simulator.** All this was tried only in our simulator, not
  on a real Latitude nor on a real BE-series NUC8: see the limitations.

## What's new in 1.11

Everything new for macOS 27 belongs to the experimental route with Anathema
("macOS 27 with Anathema" in the guide) and is a **trial**: read
[docs/limitations.md](docs/limitations.md) before using it.

- **Newer Anathema, with Safari.** The live system builds macOS 27 with a more
  recent Anathema (`d7a1104`), which checks the system programs against its
  trust list. macOS 27 now has Safari.
- **macOS takes the whole disk.** At the first start macOS grows by itself into
  the free space of the chosen disk, instead of staying at about 36 GB.
- **Intel drivers with Metal.** Behind the "Intel drivers" button the live
  system adds the macOS 26 Metal driver, adapted: programs and the desktop can
  use graphics acceleration. In the simulator it works on the Iris Plus 655
  (NUC8) and the HD 530; Metal tried in the simulator on the HD 620 too (Kaby
  Lake laptops), even with 32 MB reserved. The other Intel graphics in the table,
  such as the UHD 630, use the same driver but have not been tried yet.
- **The first real PC.** On a desktop PC with an HD 530, macOS 27 starts with
  the Intel driver, recognises the monitor and reports "Metal 3". Whether the
  desktop is really composed with Metal is still to be confirmed.
- **Network and sound picked by themselves.** The guide recognises the wired
  network card (Intel, Realtek or Killer) and the motherboard's sound, and adds
  them together with the Intel drivers, with no extra questions. Sound uses
  IOAudioHDA, which drives the motherboard's jacks and the monitor's HDMI.
- **NUC8: network and sound.** On the NUC8 the guide adds by itself the Intel
  network (I219-V) and the Realtek ALC235 sound (headphones, with the fixed
  IOAudioHDA), tried in the simulator; the NUC8 loader is in the full stick too.
- **Processors.** By default macOS 27 starts with one processor. The
  "Processors" button tries one start with all of them and, if it goes well,
  makes it permanent.
- **Known problem.** With one processor, on this Anathema version, WindowServer
  (the macOS screen) sometimes stops shortly after startup: about one time in two
  in the simulator. The way out is "Processors" → "Try with all the
  processors".
- **Full stick with the drivers ready.** The stick with macOS 27 already built
  also holds the Intel drivers for every recognised graphics: they are added
  with no Internet.
- **32 MB fix.** On laptops that reserve only 32 MB for the graphics (for
  example Kaby Lake with an HD 620) the live system adapts the driver by
  itself; where the memory is not enough it says so beforehand.
- **Accelerated OpenGL (optional).** After choosing the drivers you can add the
  macOS 26 Intel OpenGL driver: programs that use OpenGL draw with the graphics
  instead of the processor. Tried only in the simulator.
- **"EFI only" mode.** For those who already have macOS installed: HackMate
  prepares only the EFI folder, on a FAT32 stick or in a folder, with no
  Recovery and nothing formatted. "Check an EFI" verifies it without writing.
- **AMD cards in the hardware report.** The guide warns when the card is an RX 580
  2048SP or an RX 550 "Lexa", which macOS does not recognise by itself, explains
  why the integrated graphics stays without a screen next to an AMD card and why
  HackMate offers at most Ventura on Intel desktop PCs of the 4th to 6th
  generation.
- **Commands for trials.** `hml-cdclk-info` reads the display clock and the
  graphics memory of an Intel PC; the `hml-cdclk=1` argument (a trial, never
  tried on a real PC) is for 4K at 60 Hz; `hml-salva-vbios` saves an AMD card's
  VBIOS encrypted only, on your own stick or disk and never on the network. With
  32 MB of graphics memory the guide explains how far an external monitor goes
  (2560x1440).
- **Stambha 0.6.7.** Requirements and texts updated to the latest version
  (among its news: Radeon RX 6000, 7000 and 9000 and MT7921 Wi-Fi).
- **Safer automatic fixes.** On FAT32 sticks copying the kexts no longer stops
  because of file permissions. HackMate is downloaded from its new address,
  [hackmatelabs/hackmate](https://github.com/hackmatelabs/hackmate).

## Three steps

1. **Get the ISO**: download it from the repository's
   [Releases](../../releases) page (GitHub Actions builds it for every
   version), or build it yourself (Linux x86_64, root):
   ```sh
   sudo ./build.sh
   ```
2. **Write it to a USB stick** in image mode (Rufus "DD", balenaEtcher, or):
   ```sh
   sudo dd if=iso/hackmate-live-1.11-x86_64.iso of=/dev/sdX bs=4M conv=fsync status=progress
   ```
3. **Boot the computer from the stick** and follow the guide.

**Which macOS?** There are two routes; the guide offers them after
detecting the computer:

- **up to macOS Tahoe (26)**, with HackMate and OpenCore: this is the
  tested route. Tahoe is the last version Apple released for Intel
  processors; older computers get the earlier ones (Sequoia, Sonoma,
  Ventura, Monterey...);
- **macOS 27**, **experimentally**, with
  [Stambha](https://github.com/garvitsurana271/stambha). macOS 27 exists
  only for Apple Silicon and cannot be installed with OpenCore: Stambha
  boots that macOS on a PC by translating its code on the fly. HackMate-Live
  checks the requirements, downloads Stambha's tool and runs it on the
  chosen stick. Stambha's authors call it experimental: slower than a real
  Mac, and not guaranteed to boot on every computer.

See [which macOS version](docs/how-to-use.md#which-macos-version) and
[macOS 27 with Stambha](docs/how-to-use.md#macos-27-with-stambha-experimental-route).

Documentation:

- [docs/how-to-use.md](docs/how-to-use.md) – for those who use the stick;
- [docs/how-to-build.md](docs/how-to-build.md) – build, options, tests;
- [docs/limitations.md](docs/limitations.md) – what it does not do and what
  has not been verified.

## What the user sees

1. **Boot menu** (graphical, in Italian and English, starts by itself after
   6 seconds) with alternatives for difficult cases: text only, native video
   drivers, no copy to memory.
2. **Language** – Italiano or English: it is the first question, and it can
   be changed at any time (button on the welcome screen or F9 menu). Whoever
   picks English while the keyboard is still Italian is asked about the
   keyboard right away.
3. **Welcome** – "what you need" with live status: Internet, USB stick,
   laptop power, time required. It says explicitly whether a **second
   stick** is needed or the boot stick can be reused.
4. **Internet** – automatic with a cable. Otherwise: list of Wi-Fi
   networks, password, connection. The check is a real TLS connection to
   GitHub; if the PC clock is wrong (flat motherboard battery) it is fixed,
   because secure downloads would fail otherwise.
5. **Your computer** – hardware summary and notices at three levels
   (blocker / warning / note), each with a "What to do". Then **which macOS
   to pick**: the version recommended for the detected hardware and, when
   it is not the newest, the reason (for example: in Tahoe 26 the built-in
   audio stays silent). At the bottom, the
   **macOS 27 with Stambha** box: requirements met, experimental or not
   suitable, with the reason, and the expected speed (an estimate from the
   parts). On "Next" the guide asks **which macOS** to
   install: up to Tahoe 26 with HackMate (the default) or macOS 27 with
   Stambha.
6. **USB stick** – a self-refreshing list with brand, size and contents of
   every stick; a warning if other USB disks are plugged in; the boot
   stick, when no longer needed, is disconnected in software so it cannot be
   picked by mistake.
7. **Ready** – a cheat sheet for HackMate's screens, personalised with the
   name of the chosen stick and with the row of the recommended macOS
   version.
8. **HackMate** (or **Stambha**: it is downloaded, verified and run on the
   chosen stick).
9. **What to do next** – the guide checks that the stick really contains
   OpenCore, `config.plist` and the Recovery, and that among the **drivers
   (kexts)** the one for a detected part is not missing (network, graphics
   card, laptop keyboard, Wi-Fi…): if it is, it says so, without touching
   the stick. It also compares the macOS version you chose with the
   recommended one; then it explains BIOS
   settings, booting and installation, and can save the hardware report on
   the stick. For Stambha it checks the boot files and explains its own
   steps (unallocated disk space, "Install macOS").

Keys: arrows and Enter; **F2** keyboard; **F9** menu (language, start
HackMate or Stambha directly, hardware report for Anathema, shell, reboot,
power off). A root shell is always available on `Ctrl+Alt+F2`.

Real screens, captured from the ISO booted in QEMU:

| | |
|---|---|
| ![Boot menu](docs/img/1-menu-avvio.png) | ![Language choice](docs/img/0-lingua.png) |
| ![Welcome, in English](docs/img/2-welcome-english.png) | ![Hardware detection, in English](docs/img/3-your-computer-english.png) |
| ![USB stick (Italian)](docs/img/4-chiavetta.png) | ![Ready (Italian)](docs/img/5-si-parte.png) |
| ![Stambha's requirements for macOS 27 (Italian)](docs/img/6-macos27-stambha.png) | ![Which macOS do you want to install? (Italian)](docs/img/7-quale-macos.png) |
| ![The macOS version recommended for this computer (Italian)](docs/img/9-macos-consigliato.png) | ![The kext check on the stick (Italian)](docs/img/10-controllo-kext.png) |

(In the test virtual machine the outcome for Stambha is "not suitable": the
graphics card is virtual and the disk is 40 GB. The last screen was
obtained with a test stick from which the kext of the network card had been
removed on purpose.)

## Repository layout

```
build.sh                      main script: produces the ISO
config/
  build.conf                  defaults (versions, repositories, label)
  packages.txt                packages of the live system, commented
  alpine-keys/                Alpine public keys used to verify apk.static
  initramfs-init              initramfs init (finds the media, toram, overlay)
  mkinitfs-features/          modules and files to include in the initramfs
  grub.cfg, grub-theme/       boot menu
  hackmate.initd              OpenRC service   -> /etc/init.d/hackmate
  hackmate-launcher.sh        launcher         -> /usr/local/bin/hackmate-launcher
  local.d-hackmate.start      alternative autostart method (disabled)
  glibc-shim.c                compatibility library (one function) for Stambha
  interfaces, inittab         basic network and consoles
rootfs-overlay/               files copied as they are into the live system
  usr/local/bin/hackmate            wrapper: starts HackMate from /opt/hackmate
  usr/local/bin/hml-session         loop guide -> HackMate or Stambha -> guide
  usr/local/bin/hml-run-hackmate    updates and starts HackMate, handles errors
  usr/local/bin/hml-run-stambha     downloads, verifies and starts Stambha (macOS 27)
  usr/local/lib/hackmate-live/
    guide.py                  step-by-step guide (Textual)
    hmli18n.py, i18n.sh       language (Italian/English) for Python and the shell
    hmlsys.py                 network, Wi-Fi, sticks, clock: no interface
    hmlaudio.py               experimental Tahoe audio: IOAudioHDA instead of AppleALC
    hmlcorrezioni.py          known defects fixed on the stick after HackMate, records of recognised computers
    hmlanathema.py            Anathema built by the live system on a work area on the hard disk
    anathema/                 build script in Alpine (the same as the CI's) and fixes
    hwprobe/                  low-level hardware probe
    hwprobe/stambha.py        Stambha's requirements checked against the detected facts
    hwprobe/macos.py          which macOS version suits this computer
    hwprobe/kexts.py          which kexts the HackMate stick must carry
    hwprobe/anathema.py       hardware report in Anathema's format (anathema-hwdb)
    check_deps.py             checks HackMate's Python dependencies
  etc/hackmate-live/foot.ini  look of the graphical terminal
  etc/modprobe.d/, etc/profile.d/
scripts/
  lib.sh                      shared functions
  01-install-packages.sh      rootfs + packages
  02-install-hackmate.sh      HackMate in /opt/hackmate (+ SSDTTime)
  03-configure-autostart.sh   overlay, services, autostart
  04-cleanup.sh               slimming down
  05-make-iso.sh              initramfs, squashfs, GRUB, ISO
tests/
  qemu-boot.sh                boots the ISO in QEMU
  test_guide.py               the guide driven as a user would (in English too)
  test_hmlsys.py              network, Wi-Fi, sticks
  test_hmlaudio.py            IOAudioHDA: download, config.plist, restore
  test_hmlcorrezioni.py       automatic fixes: what changes, backup, restore
  test_hmlanathema.py         Anathema: work area, build start, progress
  test_hwprobe_*.py           the hardware probe on simulated machines
.github/workflows/            ISO build and Releases on GitHub
docs/                         how to build, how to use, limitations (it/en)
iso/                          the ISO ends up here (not versioned)
```

## Technical choices, and why

The criterion, as the specification asks, was "simple and robust": when
there were two ways, the one with fewer moving parts was chosen, and
wherever something can fail there is always a fallback.

### Base system

| Choice | Why |
|---|---|
| **Alpine Linux `latest-stable`** (v3.25 today) | Small, musl + busybox, up-to-date packages. The current stable branch already has `py3-textual` 8.x, the version HackMate requires. `--alpine-branch` lets you pin one. |
| **`linux-lts`** | The Alpine kernel with the widest hardware support; unneeded modules are removed (multimedia, InfiniBand, network file systems...). |
| **OpenRC** | Alpine's native init: no reason to change it. |
| **eudev** (not mdev) | HackMate and the probe use `lsblk`, `/dev/disk/by-*` and device properties: with udev they are reliable. |
| **`gcompat`** | Some tools HackMate downloads are built for glibc, and so is Stambha's tool. |

### Build

| Choice | Why |
|---|---|
| **Signed `apk.static`, not a starting ISO or minirootfs** | A single file to download, whose **signature is verified** with the Alpine keys kept in the repository. From there on everything comes from Alpine's signed repositories. |
| **Alpine build environment in a chroot** (`work/builder`) | The host needs no xorriso, GRUB, squashfs-tools...: `tar`, `openssl` and `chroot` are enough. The build is identical on any distribution. |
| **Five numbered scripts** | One per phase, readable from top to bottom. The specification had four: the fifth (`05-make-iso.sh`) separates ISO creation from cleanup. |
| **`--resume`** | Redoes only configuration and ISO in about a minute: handy when working on the guide. |
| **squashfs zstd -19, 1 MB blocks** | Much faster to decompress than xz (quicker boot) with a practically identical ISO: 422 MB against the 411 MB measured with `--comp xz`. |

### Boot

| Choice | Why |
|---|---|
| **GRUB with `grub-mkrescue`** | One tool produces a hybrid BIOS + UEFI ISO, valid both as a CD and written to a stick. No syslinux + GRUB combination to maintain. |
| **initramfs with its own init** (via `mkinitfs`) | Alpine's standard init is designed for "diskless" installs with an apkovl; here only one thing is needed: find the media labelled `HACKMATE_LIVE`, mount the squashfs, put a tmpfs overlay on top. It is 200 lines of commented shell, with an emergency screen in Italian and English if the media cannot be found. |
| **Automatic `toram` from 3 GB of RAM** | With the system in memory the boot stick is free: it can be unplugged or reused as the target ("one stick is enough"). Below the threshold the system stays on the media, without risking running out of RAM. |
| **`nomodeset` + `gfxpayload=keep` by default** | The screen stays as the firmware set it up and the kernel uses it through `simpledrm`: it works with any graphics card without drivers or firmware (which are in fact not included). The alternatives are in the menu. |
| **Precomputed OpenRC dependencies** | OpenRC would rebuild its dependency map at every boot: on a live system it is always the same, so it is computed at build time. |
| **`log_buf_len=4M`** | HackMate looks for hardware information in `dmesg`: the larger buffer keeps the first lines from being lost. |

### Starting HackMate automatically

| Choice | Why |
|---|---|
| **OpenRC service `hackmate` with `supervise-daemon`** | It is the main method named by the specification. The supervisor relaunches the interface if it closes, so the user is never left in front of an empty screen. |
| **`use net` instead of `need net`** | A deliberate difference from the specification. With `need net` an unplugged cable would keep the service from starting: a black screen with no explanation. This way the interface always starts and it is the guide that says, plainly, that the Internet is missing and how to fix it. |
| **`dhcpcd` in the background** | It does not block the boot waiting for an address and handles cable, Wi-Fi and USB tethering by itself as soon as they appear. |
| **Launcher with fallback** | It tries graphical mode; if that does not come up within a few seconds it switches to the text console and remembers it. The same program works in both. |
| **`/etc/local.d/hackmate.start`** | The alternative method foreseen by the specification is included but not executable, so that two interfaces are not started. |
| **No login** | The system is single-user (root) and offers no network services: there is nothing to protect with a password, and asking for one would only be an obstacle. Consoles 2 and 3 offer a shell to those who know what to do with it. |

### Interface

| Choice | Why |
|---|---|
| **cage + foot** (Wayland in kiosk mode, `pixman` software rendering) | The Linux console has 16 colours, few symbols and tiny characters on high-resolution screens. A full-screen graphical terminal gives true colours, characters sized to the resolution and a mouse. The cost is about 60 MB of ISO (Mesa/LLVM are wlroots dependencies even when unused). |
| **`seatd-launch`** | Gives cage access to screen and keyboard without logind/elogind. |
| **Guide in Python + Textual** | They are already in the ISO because HackMate needs them: no extra dependency. |
| **Guide *before* HackMate, no changes to HackMate** | HackMate is updated often: modifying it would mean chasing it. The guide stays around it and hands it only one file (`--spec`), which HackMate already supports. |
| **ASCII only in text mode** | The console lacks the graphical symbols: the guide uses `[OK]`, `[!!]`, `->` and works down to 80×25. |
| **Two languages, texts side by side in the code** (`L("Avanti", "Next")`) | With only two languages a separate translation catalogue is just one more file that falls behind: this way whoever changes a sentence sees the other one too. The choice is stored in `/run/hml/lang`, which the shell scripts read as well; `hml.lang=it\|en` at boot skips the question. The boot menu and the initramfs messages, which come *before* the choice, are written in both languages. |
| **Italian keyboard by default, F2 to change it** | HackMate's final confirmation requires typing `/`: with the wrong layout that would be a puzzle. Choosing English prompts for the keyboard immediately. |

### HackMate

| Choice | Why |
|---|---|
| **`git clone` into `/opt/hackmate`, `src/` only** | As per the specification; the sparse clone leaves out documentation and unneeded files. |
| **`py3-textual` from Alpine, no `pip` at build time** | Alpine's version satisfies HackMate's constraint (`textual>=8,<9`): no virtualenv, no compiling. `pip` stays in the system only in case a HackMate update asks for a new dependency. |
| **Update at startup with `git`** | HackMate would update itself anyway, asking for confirmation. `hml-run-hackmate` does it first, silently, with a time limit; if the new version does not start you can go back to the bundled one. `hml.noupdate` turns it off. |
| **SSDTTime bundled, with Alpine's `iasl`** | HackMate downloads SSDTTime and an `iasl` built for glibc that would not run on Alpine: the build prepares them in advance, linking the native `iasl`. |
| **Recovery cache disabled on low RAM** | HackMate keeps a second copy of the Recovery as a cache: useful on a PC, useless in a system that lives in RAM. Below 6 GB available it is avoided. |

### macOS 27 with Stambha

| Choice | Why |
|---|---|
| **A second route, not a replacement** | There is no macOS 27 for x86: HackMate and OpenCore cannot install it. [Stambha](https://github.com/garvitsurana271/stambha) (GPL-2.0, built on [Stela](https://github.com/tylertms/Stela)) does something else: it boots the Apple Silicon macOS and translates it. The guide asks which route to take after the hardware detection; HackMate remains the default. |
| **Requirements check inside the probe** (`hwprobe/stambha.py`) | The same facts read at a low level (CPUID, PCI, SMBIOS, EFI variables, partitions in `/sys/block`) are compared with the requirements published by Stambha 0.6.7: x86-64-v2 CPU, memory, UEFI, Secure Boot, graphics card (by PCI ID), NVMe or AHCI disk with 60 GB unallocated, network. You see the outcome *before* erasing a stick. |
| **Stambha downloaded on demand, not bundled in the ISO** | It is updated often and weighs 100 MB: a bundled copy would soon be old. `hml-run-stambha` fetches the latest version published by its authors and compares the file's SHA-256 checksum with the one published next to it; if they differ it does not run it. |
| **`gcompat` + `libgcc` + a one-function library** | The tool is built for glibc. On Alpine it runs with gcompat, except for one symbol gcompat lacks (`__res_init`): `config/glibc-shim.c` provides it and is loaded for Stambha only. |
| **"Online" installer preselected** | The "Offline" one would download about 18 GB of macOS into the user's folder, which on a live system is RAM. "Online" downloads only the boot files (about 0.5 GB); the rest arrives during installation. |
| **No changes to Stambha** | As with HackMate, the guide wraps around it: no modified copies to keep up to date, and credit and bug reports stay with its authors. |

### Hardware detection (`hwprobe`)

On Linux, HackMate detects hardware by reading the text output of `lspci`,
`/proc/cpuinfo` and `dmesg`. That works in common cases but has systematic
errors. HackMate-Live's probe reads the same information at the source and
corrects the profile HackMate will use:

| Source | What it yields |
|---|---|
| CPUID (`/dev/cpu/*/cpuid`, `/proc/cpuinfo`) | real family/model/stepping → generation and platform even when the marketing name misleads (Pentium, Celeron, "Core 7 150U", Comet Lake mistaken for Ice Lake) |
| PCI configuration space (`/sys/bus/pci`) | class, IDs, subsystem and the **full path through the bridges** of GPU, audio, network, NVMe, Thunderbolt, USB4, VMD/RST |
| HDA codecs (`/sys/class/sound`, `/proc/asound`) | the real analog codec (not the HDMI one), with Dell/HP/Lenovo OEM names mapped back to the Realtek model |
| Raw SMBIOS/DMI | model, chassis type (laptop or desktop without guessing from the battery), memory, BIOS |
| ACPI (`/sys/firmware/acpi`) | real I2C or PS/2 touchpad, tables present |
| EFI variables, MSR 0xE2 | Secure Boot, UEFI/Legacy mode, CFG Lock |

HackMate errors on Linux that get corrected (found by reading
`hardware.py`):

1. the CPU vendor stays `genuineintel`/`authenticamd` while the rest of the
   program compares against `intel`/`amd` (SSDTs and quirks are skipped);
2. the PCI address is read without the bus number: devices behind a bridge
   appear to sit on the root bridge;
3. some 10th-generation CPUs are treated as Ice Lake;
4. Pentium, Celeron, Core m and the new "Core 7" come out as generation 0;
5. only the first audio codec is read (often the HDMI one);
6. any "i2c" in the kernel messages selects the I2C touchpad driver, even
   when the touchpad is PS/2;
7. the machine type depends solely on whether a battery is present.

The corrections are passed to HackMate through its own `--spec` option,
only when needed; each is listed with its reason in the guide and in the
report. Where the data is not certain the probe does **not** correct and
notes it instead. The detected facts also feed the preventive checks:
Secure Boot on, Legacy boot, SATA in RAID/RST mode, VMD, incompatible SSDs,
unsupported GPUs, and so on.

Two more answers come from the same facts, both informative only:

- **which macOS to pick** (`hwprobe/macos.py`). The list of possible
  versions is asked to HackMate itself (`recovery.compatible_versions`), so
  it matches what the user will see; from there the probe goes down to the
  newest version that adds no limits for the detected hardware, applying
  those documented by the Dortania
  guides (AVX2, SSE4.2, drivers of the older Intel and AMD graphics, analog
  audio gone in Tahoe). Each limit is shown with its explanation;
- **which kexts the stick must carry** (`hwprobe/kexts.py`). When the work
  is done the guide reads `EFI/OC/Kexts` and reports a missing driver for a
  detected part. It downloads and adds nothing: adding a kext also means
  writing it into `config.plist` in the right order, which is HackMate's
  trade. A test compares the rules with HackMate's own selection, so the
  check gives no false alarms when HackMate changes;
- **a hardware report for Anathema** (`hwprobe/anathema.py`), a research
  project for macOS 27 without OpenCore. The verdicts come from its
  database ([anathema-hwdb](https://github.com/summythq/anathema-hwdb), MIT
  licence): the probe uses the same lookup order as their library (id with
  subsystem, id, most specific class rule) and prepares the issue in their
  template. The tests repeat, on the included copy, those of their library.

## Differences from the specification

| Specification | Implementation | Reason |
|---|---|---|
| start from an Alpine ISO/minirootfs | signed `apk.static` + repositories | one verified file, no archives to unpack |
| `need net` in the service | `use net` | the interface must start even without a network, to be able to explain it |
| four scripts in `scripts/` | five (+ `lib.sh`) | ISO creation has its own script |
| HackMate started directly | step-by-step guide, then HackMate | later request: clear interface, guided steps |
| dependencies via `pip`/venv | Alpine's `py3-textual` package | same version, fewer parts |
| text console | graphical terminal with console fallback | readability; the fallback guarantees robustness |
| – | `hwprobe` hardware probe | later request: more precise, low-level detection |
| – | Italian/English language choice | later request |
| – | second route: macOS 27 with Stambha | later request; macOS 27 cannot be installed with HackMate |

Completion criteria of the specification:

| Criterion | Status |
|---|---|
| `build.sh` produces a bootable ISO | yes, verified |
| UEFI and Legacy BIOS | yes, both verified in QEMU |
| boot to RAM, network via DHCP | yes, verified in QEMU |
| HackMate starts by itself, as root, with no login | yes, verified (preceded by the guide) |
| ISO under 600-700 MB | yes: about 580 MB |
| HackMate within 30-40 seconds | **estimated, not measured**: without KVM, emulation is 10-20 times slower than real hardware (about 2 minutes in the test VM) |
| errors handled understandably | yes: graphics → text fallback, network guidance, recovery menu if HackMate or the guide close badly |
| limitations documented | [docs/limitations.md](docs/limitations.md) |

## Security and privacy

- The build verifies the signature of `apk.static` and uses only signed
  Alpine repositories; HackMate and SSDTTime are cloned over HTTPS from
  GitHub.
- The live system has no services listening on the network, no password,
  and saves nothing on the computer: at power-off it is gone.
- HackMate-Live sends no data. To check the connection it opens a
  connection to `github.com` and to `osrecovery.apple.com`, the same servers
  HackMate will download from.
- HackMate, in turn, contacts GitHub and Apple and asks for consent before
  sharing a hardware summary.
- Stambha is downloaded from GitHub only if you choose the macOS 27 route;
  the file's SHA-256 checksum is compared with the one published by its
  authors. After that it is Stambha that downloads macOS from Apple's
  servers.
- The hardware report saved on the stick does not contain the PC's Windows
  key (ACPI tables MSDM and SLIC) nor the raw SMBIOS table with the serial
  number and UUID: those tables are not copied.

## License

The scripts and files in this repository are distributed under the MIT
license (see [LICENSE](LICENSE)). The ISO contains third-party software
under its own licenses: Alpine Linux, the Linux kernel, firmware, HackMate
(MIT), SSDTTime. [Anathema](https://github.com/summythq/anathema) and its
[drivers](https://github.com/summythq/anathema-drivers) (MIT, with parts by other
authors under their own licenses) are downloaded when macOS 27 is built: the ISO
only has our fixes. Stambha (GPL-2.0) is **not** in the ISO: it is downloaded
from its own repository when you use it, unmodified. macOS is Apple software: installing it on non-Apple
hardware may violate its license.
