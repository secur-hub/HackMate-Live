#!/bin/sh
# Taratura del simulatore: avvia un kernel Linux con il driver i915 sulla finta scheda e raccoglie il registro.
#   prova-linux.sh QEMU VMLINUZ INITRAMFS CARTELLA [opzioni del dispositivo]
# Così com'è resta acceso finché non lo si ferma, con il monitor di QEMU su CARTELLA/mon.sock. Variabili:
#   HML_SOLO=1     fa tutto da solo: guarda il monitor finto, aspetta la fine della prova e spegne. Scrive
#                  CARTELLA/serial.log (Linux), igd.log (la finta scheda) ed esito (fine | fermo | tempo, e i secondi)
#   HML_TEMPO=900  con HML_SOLO: secondi al massimo
#   HML_ACCEL=kvm  acceleratore (vuoto = quello predefinito di QEMU, TCG)      HML_CPU  processore simulato
#   HML_APPEND     argomenti del kernel
#   HML_EXTRA      altri argomenti di QEMU (per esempio il controller HDA e il codec HDMI di hml-hda.c)
set -eu
Q=$1; K=$2; I=$3; D=$4; shift 4
O=/usr/share/OVMF; S=_4M                                   # Ubuntu e Debian; su Alpine i nomi sono senza _4M
[ -f "$O/OVMF_CODE$S.fd" ] || S=
mkdir -p "$D"; cp "$O/OVMF_VARS$S.fd" "$D/vars.fd"; rm -f "$D/mon.sock" "$D/serial.log" "$D/igd.log" "$D/esito"
A=${HML_APPEND:-console=tty0 console=ttyS0,115200 fbcon=nodefer ignore_loglevel drm.debug=0x0e log_buf_len=16M}
SOLO=${HML_SOLO:-0}
[ "$SOLO" != 1 ] || A="$A hml_spegni=1"
set -- "$Q" -machine "q35${HML_ACCEL:+,accel=$HML_ACCEL}" -cpu "${HML_CPU:-Skylake-Client-v1}" -m 2048 -smp 2 \
	-display none -vga none \
	-monitor "unix:$D/mon.sock,server,nowait" -serial "file:$D/serial.log" -nic none \
	-drive "if=pflash,format=raw,readonly=on,file=$O/OVMF_CODE$S.fd" -drive "if=pflash,format=raw,file=$D/vars.fd" \
	-device "hml-igd,id=igd,addr=02.0${1:+,$1}" -kernel "$K" -initrd "$I" -append "$A" ${HML_EXTRA:-}
[ "$SOLO" = 1 ] || exec "$@"

# comandi al monitor di QEMU, uno per argomento: si aspetta la risposta di ognuno
qemu_di() {
	python3 -I - "$D/mon.sock" "$@" 2>/dev/null <<'PYEND' || true
import socket, sys
s = socket.socket(socket.AF_UNIX)
s.settimeout(60)
s.connect(sys.argv[1])
def risposta():
    b = b""
    while not b.endswith(b"(qemu) "):
        d = s.recv(4096)
        if not d:
            sys.exit(0)
        b += d
risposta()
for c in sys.argv[2:]:
    s.sendall(c.encode() + b"\n")
    risposta()
PYEND
}
# senza finestra la scheda guarda il monitor finto solo quando qualcuno chiede l'immagine: la si chiede e la si butta
# (/dev/null), così in igd.log arrivano le righe «monitor: ...» e nessuna schermata finisce su disco
guarda() { qemu_di "screendump /dev/null igd"; }

"$@" -no-reboot 2> "$D/igd.log" &
P=$!
trap 'kill "$P" 2>/dev/null || true' INT TERM
T0=$(date +%s); ESITO=fermo; N=0
while kill -0 "$P" 2>/dev/null; do
	if grep -aq '=== prova: fine' "$D/serial.log" 2>/dev/null; then
		guarda; sleep 2; guarda                    # l'ultima parola è quella con i915 a regime
		ESITO=fine
		qemu_di quit
		break
	fi
	if [ $(($(date +%s) - T0)) -ge "${HML_TEMPO:-900}" ]; then guarda; ESITO=tempo; break; fi
	N=$((N + 1)); [ $((N % 5)) -ne 0 ] || guarda
	sleep 2
done
for _ in 1 2 3 4 5; do kill -0 "$P" 2>/dev/null || break; sleep 1; done
kill "$P" 2>/dev/null || true
wait "$P" 2>/dev/null || true
echo "$ESITO $(($(date +%s) - T0))" > "$D/esito"
rm -f "$D/mon.sock" "$D/vars.fd"
echo "prova in $D: $(cat "$D/esito") s"
[ "$ESITO" = fine ]
