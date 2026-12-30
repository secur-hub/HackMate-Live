#!/bin/sh
# Dischi finti per provare la scelta del disco dell'installatore grafico (file sparsi: occupano pochi MB).
#   nvme.img  120 GB, mai inizializzato (niente partizioni)        -> NVMe interno
#   sata.img  250 GB, GPT con EFI + MSR + NTFS «Windows» da 100 GB e 150 GB liberi -> SATA interno, «con Windows»
#   usb.img    64 GB, exFAT appena formattato                       -> chiavetta USB
#   piccola.img 16 GB, FAT32                                       -> troppo piccola: si vede con il motivo
set -eu
D=${1:?cartella}
# una partizione di un disco finto su /dev/loopN (con offset: nei contenitori le partizioni dei loop non compaiono)
parte() {
	_inizio=$(sgdisk -i "$2" "$1" | sed -n 's/^First sector: \([0-9]*\).*/\1/p')
	_fine=$(sgdisk -i "$2" "$1" | sed -n 's/^Last sector: \([0-9]*\).*/\1/p')
	[ -n "$_inizio" ] && [ -n "$_fine" ] || { echo "partizione $2 di $1 non trovata" >&2; exit 1; }
	losetup -f --show -o $((_inizio * 512)) --sizelimit $(((_fine - _inizio + 1) * 512)) "$1"
}
mkdir -p "$D"
cd "$D"
rm -f nvme.img sata.img usb.img piccola.img
truncate -s 120G nvme.img
truncate -s 250G sata.img
truncate -s 64G usb.img
truncate -s 16G piccola.img
sgdisk -n1:1M:+100M -t1:EF00 -c1:EFI -n2:0:+16M -t2:0C01 -c2:MSR -n3:0:+100G -t3:0700 -c3:Windows sata.img >/dev/null
L=$(parte sata.img 1)
mkfs.vfat -F 32 -n SYSTEM "$L" >/dev/null
losetup -d "$L"
L=$(parte sata.img 3)
mkfs.ntfs -Q -q -F -L Windows "$L"
losetup -d "$L"
sgdisk -n1:1M:0 -t1:0700 -c1:DATI usb.img
L=$(parte usb.img 1)
mkfs.exfat -L DATI "$L" >/dev/null
losetup -d "$L"
mkfs.vfat -F 32 -n VECCHIA piccola.img >/dev/null
chmod 666 ./*.img
ls -ls
