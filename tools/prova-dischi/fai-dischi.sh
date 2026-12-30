#!/bin/bash
# Prova dei dischi per il doppio avvio (F33c): i dischi finti del PC, tutti sparsi, con dentro solo file di prova
# (nessun file di nessun sistema vero; il «bootmgfw.efi» di Windows è la shell UEFI di edk2, così si vede se il
# firmware lo avvia ancora).
#   fai-dischi.sh CARTELLA [LETTERE]     di base tutte: A B C D E F
#   A  disco vuoto, senza tabella delle partizioni
#   B  disco appena formattato exFAT, tutto il disco (GPT, una partizione «dati di base»)
#   C  «con Windows»: EFI 100 MiB (\EFI\Microsoft\Boot\bootmgfw.efi), MSR 16 MiB, NTFS 8 GiB con file di prova, il resto libero
#   D  «con macOS»: EFI 200 MiB, APFS (un contenitore finto: solo l'intestazione), HFS+ 4 GiB con file di prova, il resto libero
#   E  «con Linux»: EFI 512 MiB (\EFI\debian\grubx64.efi finto), ext4 8 GiB con file di prova, il resto libero
#   G  come un Latitude 5285: 256 GB, voci della tabella dal settore 2016, EFI 300 MiB (Microsoft, BOOT, OC, Dell), MSR,
#      NTFS 118 GiB, FAT32 «MACOS» da circa 120 GiB, ripristino di Windows in fondo
#   F  tabella MBR (DOS): una partizione NTFS da 8 GiB, il resto libero
# Servono sgdisk, sfdisk, mkfs.vfat, mkntfs, mkfs.exfat, mkfs.hfsplus, mkfs.ext4, mtools, losetup, python3, efi-shell-x64.
set -euo pipefail
D=${1:?serve la cartella}; shift || true
QUALI=${*:-A B C D E F}
SHELL_EFI=${HML_SHELL_EFI:-/usr/share/efi-shell-x64/shellx64.efi}
QUI=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$D"; export MTOOLS_SKIP_CHECK=1
G=$((1024 * 1024 * 1024))

loop() { local l; l=$(losetup -P --find --show "$1"); udevadm settle 2>/dev/null || sleep 2; [ -e "${l}p1" ] || partx -u "$l" 2>/dev/null || true; echo "$l"; }
riempi() { # riempi CARTELLA NOME: qualche file di prova, sempre uguali da una prova all'altra
	mkdir -p "$1/Documenti"; printf 'file di prova del disco %s\n' "$2" > "$1/LEGGIMI-prova.txt"
	python3 -c 'import sys, random; r = random.Random(sys.argv[2]); open(sys.argv[1], "wb").write(r.randbytes(3 << 20))' "$1/Documenti/dati.bin" "$2"
}
efi() { # efi PARTIZIONE ETICHETTA FILE...: FAT32 con i file indicati (la shell di edk2 al posto dei programmi di avvio)
	local p=$1 lab=$2; shift 2; mkfs.vfat -F 32 -n "$lab" "$p" >/dev/null
	local f; for f in "$@"; do local parti="" x; for x in $(dirname "$f" | tr / ' '); do parti="$parti/$x"; mmd -i "$p" "::$parti" 2>/dev/null || true; done
		mcopy -o -i "$p" "$SHELL_EFI" "::/$f"; done
}
nsh() { # nsh PARTIZIONE CARTELLA SEGNO: startup.nsh nella cartella del programma (la shell lo cerca lì e in FS0)
	printf 'echo %s\r\nstall 2000000\r\nreset -s\r\n' "$3" > /tmp/startup.nsh; mcopy -o -i "$1" /tmp/startup.nsh "::/$2/startup.nsh"; rm -f /tmp/startup.nsh
}
apfs_finto() { # solo l'intestazione di un contenitore APFS (NXSB, blocchi da 4096, somma Fletcher giusta): blkid lo vede come apfs
	python3 - "$1" <<'PY'
import struct, sys, uuid
b = bytearray(4096)
struct.pack_into("<QQHHHH4sIQ", b, 8, 1, 1, 1, 0x8000, 0, 0, b"NXSB", 4096, 0)
b[72:88] = uuid.UUID("5a3a8b5e-0f33-4c33-9c33-000000000f33").bytes
s1 = s2 = 0
for i in range(8, 4096, 4):
    s1 = (s1 + int.from_bytes(b[i:i + 4], "little")) % 0xFFFFFFFF; s2 = (s2 + s1) % 0xFFFFFFFF
c1 = 0xFFFFFFFF - ((s1 + s2) % 0xFFFFFFFF); c2 = 0xFFFFFFFF - ((s1 + c1) % 0xFFFFFFFF)
struct.pack_into("<II", b, 0, c1, c2)
with open(sys.argv[1], "r+b") as f:
    f.write(b)
PY
}

for x in $QUALI; do
	f=$D/$x.raw; rm -f "$f"
	case $x in
	A) truncate -s $((64 * G)) "$f" ;;
	B) truncate -s $((64 * G)) "$f"; sgdisk -n 1:2048:0 -t 1:0700 -c 1:"DATI" "$f" >/dev/null
		l=$(loop "$f"); mkfs.exfat -L DATI-EXFAT "${l}p1" >/dev/null; losetup -d "$l" ;;
	C) truncate -s $((100 * G)) "$f"
		sgdisk -n 1:2048:+100M -t 1:EF00 -c 1:"EFI system partition" -n 2:0:+16M -t 2:0C01 -c 2:"Microsoft reserved partition" \
			-n 3:0:+8G -t 3:0700 -c 3:"Basic data partition" "$f" >/dev/null
		l=$(loop "$f"); efi "${l}p1" SYSTEM EFI/Microsoft/Boot/bootmgfw.efi EFI/BOOT/BOOTX64.EFI
		nsh "${l}p1" EFI/Microsoft/Boot HMLDOPPIO-WINDOWS-FINTO-AVVIATO; nsh "${l}p1" . HMLDOPPIO-WINDOWS-FINTO-AVVIATO
		mkntfs -Q -q -L Windows "${l}p3" 2>/dev/null; m=$(mktemp -d); ntfs-3g "${l}p3" "$m"; mkdir -p "$m/Windows/System32"; riempi "$m" C
		echo "finto" > "$m/Windows/System32/prova.txt"; umount "$m"; rmdir "$m"; losetup -d "$l" ;;
	D) truncate -s $((100 * G)) "$f"
		sgdisk -n 1:2048:+200M -t 1:EF00 -c 1:"EFI System Partition" -n 2:0:+2G -t 2:7C3457EF-0000-11AA-AA11-00306543ECAC -c 2:"Contenitore finto" \
			-n 3:0:+4G -t 3:AF00 -c 3:"Macintosh HD finto" "$f" >/dev/null
		l=$(loop "$f"); efi "${l}p1" EFI EFI/BOOT/BOOTX64.EFI; apfs_finto "${l}p2"
		mkfs.hfsplus -v "Macintosh HD finto" "${l}p3" >/dev/null; m=$(mktemp -d)
		if mount -t hfsplus "${l}p3" "$m" 2>/dev/null; then riempi "$m" D; umount "$m"; else echo "   HFS+ vuoto (questo Linux non lo monta)"; fi; rmdir "$m"
		losetup -d "$l" ;;
	E) truncate -s $((100 * G)) "$f"
		sgdisk -n 1:2048:+512M -t 1:EF00 -c 1:"EFI" -n 2:0:+8G -t 2:8304 -c 2:"linux" "$f" >/dev/null
		l=$(loop "$f"); efi "${l}p1" EFI EFI/debian/grubx64.efi EFI/BOOT/BOOTX64.EFI
		mkfs.ext4 -q -F -L linux -U 0f330f33-0f33-4f33-8f33-0f330f330f33 -E nodiscard,lazy_itable_init=0,lazy_journal_init=0 "${l}p2"
		m=$(mktemp -d); mount "${l}p2" "$m"; riempi "$m" E; mkdir -p "$m/etc"; echo "PRETTY_NAME=\"Linux finto\"" > "$m/etc/os-release"; umount "$m"; rmdir "$m"
		losetup -d "$l" ;;
	G) truncate -s 256060514304 "$f"
		sgdisk -o -j 2016 "$f" >/dev/null
		sgdisk -n 1:2048:+300M -t 1:EF00 -c 1:"EFI system partition" -n 2:0:+16M -t 2:0C01 -c 2:"Microsoft reserved partition" \
			-n 3:0:+118G -t 3:0700 -c 3:"Basic data partition" -n 4:0:-600M -t 4:0700 -c 4:"MACOS" -n 5:0:0 -t 5:2700 -c 5:"Recovery" "$f" >/dev/null
		sgdisk -p "$f" | grep -i 'table begins\|usable'
		l=$(loop "$f"); efi "${l}p1" ESP EFI/Microsoft/Boot/bootmgfw.efi EFI/BOOT/BOOTX64.EFI EFI/OC/OpenCore.efi EFI/Dell/prova.efi
		nsh "${l}p1" EFI/Microsoft/Boot HMLDOPPIO-WINDOWS-FINTO-AVVIATO; nsh "${l}p1" . HMLDOPPIO-WINDOWS-FINTO-AVVIATO
		mkntfs -Q -q -L Windows "${l}p3" 2>/dev/null; m=$(mktemp -d); ntfs-3g "${l}p3" "$m"; mkdir -p "$m/Windows/System32"; riempi "$m" G
		echo "finto" > "$m/Windows/System32/prova.txt"; umount "$m"
		mkfs.vfat -F 32 -n MACOS "${l}p4" >/dev/null; mount -t vfat "${l}p4" "$m"; riempi "$m" G4; umount "$m"
		mkntfs -Q -q -L Ripristino "${l}p5" 2>/dev/null; ntfs-3g "${l}p5" "$m"; riempi "$m" G5; umount "$m"; rmdir "$m"; losetup -d "$l" ;;
	F) truncate -s $((64 * G)) "$f"; printf 'label: dos\nstart=2048, size=%d, type=7, bootable\n' $((8 * G / 512)) | sfdisk -q "$f"
		l=$(loop "$f"); mkntfs -Q -q -L DATI-MBR "${l}p1" 2>/dev/null; m=$(mktemp -d); ntfs-3g "${l}p1" "$m"; riempi "$m" F; umount "$m"; rmdir "$m"; losetup -d "$l" ;;
	*) echo "disco sconosciuto: $x"; exit 2 ;;
	esac
	echo "== $x: $(du -h --apparent-size "$f" | cut -f1) ($(du -h "$f" | cut -f1) usati davvero)"
	sfdisk -d "$f" 2>/dev/null | sed -n '/^label:/p; /start=/p' || echo "   senza tabella"
done
python3 -I "$QUI/impronte.py" prima "$D" $QUALI > "$D/impronte-prima.txt"
echo "impronte prima: $(wc -l < "$D/impronte-prima.txt") righe"
