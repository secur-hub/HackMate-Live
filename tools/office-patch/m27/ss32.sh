#!/bin/bash
# Prove a 32 bit con e senza la patch 57, alternate sulla stessa macchina. Nel pacchetto prende il posto di gira.sh.
#   ss32.sh CARTELLA REGISTRI     CARTELLA: motore/, gcenx/, wow64cpu-0.dll (del motore), -base (ricompilata), -57 (con la patch), ss32.exe, ss64.exe
set -u
W=$(cd "$1" && pwd); mkdir -p "$2"; R=$(cd "$2" && pwd); export WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDEBUG=err+all,fixme-all
entro() { local t=$1 p i=0; shift; "$@" & p=$!; while kill -0 $p 2>/dev/null; do sleep 0.2; i=$((i + 1)); [ $i -lt $((t * 5)) ] || { kill -9 $p 2>/dev/null; echo "CHIUSO dopo $t s"; break; }; done; wait $p 2>/dev/null; }
motore() { M=$1; export WINEPREFIX="$W/$2"; [ -d "$WINEPREFIX" ] || cp -R "$W/motore/template" "$WINEPREFIX"; "$M/bin/wineserver" -p900; entro 300 "$M/bin/wine" cmd.exe /c exit > /dev/null 2>&1; }
monta() { local d; for d in "$M/lib/wine/x86_64-windows" "$WINEPREFIX/drive_c/windows/system32"; do cp "$W/wow64cpu-$1.dll" "$d/wow64cpu.nuovo" && mv -f "$d/wow64cpu.nuovo" "$d/wow64cpu.dll" && cmp -s "$W/wow64cpu-$1.dll" "$d/wow64cpu.dll" || echo "ERRORE: $1 non montata"; done; }
passaggi() { local e; entro 90 "$M/bin/wine" "$W/$2" passaggi 20 > "$R/una.txt" 2> "$R/una.err" < /dev/null; e=$?; echo "$1 uscita $e: $(tr -d '\r' < "$R/una.txt" | head -12)"; [ $e = 0 ] || grep -a . "$R/una.err" | head -5 | cut -c1-200; }
costo() { entro 120 "$M/bin/wine" "$W/ss32.exe" costo 2>/dev/null < /dev/null | tr -d '\r' | sed "s/^/$1 /"; }

# un programma vero, con finestre e Direct3D: gli stessi modi che sparivano nelle prove di altri giri
blocco() { local e; DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" HML_FERMO=60 HML_MAX=100 entro 130 "$M/bin/wine" "$W/blocco32.exe" "$2" > "$R/una.txt" 2> "$R/una.err" < /dev/null; e=$?
    if grep -q '^FINE' "$R/una.txt"; then e=ok; elif grep -q SCADUTO "$R/una.txt"; then e=scaduto; elif grep -qi 'stack overflow' "$R/una.err"; then e="CADUTO, stack overflow"; else e="CADUTO, uscita $e"; fi; echo "BLOCCO $1 $2: $e" | tee -a "$R/conta-blocco.txt"; }

# le ripetizioni lunghe dei passaggi, gli avvii e il Wine di Gcenx sono nel giro 52438555777 (commit 63e8a76)
motore "$W/motore" pfx; monta 0; "$M/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1
for v in 0 57; do monta $v; passaggi "$v" ss32.exe; done
for i in 1 2 3 4 5 6; do for v in base 57; do monta $v; costo "$v giro $i"; done; done
for i in 1 2 3 4 5 6 7 8; do for m in avvio due distrugge distrugge-subito uscite; do for v in 0 57; do monta $v; blocco $v $m; done; done; done
"$M/bin/wineserver" -k; rm -f "$R/una.txt" "$R/una.err"; sort "$R/conta-blocco.txt" | uniq -c | sed 's/^/CONTA/'
echo "GIRI FINITI"
