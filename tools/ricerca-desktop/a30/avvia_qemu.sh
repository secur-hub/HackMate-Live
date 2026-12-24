#!/bin/bash
# Avvia in QEMU (UEFI/OVMF, chiavetta USB) una EFI fatta da costruisci_efi.py e guarda se OpenCore arriva
# al menu: misura lo schermo (punti accesi, colori) e copia il registro opencore-*.txt dalla chiavetta.
# Adattato da tools/prova-menu-opencore/avvia.sh di D (ramo simulatore/kbl-edp); senza KVM usa TCG.
# Uso: avvia_qemu.sh <cartella con EFI/> <cartella esito> [secondi, predefinito 240]
# Nessuna immagine salvata: solo numeri e il registro di testo di OpenCore.
set -eu
E=$1 D=$2 T=${3:-240}
mkdir -p "$D"
IMG="$D/chiavetta.img"
truncate -s 512M "$IMG"
sgdisk -n 1:2048:0 -t 1:EF00 -c 1:HACKINTOSH "$IMG" >/dev/null
OFF=$((2048*512))
mkfs.vfat -F 32 -n HACKINTOSH --offset 2048 "$IMG" $(( (512*1024*1024 - OFF - 34*512) / 1024 )) >/dev/null
export MTOOLS_SKIP_CHECK=1
mcopy -s -i "$IMG@@$OFF" "$E/EFI" ::/
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$D/vars.fd"
ACC="-machine q35,accel=tcg -cpu Skylake-Client"
[ -e /dev/kvm ] && ACC="-machine q35,accel=kvm -cpu host"
# shellcheck disable=SC2086
timeout $((T + 15)) qemu-system-x86_64 $ACC -smp 2 -m 3072 -nic none -display none \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd -drive if=pflash,format=raw,file="$D/vars.fd" \
  -vga none -device VGA,edid=on,xres=1920,yres=1080,vgamem_mb=64 \
  -device qemu-xhci -device usb-kbd -drive if=none,id=u,format=raw,file="$IMG" -device usb-storage,drive=u,bootindex=0 \
  -serial "file:$D/seriale.log" -monitor "unix:$D/mon,server,nowait" &
sleep 2
for i in $(seq 1 $((T / 3))); do
  printf 'sendkey down\nscreendump %s\n' "$D/s.ppm" | socat - "UNIX-CONNECT:$D/mon" >/dev/null 2>&1 || break
  sleep 1
  [ -s "$D/s.ppm" ] || continue
  python3 -I - "$D/s.ppm" "$((i * 3))" <<'P' || true
import sys, collections
d = open(sys.argv[1], 'rb').read(); p = d.split(b'\n', 3); x, y = map(int, p[1].split()); q = p[3]
n = x * y; c = collections.Counter(q[i:i + 3] for i in range(0, n * 3, 3 * 7)); t = sum(c.values())
print(f"secondo ~{sys.argv[2]}: {x}x{y}, punti accesi {100 * (1 - c.get(bytes(3), 0) / t):.1f}%, colori {len(c)}")
P
  sleep 2
done | tee "$D/schermo.txt" | awk -F: '$2 != p { print; p = $2 }'
printf 'quit\n' | socat - "UNIX-CONNECT:$D/mon" >/dev/null 2>&1 || true
wait || true
mdir -b -i "$IMG@@$OFF" ::/ | grep -i opencore || echo "nessun opencore-*.txt"
mcopy -n -i "$IMG@@$OFF" '::/opencore-*.txt' "$D/" 2>/dev/null || true
rm -f "$IMG" "$D/s.ppm" "$D/vars.fd" "$D/mon"
