#!/bin/bash
# Un giro: programma di prova, LibreOffice installato, avvio senza traccia (conversione in PDF) e con traccia.
#   giro.sh NOME CANALI      (dalla cartella del repository, dopo la compilazione in wb/)
set -uo pipefail
n=$1; export WINEPREFIX=$PWD/pref-$n WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=$PWD
W="$PWD/wb/wine"; esito=0
# Uno schermo finto: senza driver grafico soffice esce subito, anche con --headless.
if [ -z "${DISPLAY:-}" ]; then Xvfb :7 -screen 0 1280x800x24 >/dev/null 2>&1 & export DISPLAY=:7; sleep 2; fi
rm -rf "$WINEPREFIX"; timeout 300 "$W" wineboot -i >/dev/null 2>&1; "$PWD/wb/server/wineserver" -w
echo "== $n: programma di prova"
timeout 120 "$W" "$PWD/eccezioni.exe" 2>&1 | tail -30 || esito=1
echo "== $n: installo LibreOffice"
t=$(date +%s); timeout 900 "$W" msiexec /i "$PWD/lo.msi" /qn >/dev/null 2>&1; echo "uscita $? in $(( $(date +%s) - t )) s"
S="$WINEPREFIX/drive_c/Program Files/LibreOffice/program/soffice.exe"; [ -f "$S" ] || { echo "NO soffice.exe non c'è"; exit 1; }
"$PWD/wb/server/wineserver" -w
echo "== $n: conversione in PDF senza traccia"
rm -rf out-$n; mkdir out-$n
WINEDEBUG=err+all timeout 300 "$W" "$S" --headless --norestore --convert-to pdf --outdir "Z:$PWD/out-$n" "Z:$PWD/prova.html" > lo-$n.txt 2>&1; echo "uscita $?"
sort lo-$n.txt | uniq -c | sort -rn | head -25 | cut -c1-250
"$PWD/wb/server/wineserver" -k; sleep 2
if [ -s out-$n/prova.pdf ]; then echo "ok   PDF fatto ($(stat -c %s out-$n/prova.pdf) byte)"; else echo "NO   PDF non fatto"; esito=1; fi
echo "== $n: avvio con traccia $2"
WINEDEBUG="$2" timeout 300 "$W" "$S" --headless --norestore --convert-to pdf --outdir "Z:$PWD/out-$n" "Z:$PWD/prova.html" > traccia-$n.txt 2>&1
"$PWD/wb/server/wineserver" -k; sleep 2
echo "righe $(wc -l < traccia-$n.txt)"; [ "$(wc -l < traccia-$n.txt)" -lt 300 ] && cut -c1-250 traccia-$n.txt; grep -c 'already unregistered' traccia-$n.txt
f=$(grep -m1 'already unregistered' traccia-$n.txt | sed -n 's/.*frame \([0-9A-Fa-f]*\) already.*/\1/p' | tr A-F a-f)
if [ -n "$f" ]; then
    l=$(grep -n -m1 'already unregistered' traccia-$n.txt | cut -d: -f1)
    echo "== righe con il frame $f"; grep -n -i "$f" traccia-$n.txt | head -60
    p=$(grep -n -i "$f" traccia-$n.txt | head -1 | cut -d: -f1); p=$((p > 120 ? p - 120 : 1))
    echo "== dalla riga $p alla $l (al massimo 900)"; sed -n "${p},${l}p" traccia-$n.txt | tail -900 | cut -c1-260
fi
grep -n -m3 -B60 'Unhandled\|unhandled' traccia-$n.txt | cut -c1-260 | tail -130
exit $esito
