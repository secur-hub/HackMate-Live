#!/bin/bash
# Prove a 32 bit con e senza la patch 57, alternate sulla stessa macchina. Nel pacchetto prende il posto di gira.sh.
#   ss32.sh CARTELLA REGISTRI     CARTELLA: motore/, gcenx/, wow64cpu-0.dll (del motore), -base (ricompilata), -57 (con la patch), ss32.exe, ss64.exe
set -u
W=$(cd "$1" && pwd); mkdir -p "$2"; R=$(cd "$2" && pwd); export WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDEBUG=err+all,fixme-all
entro() { local t=$1 p i=0; shift; "$@" & p=$!; while kill -0 $p 2>/dev/null; do sleep 0.2; i=$((i + 1)); [ $i -lt $((t * 5)) ] || { kill -9 $p 2>/dev/null; echo "CHIUSO dopo $t s"; break; }; done; wait $p 2>/dev/null; }
motore() { M=$1; export WINEPREFIX="$W/$2"; [ -d "$WINEPREFIX" ] || cp -R "$W/motore/template" "$WINEPREFIX"; "$M/bin/wineserver" -p900; entro 300 "$M/bin/wine" cmd.exe /c exit > /dev/null 2>&1; }
monta() { local d; for d in "$M/lib/wine/x86_64-windows" "$WINEPREFIX/drive_c/windows/system32"; do cp "$W/wow64cpu-$1.dll" "$d/wow64cpu.nuovo" && mv -f "$d/wow64cpu.nuovo" "$d/wow64cpu.dll" && cmp -s "$W/wow64cpu-$1.dll" "$d/wow64cpu.dll" || echo "ERRORE: $1 non montata"; done; }
passaggi() { local e; entro 90 "$M/bin/wine" "$W/$2" passaggi 20 > "$R/una.txt" 2> "$R/una.err" < /dev/null; e=$?; echo "$1 uscita $e: $(tr -d '\r' < "$R/una.txt" | head -12)"; [ $e = 0 ] || grep -a . "$R/una.err" | head -5 | cut -c1-200; }
avvii() { local i e ok=0 no=0 c=; for i in $(seq "$2"); do entro 60 "$M/bin/wine" "$W/ss32.exe" avvio > "$R/una.txt" 2> /dev/null < /dev/null; e=$?; if grep -q '^FINE' "$R/una.txt" && [ $e = 0 ]; then ok=$((ok + 1)); else no=$((no + 1)); c="$c $e"; fi; done; echo "AVVII $1: riusciti $ok, caduti $no${c:+, uscite$c}"; }
costo() { entro 120 "$M/bin/wine" "$W/ss32.exe" costo 2>/dev/null < /dev/null | tr -d '\r' | sed "s/^/$1 /"; }

motore "$W/motore" pfx; monta 0
passaggi "64 bit" ss64.exe
for i in 1 2 3 4 5; do for v in 0 57 base; do monta $v; passaggi "$v giro $i" ss32.exe; done; done
for i in 1 2 3 4; do for v in 0 57; do monta $v; avvii "$v giro $i" 15; done; done
for i in 1 2 3 4; do for v in base 57; do monta $v; costo "$v giro $i"; done; done
"$M/bin/wineserver" -k
G=$(ls -d "$W"/gcenx/*.app/Contents/Resources/wine | head -1); motore "$G" pfx-gcenx
for i in 1 2 3; do passaggi "Gcenx giro $i" ss32.exe; done; avvii Gcenx 15
monta 57; for i in 1 2 3; do passaggi "Gcenx con la 57 giro $i" ss32.exe; done; avvii "Gcenx con la 57" 15
"$M/bin/wineserver" -k; rm -f "$R/una.txt" "$R/una.err"
echo "GIRI FINITI"
