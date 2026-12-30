#!/bin/bash
# LibreOffice nel motore su macOS: installazione, conversione in PDF di un documento nostro, avvio della finestra.
#   mac.sh MOTORE NOME LO.msi [eccezioni.exe]      (MOTORE già montato, con template; esce con 1 se non va)
set -uo pipefail
M=$(cd "$1" && pwd); n=$2; msi=$(cd "$(dirname "$3")" && pwd)/$(basename "$3"); E=${4:-}
export WINEPREFIX="$PWD/pfx-lo-$n" WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" WINEMSYNC=1
W="$M/bin/wine"; esito=0; rm -rf "$WINEPREFIX"; cp -cR "$M/template" "$WINEPREFIX" 2>/dev/null || cp -R "$M/template" "$WINEPREFIX"
fine() { "$M/bin/wineserver" -k 2>/dev/null; sleep 2; }
if [ -n "$E" ]; then
    echo "== $n: programma di prova delle eccezioni"
    perl -e 'alarm 120; exec @ARGV' "$W" "$E" 2>&1 | tail -25 | tee eccezioni-$n.txt; grep -q '^errori: 0' eccezioni-$n.txt || esito=1; fine
fi
echo "== $n: installo LibreOffice"
t=$(date +%s); perl -e 'alarm 900; exec @ARGV' "$W" msiexec /i "$msi" /qn >/dev/null 2>&1; echo "uscita $? in $(( $(date +%s) - t )) s"; fine
S="$WINEPREFIX/drive_c/Program Files/LibreOffice/program/soffice.exe"; [ -f "$S" ] || { echo "NO   soffice.exe non c'è"; exit 1; }
d=$(mktemp -d); printf '<html><body><h1>Prova</h1><p>Documento di prova di HackMate-Live.</p></body></html>\n' > "$d/prova.html"
for giro in 1 2; do
    echo "== $n: conversione in PDF, giro $giro"
    rm -f "$d/prova.pdf"; t=$(date +%s)
    WINEDEBUG=err+all perl -e 'alarm 400; exec @ARGV' "$W" "$S" --headless --norestore --convert-to pdf --outdir "Z:$d" "Z:$d/prova.html" > lo-$n-$giro.txt 2>&1
    u=$?; s=$(( $(date +%s) - t )); fine
    if [ -s "$d/prova.pdf" ]; then echo "ok   PDF fatto in $s s ($(wc -c < "$d/prova.pdf" | tr -d ' ') byte), uscita $u"; else echo "NO   PDF non fatto (uscita $u, $s s)"; esito=1; fi
    grep -E 'err:|Unhandled|unhandled' lo-$n-$giro.txt | sed 's/^[0-9a-f]*://' | sort | uniq -c | sort -rn | head -12 | cut -c1-220
done
echo "== $n: avvio di Writer con la finestra (60 s)"
[ ! -x ./finestre-aperte ] || ./finestre-aperte | sort -u > "$d/prima.txt"
WINEDEBUG=err+all "$W" "$S" --writer --norestore > lo-$n-finestra.txt 2>&1 & p=$!
sleep 60; if kill -0 $p 2>/dev/null; then echo "ok   Writer ancora acceso dopo 60 s"; else wait $p; echo "NO   Writer uscito ($?) prima di 60 s"; esito=1; fi
# acceso non basta: anche con winedbg aperto il programma sembra vivo. Ci vuole una finestra grande, che prima non c'era, e nessuna caduta.
if [ -x ./finestre-aperte ]; then
    v=$(./finestre-aperte | sort -u | comm -13 "$d/prima.txt" -); echo "$v" | sed 's/^/     finestra /'
    echo "$v" | awk '$1>=600 && $2>=400{s=1} END{exit !s}' && echo "ok   la finestra di Writer si vede" || { echo "NO   nessuna finestra grande"; esito=1; }
fi
c=$(cat lo-$n-*.txt | grep -cE 'already unregistered|Unhandled'); echo "righe di caduta in tutti gli avvii: $c"; [ "$c" = 0 ] || { echo "NO   ci sono cadute"; esito=1; }; fine
rm -rf "$d"; exit $esito
