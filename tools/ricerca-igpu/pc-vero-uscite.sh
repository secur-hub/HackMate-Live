#!/bin/bash
# Le uscite video di un portatile con grafica Intel (pensato per il Latitude 5285, HD 620), dalla live Linux, come root.
#
#   pc-vero-uscite.sh [CARTELLA]      CARTELLA locale per i file (predefinita /tmp/hml-uscite)
#   pc-vero-uscite.sh --stato         solo lo stato delle uscite (per quando si sposta il cavo da una USB-C all'altra)
#
# Che cosa fa, SOLO IN LOCALE (non carica, non manda e non pubblica niente):
#   1. copia la tabella video del BIOS (VBT) da /sys/kernel/debug/dri/*/i915_vbt in CARTELLA/vbt.bin;
#   2. la decodifica con intel_vbt_decode (intel-gpu-tools), se c'è, e ne stampa solo le righe delle uscite;
#      in ogni caso la legge anche da sé (python3) e stampa, per ogni uscita: porta, canale AUX, tipo, pin DDC e i bit
#      USB-C/Thunderbolt/LSPCON;
#   3. mostra lo stato di ogni uscita (/sys/class/drm/card*-*/status) e, dal debugfs di i915, quale uscita della
#      grafica (DDI B, DDI C) ha un monitor: con un monitor su una USB-C alla volta si vede quale USB-C va su quale DDI.
#
# La VBT è del costruttore del PC e contiene dati del modello: resta nella CARTELLA locale. Non caricarla, non
# allegarla e non metterla nel repository. Per il rapporto basta copiare il testo che lo script stampa (solo nomi e
# numeri). Proposta di A27 (seguito di A24): non fa parte della live.
set -u
CART=/tmp/hml-uscite
SOLO_STATO=0
case "${1:-}" in
	--stato) SOLO_STATO=1 ;;
	-h|--help) sed -n '2,20p' "$0"; exit 0 ;;
	"") ;;
	*) CART=$1 ;;
esac

[ "$(id -u)" = 0 ] || { echo "Serve root (il debugfs di i915 si legge solo da root): sudo $0 $*"; exit 1; }
mountpoint -q /sys/kernel/debug 2>/dev/null || mount -t debugfs none /sys/kernel/debug 2>/dev/null || true

stato() {
	echo "== uscite (sysfs): nome, stato, accesa"
	for c in /sys/class/drm/card*-*; do
		[ -e "$c/status" ] || continue
		printf '  %-22s %-13s %s\n' "${c##*/}" "$(cat "$c/status" 2>/dev/null)" "$(cat "$c/enabled" 2>/dev/null)"
	done
	# i915: connettore, stato ed encoder (l'encoder dice l'uscita della grafica: «DDI B/PHY B», «DDI C/PHY C»)
	for f in /sys/kernel/debug/dri/*/i915_display_info; do
		[ -r "$f" ] || continue
		echo "== uscite viste da i915 ($f): connettore, stato, encoder"
		grep -E '^\[CONNECTOR:|^[[:space:]]*\[ENCODER:|^\[ENCODER:|^[[:space:]]*(physical dimensions|DPCD rev|audio support|HDCP version)' "$f" \
			| sed -E 's/^[[:space:]]+/    /' | head -60
	done
	echo "== modalità alternativa DisplayPort sulle USB-C (se il kernel la vede; spesso la gestisce il firmware)"
	found=0
	for p in /sys/class/typec/port*; do
		[ -d "$p" ] || continue
		found=1
		printf '  %s: ruolo dati %s' "${p##*/}" "$(cat "$p/data_role" 2>/dev/null | tr -d '\n')"
		for a in "$p"-partner/*.*/; do
			[ -r "$a/svid" ] || continue
			printf ', svid %s (%s)' "$(cat "$a/svid")" "$( [ "$(cat "$a/svid")" = ff01 ] && echo DisplayPort || echo altro)"
		done
		echo
	done
	[ "$found" = 1 ] || echo "  nessuna porta in /sys/class/typec (il firmware fa da sé; ucsi_acpi non caricato o assente)"
}

if [ "$SOLO_STATO" = 1 ]; then
	stato
	exit 0
fi

mkdir -p "$CART" && chmod 700 "$CART"
VBT=$CART/vbt.bin
src=
for f in /sys/kernel/debug/dri/*/i915_vbt; do
	[ -r "$f" ] || continue
	cat "$f" > "$VBT" 2>/dev/null && [ -s "$VBT" ] && { src=$f; break; }
done
if [ -z "$src" ]; then
	echo "VBT non trovata: i915 non è caricato o il debugfs non c'è (lsmod | grep i915)."
else
	echo "== VBT copiata da $src in $VBT ($(stat -c %s "$VBT") byte): resta qui, non va caricata né pubblicata"
	if command -v intel_vbt_decode >/dev/null; then
		echo "== intel_vbt_decode: solo le righe delle uscite"
		intel_vbt_decode --file "$VBT" 2>/dev/null > "$CART/vbt-decodificata.txt"
		grep -iE 'child device info|device handle|device type|dvo port|aux channel|ddc pin|ddc bus|type-c|usb-type|tbt|thunderbolt|lspcon|hdmi support|dp support|hpd invert|lane reversal' \
			"$CART/vbt-decodificata.txt" | sed -E 's/^[[:space:]]+/    /' | head -120
		echo "(tutto il testo in $CART/vbt-decodificata.txt, anche questo solo in locale)"
	else
		echo "== intel_vbt_decode non c'è (pacchetto intel-gpu-tools): uso solo la lettura qui sotto"
	fi
	if command -v python3 >/dev/null; then
		echo "== uscite nella VBT (lettura propria: porta, AUX, tipo, DDC)"
		python3 -I - "$VBT" <<'PYEND'
import struct, sys
# Strutture come in i915 (intel_vbt_defs.h): intestazione «$VBT», blocco dati «BIOS_DATA_BLOCK», blocco 2 (definizioni
# generali) con le uscite («child device»): handle +0, tipo +2, porta +16, pin DDC +19, bit +23/+24, AUX +25, USB-C +33
d = open(sys.argv[1], "rb").read()
v = d.find(b"$VBT")
if v < 0:
    sys.exit("  firma $VBT non trovata")
bdb = v + struct.unpack_from("<I", d, v + 0x1C)[0]
if d[bdb:bdb + 16] != b"BIOS_DATA_BLOCK ":
    sys.exit("  blocco BIOS_DATA_BLOCK non trovato")
ver, hsz, size = struct.unpack_from("<HHH", d, bdb + 16)
print(f"  versione dei dati (BDB) {ver}")
PORTA = {0: "HDMI A", 1: "HDMI B", 2: "HDMI C", 3: "HDMI D", 4: "LVDS", 5: "TV", 6: "VGA", 7: "DP B", 8: "DP C",
         9: "DP D", 10: "DP A (eDP)", 11: "DP E", 12: "HDMI E", 13: "DP F", 14: "HDMI F"}
AUX = {0x40: "A", 0x10: "B", 0x20: "C", 0x30: "D", 0x50: "E", 0x60: "F"}
# pin DDC (GMBUS): Sunrise Point (Kaby Lake U) 5 = B, 4 = C, 6 = D; dai PCH serie 300 in poi 1, 2, 3
DDC = {0x05: "B", 0x04: "C", 0x06: "D", 0x01: "B (PCH 300+)", 0x02: "C (PCH 300+)", 0x03: "D (PCH 300+)"}
BIT = [(1 << 12, "interna"), (1 << 11, "non HDMI"), (1 << 6, "alta velocità"), (1 << 5, "LVDS"),
       (1 << 4, "TMDS (DVI/HDMI)"), (1 << 2, "DisplayPort"), (1 << 1, "digitale"), (1 << 0, "analogica")]
p, fine, n = bdb + hsz, bdb + size, 0
while p + 3 <= fine:
    bid, bsz = d[p], struct.unpack_from("<H", d, p + 1)[0]
    if bid == 2 and bsz >= 5:
        csz = d[p + 3 + 4]
        q = p + 3 + 5
        while csz and q + csz <= p + 3 + bsz:
            c = d[q:q + csz]
            q += csz
            handle, tipo = struct.unpack_from("<HH", c, 0)
            if not tipo:
                continue
            n += 1
            porta, ddc = c[16], c[19]
            aux = c[25] if csz > 25 else 0
            f0 = c[23] if csz > 23 else 0
            f1 = c[24] if csz > 24 else 0
            usbc = (c[33] & 1) if csz > 33 and ver >= 195 else None
            tbt = (c[33] >> 1 & 1) if csz > 33 and ver >= 209 else None
            desc = ", ".join(s for b, s in BIT if tipo & b)
            altro = []
            if ver >= 192 and f0 & 4: altro.append("LSPCON")
            if ver >= 184 and f0 & 2: altro.append("corsie invertite")
            if ver >= 196 and f0 & 16: altro.append("HPD invertito")
            if ver >= 158: altro.append(f"HDMI {'sì' if f1 & 1 else 'no'}, DP {'sì' if f1 & 2 else 'no'}")
            if usbc is not None: altro.append(f"USB-C {'sì' if usbc else 'no'}")
            if tbt is not None: altro.append(f"Thunderbolt {'sì' if tbt else 'no'}")
            print(f"  uscita {n}: porta {PORTA.get(porta, hex(porta))} ({porta:#04x}), AUX {AUX.get(aux, hex(aux))} "
                  f"({aux:#04x}), DDC {DDC.get(ddc, hex(ddc))} ({ddc:#04x}), tipo {tipo:#06x} ({desc}); "
                  f"handle {handle:#06x}; {'; '.join(altro)}")
        break
    p += 3 + bsz
if not n:
    print("  nessuna uscita trovata nel blocco 2")
PYEND
	fi
fi
stato
cat <<'FINE'

Come capire quale USB-C va su quale uscita: collega il monitor (cavo USB-C -> DisplayPort o adattatore USB-C -> HDMI)
a UNA USB-C, aspetta qualche secondo e lancia «pc-vero-uscite.sh --stato»; poi sposta il cavo sull'altra USB-C e
rilancia. L'uscita «connected» e il suo encoder («DDI B» o «DDI C») dicono la strada. Copia nel rapporto solo il testo
qui sopra: la VBT resta nella cartella locale.
FINE
