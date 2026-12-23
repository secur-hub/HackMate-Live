#!/bin/sh
# Avvia la ISO di HackMate-Live in QEMU per una prova rapida.
#
#   tests/qemu-boot.sh [opzioni] [file.iso]
#
#   --uefi        avvio UEFI (serve OVMF; predefinito: BIOS)
#   --usb         presenta la ISO come chiavetta USB invece che come CD
#   --mem MB      memoria della macchina virtuale (predefinita 4096)
#   --text        niente finestra: console seriale nel terminale
#   --no-target   non collega la "chiavetta di destinazione" di prova
#
# Viene creato un disco USB virtuale da 8 GB (work/qemu-target.img) che fa
# da chiavetta di destinazione: così si può provare tutto il percorso senza
# rischiare dischi veri. Senza KVM (/dev/kvm) l'emulazione è molto lenta:
# l'avvio può richiedere 2-3 minuti invece di 20-30 secondi.
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
fw=bios
media="cd"
mem=4096
text=0
target=1
iso=""

while [ $# -gt 0 ]; do
	case "$1" in
		--uefi) fw=uefi ;;
		--usb) media=usb ;;
		--mem) mem=$2; shift ;;
		--text) text=1 ;;
		--no-target) target=0 ;;
		-h | --help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
		-*) echo "opzione sconosciuta: $1" >&2; exit 2 ;;
		*) iso=$1 ;;
	esac
	shift
done

if [ -z "$iso" ]; then
	# shellcheck disable=SC2012
	iso=$(ls -t "$here"/iso/*.iso 2>/dev/null | head -n 1 || true)
fi
[ -n "$iso" ] && [ -f "$iso" ] || { echo "ISO non trovata: esegui prima ./build.sh" >&2; exit 1; }
command -v qemu-system-x86_64 >/dev/null 2>&1 || { echo "qemu-system-x86_64 non installato" >&2; exit 1; }

set -- -machine q35 -m "$mem" -smp 2 \
	-device qemu-xhci,id=xhci -device usb-kbd -device usb-tablet \
	-netdev user,id=n0 -device e1000e,netdev=n0

if [ -w /dev/kvm ]; then
	set -- "$@" -enable-kvm -cpu host
else
	echo "KVM non disponibile: emulazione software (lenta)." >&2
	set -- "$@" -cpu Haswell-noTSX
fi

if [ "$fw" = uefi ]; then
	code=""
	for f in /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd \
		/usr/share/edk2/ovmf/OVMF_CODE.fd /usr/share/ovmf/x64/OVMF_CODE.fd /usr/share/qemu/OVMF.fd; do
		[ -f "$f" ] && code=$f && break
	done
	[ -n "$code" ] || { echo "OVMF non trovato (pacchetto ovmf / edk2-ovmf)" >&2; exit 1; }
	set -- "$@" -drive "if=pflash,format=raw,readonly=on,file=$code"
	# Con OVMF la scheda video "std" di QEMU non offre una modalità grafica
	# utilizzabile da GRUB: bochs-display sì.
	set -- "$@" -vga none -device bochs-display
else
	set -- "$@" -vga std
fi

if [ "$media" = usb ]; then
	set -- "$@" -drive "file=$iso,format=raw,if=none,id=stick,readonly=on" \
		-device usb-storage,drive=stick,bootindex=0,removable=on
else
	set -- "$@" -cdrom "$iso" -boot d
fi

if [ "$target" = 1 ]; then
	img="$here/work/qemu-target.img"
	mkdir -p "$here/work"
	[ -f "$img" ] || qemu-img create -f raw "$img" 8G >/dev/null
	set -- "$@" -drive "file=$img,format=raw,if=none,id=tgt" -device usb-storage,drive=tgt,removable=on
fi

if [ "$text" = 1 ]; then
	echo "Console seriale: al menu scegli una voce e aggiungi 'hml.serial console=ttyS0' (tasto e)." >&2
	set -- "$@" -display none -serial mon:stdio
fi

exec qemu-system-x86_64 "$@"
