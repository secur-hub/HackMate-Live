#!/bin/sh
# Taratura del simulatore: avvia un kernel Linux con il driver i915 sulla finta scheda e raccoglie il registro.
#   prova-linux.sh QEMU VMLINUZ INITRAMFS CARTELLA [opzioni del dispositivo]
set -eu
Q=$1; K=$2; I=$3; D=$4; shift 4
mkdir -p "$D"; cp /usr/share/OVMF/OVMF_VARS_4M.fd "$D/vars.fd"; rm -f "$D/mon.sock" "$D/serial.log"
exec "$Q" -machine q35 -cpu Skylake-Client-v1 -m 2048 -smp 2 -display none -vga none \
	-monitor "unix:$D/mon.sock,server,nowait" -serial "file:$D/serial.log" -nic none \
	-drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd -drive "if=pflash,format=raw,file=$D/vars.fd" \
	-device "hml-igd,id=igd,addr=02.0${1:+,$1}" -kernel "$K" -initrd "$I" \
	-append "${HML_APPEND:-console=tty0 console=ttyS0,115200 fbcon=nodefer ignore_loglevel drm.debug=0x0e log_buf_len=16M}"
