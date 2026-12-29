#!/bin/bash
# Dentro macOS 27, nel simulatore: lo avvia launchd come root e tutto va sulla console, che è la porta seriale.
# Il secondo disco USB porta: 1 MiB l'intestazione «HMLPROG1 <byte>», 2 MiB il pacchetto (tar.gz), 3 GiB il posto per i registri.
exec >/dev/console 2>&1
W=/Users/Shared/hml-programmi M=1048576; U=$(id -un 501 2>/dev/null)
# il nome dell'utente della copia non deve finire nei registri
p() { while IFS= read -r l; do printf 'HMLPW %.260s\n' "${l//${U:-nessuno}/utente}"; done; }
d() { echo "$*" | p; }
fine() { d "CHIUSO $(date -u +%H:%M:%S)"; exit; }
d "inizio $(date -u +%H:%M:%S)"; sleep 40; caffeinate -dimsu &
sw_vers 2>&1 | tr '\n' ' ' | p; sysctl -n machdep.cpu.brand_string hw.ncpu | tr '\n' ' ' | p; csrutil status 2>&1 | head -1 | p
[ -n "$U" ] || { d "ERRORE: manca l'utente 501"; fine; }
D=
for _ in 1 2 3 4 5 6; do
  for x in /dev/rdisk[0-9] /dev/rdisk[0-9][0-9]; do
    [ -c "$x" ] || continue
    t=$(dd if="$x" bs=$M skip=1 count=1 2>/dev/null | head -c 40 | tr -d '\0' | head -1)
    case "$t" in "HMLPROG1 "*) D=$x; B=${t#HMLPROG1 }; break 2 ;; esac
  done; sleep 10
done
[ -n "$D" ] || { d "ERRORE: il disco con l'app non si vede"; fine; }
# macOS si allarga da solo a tutto il disco nei primi minuti, come sulle chiavette vere
i=0; while [ "$(df -g / | awk 'END{print $4}')" -lt 12 ] && [ $i -lt 24 ]; do sleep 10; i=$((i + 1)); done
df -g / | tail -1 | p
mkdir -p "$W/registri"; t0=$(date +%s)
dd if="$D" bs=$M skip=2 count=$(((B + M - 1) / M)) 2>/dev/null | tar xzf - -C "$W" 2>&1 | tail -3 | p
chown -R 501 "$W"; d "aperto in $(($(date +%s) - t0)) s"
i=0; while ! pgrep -x Dock >/dev/null && [ $i -lt 60 ]; do sleep 10; i=$((i + 1)); done
if pgrep -x Dock >/dev/null; then d "scrivania pronta"; else d "ERRORE: la scrivania non arriva"; fi
sleep 30
launchctl asuser 501 sudo -u "$U" -H /bin/bash "$W/utente.sh" 2>&1 | p
for f in $(find /Users/"$U"/Library/Logs/DiagnosticReports /Library/Logs/DiagnosticReports -name '*.ips' -newer "$W/utente.sh" 2>/dev/null | head -6); do
  d "arresto: $(basename "$f")"; grep -E '"(type|signal|subtype|indicator)"' "$f" | head -6 | p; done
find "$W/registri" -type f ! -name '*.png' -exec env LC_ALL=C sed -i '' "s/$U/utente/g" {} +
tar czf "$W/r.tgz" -C "$W" registri; dd if="$W/r.tgz" of="$D" bs=$M seek=3072 conv=sync 2>/dev/null; sync
fine
