#!/bin/bash
# Caratteri sostituiti e originali che vincono, a 64 e 32 bit.   caratteri-prova.sh MOTORE PREFISSO PROGRAMMI     (PREFISSO con office.reg)
set -u; R=$(cd "$1" && pwd); export WINEPREFIX=$(cd "$2" && pwd) WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='; P=$(cd "$3" && pwd); e=0
lancia() { "$R/bin/wine" "$@" < /dev/null 2>/dev/null | tr -d '\r'; [ "${PIPESTATUS[0]}" = 0 ] || { echo "   ^ non riuscita"; e=1; }; }
# Un finto Calibri per la prova, che non si pubblica: Caladea con un altro nome della stessa lunghezza.
python3 - "$R/share/wine/fonts/Caladea-Regular.ttf" "$WINEPREFIX/drive_c/finto.ttf" <<'Q'
import sys; b = open(sys.argv[1], "rb").read()
for k in ("utf-16-be", "ascii"): b = b.replace("Caladea".encode(k), "Calibri".encode(k))
open(sys.argv[2], "wb").write(b)
Q
for b in 64 32; do lancia "$P/caratteri$b.exe"; lancia "$P/caratteri$b.exe" privato 'C:\finto.ttf'; done
"$R/bin/wineserver" -k; "$R/bin/wineserver" -w; cp "$WINEPREFIX/drive_c/finto.ttf" "$WINEPREFIX/drive_c/windows/Fonts/finto.ttf"
"$R/bin/wine" reg add 'HKLM\Software\Microsoft\Windows NT\CurrentVersion\Fonts' /v 'Calibri (TrueType)' /d finto.ttf /f > /dev/null 2>&1
"$R/bin/wineserver" -k; "$R/bin/wineserver" -w
for b in 64 32; do lancia "$P/caratteri$b.exe" installato; done; "$R/bin/wineserver" -k; "$R/bin/wineserver" -w; exit $e
