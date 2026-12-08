**English** · [Italiano](come-usare.md)

# How to use HackMate-Live

HackMate-Live is a bootable stick: start the computer from it and you find
yourself inside a step-by-step guide, in Italian or English, that prepares,
with [HackMate](https://github.com/riftaway7-code/hackmate), the macOS
install stick suited to **that** computer. There is nothing to install and
there are no users or passwords.

## What you need

| What | Notes |
|---|---|
| The computer you want to install macOS on | 64-bit, at least 2 GB of RAM (4 GB or more is better) |
| A stick for HackMate-Live | 1 GB or larger |
| A stick for macOS | 4 GB or larger, **it will be erased**. If the computer has at least 3 GB of RAM it can be *the same one* as HackMate-Live (see below) |
| Internet | network cable (recommended), Wi-Fi or an Android phone with USB tethering |
| 20-40 minutes | nearly all of it downloading (about 700 MB) |

## 1. Write the ISO to the stick

The ISO must be written "as is" (image/DD mode), not copied as a file.

- **Windows**: [Rufus](https://rufus.ie) → select the ISO → when it asks
  for the mode choose **"Write in DD Image mode"**. Alternatively
  [balenaEtcher](https://etcher.balena.io).
- **macOS**: balenaEtcher, or from the Terminal
  `sudo dd if=hackmate-live-1.0-x86_64.iso of=/dev/rdiskN bs=4m` (where
  `diskN` is the stick, see `diskutil list`; unmount it first with
  `diskutil unmountDisk /dev/diskN`).
- **Linux**:
  `sudo dd if=hackmate-live-1.0-x86_64.iso of=/dev/sdX bs=4M conv=fsync status=progress`
  (where `/dev/sdX` is the stick, see `lsblk`).

Always double-check the disk name: `dd` erases without asking.

You can verify that the download is intact by comparing its checksum with
the `.sha256` file that comes with the ISO
(`sha256sum -c hackmate-live-*.sha256`).

## 2. Boot the computer from the stick

Plug in the stick, power on and open the boot menu (usually **F12**; on
some computers F9, F11, F8 or Esc). Choose the stick, preferably the entry
that starts with **UEFI**.

If the computer refuses the stick ("Secure Boot violation" or similar),
enter the BIOS and turn off **Secure Boot**: it has to be off for macOS
anyway.

The HackMate-Live menu appears. If you touch nothing, the first entry
starts after 6 seconds.

| Entry | When to use it |
|---|---|
| **Avvia HackMate-Live / Start HackMate-Live** | always, as the first choice |
| Schermo nero? Solo testo / Black screen? Text mode | if the screen stays black with the first entry |
| Driver video nativi / Native video drivers | last resort, if the first two show nothing |
| Meno di 4 GB di RAM / Less than 4 GB of RAM | the system is not copied to memory: the stick must stay plugged in |

The menu entries are written in Italian and English: you choose the
language a moment later.

## 3. Follow the guide

In about half a minute the first question appears: **Lingua / Language**.
Pick *Italiano* or *English* with the arrow keys and press Enter. You can
change it later, from the "Language" button on the welcome screen or from
the **F9** menu. If you pick English you are asked about the keyboard right
away.

Then the guide starts. You move with the **arrow keys** (or Tab, or the
mouse) and confirm with **Enter**.

1. **Welcome** – the list of what you need, with live status (is the
   Internet there? is the stick plugged in? is the laptop charging?). With
   **F2** you choose your keyboard layout.
2. **Internet** – with a cable there is nothing to do. Without one the list
   of Wi-Fi networks appears: pick yours and type the password. The check
   is real (a secure connection to GitHub), not a mere "ping"; if the PC
   clock is wrong it is fixed automatically.
3. **Your computer** – hardware detection: processor, graphics, audio,
   network, disks, firmware settings. The notices say plainly what will not
   work and **what to do** (for example "Secure Boot is on → turn it off in
   the BIOS").
4. **USB stick** – choose which stick to prepare. The list refreshes by
   itself when you plug one in. The guide shows brand, size and contents of
   each, so you recognise it, and warns you if other USB disks are plugged
   in that you might erase by mistake.
5. **Ready** – the guide leaves you a cheat sheet, screen by screen, of
   what to choose in HackMate, including the exact phrase to type for the
   final confirmation (`WRITE /dev/sdX1`).

When HackMate closes, the guide comes back, **checks the stick** (are
OpenCore, the configuration and the macOS Recovery there?) and explains the
next steps: BIOS settings, booting from the stick, installation. "Save
report" copies the full hardware report to the stick (folder
`HackMate-Live-Report`), useful if you need to ask for help.

### One stick or two?

- **Two sticks (recommended)**: one for HackMate-Live, one for macOS. As
  soon as you choose the target, the guide "disconnects" the boot stick in
  software: you can unplug it and you cannot pick it by mistake in HackMate.
- **One stick only**: possible if the system was loaded into memory (this
  happens automatically with 3 GB of RAM or more). In the guide choose the
  boot stick as the target: it will be erased and become the macOS stick.
  HackMate-Live keeps working until you power off; to use it again you will
  have to write the ISO again.

## Which macOS version?

You choose the version inside HackMate (screen 4, "macOS version").
HackMate suggests the one suited to your computer: when in doubt, keep the
suggested one.

| Version | Intel processor required (according to HackMate) |
|---|---|
| **macOS Tahoe (26)** – the newest one that can be installed | 7th generation or later; an NVIDIA card, if present, must be disabled in the BIOS |
| macOS Sequoia (15), Sonoma (14) | 7th generation or later |
| macOS Ventura (13) | 6th generation or later |
| macOS Monterey (12) | from the 2nd generation: it is the last one for processors older than Skylake |
| macOS Big Sur (11) and earlier, down to Yosemite (10.10) | for older computers |

With AMD Ryzen processors and with some graphics cards (NVIDIA in
particular) the list gets shorter: HackMate shows only the versions that
are possible.

**macOS 27 and later cannot be installed with HackMate**, nor with any
other OpenCore-based method: Apple declared macOS Tahoe (26) the last
version for Intel processors, and from 27 onwards macOS exists only for
Macs with Apple Silicon. There is no x86 macOS left to boot, so this is not
a limit of HackMate-Live, nor something an update could fix.

For macOS 27 on a PC there are projects of a completely different kind,
such as [Stela](https://github.com/tylertms/Stela) and
[Stambha](https://github.com/garvitsurana271/stambha) (derived from it):
they do not use OpenCore, they boot the Apple Silicon macOS and translate
its code on the fly. As of late 2026 they are under heavy development and
their own authors call them experimental: slower than a real Mac and not
guaranteed to boot on every computer; the supported graphics are NVIDIA
(GTX 16, RTX 20-50), while AMD and Intel are being tested. HackMate-Live
neither uses nor prepares them: for those, follow the instructions of the
respective projects. With HackMate the newest version remains Tahoe.

The exact list depends on HackMate, which updates itself at startup: if it
changes, what you see on the screen is what counts.

## Useful keys

| Key | What it does |
|---|---|
| Arrows, Tab | move around; ↑ ↓ scroll the text when it is longer than the screen |
| Enter | confirm |
| **F2** | change keyboard layout |
| **F9** | menu: start over, language, start HackMate now, shell, reboot, power off |
| Ctrl+Alt+F2 | a root shell on another console (Ctrl+Alt+F1 to go back) |

## If something goes wrong

- **Black screen after the menu** → restart and choose "Black screen? Text
  mode".
- **The Internet does not work** → use a cable; alternatively an Android
  phone connected over USB with "USB tethering" on. Networks with a sign-in
  page (hotels) and company networks with a user name are not supported.
- **The stick does not show up in the list** → try another USB port (a
  rear/USB 2.0 port is best). SD cards in built-in readers cannot be used.
- **HackMate closes with an error** → the guide comes back and offers to
  retry or to go back to the HackMate version bundled in the ISO.
- **For those who want to investigate** → the logs are in `/var/log/`:
  `hackmate-launcher.log`, `hml-gui.log`, `hml-guide.log`,
  `hml-hackmate.log`.

## Boot options (for experts)

At the menu press `e`, add the options at the end of the `linux` line and
boot with F10.

| Option | Effect |
|---|---|
| `hml.text` | use the text console instead of the graphical terminal |
| `hml.kbd=us` | initial keyboard layout (codes: it, us, gb, de, fr, es...) |
| `hml.lang=en` / `it` | language of the guide: skips the initial question |
| `hml.fontpx=24` | character height, in pixels, in the graphical terminal |
| `hml.toram=yes` / `no` | force or prevent copying the system to memory |
| `hml.noupdate` | do not update HackMate at startup: use the bundled version |
| `hml.wait=90` | maximum seconds to wait for the boot stick (default 45) |
| `hml.shell` | opens a shell in the initramfs, before starting the system |
| `hml.serial` | root shell on the `ttyS0` serial port (testing in a virtual machine) |
