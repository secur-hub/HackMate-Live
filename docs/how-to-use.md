**English** · [Italiano](come-usare.md)

# How to use HackMate-Live

HackMate-Live is a bootable stick: start the computer from it and you find
yourself inside a step-by-step guide, in Italian or English, that prepares,
with [HackMate](https://github.com/hackmatelabs/hackmate), the macOS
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

**macOS 27** (the experimental route with Stambha) needs more: an 8 GB
stick, 8 GB of RAM, 60 GB of unallocated disk space. See
[macOS 27 with Stambha](#macos-27-with-stambha-experimental-route).

## 1. Write the ISO to the stick

The ISO must be written "as is" (image/DD mode), not copied as a file.

- **Windows**: [Rufus](https://rufus.ie) → select the ISO → when it asks
  for the mode choose **"Write in DD Image mode"**. Alternatively
  [balenaEtcher](https://etcher.balena.io).
- **macOS**: balenaEtcher, or from the Terminal
  `sudo dd if=hackmate-live-1.11-x86_64.iso of=/dev/rdiskN bs=4m` (where
  `diskN` is the stick, see `diskutil list`; unmount it first with
  `diskutil unmountDisk /dev/diskN`).
- **Linux**:
  `sudo dd if=hackmate-live-1.11-x86_64.iso of=/dev/sdX bs=4M conv=fsync status=progress`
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
   the BIOS"). Below the notices there is **which macOS to pick**: the
   version recommended for this computer, with the reason when it is not
   the newest one (see [further down](#which-macos-version)). At the bottom
   there is the **macOS 27 with Stambha** box,
   with the outcome of the check of its requirements. When you press "Next"
   the guide asks **which macOS you want to install**: up to Tahoe 26 with
   HackMate (already selected: just press Enter) or macOS 27 with Stambha.
4. **USB stick** – choose which stick to prepare. The list refreshes by
   itself when you plug one in. The guide shows brand, size and contents of
   each, so you recognise it, and warns you if other USB disks are plugged
   in that you might erase by mistake.
5. **Ready** – the guide leaves you a cheat sheet, screen by screen, of
   what to choose in HackMate: the row of the recommended macOS version and
   the exact phrase to type for the final confirmation (`WRITE /dev/sdX1`).

When HackMate closes, the guide comes back, **checks the stick** (are
OpenCore, the configuration and the macOS Recovery there?) and explains the
next steps: BIOS settings, booting from the stick, installation. It also
checks the **drivers (kexts)**: if the stick lacks the one for a part
detected in your computer – the network card, for example – it tells you,
with the name of the kext and what would not work (see
[The driver check](#the-driver-kext-check)). "Save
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
  have to write the ISO again. The same holds for the macOS 27 route, with
  a stick of at least 8 GB.

## Which macOS version?

You choose the version inside HackMate (screen 4, "Select macOS
Version"). HackMate lists every version your processor and your graphics
card allow, **from the newest down**. The newest, however, is not always
the best choice: it can install and still leave a part of your very
computer without a driver.

That is why, on the "Your computer" step, the guide tells you **which
version it recommends**: the newest one among those HackMate offers that
takes nothing away from what it detected (with later ones something more
stops working).
When it is not the first of the list it explains why, and the cheat sheet
on the "Ready" step tells you which row to take. It remains advice: you can
pick another version, and at the end the guide reminds you what that
implies.

![The recommended version on the "Your computer" step (Italian)](img/9-macos-consigliato.png)

(Screen taken in a virtual machine: the hardware is the simulated one.)

The limits it takes into account (source: the Dortania guides):

| If the computer has… | …the recommended version is at most | Why |
|---|---|---|
| a built-in audio chip (nearly all do) | **macOS Sequoia (15)** | in Tahoe (26) Apple removed the audio driver AppleALC builds on: with HackMate's configuration speakers, headphones and microphone stay silent. HDMI/DisplayPort and USB audio work. With the experimental IOAudioHDA driver they can work in Tahoe too (see below) |
| a processor without AVX2 | macOS Monterey (12) | from Ventura (13) on Apple requires AVX2 |
| a processor without SSE4.2 | macOS High Sierra (10.13) | from Mojave (10.14) on Apple requires SSE4.2 |
| only 4th or 5th generation Intel integrated graphics | macOS Monterey (12) | driver removed in Ventura |
| only 3rd generation Intel integrated graphics | macOS Big Sur (11) | driver removed in Monterey |
| only 2nd generation Intel integrated graphics | macOS High Sierra (10.13) | driver removed in Mojave |
| a Radeon HD 7000/8000 or R7/R9 200-300 series card | macOS Monterey (12) | driver removed in Ventura |

On top of that the guide points out, without changing its advice, what
depends on the version for Wi-Fi: Broadcom cards work by themselves up to
Ventura (13), Intel cards appear in the Wi-Fi menu only up to Sonoma (14)
and are managed with HeliPort afterwards.

The versions HackMate offers, by processor:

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

The exact list depends on HackMate, which updates itself at startup: if it
changes, what you see on the screen is what counts.

**macOS 27 and later cannot be installed with HackMate**, nor with any
other OpenCore-based method: Apple declared macOS Tahoe (26) the last
version for Intel processors, and from 27 onwards macOS exists only for
Macs with Apple Silicon. There is no x86 macOS left to boot, so this is not
something an update of HackMate could fix. For macOS 27 HackMate-Live
offers a second route, of a completely different kind.

## The driver (kext) check

Kexts are macOS drivers: HackMate chooses and downloads them while it
prepares the stick. If one download fails, the stick is written anyway and
nobody tells you that a part of the computer was left without its driver.

At the end the guide opens the stick read-only, reads the `EFI/OC/Kexts`
folder and compares it with the hardware it detected:

- **everything there** → one confirmation line with the number of kexts;
- **an important driver is missing** (Lilu, VirtualSMC, graphics card, wired
  network, laptop keyboard) → the stick is reported as "written, but an
  important driver is missing": choose "Reopen HackMate" and run the
  preparation again, it is nearly always a failed download;
- **a secondary driver is missing** (Wi-Fi, Bluetooth, audio, touchpad,
  battery, NVMe, USB ports) → a note: the stick works, that part does not.

![The kext check on the final screen (Italian)](img/10-controllo-kext.png)

(Test stick in a virtual machine, from which the kext of the network card
had been removed on purpose.)

If you told HackMate to leave the built-in Wi-Fi alone, its kexts are not
looked for. The check **adds and changes nothing** on the stick: a kext
also has to be written into OpenCore's configuration, in the right order,
and that is HackMate's job. On the same screen you find the macOS version
you chose, compared with the recommended one.

### Automatic fixes

When HackMate is done and the stick is complete, the guide fixes the known
defects by itself, only if they are really there:

- **Intel Wi-Fi**: it puts the right driver, itlwm, when HackMate copied the
  one for macOS Big Sur;
- **keyboard, touchpad and touch screen**: it switches on the VoodooPS2Controller
  and VoodooI2C components missing from the configuration;
- **OpenCore menu**: it uses the text one, because the graphical one froze on
  a real computer with a black screen;
- **Wi-Fi network without a password**: if you are using one now, it is also
  set for the macOS installation. Networks with a password are not saved.

If it recognises your computer it adds what that model needs. For now it
knows one, the **Dell Latitude 5285**: graphics and screen, USB ports and a
Mac model accepted by Sequoia.

The final screen lists what was fixed. The guide first saves a copy,
`EFI/OC/config.plist.prima-delle-correzioni` (and the replaced drivers in
`EFI/OC/Kexts-prima-delle-correzioni`): **"Remove the fixes"** puts everything
back. To never make them, add `hml.nofix` to the boot parameters.

### Built-in audio in Tahoe: IOAudioHDA (experimental)

In macOS Tahoe (26) Apple removed the driver AppleALC builds on: with
HackMate's configuration the computer's speakers, headphones and microphone
stay silent. [IOAudioHDA](https://github.com/chris1111/IOAudioHDA), by
chris1111, is a new driver that drives the audio chip directly and reads
from the chip itself how speakers, headphones and microphone are wired: no
AppleALC and no layout are needed.

If you chose Tahoe and the guide detected a built-in audio chip, the final
screen shows the **"Built-in audio in Tahoe (experimental)"** section with
the **"Try IOAudioHDA"** button. After a confirmation, the guide:

1. downloads IOAudioHDA 1.0.3 from the official page and checks its SHA-256
   checksum (the Internet is needed);
2. saves an identical copy of HackMate's configuration,
   `EFI/OC/config.plist.prima-di-IOAudioHDA`;
3. copies `IOAudioHDA.kext` into `EFI/OC/Kexts` and adds it to the
   configuration;
4. switches AppleALC off (and SimpleHDA, VoodooHDA, HDAUniversal if
   present) without deleting them, puts `#` in front of `layout-id`
   (OpenCore ignores entries starting with `#`) and removes `alcid=` from the
   boot arguments, as IOAudioHDA's author says.

If macOS then does not boot or the audio does not work, boot HackMate-Live
again, reach the final screen (**F9** menu → "Start HackMate now" and then
"Quit", or after a new preparation) and choose **"Put AppleALC back"**:
HackMate's configuration goes back in place and IOAudioHDA is removed.

It is experimental: its author tried it on a few computers, and a kernel
driver that does not get along with a chip can stop the boot. That is why
the guide never uses it on its own and always leaves the way back.

![The IOAudioHDA offer on the final screen (Italian)](img/13-audio-tahoe.png)

(Test stick in a virtual machine, with a `config.plist` generated by
HackMate's code for macOS Tahoe.)

## Only the EFI folder (if you already have macOS)

If macOS is already installed on the computer (for example a laptop with
Tahoe) and you only need a new or updated OpenCore EFI, the guide can
prepare it **without downloading the macOS installer and without erasing
any stick**. It uses HackMate as always, with the guide's precise detection
and the same automatic fixes as the full stick.

It opens from the "Your computer" step: **Next** → the last entry in the
list of routes, **"I already have macOS here: only the OpenCore EFI folder,
or check an EFI"**. It is also in the **F9** menu.

### Preparing the EFI

With **"Prepare the EFI"** the guide asks:

1. **where to put it**:
   - *in the main folder of a FAT32 stick* (recommended): the stick can be
     booted to try the EFI;
   - *in a new folder* `HackMate-EFI-YYYYMMDD` on a FAT32 or exFAT stick:
     only a copy to take where it is needed;
2. **which stick**: only the FAT32 (or exFAT) partitions of USB sticks and
   disks are listed. The internal disk does not appear here: a new EFI is
   tried from the stick first;
3. **for which macOS** (the one on the computer, or the one you will
   install), the **Wi-Fi**, the **second graphics card** if there is one,
   and whether **Windows or Linux** are on the computer too: these are
   HackMate's questions;
4. a confirmation with a summary.

Then HackMate prepares the EFI (OpenCore, `config.plist`, kexts, ACPI
tables) in an empty folder in the live system's memory, and only at the end
does the guide copy it to the stick:

- the stick is **not formatted** and the other files stay where they are;
- if there is already an `EFI` folder, it is **neither deleted nor
  overwritten**: the new one is first copied next to it and checked, then
  the old one is renamed `EFI.prima-di-HackMate-YYYYMMDD` (with `-2`,
  `-3`... if you do it more than once on the same day) and the new one
  takes the name `EFI`;
- if the old EFI was for the same Mac model, the new one keeps its **serial
  number** (with MLB, UUID and ROM), like HackMate's "Repair EFI": for macOS
  it stays the same computer, and iCloud and iMessage do not change;
- if there is not enough space, or the partition is not FAT32, the guide
  says so and writes nothing;
- next to the EFI there is a `HackMate-Live-solo-EFI.txt` file that recalls
  what was done and how to go back.

After writing, the guide checks the EFI on the stick again: the kext check
described above and HackMate's check (`hackmate.py --doctor`), then it
explains:

- **how to try it safely**: boot from the stick (the PC's boot menu, UEFI
  entry) and pick your macOS disk in OpenCore. The computer's disk is not
  touched: if something is wrong, just unplug the stick;
- **how to put it on the computer's disk**, when all is well: from macOS
  mount the EFI partition (`sudo diskutil mount disk0s1`, `diskutil list`
  tells the right number), rename its `EFI` to `EFI-old` and copy the new
  one;
- **how to go back**: on the stick delete `EFI` and rename
  `EFI.prima-di-HackMate-YYYYMMDD` to `EFI`; on the internal disk put
  `EFI-old` back.

Good to know:

- the USB port map (UTBMap) is HackMate's automatic one: for a precise map
  use USBToolBox from Windows (it is in `EFI/HackMate-Extras`);
- the `EFI/HackMate-Extras` folder holds apps to open in macOS (HeliPort,
  USBToolBox): no need to copy it to the internal disk, whose EFI
  partition is often small (100-200 MB);
- the ACPI tables (SSDTs) are made by SSDTTime from this computer's tables
  and only fit here; those SSDTTime cannot make are listed in
  `EFI/OC/ACPI/README_MANUAL_SSDTS.txt`;
- a hand-made EFI may hold fixes HackMate does not know about: if yours had
  special things, compare the two `config.plist` files before switching.

### Checking an existing EFI

With **"Check an EFI"** the guide lists the FAT32 partitions of all disks,
the internal disks' EFI partitions first. The chosen one is opened
**read-only** (nothing is written, not even on the internal disk) and the
guide shows:

- HackMate's check (`hackmate.py --doctor`): how many critical problems,
  warnings and notes, and the items one by one, as HackMate writes them;
- the kext check against the detected hardware;
- the configured Mac model and the other folders in the EFI (for example
  `Microsoft`).

An EFI without OpenCore (Windows or Linux only) is recognised and left
alone.

## macOS 27 with Stambha (experimental route)

[Stambha](https://github.com/garvitsurana271/stambha), built on
[Stela](https://github.com/tylertms/Stela), does not use OpenCore: it boots
the real Apple Silicon macOS on a PC, translating its code as it runs. It
is a project by other authors, under heavy development, and they call it
**experimental** themselves: "It may not boot on your hardware, and it's
slower than a real Mac". HackMate-Live does not modify it: it checks
whether your computer meets its requirements, downloads it and runs it on
the stick you chose.

### What you need (requirements of Stambha 0.6.7)

| What | Requirement |
|---|---|
| Processor | Intel or AMD x86-64-v2 (from Intel Nehalem, AMD Bulldozer) |
| Memory | 8 GB with a dedicated graphics card (16 GB recommended); 12 GB or more with built-in graphics (since 0.6.6 you can also try with 8, experimentally) |
| Firmware | 64-bit UEFI, Secure Boot off |
| Graphics | NVIDIA GeForce GTX 16 or RTX 20/30/40/50, AMD Radeon RX 6000/7000/9000 (since 0.6.7; some apps may draw wrong). Intel (Iris Xe, UHD) and Ryzen built-in graphics: experimental. Laptops with a MUX: "dedicated card only" mode |
| Disk | NVMe, or SATA in AHCI mode, with **at least 60 GB of unallocated space** (shrink a partition and leave the space empty: Stambha does not touch existing partitions) |
| Network (to install) | cable (Intel, Realtek, Broadcom, Aquantia, Qualcomm Atheros, common USB adapters) or a supported Wi-Fi: Realtek RTL8852CE, Intel AX201/AX211, MediaTek MT7921 and MT7922; others are experimental (also Realtek RTL8852BE and RTL8821CE, MediaTek MT7920, Broadcom BCM4350/DW1820A, Intel BE200); the Intel Wireless-AC 3165 works only with the boot option `--intel-wifi-7000`; other Broadcom cards have no driver |
| USB stick | **8 GB** or larger, it will be erased |

In the "Your computer" step the **macOS 27 with Stambha** box compares
these requirements with what the probe read from the computer and gives an
outcome:

- **requirements met** – nothing prevents it (this is no guarantee that it
  will boot);
- **experimental** – the graphics card is among those Stambha considers
  under test;
- **not suitable** – a requirement is missing (for example unsupported
  graphics card, Legacy boot, no NVMe/AHCI disk): the guide says which one
  and, when it can be fixed, how;
- the items "to fix first" are things you can correct yourself: Secure Boot
  on, SATA in RAID mode, not enough unallocated space.

When the requirements are met, the box adds the **expected speed**: good,
fair or low. With Stambha macOS is translated as it runs, so the hardware
matters a lot. The guide lists what brakes it:

| What brakes it | How much |
|---|---|
| processor without the AVX2 instructions | a lot |
| processor with 2 cores or fewer | a lot |
| mechanical disk (HDD) | a lot |
| 8 GB of memory with built-in graphics only | a lot |
| processor with 3-4 cores | a little |
| less than 16 GB of memory | a little |
| built-in graphics only | a little |

One strong brake is enough for "low"; with mild brakes only it is "fair".
It is an **estimate from the parts, not a measurement**: in any case macOS
with Stambha is slower than on a real Mac.

![The expected speed in the Stambha box (Italian)](img/11-stambha-velocita.png)

(Screen of the ISO in a virtual machine that was given the data of a
simulated reference laptop: the virtual machine has no graphics card
suitable for Stambha.)

![The Stambha box in the "Your computer" step (Italian)](img/6-macos27-stambha.png)

### How it goes

1. At the question "Which macOS do you want to install?" choose **macOS 27
   - Stambha**. If the computer turns out not to be suitable the guide asks
   for confirmation.
2. **USB stick**: choose one of at least 8 GB.
3. **Ready**: HackMate-Live downloads the latest Stambha version (about
   35 MB), verifies its SHA-256 checksum and runs it on the chosen stick.
   It uses the "Online" installer (the "Offline" one needs a 32 GB stick
   and would download 18 GB into the memory of the live system). Stambha
   asks a single question; the guide leaves a cheat sheet:
   - *Erase sdX (model, size)? Everything on it is deleted.* → check that
     it is your stick; the answer starts on "No": **up** arrow to move to
     **Yes**, then Enter;
   - *Type its model or size to erase it* (only with some USB disks) →
     type the size of the stick as the guide shows it (for example
     `32.0GB`): an extra safety check by Stambha.

   Then Stambha downloads the boot files (about half a GB) and writes the
   stick. It downloads first and erases only afterwards: if the download
   fails, the stick stays as it was.
4. When it closes, the guide comes back, checks that Stambha's boot files
   are on the stick and explains the next steps.

![The cheat sheet before starting Stambha (Italian)](img/8-stambha-si-parte.png)

### Afterwards: installing macOS 27

1. Prepare **at least 60 GB of unallocated space** on the computer's disk
   (from Windows: Disk Management → "Shrink Volume"). Stambha installs
   only into empty space.
2. In the BIOS: Secure Boot off, SATA in AHCI mode.
3. Boot from the stick and choose **Install macOS**. To use Wi-Fi during
   the installation press **W** in Stambha's menu.
4. If it does not boot: the boot log is on the stick, in
   `EFI/stela/boot.log`. For help and bug reports turn to Stambha (GitHub
   and their Discord): it is their program that does the work.

Good to know, according to Stambha's authors (version 0.6.6): microphones
do not work, there is no real sleep, sound and Bluetooth are new, AirDrop
does not work and updating macOS to 27.3 is not supported yet (stay on
27.2). Intel graphics: on Lunar Lake the desktop can stay black, on Arrow
Lake the GPU does not start yet.

**Speed reports (since 0.6.7).** Stambha asks, once, whether to send its
authors reports on how fast macOS runs on your PC. You can say no. With the
stick plugged in, `stambha report` shows the last report sent and
`stambha report --off` turns them off.

**Stambha betas.** If its authors have published a test version newer than the
stable one, HackMate-Live asks which to use: **1** the stable one (recommended,
just press Enter), **2** the beta. The beta has the latest fixes, for example for
8 GB PCs with Intel graphics, but is less tested. The requirements shown by the
guide remain those of the stable version.

The boot parameter `hml.stambha=0.6.5` uses that exact Stambha version
instead of the latest (a beta works too: `0.6.7-beta.3`); `hml.stambha=beta`
takes the latest beta without asking.

## Hardware report for Anathema (research project)

[Anathema](https://github.com/summythq/anathema) is another project for
macOS 27 on PCs: it boots macOS's Intel kernel with its own boot loader,
without OpenCore. **It is not a route to install**: according to its
developers nobody has booted macOS 27.3 on a real PC yet, and to know which
PCs to work on they ask for hardware reports.

HackMate-Live can prepare one: **F9** menu → "Hardware report for
Anathema". The guide:

1. tries to download Anathema's updated database
   ([anathema-hwdb](https://github.com/summythq/anathema-hwdb)); without the
   Internet it uses the included copy, and says which day it is from;
2. shows, part by part, what that database says: works (tried on a real
   PC), partly, there is a driver but nobody has tried it, no driver;
3. with "Save to a USB stick" writes three files in an `Anathema-Report`
   folder on a stick formatted FAT32 or exFAT (not the HackMate-Live one).
   It erases nothing that is already there.

On a computer with the Internet open `anathema-report.html` and click the
link: the report opens on GitHub already filled in with their template (a
GitHub account is needed). The last three items are up to you: what you
tried, the result, the logs; if you have not tried Anathema write "not
tried". The `anathema-devices.txt` file holds every PCI device in the format
their `hwdb check` tool reads.

The report holds the computer model, motherboard and BIOS version,
processor and device codes. **No serial numbers, UUIDs, network addresses
or user names**: the probe does not read them.

![The report for Anathema from the F9 menu (Italian)](img/12-rapporto-anathema.png)

(Screen taken in a virtual machine without the Internet: that is why the
guide warns that the computer is virtual and uses the included copy of the
database.)

## Building Anathema on the hard disk (research, experimental)

From the **F9** menu → "Anathema: build macOS 27 on the hard disk (research)"
the live system builds Anathema's disk by itself, with no Mac and no other
Linux. It is for those who want to try the project and send feedback: **it
is not an installation for everyday use**.

What is needed:

- **16 GB of RAM**, **Internet** (about 22 GB to download) and **UEFI** boot;
- a partition of the computer with at least **115 GB free**: Windows (NTFS),
  exFAT or Linux (ext4, XFS, Btrfs), also on an external disk;
- a **disk of at least 40 GB** to install macOS 27 on, which will be erased
  completely: a **free SSD or internal disk**, or a 64 GB stick or external USB
  disk;
- **hours** of work with the computer on.

How it goes:

1. **Work area.** Pick the partition: the live system creates the
   `HackMate-Live-Anathema` folder in it with a single 110 GB file, which
   takes space only as needed. Nothing is formatted or resized. If Windows was
   not fully shut down (Fast Startup), the NTFS partition cannot be written:
   the guide says so and explains what to do.
2. **Tools.** Inside that file the live system installs a small Alpine with
   the official packages and downloads Anathema's source at a fixed version.
3. **Apple licenses.** The build downloads from Apple macOS 27.3 and the
   macOS SDK headers: you accept their licenses yourself by typing AGREE. The
   beta's asks for confidentiality; the SDK's normally allows its use on Apple
   computers only.
4. **Build.** Hours. The screen shows the steps done and the one running; you
   can go back to the guide, the build carries on. If it stops, it resumes
   from the interrupted step.
5. **Install on a disk.** "Install on a disk" lists SSDs and internal disks as
   well as USB ones (never the live system's disk or the work area's). For an
   internal disk the guide first shows what it holds and warns if Windows is
   there; then you retype the disk name to confirm. The live system writes
   macOS 27, already installed, and Anathema's loader to it and, on an internal
   disk, adds a **"macOS 27 Golden Gate"** entry to the PC's boot menu. Restart
   (Secure Boot off) and pick that entry, or the USB disk's UEFI entry; note how
   far it gets and send the report (F9 → "Hardware report for Anathema"). For
   now the whole disk is used: installing next to Windows on the same disk will
   come later.
   **The password to log in to macOS** is asked by the guide before you choose
   the disk. It suggests `Hackmate2026!`: press Enter to keep it, or type your
   own, 8 to 64 characters without accents. It is the administrator password
   too. The suggested one is written here, in a public project, and everybody
   knows it: if the Mac will hold real data change it, in the guide or later in
   System Settings › Users & Groups, and do not use it elsewhere. If a sign may
   be on another key at the login window, the guide warns you. At the end the guide shows the user name and password of that
   disk: if it could not put the one you chose, the random one of the copy
   applies, and it says so.
   **With the guide in English macOS stays in English**, with the American
   keyboard: on an Italian one letters, digits and `! $ % , .` are typed the
   same way, the other signs are not. With the guide in Italian macOS starts in
   Italian: language, country, time zone and, if it is the one picked in the
   guide (F2), the Italian keyboard, with the American one (ABC) as a spare in
   the keyboard menu, at the login window too.
   **macOS takes the whole disk.** The system Anathema prepares takes about
   36 GB, and Linux cannot grow an APFS container. When the chosen disk is
   larger (at least 2 GB more), the live leaves the free space right after the
   macOS partition and puts a small one-shot service into macOS: at the first
   start, a few minutes after power-on, it runs
   `diskutil apfs resizeContainer <partition> 0`, which grows partition and
   container to the end of the disk, and then removes itself. If it
   fails it tries again at the next two starts, then removes itself anyway and
   macOS stays as it was, with about 36 GB. How it went is in
   `/Library/Logs/HackMate/allarga-disco.log` (in macOS, with Console or `cat` in
   Terminal). By hand, from Terminal in macOS: `diskutil list`, then
   `sudo diskutil apfs resizeContainer disk0s2 0` with the disk's "Apple_APFS"
   partition.
6. **Cleanup.** "Delete the work area" deletes the file: the space is free
   again.

The longest step recompiles about a thousand macOS 27 programs: the live
system decides by itself how many pieces to compile at once from the memory
(about one every 3 GB, keeping 4 in reserve), so the computer does not end up
swapping and looking stuck for hours.

It is the same procedure HackMate-Live's CI tries on GitHub
(`rootfs-overlay/usr/local/lib/hackmate-live/anathema/`).

**Use my copy.** Whoever ran the build with the GitHub workflow and the
`copia_personale` option has a copy encrypted with their password (the
repository's `CHIAVE_PERSONALE` secret). With the area open, press "Use my
copy" and choose where to take it from: **from the Internet**, typing the
address that downloads the file directly from your personal space or the
**Google Drive** share link (the file must be shared with "Anyone with the
link"; Google's "virus scan" page is passed on its own). A shortened link
(tinyurl.com, is.gd...) works too: on the PC the link is typed by hand, and a
short one is harder to get wrong. The download resumes
if it stops and is deleted once opened. Or **from a disk**,
with the file (`PERSONALE-cifrato-anathema-....zip`) on a USB disk in exFAT or
NTFS or on the work area's partition. Then type the password, which is not
saved. The **final result** is written
straight to the USB disk, with no download from Apple and no compiling; the
**recompiled programs** make the build skip its longest step. The copy holds
Apple software: it is for personal use only and must not be shared.

**Intel graphics drivers (experimental, optional).** macOS 27 has no drivers for
Intel graphics. When macOS 27 is ready (built, or from your copy) and the
computer has known graphics, the "Intel drivers" button appears: the live system
downloads the macOS 26 (Tahoe) drivers from Apple, adapts them and rebuilds only
the loader. Do it **before** "Install on a disk".

| Graphics | Computer | Tested |
|---|---|---|
| Iris Plus 655 (`3EA5`) | NUC8, not laptops | only in a simulator |
| UHD 620 (`3EA9`) | NUC8 of the BE series, not laptops | one real PC (desktop, Metal, wired network, sound) and the simulator |
| UHD 630 (`3E92`, `3E98`, `3E91`) | Coffee Lake desktop PCs (8th and 9th generation), not laptops | only in a simulator |
| HD 530 (`1912`) | Skylake desktop PCs | one real PC (macOS 27 starts, reports Metal 3) and the simulator |
| HD 630 (`5912`) | Kaby Lake desktop PCs | never |
| HD 620 (`5916`) | Kaby Lake laptops | only in a simulator |
| HD 515, 520, 530, Iris 540 and 550 | Skylake laptops | never |

Many laptops, Dell ones above all, reserve only **32 MB** for the graphics and
do not let you change it: that is too little for the original drivers and macOS
stops at startup. The live system notices it and adapts the driver by itself. In
the other cases where the memory is too little it says so and does not add the
drivers: raise the BIOS entry *DVMT Pre-Allocated* to 64 MB.

With 32 MB of graphics memory, as on the Latitude 5285, an external monitor goes
up to 2560x1440 or 2560x1600 at most (3440x1440 too): macOS drops the bigger
modes by itself and turns on the highest one the monitor offers among those that
fit. 4K (3840x2160), at 30 or 60 Hz, only comes with 64 MB reserved, if the BIOS
allows it.

**Kaby Lake laptops (trial).** With the laptops' HD 620 (platform `59160000`,
like the Latitude 5285) the live system adds by itself, together with the Intel
drivers, Anathema's laptop drivers (`M27_LAPTOP`: keyboard and touchpad, battery,
power adapter, lid) and the Realtek ALC225 sound with the fixed IOAudioHDA. If
the laptop has no supported network socket the guide offers the "Wi-Fi" network
(itlwm and USB adapters, see below). All tried only in the simulator, never on a
real laptop.

**UHD 630 of Coffee Lake desktop PCs (trial).** With the UHD 630 (for example
office mini PCs with an i5-8500T or i7-8700T) the live system uses the Coffee
Lake display drivers with the desktop platform `3E9B0007`, three DisplayPort
outputs, and needs at least 64 MB of graphics memory reserved by the BIOS. These
drivers do not turn on the motherboard's native HDMI sockets: connect the monitor
to a **DisplayPort** (an HDMI monitor through a DisplayPort to HDMI adapter is at
risk: [the limits](limitations.md)). The guide reminds you when the BIOS says
there is an HDMI socket.

It needs the Internet, about 12 GB free in the work area (the full stick has too
little room) and accepting Apple's licenses (AGREE). On desktop PCs the live
system reads the HDMI outputs from the BIOS. If there is a suitable Intel Ethernet
card (I217, I218, I219, I210 and the like) Anathema's **wired networking**,
experimental too, can be added as well. With an Intel Wi-Fi card between the 7260
and the 8265, **Wi-Fi** can be added with
[itlwm](https://github.com/OpenIntelWireless/itlwm): the guide asks for the network
name and password (WPA or WPA2) before installing and writes them, in plain text,
only to the macOS 27 disk. The same choice covers USB to Ethernet adapters with
Realtek (RTL8153, RTL8156) or ASIX (AX88179) chips. On macOS 27 it was never tested
with a real card. With an Intel 9260, 9560 (the NUC8's), AX200, AX201, AX210 or
AX211 Wi-Fi card the guide uses Anathema's Wi-Fi driver instead, together with
the Intel wired network: here too name and password are chosen before installing
(WPA2 or open networks only; they go into the disk's boot arguments); until restart they
can also be changed from the Terminal with
`sudo sysctl -w net.anxwifi.ssid="NAME" net.anxwifi.psk="PASSWORD"`. Tried only in
the simulator with an emulated card; USB adapters do not work with this choice.
"Remove the Intel drivers" puts the
previous loader back; a disk already written has to be installed again.

**Metal, graphics acceleration (trial).** Behind the "Intel drivers" button the
live system offers "with Metal" first: it takes the Metal driver for the
graphics it found from macOS 26, adapts it and puts it on the disk when you
press "Install on a disk". It needs 10 GB more free space, about 1.6 GB more to
download, and a processor with AVX2. **It was tried on two real computers**:
a BE-series NUC8 with the UHD 620 (`3EA9`), where it works, and a desktop PC with
an HD 530, where macOS 27 reports "Metal 3"; whether the desktop there is really composed with Metal is still to be confirmed.

| Graphics | Metal in the simulator |
|---|---|
| Iris Plus 655 (`3EA5`) | macOS uses it for the desktop, 30 minutes without errors |
| NUC8 UHD 620 (`3EA9`) | macOS uses it for the desktop, 40 minutes without errors |
| desktop PC UHD 630 (`3E92`) | macOS uses it for the desktop, 40 minutes without errors (DisplayPort monitor) |
| HD 530 (`1912`) | macOS uses it for the desktop, 40 minutes without errors |
| HD 620 (`5916`) | macOS uses it for the desktop, even with 32 MB reserved |
| all the others in the table (UHD 630 `3E98` and `3E91` too) | never tested |

The simulator counts the card's jobs but does not show the picture: only a real
computer can tell whether the desktop looks right.

If the screen stays black or freezes, use "Intel drivers" again, choose
"without Metal" and reinstall. Metal's log stays in macOS in the file
`/private/var/tmp/HMLMetal.log`: attach it to your report. AMD and NVIDIA cards
are not covered.

**Accelerated Intel OpenGL (experimental, optional).** After choosing the drivers
the live system asks whether to add accelerated OpenGL too: programs that use
OpenGL draw with the Intel graphics instead of the processor. The macOS 26
(Tahoe 26.7.3) OpenGL driver is not a kext but part of the system: the live
system downloads about 1.7 GB in pieces from the Tahoe installer, rebuilds the
driver from the library cache, signs it and keeps it ready; it copies it into the
macOS 27 system at every "Install on a disk". It applies to all the graphics in
the table (it is the KBL accelerator's driver); it was tried **only in the
simulator** (Iris Plus 655 and HD 530: accelerated renderer and OpenGL 4.1
contexts created), never on a real PC. It needs 10 GB more free in the work area
and the macOS Tahoe license, included in the AGREE; it needs the Internet even
with the full stick. It has not been tested together with Metal yet. If it fails,
the Intel drivers stay and macOS 27 starts all the same, without accelerated
OpenGL.

**The full stick.** There is also a way with no work area and no Internet: the
`chiavetta-completa` workflow on GitHub takes the personal copy and the ISO and
prepares an image to write with balenaEtcher. It holds the live system and, in
an extra partition (`HML-MACOS27`), macOS 27 ready to go with the tools to
install it. It comes in a 7z archive encrypted with the `CHIAVE_PERSONALE`
password: open it with 7-Zip, not other programs. Write the image to the stick
(Etcher warns if it is too small) and boot the PC from it. Linux starts, you
pick the language and the guide opens the Anathema screen by itself with
"Install on a disk". Choose the SSD or disk, and the live system writes macOS 27
and Anathema's loader to it and adds the boot entry, as above. If it was
prepared with `driver_intel`, it already has the Intel drivers and Metal for all
the cards in the table: the guide offers the PC's own one by itself and
downloads nothing. The stick stays
as it is: the same stick can install again. It holds Apple software: it is for
personal use only.

## Updating Anathema in an installed macOS 27

If you installed macOS 27 with an earlier stick (1.11 or later), you can bring it to the version of a newer stick **without
reinstalling**. Files, programs, password, settings and Wi-Fi stay. Windows and other systems on the same disk are not touched.

You need the **complete stick** of the latest version (the one with macOS 27 inside), used on the computer that has that macOS 27.
Back up your important files first, as before any update.

**Step 1: the start files (a few minutes, plus a test)**

1. In macOS 27 choose **Shut Down** from the Apple menu. Then start the computer from the stick.
2. Press **F9** → "Update Anathema in an installed macOS 27". In the graphical installer the entry is under **Tools**.
3. Choose the disk. The stick tells you which version is there, what changes, or why it cannot be done.
4. Choose "Update, with one test start". A copy is saved on the stick first.
5. Restart and leave the stick connected. In its menu choose **"Test the updated macOS 27"**. If that entry is not there, start
   macOS 27 from the disk.
6. Check that you reach the desktop and that screen, network and sound work. Then choose **Restart** from the Apple menu, start from
   the stick again and go back to the same entry.
7. All well? Choose "Yes, keep the new version". Something wrong? Choose "Go back to the previous version".

If macOS hangs during the test, hold the power button until the computer turns off, and turn it on again **without** the stick: it
goes back to the previous version by itself.

**Step 2: the files inside macOS (5-20 minutes)**

Needed only if that macOS 27 comes from a different Anathema version, or if the Metal graphics pieces change: then the same entry
offers it after step 1. About 8 GB free are needed on the disk.

1. In the same entry choose "Update the files inside macOS" and wait. Do not power off and do not unplug the stick.
2. Restart, unplug the stick and use macOS 27.
3. The previous files are kept aside on the disk. If something is wrong, the same entry takes you back. If after a few days all is well,
   choose "All is well: free the space": you get about 6 GB back, but then there is no way back.

**What if the power goes, or the stick is unplugged?** macOS 27 still starts, with the previous files or the new ones, never a mix.
Start from the stick again and open the same entry: it tells you where you are and goes on from there.

**When it cannot be done:** macOS 27 installed with HackMate-Live 1.10 or earlier, a macOS version different from the stick's, a disk
that was not shut down properly (start macOS, choose Shut Down and try again), a stick without the drivers of that computer. In all
these cases the stick says so and writes nothing.

## Putting the boot partition back as it was

When F9 → "macOS 27 does not start? Go back to one processor" finds the boot
partition (EFI) damaged, before writing it saves a copy of it on the complete
stick, in the `copie-efi` folder. The copy stays there with the computer off. To
undo the repair: start from that stick with the disk connected, **F9** menu →
"Open a root shell", and type

```sh
hml-rimetti-efi              # lists the copies
hml-rimetti-efi NAME         # puts that one back, after asking
```

It writes only on the partition the copy came from, after checking that the copy
is intact, and reads it again at the end. The partition is damaged again as it
was: this is for trying another way. Do not give those copies away: they may hold
the Wi-Fi password and Apple files.

## Commands for trials (from the root shell)

Two commands of the live system collect data for macOS 27 trials on your own
PC. Run them from the **F9** menu → "Open a root shell".

**`hml-cdclk-info`: CDCLK and graphics memory (Intel graphics).** It reads, read
only, the display engine clock left by the BIOS (CDCLK) and the memory reserved
for the graphics, and prints numbers only: no files, no network. A 4K monitor at
60 Hz needs at least 594 MHz; Apple's display driver does not raise the CDCLK and
keeps what it finds, so with 450 or 540 MHz 4K turns on at 30 Hz. If i915 is
loaded the value is the one Linux is using at that moment: for the BIOS one,
boot the live system with `modprobe.blacklist=i915`.

**4K at 60 Hz: the `hml-cdclk=1` argument (trial).** With this boot argument our
`HMLGraficaIntel` driver raises the CDCLK before Apple's driver starts
(`hml-cdclk=540` for 540 MHz). Without the argument nothing changes. In the
simulator it brings the NUC8 to 3840x2160 at 60 Hz; **it was never tried on a
real PC**: the change happens with the screen on and could give a moment of
black or worse. It only matters for 4K at 60 Hz over DisplayPort or HDMI 2.0 (on
the NUC8); with an HDMI 1.4 output, like that of many motherboards with an HD
530, 4K stays at 30 Hz anyway. To try it **once** (on the start after that the
loader goes back by itself to the usual arguments), with the macOS 27 disk
connected and its EFI partition in place of `/dev/sdX1`:

```sh
mount /dev/sdX1 /mnt
printf '%s hml-cdclk=1\n' "$(tr '\n' ' ' < /mnt/anathema/xargs.txt)" > /mnt/anathema/xargs-try.txt
umount /mnt
```

If it goes well, add the same argument to `xargs.txt` to make it permanent.

**`hml-salva-vbios`: an AMD card's VBIOS, encrypted only.** AMD driver trials
under macOS 27 (for example with an RX 570 or 580) sometimes need the card's
VBIOS. The command reads it (from the card's ROM, from amdgpu's copy or from the
ACPI VFCT table), says whether macOS would accept it and saves it **encrypted
only** with a personal key of at least 12 characters, asked without showing it,
on the stick or disk you name:

```sh
mount /dev/sdX1 /mnt          # a stick or disk of yours
hml-salva-vbios -o /mnt
umount /mnt
```

The command does not use the network: the `PERSONALE-cifrato-vbios-....rom.aes`
file stays only where you saved it. **A real PC's VBIOS must never be published
or uploaded anywhere**, not even encrypted in a public place. To open it again:
`openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in FILE.rom.aes -out vbios.rom`.

## Assisted mode: getting remote help

If someone you trust is helping you, they can follow what happens on your
computer from their web console. It needs the Internet.

1. Once the Internet works, press "Assistance" at the Internet step, or menu
   **F9** → "Assisted mode". If the guide asks for an address, your helper gives
   it to you.
2. A 16-character **code** appears, new every time. Read it out to your helper
   and to nobody else.
3. When they enter, the guide asks whether to accept them. No data leaves before
   you say yes.

Your helper sees the hardware report, the disks (names, sizes and labels), the
logs with the errors, and the HackMate and Stambha screens. They can show you a
message and ask you to open a step or a tool: **you decide each time**. On
their own they cannot write to a disk, use a shell or read your documents; erasing, passwords
and licences stay on your keyboard.

**Full control** is a separate permission, off until you type "ACCEPT". With it your
helper can run **any command** as administrator: copy your files, change settings,
erase disks. Accept it only if you trust that person and have a copy of your data. A
panel shows you every command with its answer; for long ones and those recognised as
dangerous the guide asks again. It goes off with "Withdraw full control", with F10,
when the connection ends and when another step is opened. A command run as
administrator can resist, though: **once you turned full control on, the only safe
way to stop is to power off the computer or unplug the network.**

Serial numbers, network addresses, the Wi-Fi name and passwords are removed from texts
before sending; files copied with full control are sent as they are. **F10** stops the connection; nothing is left after power-off.

### HackMate Assistenza: remote help from macOS 27

It is the same assistance, but inside the macOS 27 installed with Anathema: it helps find out
why graphics, sound or networking are missing, or why something quit, without starting
from the stick again.

**It is off until you open it.** It does not start by itself, leaves nothing running and
opens no ports to the outside. Closing the window ends everything.

1. Open **Applications** and double-click **HackMate Assistenza**.
2. Press "Connect" and read the **code** out to your helper. It is new every time. If the
   window asks for an address, your helper has it.
3. When someone asks to enter, press "Let them in" only if you know them and were
   expecting them.

**If the mouse does not work**, the keyboard is enough: press Command-Space, type
`HackMate Assistenza` and press Return to open it. In the window **Tab** moves from one
button to the next and **Space** presses it. Page Down scrolls a long text. Saying yes
always takes Space: Return never accepts anything. **With VoiceOver** it works the same way:
"Let them in" and "Accept" are pressed only with the mouse or with Tab and Space, not with
VoiceOver's own press command; the other buttons are. It has not been tested yet with
VoiceOver turned on.

**What your helper sees.** Only read-only checks from a fixed list: macOS version,
processors, loaded drivers, graphics and Metal, sound, network, USB, space, programs that
quit badly and system logs. On entering they receive a report with this information.
Serial numbers, network addresses, network names and your user name are removed first.
They do not see your screen or your documents.

**Full control** is separate, and turns on only if you type "ACCEPT". It is like handing
over the keys to the Mac: your helper can see, change and delete your files. Accept only if
you really trust them.

- Only commands from a list that just reads start without asking. Every other command, and
  every file copy, needs your yes. Commands appear in the window.
- These warnings help against mistakes, but they do not stop someone who means harm.
- **Never type your password in a window that appears by itself.** Type it only if you have
  just read, in the assistance window, a command that starts with `sudo` and you agree.
- It does not turn on while you enter macOS with the password suggested by the guide, which
  is public and the same for everyone: change it in System Settings, Users & Groups. The
  program tries only that one. Checks and report still work.
- It turns off if you close, cover or minimize the window, if the screen locks, or with
  "Withdraw control".

**A stick does not show up?** With Anathema, macOS 27 gives no warning when it cannot read one.
The "USB" check, also in the report, says whether it was seen but has a format that cannot be
read, and which one; was seen but macOS did not open it; or was not seen at all. If macOS offers to initialize it, do not: that
erases everything.

**Without Internet** press "Save a report": the file goes to `/Users/Shared/HackMate` and
you can copy it to a stick.

**If macOS 27 is already installed**, the app is added without reinstalling. It only needs
to be in Applications:

- **With Internet.** In macOS 27 open Terminal and paste this line, which takes it from
  this project:

  ```sh
  cd /Applications && curl -fL https://github.com/secur-hub/HackMate-Live/archive/refs/tags/v1.13.tar.gz | tar -xz --strip-components 11 "*/nel-disco/assistenza/radice/Applications/HackMate Assistenza.app"
  ```

- **With the HackMate-Live stick.** Plug it in while macOS 27 is running. If the
  `HACKMATE_LIVE` disk opens, drag **HackMate Assistenza** into Applications. On some
  computers it may not show up: use one of the other two ways.
- **With another stick.** Start HackMate-Live, plug in a second stick formatted FAT32 or exFAT,
  press **F9** → "Assistance for an installed macOS 27: copy it to a stick". Then, from
  macOS 27, open the `HackMate-macOS` folder and drag **HackMate Assistenza** into
  Applications.

## Useful keys

| Key | What it does |
|---|---|
| Arrows, Tab | move around; ↑ ↓ scroll the text when it is longer than the screen |
| Enter | confirm |
| **F2** | change keyboard layout |
| **F10** | stops assisted mode |
| **F9** | menu: assisted mode, copy of the assistance for macOS 27, start over, language, start HackMate or Stambha now, report for Anathema, shell, reboot, power off |
| Ctrl+Alt+F2 | a root shell on another console (Ctrl+Alt+F1 to go back) |

## If something goes wrong

- **Black screen after the menu** → restart and choose "Black screen? Text
  mode".
- **The Internet does not work** → use a cable; alternatively an Android
  phone connected over USB with "USB tethering" on. Networks with a sign-in
  page (hotels) and company networks with a user name are not supported.
- **The stick does not show up in the list** → try another USB port (a
  rear/USB 2.0 port is best). SD cards in built-in readers cannot be used.
- **macOS 27 (Anathema) does not show a USB stick or disk** → while the screen is
  locked macOS refuses new sticks: unlock it before plugging them in. If yours was
  already in, unplug it and plug it in again. Nor does macOS tell you when a disk is not readable. Open Disk Utility → View → "Show All Devices": if it is
  there, the format is the problem. Use FAT32 or exFAT; NTFS, old-style encrypted Mac
  disks and Linux partitions (this stick's own too) do not open. **Never press
  "Initialize"**: it erases everything. If it is not there either, try another port,
  without a hub, or power on the computer with the stick already plugged in there: from
  1.13 the loader remembers that socket. [The details](limitations.md).
- **HackMate closes with an error** → the guide comes back and offers to
  retry or to go back to the HackMate version bundled in the ISO.
- **Stambha does not download or does not start** → a menu appears: try
  again (check the Internet connection) or go back to the guide. If the
  file's checksum does not match the published one, the file is not used.
- **For those who want to investigate** → the logs are in `/var/log/`:
  `hackmate-launcher.log`, `hml-gui.log`, `hml-guide.log`,
  `hml-hackmate.log`, `hml-stambha.log`.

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
| `hml.nofix` | do not make the automatic fixes on the stick after HackMate |
| `hml.noupdate` | do not update HackMate at startup: use the bundled version |
| `hml.stambha=0.6.5` | macOS 27 route: use this Stambha version instead of the latest; `beta` takes the latest beta |
| `hml.wait=90` | maximum seconds to wait for the boot stick (default 45) |
| `hml.shell` | opens a shell in the initramfs, before starting the system |
| `hml.serial` | root shell on the `ttyS0` serial port (testing in a virtual machine) |
