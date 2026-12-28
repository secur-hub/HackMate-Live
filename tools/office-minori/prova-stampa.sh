#!/bin/bash
# La stampante di riserva «PDF (Wine)», senza e con una stampante vera di CUPS.   prova-stampa.sh MOTORE PROGRAMMI REGISTRI NOME
# La stampante «vera» è una coda di CUPS che non arriva da nessuna parte: serve sudo, si crea e si toglie qui.
set -u
qui=$(cd "$(dirname "$0")" && pwd); motore=$(cd "$1" && pwd); prog=$(cd "$2" && pwd); mkdir -p "$3"; reg=$(cd "$3" && pwd); nome=$4
w="$motore/bin/wine"; [ -x "$w" ] || w="$motore/bin/wine64"; ws="$motore/bin/wineserver"
export WINEPREFIX="$reg/pfx-stampa-$nome" WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
if [ -d "$motore/template" ]; then cp -R "$motore/template" "$WINEPREFIX"; else mkdir -p "$WINEPREFIX"; fi
r="$reg/stampa-$nome.txt"; : > "$r"; echo "code di CUPS prima: $(lpstat -e 2>&1 | head -3 | tr '\n' ' ')" >> "$r"
"$w" wineboot -u > "$reg/stampa-$nome-avvio.log" 2>&1 < /dev/null; "$w" reg add 'HKCU\Software\Wine\WineDbg' /v ShowCrashDialog /t REG_DWORD /d 0 /f > /dev/null 2>&1 < /dev/null; "$ws" -k; "$ws" -w
gira() { echo "== $nome: $*" >> "$r"; ( sleep 300; echo "NO bloccata: $*" >> "$r"; "$ws" -k ) > /dev/null 2>&1 & k=$!
    "$w" "$prog/$@" 2>> "$reg/stampa-$nome.log" < /dev/null > "$reg/uscita.txt"; kill $k 2> /dev/null; tr -d '\r' < "$reg/uscita.txt" >> "$r"; "$ws" -k; "$ws" -w; }
immagine() { if [ "$(uname)" = Darwin ]; then sips -s format bmp "$1" --out "$2.bmp" > /dev/null 2>&1; echo "$2.bmp"; else pdftoppm -r 72 -f 1 -l 1 -singlefile "$1" "$2"; echo "$2.ppm"; fi; }
gira prova-stampa64.exe senza 64; gira prova-stampa32.exe senza 32
i=0; grep '^FILE ' "$r" > "$reg/file.txt"; while read -r _ che f; do i=$((i + 1)); python3 "$qui/guarda.py" "$(immagine "$f" "$reg/pagina-$nome-$i")" "$che" >> "$r" 2>&1 || echo "NO pagina-guardata: $f" >> "$r"; rm -f "$f"; done < "$reg/file.txt"
if [ "$(uname)" = Darwin ]; then
    ppd=$(find /System/Library/Frameworks/ApplicationServices.framework/Versions/A/Frameworks/PrintCore.framework -name Generic.ppd 2> /dev/null | head -1); sudo -n lpadmin -p ProvaVera -E -v socket://127.0.0.1:9 -P "$ppd" >> "$r" 2>&1
else sudo -n lpadmin -p ProvaVera -E -v socket://127.0.0.1:9 -m drv:///sample.drv/generic.ppd >> "$r" 2>&1; fi
echo "code di CUPS adesso: $(lpstat -e 2>&1 | head -3 | tr '\n' ' ')" >> "$r"
gira prova-stampa64.exe con ProvaVera; if lpstat -o ProvaVera 2>&1 | grep -q ProvaVera; then echo "ok arrivata-a-CUPS               $(lpstat -o ProvaVera | head -1)" >> "$r"; else echo 'NO arrivata-a-CUPS' >> "$r"; fi
gira prova-stampa32.exe con ProvaVera
sudo -n lpadmin -x ProvaVera >> "$r" 2>&1; echo "code di CUPS alla fine: $(lpstat -e 2>&1 | head -3 | tr '\n' ' ')" >> "$r"
gira prova-stampa64.exe senza di-nuovo; grep '^FILE ' "$r" | grep di-nuovo | while read -r _ _ f; do rm -f "$f"; done
cat "$r"; [ "$(grep -c 'prove riuscite, 0 no' "$r")" = 5 ] && ! grep -q '^NO ' "$r"
