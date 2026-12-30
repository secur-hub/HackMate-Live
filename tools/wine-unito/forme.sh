#!/bin/bash
# Direct2D con forme che hanno curve uguali (la 59): dodici casi a 64 e 32 bit, tre volte, e quello più lungo altre sei. Prima, per controllo,
# la d2d1 vecchia su tre casi: deve restare ferma, se no la prova non vede il difetto.
#   forme.sh MOTORE PROVE REGISTRI D2D1_VECCHIE      in PROVE curve64.exe, curve32.exe, opengl-processore.dylib; in D2D1_VECCHIE x86_64.dll e i386.dll
set -u
M=$(cd "$1" && pwd); P=$(cd "$2" && pwd); mkdir -p "$3"; R=$(cd "$3" && pwd); V=$(cd "$4" && pwd); male=0
export WINEPREFIX="$R/pfx" WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDEBUG=-all WINEMSYNC=1 WINEDLLPATH_FIRST="$M/lib/wine-wined3d"
cp -cR "$M/template" "$WINEPREFIX"; "$M/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1; "$M/bin/wineserver" -p900
una() { # bit caso secondi: la riga scritta dal programma; senza «superficie» se non è finito
    local p i=0; DYLD_INSERT_LIBRARIES="$P/opengl-processore.dylib" "$M/bin/wine" "$P/curve$1.exe" "$2" > "$R/una.txt" 2> /dev/null < /dev/null & p=$!
    while kill -0 $p 2> /dev/null && [ $i -lt $(($3 * 5)) ]; do sleep 0.2; i=$((i + 1)); done
    [ $i -lt $(($3 * 5)) ] || { "$M/bin/wineserver" -k; kill -9 $p 2> /dev/null; "$M/bin/wineserver" -p900; }
    wait $p 2> /dev/null; tr -d '\r\n' < "$R/una.txt"; }
monta() { local a s d; while read -r a s; do for d in "$M/lib/wine/$a-windows" "$WINEPREFIX/drive_c/windows/$s"; do cp "$1/$a.dll" "$d/d2d1.nuovo" && mv -f "$d/d2d1.nuovo" "$d/d2d1.dll"; done; done <<< $'x86_64 system32\ni386 syswow64'; }
giudica() { # finita, e superficie entro il 2,5 per cento (o 5 punti) da quella di Windows
    awk -v r="$1" 'BEGIN { if (r !~ /superficie/) { print "NO  " r "non finita"; exit 1 } s = r; sub(/.*superficie /, "", s); a = r; sub(/.*in Windows /, "", a); s += 0; a += 0
        d = s - a; if (d < 0) d = -d; t = a * 0.025; if (t < 5) t = 5; ok = s >= 0 && d <= t; print (ok ? "ok  " : "NO  ") r; exit !ok }' || male=1; }
mkdir -p "$R/nostre"; for a in x86_64 i386; do cp "$M/lib/wine/$a-windows/d2d1.dll" "$R/nostre/$a.dll"; done
echo "== controllo: la d2d1 vecchia"; monta "$V"
for b in 64 32; do for i in 2 3 11; do r=$(una $b $i 25); case $r in *superficie*) echo "NO  la vecchia finisce: $r"; male=1;; *) echo "ok  ${r}ferma dopo 25 s";; esac; done; done
echo "== la d2d1 di questo motore"; monta "$R/nostre"
for g in 1 2 3; do for b in 64 32; do for i in 0 1 2 3 4 5 6 7 8 9 10 11; do giudica "$(una $b $i 90)"; done; done; done
echo "== lo stesso cerchio nei due versi, altre sei volte"; for g in 1 2 3; do for b in 64 32; do giudica "$(una $b 7 90)"; done; done
"$M/bin/wineserver" -k; rm -rf "${R:?}/pfx" "${R:?}/nostre"; echo "FORME FINITE, male=$male"; exit $male
