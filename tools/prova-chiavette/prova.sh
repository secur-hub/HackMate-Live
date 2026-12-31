#!/bin/bash
# Prova delle chiavette su dispositivi veri (GitHub, Ubuntu): «Salva rapporto» e il passo «Chiavetta» devono vedere
# ogni chiavetta collegata. Le chiavette sono immagini su disco presentate dal kernel come dispositivi USB veri
# (dummy_hcd + g_mass_storage: lsblk le vede con TRAN=usb); se il kernel non ha quei moduli si usano dispositivi loop
# e si dice chiaramente che il trasporto è finto. Poi hmlsys.save_candidates() e una copia vera su ognuna.
# Solo testo nei risultati.
set -u
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
work=${WORK:-/tmp/prova-chiavette}
rm -rf "$work"
mkdir -p "$work/img"
cd "$work" || exit 1

mkimg() {   # nome, MB
	truncate -s "${2}M" "img/$1.img"
}
part1() {   # immagine, tabella, tipo per parted
	parted -s "img/$1.img" mklabel "$2" mkpart primary "$3" 1MiB 100%
}
loopof() {
	sudo losetup --find --show --partscan "img/$1.img"
}

# 1. FAT32 sul disco intero, senza partizioni
mkimg fat-intera 300; mkfs.vfat -F 32 -n TUTTO img/fat-intera.img >/dev/null
# 2. exFAT su una partizione (GPT)
mkimg exfat 300; part1 exfat gpt fat32
# 3. NTFS su una partizione (MBR)
mkimg ntfs 300; part1 ntfs msdos ntfs
# 4. vuota, mai formattata
mkimg vuota 300
# 5. ext4 su una partizione
mkimg ext4 300; part1 ext4 gpt ext4
# 6. tre partizioni: FAT32 piccola, exFAT, NTFS
mkimg tre 600
parted -s img/tre.img mklabel gpt mkpart a fat32 1MiB 101MiB mkpart b 101MiB 350MiB mkpart c 350MiB 100%
# 7. la chiavetta della live scritta con Rufus (FAT32 HACKMATE_LI): con il sistema in memoria si può salvare lì
mkimg live 300; part1 live msdos fat32

# i file system dentro le partizioni, attraverso un loop temporaneo
fmt() {   # immagine, numero partizione, comando...
	local img=$1 n=$2; shift 2
	local dev
	dev=$(loopof "$img")
	sudo "$@" "${dev}p$n" >/dev/null
	sudo losetup -d "$dev"
}
fmt exfat 1 mkfs.exfat -L DATI
fmt ntfs 1 mkfs.ntfs -Q -L WINDOWS
fmt ext4 1 mkfs.ext4 -q -L linux
fmt tre 1 mkfs.vfat -F 32 -n PICCOLA
fmt tre 2 mkfs.exfat -L GRANDE
fmt tre 3 mkfs.ntfs -Q -L NTFS3
fmt live 1 mkfs.vfat -F 32 -n HACKMATE_LI

names="fat-intera exfat ntfs vuota ext4 tre live"
files=""
for n in $names; do files="$files${files:+,}$work/img/$n.img"; done

transport=usb
if sudo modprobe dummy_hcd 2>/dev/null && sudo modprobe g_mass_storage "file=$files" removable=1 ro=0 stall=0 \
	2>/dev/null; then
	echo "Chiavette USB vere (dummy_hcd + g_mass_storage)."
	for _ in $(seq 1 30); do
		[ "$(lsblk -dn -o TRAN | grep -c usb)" -ge 7 ] && break
		sleep 1
	done
else
	transport=loop
	echo "ATTENZIONE: dummy_hcd/g_mass_storage non disponibili: uso dispositivi loop con il trasporto finto «usb»."
	for n in $names; do loopof "$n" >/dev/null; done
fi
sudo udevadm settle --timeout=20 || true
echo
echo "== lsblk =="
lsblk -o NAME,SIZE,TYPE,TRAN,RM,FSTYPE,LABEL

sudo env TRANSPORT="$transport" HML_RUN="$work/run" PYTHONPATH="$repo/rootfs-overlay/usr/local/lib/hackmate-live" \
	python3 "$here/prova.py"
rc=$?
sudo rmmod g_mass_storage 2>/dev/null || true
for n in $names; do
	for d in $(sudo losetup -j "$work/img/$n.img" -O NAME -n 2>/dev/null); do sudo losetup -d "$d"; done
done
exit $rc
