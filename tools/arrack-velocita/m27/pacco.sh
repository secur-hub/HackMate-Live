#!/bin/bash
# Su un Mac: pacco.sh CARTELLA_ARRACK MOTORI USCITA.tar.gz. Wine di Arrack con tre motori (originale, arrack, nostro) e le misure.
# Il ponte con Steam non c'è: la licenza dello Steamworks SDK non permette di metterlo in un file pubblico.
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); K="$Q/../../arrack-m27"; G=$(cd "$2" && pwd); U=$(cd "$(dirname "$3")" && pwd)/$(basename "$3"); cd "$1"
[ ! -e build/bridge ] || { echo "c'è il ponte con Steam: non si impacchetta"; exit 1; }
P=$(mktemp -d)/p; mkdir -p "$P"; cp -cR engine/run "$P/run"
if find "$P" -iname '*lsteamclient*' | grep .; then echo "c'è il ponte con Steam: non si impacchetta"; exit 1; fi
O="engine/wine/Wine Devel.app/Contents/Resources/wine"
( cd "$G/nostro" && find . -type f ) | while read -r f; do
  for m in originale arrack nostro; do
    d=$G/$m; [ $m = originale ] && d=$O; [ -f "$d/$f" ] || d=$O     # un pezzo che un motore non cambia è quello originale
    mkdir -p "$P/motori/$m/$(dirname "$f")"; cp "$d/$f" "$P/motori/$m/$f"; chmod 755 "$P/motori/$m/$f"
  done
  if cmp -s "$P/motori/originale/$f" "$P/motori/nostro/$f"; then echo "$f non cambia"; exit 1; fi
done
M=engine/mingw/bin
$M/x86_64-w64-mingw32-clang -O2 -w -o "$P/misure.exe" "$Q/../misure.c" -lgdi32 -luser32 -ladvapi32 -lmsimg32
$M/x86_64-w64-mingw32-clang -O2 -o "$P/finestra64.exe" "$K/finestra.c" -luser32 -lgdi32
$M/i686-w64-mingw32-clang -O2 -o "$P/finestra32.exe" "$K/finestra.c" -luser32 -lgdi32
make -s build/sync.exe > make-pacco.log 2>&1 || { tail -20 make-pacco.log; exit 1; }
cp build/sync.exe "$Q/utente.sh" "$P/"; clang -arch x86_64 -mmacosx-version-min=15.0 -O2 -fobjc-arc -framework Cocoa -o "$P/finestre" "$K/finestre.m"
COPYFILE_DISABLE=1 tar czf "$U" -C "$P" .; ls -l "$U"
