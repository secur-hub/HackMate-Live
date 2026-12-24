#!/bin/sh
# Salva la VBIOS di una scheda video AMD (pensata per le RX 470/480/570/580/590, Polaris, ma va con ogni scheda 1002)
# dalla live, SOLO CIFRATA con la chiave personale. Proposta per C (sessione A, agente A33, 24/12): non fa parte della live.
#
#   salva-vbios.sh [-o CARTELLA] [-f rom|debugfs|vfct|tutte] [SCHEDA]
#
#   SCHEDA   indirizzo PCI come in lspci -D (0000:01:00.0); senza, tutte le schede video AMD (vendor 1002, classe 03)
#   -o       dove scrivere il file cifrato (predefinita: la cartella corrente; meglio la chiavetta o un disco)
#   -f       da dove leggerla: rom = /sys/bus/pci/devices/SCHEDA/rom (echo 1, cat, echo 0), debugfs = la copia di amdgpu
#            (/sys/kernel/debug/dri/N/amdgpu_vbios), vfct = la tabella ACPI VFCT che il firmware UEFI lascia per la
#            scheda che ha acceso; tutte (predefinito) = nell'ordine rom, debugfs, vfct, la prima che dà una VBIOS ATOM
#
# La chiave arriva nella variabile HML_CHIAVE (come costruisci-in-alpine.sh) oppure si scrive qui, senza eco, se lo
# script gira in un terminale. Non si passa mai sulla riga di comando e non si scrive in chat.
# Cifratura uguale alle copie personali: openssl enc -aes-256-cbc -pbkdf2 -iter 200000 (sale casuale). Per riaprirla:
#   openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:HML_CHIAVE -in FILE.rom.aes -out vbios.rom
#
# Sullo schermo e nel registro vanno solo: identità (numeri PCI, numero di parte del VBIOS), grandezze, sha256 e se
# macOS la accetterebbe. Il file in chiaro sta solo in memoria (/dev/shm), si sovrascrive e si cancella subito.
# La VBIOS vera non si pubblica mai: il file .aes resta personale (come gli artifact PERSONALE-cifrato-*).
#
# Prove senza il PC vero: HML_SYSFS=CARTELLA (al posto di /sys) e HML_DEBUGFS=CARTELLA; con HML_SYSFS diverso da /sys
# lo script non scrive «1»/«0» nel file rom (è un file finto). Vedi prova-finta.sh.
set -eu

SYSFS=${HML_SYSFS:-/sys}
DEBUGFS=${HML_DEBUGFS:-/sys/kernel/debug}
OUT=.
FONTE=tutte
QUI=$(cd "$(dirname "$0")" && pwd)

uso() { sed -n '4,12p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
while getopts "o:f:h" o; do
	case $o in
	o) OUT=$OPTARG ;;
	f) FONTE=$OPTARG ;;
	*) uso ;;
	esac
done
shift $((OPTIND - 1))
case $FONTE in rom|debugfs|vfct|tutte) ;; *) echo "fonte sconosciuta: $FONTE"; uso ;; esac
[ $# -le 1 ] || uso
SCHEDA=${1:-}
FINTO=0; [ "$SYSFS" = /sys ] || FINTO=1

if [ "$FINTO" = 0 ] && [ "$(id -u)" != 0 ]; then echo "serve root (la ROM della scheda si legge solo da root)"; exit 2; fi
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)

# --------------------------------------------------------------------------- strumenti
command -v python3 >/dev/null || { echo "manca python3"; exit 2; }
if ! command -v openssl >/dev/null; then
	echo "openssl non c'è: provo a installarlo (apk add openssl)"
	apk add --no-cache -q openssl >/dev/null 2>&1 || true
fi
command -v openssl >/dev/null || { echo "manca openssl: senza non salvo niente (la VBIOS non resta mai in chiaro)"; exit 2; }

# --------------------------------------------------------------------------- chiave
if [ -z "${HML_CHIAVE:-}" ]; then
	if [ -t 0 ]; then
		printf 'Chiave personale (non si vede mentre la scrivi): '
		stty -echo; IFS= read -r k1 || true; stty echo; echo
		printf 'Ancora una volta: '
		stty -echo; IFS= read -r k2 || true; stty echo; echo
		[ "$k1" = "$k2" ] || { echo "le due chiavi non sono uguali"; exit 2; }
		HML_CHIAVE=$k1; unset k1 k2
	else
		echo "manca la chiave (variabile HML_CHIAVE)"; exit 2
	fi
fi
[ "${#HML_CHIAVE}" -ge 12 ] || { echo "la chiave è troppo corta (almeno 12 caratteri, come CHIAVE_PERSONALE)"; exit 2; }
export HML_CHIAVE

# --------------------------------------------------------------------------- area in memoria
umask 077
BASE=/dev/shm; [ -d "$BASE" ] && [ -w "$BASE" ] || BASE=${TMPDIR:-/tmp}
T=$(mktemp -d "$BASE/hml-vbios.XXXXXX")
ROMFILE=""
pulisci() {
	# rom lasciata accesa da un'interruzione: si spegne
	if [ -n "$ROMFILE" ] && [ "$FINTO" = 0 ]; then echo 0 > "$ROMFILE" 2>/dev/null || true; fi
	for f in "$T"/*; do
		[ -f "$f" ] || continue
		dd if=/dev/zero of="$f" bs=1024 count=$(( ($(wc -c < "$f") + 1023) / 1024 )) conv=notrunc 2>/dev/null || true
		rm -f "$f"
	done
	rmdir "$T" 2>/dev/null || true
}
trap pulisci EXIT INT TERM HUP

# --------------------------------------------------------------------------- fonti
leggi_rom() {  # $1 = scheda; scrive $T/vbios.rom
	ROMFILE=$SYSFS/bus/pci/devices/$1/rom
	[ -e "$ROMFILE" ] || { echo "  rom: $1 non ha il file rom"; ROMFILE=""; return 1; }
	[ "$FINTO" = 1 ] || echo 1 > "$ROMFILE" || { echo "  rom: non riesco ad accenderla"; ROMFILE=""; return 1; }
	r=0; cat "$ROMFILE" > "$T/vbios.rom" 2>/dev/null || r=$?
	[ "$FINTO" = 1 ] || echo 0 > "$ROMFILE" || true
	ROMFILE=""
	if [ $r != 0 ]; then
		echo "  rom: lettura fallita (succede con la scheda che fa da schermo principale e senza copia del firmware)"
		return 1
	fi
	[ -s "$T/vbios.rom" ] || { echo "  rom: vuota"; return 1; }
}

leggi_debugfs() {  # copia che amdgpu ha già preso (serve amdgpu caricato)
	if [ "$FINTO" = 0 ] && [ ! -d "$DEBUGFS/dri" ]; then
		mount -t debugfs none "$DEBUGFS" 2>/dev/null || true
	fi
	for d in "$DEBUGFS"/dri/*; do
		[ -r "$d/amdgpu_vbios" ] || continue
		# il file name di ogni dri dice «amdgpu dev=0000:01:00.0 ...»
		grep -q "dev=$1" "$d/name" 2>/dev/null || continue
		cat "$d/amdgpu_vbios" > "$T/vbios.rom" 2>/dev/null && [ -s "$T/vbios.rom" ] && return 0
	done
	echo "  debugfs: nessuna copia di amdgpu per $1 (amdgpu non caricato o debugfs assente)"
	return 1
}

leggi_vfct() {  # tabella ACPI VFCT: la VBIOS che il firmware UEFI ha usato per accendere la scheda
	t=$SYSFS/firmware/acpi/tables/VFCT
	[ -r "$t" ] || { echo "  vfct: il firmware non ha la tabella VFCT"; return 1; }
	python3 -I "$QUI/vbios-info.py" vfct "$t" "$(cat "$DEV/vendor")" "$(cat "$DEV/device")" "$1" "$T/vbios.rom"
}

# --------------------------------------------------------------------------- schede
schede() {
	for d in "$SYSFS"/bus/pci/devices/*; do
		[ -r "$d/vendor" ] || continue
		[ "$(cat "$d/vendor")" = 0x1002 ] || continue
		case $(cat "$d/class") in 0x03*) basename "$d" ;; esac
	done
}
if [ -n "$SCHEDA" ]; then ELENCO=$SCHEDA; else ELENCO=$(schede); fi
[ -n "$ELENCO" ] || { echo "nessuna scheda video AMD (vendor 1002, classe 03)"; exit 1; }

salvate=0
for B in $ELENCO; do
	DEV=$SYSFS/bus/pci/devices/$B
	[ -r "$DEV/vendor" ] || { echo "$B: non esiste"; continue; }
	ven=$(cat "$DEV/vendor"); dev=$(cat "$DEV/device"); rev=$(cat "$DEV/revision" 2>/dev/null || echo 0x??)
	ssv=$(cat "$DEV/subsystem_vendor" 2>/dev/null || echo 0x0); ssd=$(cat "$DEV/subsystem_device" 2>/dev/null || echo 0x0)
	echo "== $B  ${ven#0x}:${dev#0x} rev ${rev#0x}  sottosistema ${ssv#0x}:${ssd#0x}"
	case $FONTE in tutte) prova="rom debugfs vfct" ;; *) prova=$FONTE ;; esac
	presa=""
	for f in $prova; do
		rm -f "$T/vbios.rom"
		"leggi_$f" "$B" || continue
		if python3 -I "$QUI/vbios-info.py" info "$T/vbios.rom" "$ven" "$dev" "$f"; then presa=$f; break; fi
		echo "  $f: non è una VBIOS ATOM valida, provo la fonte successiva"
	done
	[ -n "$presa" ] || { echo "  nessuna fonte ha dato la VBIOS di $B"; continue; }
	nome="PERSONALE-cifrato-vbios-${ven#0x}-${dev#0x}-${rev#0x}-${ssv#0x}-${ssd#0x}-$presa.rom.aes"
	openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:HML_CHIAVE -in "$T/vbios.rom" -out "$OUT/$nome.tmp"
	# controllo: si riapre in memoria e deve dare lo stesso sha256
	a=$(sha256sum < "$T/vbios.rom" | cut -d' ' -f1)
	b=$(openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:HML_CHIAVE -in "$OUT/$nome.tmp" | sha256sum | cut -d' ' -f1)
	[ "$a" = "$b" ] || { rm -f "$OUT/$nome.tmp"; echo "  la copia cifrata non si riapre uguale: non salvata"; continue; }
	mv -f "$OUT/$nome.tmp" "$OUT/$nome"
	echo "  salvata cifrata: $OUT/$nome ($(wc -c < "$OUT/$nome") byte)"
	salvate=$((salvate + 1))
done
echo "VBIOS salvate (solo cifrate): $salvate"
[ "$salvate" -gt 0 ]
