#!/bin/bash
# Dentro macOS 27, nel simulatore: lo avvia launchd come root e tutto va sulla console, che è la porta seriale.
# Il secondo disco USB porta: 1 MiB l'intestazione «HMLOFF1 <byte del motore> <byte di Office>», 2 MiB il motore (tar.gz),
# 2 GiB i file di Office (tar), 8 GiB il posto per i registri. Il disco resta sul computer di prova, che si cancella.
exec >/dev/console 2>&1
W=/Users/Shared/hml-wine; M=1048576
d() { echo "HMLWINE $*"; }
p() { while IFS= read -r l; do printf 'HMLWINE | %.230s\n' "$l"; done; }
d "inizio $(date -u +%H:%M:%S)"; sleep 40; caffeinate -dimsu & 
sw_vers 2>&1 | p; sysctl -n hw.ncpu hw.memsize | p; df -g / | tail -1 | p
D=
for n in 1 2 3 4 5 6; do
  for x in /dev/rdisk[0-9] /dev/rdisk[0-9][0-9]; do
    [ -c "$x" ] || continue
    t=$(dd if="$x" bs=$M skip=1 count=1 2>/dev/null | head -c 60 | tr -d '\0' | head -1)
    case "$t" in "HMLOFF1 "*) D=$x; read -r _ A B <<< "$t"; break 2 ;; esac
  done; sleep 10
done
[ -n "$D" ] || { d "ERRORE: il disco con Office non si vede"; d CHIUSO; exit 1; }
# Il sistema occupa quasi tutti i suoi 33 GB: Wine e Office vanno su un disco SATA vuoto del simulatore, riconosciuto dalla
# scritta «HMLVUOTO». Se non c'è si prova ad allargare quello di sistema.
diskutil list physical | grep -E '^/dev|\*' | p; V=
for x in /dev/disk[0-9] /dev/disk[0-9][0-9]; do
  [ -b "$x" ] && [ "$(dd if="/dev/r${x#/dev/}" bs=$M skip=1 count=1 2>/dev/null | head -c 8)" = HMLVUOTO ] || continue
  d "preparo $x"; diskutil eraseDisk APFS HMLOFF GPT "$x" 2>&1 | tail -3 | p
  [ -d /Volumes/HMLOFF ] && { V=1; W=/Volumes/HMLOFF/w; mkdir -p "$W"; diskutil enableOwnership /Volumes/HMLOFF 2>&1 | p; mdutil -i off /Volumes/HMLOFF >/dev/null 2>&1; }; break
done
[ -n "$V" ] || { F=$(diskutil info / | sed -n 's/^ *APFS Physical Store: *//p' | head -1); d "allargo $F"; diskutil apfs resizeContainer "$F" 0 2>&1 | p; }
mkdir -p "$W"; df -g "$W" | tail -1 | p; L=$(df -g "$W" | awk 'END{print $4}')
[ "${L:-0}" -ge 20 ] || { d "ERRORE: liberi solo $L GB"; d CHIUSO; exit 1; }
mkdir -p "$W/sorgente"; t0=$(date +%s)
dd if="$D" bs=$M skip=2 count=$(((A + M - 1) / M)) 2>/dev/null | tar xzf - -C "$W" 2>&1 | tail -3 | p
dd if="$D" bs=$M skip=2048 count=$(((B + M - 1) / M)) 2>/dev/null | tar xf - -C "$W/sorgente" 2>&1 | tail -3 | p
d "aperti in $(($(date +%s) - t0)) s: $(du -sm "$W/run" "$W/sorgente" | tr '\n\t' '; ')"; df -g "$W" | tail -1 | p
U=$(id -un 501 2>/dev/null); [ -n "$U" ] || { d "ERRORE: manca l'utente 501"; d CHIUSO; exit 1; }
chown -R 501 "$W"
i=0; while ! pgrep -x Dock >/dev/null && [ $i -lt 60 ]; do sleep 10; i=$((i + 1)); done
pgrep -x Dock >/dev/null && d "scrivania pronta" || d "ERRORE: la scrivania non arriva (si prova lo stesso)"
sleep 20
launchctl asuser 501 sudo -u "$U" -H env LAVORO="$W" OFFICE_VERSIONE="$(cat "$W/versione")" SENZA_PYTHON=1 FERMO=900 TEMPO=4200 \
  /bin/bash "$W/attrezzi/prova.sh" win11 2>&1 | p
C=$W/pfx/drive_c
for f in $(ls -t /Users/"$U"/Library/Logs/DiagnosticReports/*wine* 2>/dev/null | head -2); do d "arresto: $(basename "$f")"; grep -E '"(type|signal|subtype|indicator)"' "$f" | head -8 | p; done
(cd "$W" && find registri pfx/drive_c/registri pfx/drive_c/users -type f -name '*.log' -size -60000k > e.txt; tar czf r.tgz -T e.txt) 2>/dev/null
dd if="$W/r.tgz" of="$D" bs=$M seek=8192 conv=sync 2>/dev/null; sync; d "CHIUSO $(date -u +%H:%M:%S)"
