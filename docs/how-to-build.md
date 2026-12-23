**English** · [Italiano](come-costruire.md)

# How to build the ISO

## In short

```sh
git clone <this repository> HackMate-Live
cd HackMate-Live
sudo ./build.sh
```

(If you only need the ISO you do not have to build anything: the
`.github/workflows/build-iso.yml` workflow builds it on GitHub at every
push and attaches it to the *Releases* page for every `v*` tag.)

After a few minutes you will find in `iso/`:

- `hackmate-live-1.6-x86_64.iso` – the bootable ISO (UEFI + Legacy BIOS,
  good both for a USB stick and for a CD/virtual machine);
- `hackmate-live-1.6-x86_64.iso.sha256` – its checksum.

Quick test in a virtual machine: `tests/qemu-boot.sh` (see below).

## Requirements of the build computer

- Linux **x86_64** (tested on Ubuntu 24.04; any distribution will do, also
  inside a privileged container);
- **root** permissions (`chroot` and `mount` are needed);
- basic tools: `sh`, `tar`, `openssl`, `chroot`, `mount` and `curl` or
  `wget`;
- Internet (Alpine mirror and GitHub);
- about 3 GB of free disk space, 2 GB of RAM.

Nothing else is needed: xorriso, squashfs-tools, GRUB, mtools and git do
**not** have to be installed on your system. The build creates a small
Alpine environment in `work/builder` with all the tools inside, and works
there. So the result is the same on Debian, Ubuntu, Fedora, Arch or Alpine.

## What `build.sh` does

1. **Downloads `apk.static`** (Alpine's package manager, statically
   linked) from the mirror and **verifies its signature** with the Alpine
   public keys kept in `config/alpine-keys/`. If the signature does not
   match, it stops.
2. **Creates the build environment** in `work/builder` (minimal Alpine +
   xorriso, squashfs-tools, GRUB for BIOS and UEFI, mtools, git, gcc).
3. Runs, inside that environment, the scripts in `scripts/`:

   | Script | What it does |
   |---|---|
   | `01-install-packages.sh` | creates the rootfs of the live system and installs the packages in `config/packages.txt` |
   | `02-install-hackmate.sh` | clones HackMate into `/opt/hackmate`, checks the Python dependencies, prepares SSDTTime |
   | `03-configure-autostart.sh` | copies `rootfs-overlay/` and `config/`, builds the compatibility library for Stambha (`config/glibc-shim.c`), enables the OpenRC services and the autostart |
   | `04-cleanup.sh` | removes documentation, firmware and modules that are not needed; precomputes the OpenRC dependencies |
   | `05-make-iso.sh` | generates initramfs, squashfs, GRUB menu and the hybrid ISO |

A full build takes 2-4 minutes on a good connection (nearly all of it is
the squashfs compression).

## Options

```
sudo ./build.sh [options]

  --alpine-branch BRANCH  Alpine branch: latest-stable (default), v3.25, edge...
  --mirror URL            Alpine mirror
  --hackmate-repo URL     HackMate git repository
  --hackmate-ref REF      HackMate branch or tag to include (default: main)
  --comp zstd|xz          squashfs compression (default: zstd)
  --keymap LAYOUT         default keyboard layout (default: it)
  --work DIR              work directory (default: ./work)
  --output FILE           path of the ISO
  --resume                reruns only scripts 03-05 on the rootfs already built
  --clean                 deletes the work directory and exits
```

The defaults live in `config/build.conf`; every variable can also be set
from the environment (`HML_VERSION=1.5 sudo -E ./build.sh`).

- **`--comp xz`** produces a slightly smaller ISO (measured: 411 MB against
  422, about 3%) but slower to decompress at boot: that is why zstd is the
  default.
- **`--resume`** is meant for those who change `rootfs-overlay/` or
  `config/`: it skips downloading and installing packages and rebuilds the
  ISO in about a minute. If you change `config/packages.txt` a full build
  is needed.
- **Behind a proxy**: `https_proxy`/`http_proxy` are honoured. If the proxy
  intercepts TLS, point to its certificate with `SSL_CERT_FILE=/path`: it
  is used only during the build and does not end up in the ISO.

## Testing the ISO

```sh
tests/qemu-boot.sh                 # BIOS, ISO as a CD
tests/qemu-boot.sh --uefi          # UEFI (needs the ovmf package)
tests/qemu-boot.sh --usb           # ISO as a USB stick
tests/qemu-boot.sh --mem 2048      # test with little memory
```

The script also attaches an 8 GB virtual USB disk (`work/qemu-target.img`)
that acts as the "target stick": you can walk through the whole procedure
without risking real disks.

With KVM the boot takes 20-30 seconds. Without KVM (for example in a
container) QEMU emulates everything in software and is 10-20 times slower.

Automated tests of the guide, network/sticks and the hardware probe (they
need neither root nor the ISO; the guide tests need `pip install textual`):

```sh
python3 -m unittest discover -s tests
# with HackMate's sources at hand, the tests of compatibility with its
# profile format are enabled too:
HACKMATE_SRC=/path/to/hackmate/src python3 -m unittest discover -s tests
```

## Customising

| I want to... | Where |
|---|---|
| add or remove packages | `config/packages.txt` |
| add files to the live system | `rootfs-overlay/` (same layout as `/`) |
| change the boot menu | `config/grub.cfg`, `config/grub-theme/` |
| change the texts of the guide | `rootfs-overlay/usr/local/lib/hackmate-live/guide.py`: every sentence is a pair `L("italiano", "english")` |
| change what is detected or corrected about the hardware | `rootfs-overlay/usr/local/lib/hackmate-live/hwprobe/` |
| update Stambha's requirements (graphics cards, Wi-Fi, thresholds) | `rootfs-overlay/usr/local/lib/hackmate-live/hwprobe/stambha.py` |
| change how Stambha is downloaded and started | `rootfs-overlay/usr/local/bin/hml-run-stambha` |
| pin an exact HackMate version | `--hackmate-ref <tag>` and, at boot, `hml.noupdate` |
| add drivers to the initramfs | `config/mkinitfs-features/hml.modules` |

## Layout of the ISO

```
/boot/vmlinuz            kernel (Alpine's linux-lts)
/boot/initramfs          initramfs with the init from config/initramfs-init
/boot/grub/              menu, theme, fonts, GRUB modules (BIOS and UEFI)
/live/rootfs.squashfs    the system, compressed
/LEGGIMI.txt, /README.txt   a few lines (it/en) for those who open the stick from Windows
```

The volume label is `HACKMATE_LIVE`: that is how the initramfs finds the
boot media, whatever name the kernel gives it (`sdb`, `sr0`, `nvme0n1`...).

## Common problems

- **"build.sh va eseguito come root"** (the build needs root; its own messages
  are in Italian) → use `sudo ./build.sh`.
- **Invalid apk.static signature** → the mirror rotated its keys or the
  download is corrupt. Retry with a different `--mirror`; if Alpine has
  published new keys, add them to `config/alpine-keys/`, taking them from a
  trusted source (the `alpine-keys` package).
- **`mount: permission denied` in a container** → the container must be
  allowed to use `mount` and `chroot` (Docker: `--privileged`).
- **Interrupted build** → run it again: leftover mounts are unmounted at
  the start. `sudo ./build.sh --clean` resets everything.
