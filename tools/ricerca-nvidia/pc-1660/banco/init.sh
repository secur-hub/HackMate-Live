#!/bin/sh
# Il primo programma della macchina del banco (al posto di OpenRC): quello che serve a lsblk e ai montaggi, poi dentro.py.
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev 2>/dev/null; mkdir -p /dev/shm /dev/pts
mount -t tmpfs run /run; mount -t tmpfs tmp /tmp; mount -t tmpfs log /var/log; mkdir -p /run/hml
for m in xhci_pci usb_storage uas sd_mod ahci vfat nls_cp437 nls_iso8859-1 nls_utf8 ext4; do modprobe -q $m 2>/dev/null; done
/sbin/udevd --daemon 2>/dev/null; udevadm trigger; udevadm settle --timeout=20
i=0; while [ $i -lt 20 ] && ! blkid -L HML-PROVA >/dev/null; do sleep 0.5; i=$((i + 1)); done; udevadm settle --timeout=20
python3 -u /banco/dentro.py
sync; poweroff -f
