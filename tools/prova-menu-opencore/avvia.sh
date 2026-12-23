#!/bin/bash
# Avvia in QEMU (UEFI, chiavetta USB) la EFI di una variante e guarda se sullo schermo compare il menu di OpenCore.
# Uso: avvia.sh <variante> <larghezza> <altezza> <cartella di lavoro>
set -eu
V=$1 X=$2 Y=$3 W=$4; N="$V-${X}x$Y"; D="$W/esito/$N"; mkdir -p "$D"
IMG="$D/chiavetta.img"
truncate -s 1G "$IMG"
sgdisk -n 1:2048:0 -t 1:EF00 -c 1:HACKINTOSH "$IMG" >/dev/null
OFF=$((2048*512))
mkfs.vfat -F 32 -n HACKINTOSH --offset 2048 "$IMG" $(( (1024*1024*1024 - OFF - 34*512) / 1024 )) >/dev/null
export MTOOLS_SKIP_CHECK=1
mcopy -s -i "$IMG@@$OFF" "$W/$V/EFI" ::/
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$D/vars.fd"
timeout 75 qemu-system-x86_64 -machine q35,accel=kvm -cpu host -smp 2 -m 3072 -nic none -display none \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd -drive if=pflash,format=raw,file="$D/vars.fd" \
  -vga none -device VGA,edid=on,xres="$X",yres="$Y",vgamem_mb=64 \
  -device qemu-xhci -device usb-kbd -drive if=none,id=u,format=raw,file="$IMG" -device usb-storage,drive=u,bootindex=0 \
  -serial "file:$D/seriale.log" -monitor "unix:$D/mon,server,nowait" &
sleep 1
for i in $(seq 1 50); do
  # la freccia ferma il conto di 5 secondi del menu
  printf 'sendkey down\nscreendump %s\n' "$D/s.ppm" | socat - "UNIX-CONNECT:$D/mon" >/dev/null 2>&1 || break
  sleep 0.5
  [ -s "$D/s.ppm" ] || continue
  python3 - "$D/s.ppm" "$i" <<'P' || true
import sys, collections
d = open(sys.argv[1], 'rb').read(); p = d.split(b'\n', 3); x, y = map(int, p[1].split()); q = p[3]
n = x * y; c = collections.Counter(q[i:i + 3] for i in range(0, n * 3, 3 * 7)); t = sum(c.values())
print(f"secondo ~{sys.argv[2]}: {x}x{y}, punti accesi {100 * (1 - c.get(bytes(3), 0) / t):.1f}%, colori {len(c)}")
P
  case $i in 5|10|15|20|30|40|50) convert "$D/s.ppm" "$D/foto-$i.png" ;; esac
  sleep 0.5
done | tee "$D/schermo.txt" | awk -F: '$2 != p { print; p = $2 }'
printf 'quit\n' | socat - "UNIX-CONNECT:$D/mon" >/dev/null 2>&1 || true
wait || true
mdir -b -i "$IMG@@$OFF" ::/ | grep -i opencore || echo "nessun opencore-*.txt"
mcopy -n -i "$IMG@@$OFF" '::/opencore-*.txt' "$D/" 2>/dev/null || true
rm -f "$IMG" "$D/s.ppm" "$D/vars.fd" "$D/mon"
