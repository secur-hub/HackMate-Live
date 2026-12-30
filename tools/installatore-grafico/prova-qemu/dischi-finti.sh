#!/bin/sh
# Dischi finti per provare la scelta del disco dell'installatore grafico (file sparsi: occupano pochi MB).
#   nvme.img  120 GB, mai inizializzato (niente partizioni)        -> NVMe interno
#   sata.img  250 GB, GPT con EFI + MSR + NTFS «Windows» da 100 GB e 150 GB liberi -> SATA interno, «con Windows»
#   usb.img    64 GB, exFAT appena formattato                       -> chiavetta USB
#   piccola.img 16 GB, FAT32                                       -> troppo piccola: si vede con il motivo
set -eu
D=${1:?cartella}
mkdir -p "$D"
cd "$D"
rm -f nvme.img sata.img usb.img piccola.img
truncate -s 120G nvme.img
truncate -s 250G sata.img
truncate -s 64G usb.img
truncate -s 16G piccola.img
sgdisk -q -n1:1M:+100M -t1:EF00 -c1:EFI -n2:0:+16M -t2:0C01 -c2:MSR -n3:0:+100G -t3:0700 -c3:Windows sata.img
L=$(losetup -fP --show sata.img)
mkfs.vfat -F 32 -n SYSTEM "${L}p1" >/dev/null
mkfs.ntfs -Q -q -L Windows "${L}p3"
losetup -d "$L"
sgdisk -q -n1:1M:0 -t1:0700 -c1:DATI usb.img
L=$(losetup -fP --show usb.img)
mkfs.exfat -L DATI "${L}p1" >/dev/null
losetup -d "$L"
mkfs.vfat -F 32 -n VECCHIA piccola.img >/dev/null
chmod 666 ./*.img
ls -ls
