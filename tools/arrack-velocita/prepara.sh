#!/bin/bash
# Prepara il banco di misura: un Wine intero per ogni motore, il programma di misura e la cartella Windows pronta.
#   prepara.sh CARTELLA_MOTORI      Scrive in arrack/: banco/NOME, misure.exe, pronto-NOME
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd); motori=$(cd "$1" && pwd)
sysctl -n machdep.cpu.brand_string hw.ncpu; sysctl -n hw.optional.avx2_0; sw_vers -productVersion
for i in 1 2 3 4; do git clone -q https://github.com/idiazraz/arrack && break; sleep 5; done; git -C arrack checkout -q "$ARRACK_REV"
cd arrack; bin/fetch-components; mkdir -p o mingw banco
tar xf downloads/wine-devel-*.tar.xz -C o & a=$!; tar xf downloads/llvm-mingw-*.tar.xz -C mingw --strip-components=1 & b=$!; wait $a; wait $b
O="o/Wine Devel.app/Contents/Resources/wine"
for m in originale $(ls "$motori"); do # -p tiene le date: se wine.inf sembra nuovo, Wine rifà la cartella Windows
    cp -cRp "$O" "banco/$m"; [ $m = originale ] && continue
    (cd "$motori/$m" && find . -type f) | while read -r f; do mkdir -p "banco/$m/${f%/*}"; cp "$motori/$m/$f" "banco/$m/$f.nuovo"; chmod +x "banco/$m/$f.nuovo"; mv -f "banco/$m/$f.nuovo" "banco/$m/$f"; done
done; ls banco
mingw/bin/x86_64-w64-mingw32-clang -O2 -w -o misure.exe "$qui/misure.c" -lgdi32 -luser32 -ladvapi32 -lmsimg32
export WINEDEBUG=-all WINEMSYNC=1 WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
for m in ${PRONTI:-originale arrack}; do
    t=$(date +%s); WINEPREFIX="$PWD/pronto-$m" banco/$m/bin/wine wineboot --init >/dev/null 2>&1; WINEPREFIX="$PWD/pronto-$m" banco/$m/bin/wineserver -w
    echo "Windows nuovo con $m: $(( $(date +%s) - t )) s"
done
