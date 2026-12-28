#!/bin/sh
# HackMate: le prove per Office (Windows) nel nostro Wine dentro macOS 27, nel simulatore. launchd lo avvia come root; quello che
# dice va sulla porta seriale. Secondo disco USB: 1 MiB «HMLOFF1 <byte Wine> <byte prove> <bit>», 2 MiB Wine, 2 GiB le prove, 3 GiB i registri.
exec >/dev/console 2>&1
W=/Users/Shared/hml-office
d() { echo "HMLOFF $*"; }
D=
for n in 1 2 3 4 5 6 7 8 9 10; do
  for x in /dev/rdisk[0-9] /dev/rdisk[0-9][0-9]; do
    [ -c "$x" ] || continue
    t=$(dd if="$x" bs=1048576 skip=1 count=1 2>/dev/null | head -c 60 | tr -d '\0' | head -1)
    case "$t" in "HMLOFF1 "*) D=$x; set -- $t; break 2 ;; esac
  done; sleep 10
done
[ -n "$D" ] || { d "ERRORE: il disco di prova non si vede"; d CHIUSO; exit 1; }
apri() { dd if="$D" bs=1048576 skip="$1" count=$(( ($2 + 1048575) / 1048576 )) 2>/dev/null | tar xzf - -C "$3"; }
mkdir -p "$W/motore" "$W/prove" "$W/uscita"; apri 2 "$2" "$W/motore"; apri 2048 "$3" "$W/prove"; chown -R 501 "$W"
d "aperto: $(du -sm "$W" | cut -f1) MB, $(df -g / | tail -1 | awk '{print $4}') GB liberi, rete: $(ifconfig -l)"
U=$(id -un 501); i=0; while ! pgrep -x Dock >/dev/null && [ $i -lt 60 ]; do sleep 10; i=$((i + 1)); done
pgrep -x Dock >/dev/null && d "scrivania pronta" || d "ERRORE: la scrivania non arriva"; sleep 25
( sleep 3000; pkill -f prove/prove.sh ) &   # se qualcosa resta appeso si salva quello che c'è
( launchctl asuser 501 sudo -u "$U" -H /usr/bin/env BITS="$4" TEMPO_DISEGNO=45 /bin/bash "$W/prove/prove.sh" "$W/motore/run" "$W/prove" "$W/uscita"; echo "uscita $?" ) 2>&1 | while IFS= read -r l; do d "$(printf '%.200s' "$l")"; done
cd "$W/uscita" && tar czf /private/var/tmp/hml.tgz ./*.txt ./*.log; dd if=/private/var/tmp/hml.tgz of="$D" bs=1048576 seek=3072 conv=sync 2>/dev/null; sync
awk -F'|' '$6=="NO"{print $1,$3,$5,$7,$8}' "$W/uscita/righe.txt" | sort -u | while IFS= read -r l; do echo "HMLOFF NO $l"; done
d CHIUSO
