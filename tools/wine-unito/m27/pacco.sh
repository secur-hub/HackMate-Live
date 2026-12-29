#!/bin/bash
# Su un Mac: i tre pacchetti per macOS 27 nel simulatore.   pacco.sh ARRACK UNITO MOTORI PROVE ALTRI USCITA
#   velocita.tar.gz: Wine di Arrack con tre motori (arrack, veloce, unito) e le misure;  finestre.tar.gz: le finestre di altri processi
#   disegno.tar.gz: il disegno dopo il cambio di misura e i blocchi, a 64 e a 32 bit, con il motore unito
# Il ponte con Steam non c'è: la licenza dello Steamworks SDK non permette di metterlo in un file pubblico.
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); K="$Q/../../arrack-m27"; V="$Q/../../arrack-velocita"
A=$(cd "$1" && pwd) N=$(cd "$2/motore" && pwd) G=$(cd "$3" && pwd) B=$(cd "$4" && pwd) F=$(cd "$5/wine-finestre" && pwd); mkdir -p "$6"; U=$(cd "$6" && pwd)
[ ! -e "$A/build/bridge" ] || { echo "c'è il ponte con Steam: non si impacchetta"; exit 1; }
if find "$A/engine/run" "$N" -iname '*lsteamclient*' | grep .; then echo "c'è il ponte con Steam: non si impacchetta"; exit 1; fi
T=$(mktemp -d)

P=$T/velocita; mkdir -p "$P"; cp -cR "$A/engine/run" "$P/run"; mkdir -p "$P/run/lib/wine-wined3d/"{x86_64,i386}-windows
( cd "$N" && find . -type f ) | while read -r f; do
  for m in arrack veloce unito; do   # un pezzo che un motore non cambia è quello del motore di Arrack; i pezzi nuovi agli altri non servono
    d=$G/$m; [ $m = unito ] && d=$N; [ -f "$d/$f" ] || d=$A/engine/run; [ -f "$d/$f" ] || d=$N
    mkdir -p "$P/motori/$m/$(dirname "$f")"; cp "$d/$f" "$P/motori/$m/$f"; chmod 755 "$P/motori/$m/$f"
  done
done
M=$A/engine/mingw/bin
$M/x86_64-w64-mingw32-clang -O2 -w -o "$P/misure.exe" "$V/misure.c" -lgdi32 -luser32 -ladvapi32 -lmsimg32
$M/x86_64-w64-mingw32-clang -O2 -o "$P/finestra64.exe" "$K/finestra.c" -luser32 -lgdi32
$M/i686-w64-mingw32-clang -O2 -o "$P/finestra32.exe" "$K/finestra.c" -luser32 -lgdi32
make -s -C "$A" build/sync.exe > "$T/make.log" 2>&1 || { tail -20 "$T/make.log"; exit 1; }
cp "$A/build/sync.exe" "$P/"; cp "$Q/velocita.sh" "$P/utente.sh"
clang -arch x86_64 -mmacosx-version-min=15.0 -O2 -fobjc-arc -framework Cocoa -o "$P/finestre" "$K/finestre.m"

P=$T/finestre; mkdir -p "$P"; cp -cR "$N" "$T/n"; mv "$T/n/lib/wine-wined3d" "$T/w3d"
bash "$F/motore.sh" "$A" "$P/motore" "$T/n"; cp -R "$T/w3d" "$P/motore/lib/wine-wined3d"
f=$(cd "$(dirname "$(find "$G/finestre" -name win32u.so | head -1)")/../../.." && pwd); bash "$F/motore.sh" "$A" "$P/finestre" "$f"   # le sole finestre, per confronto
python3 "$Q/due-chiusa.py" "$F/due.c" > "$T/due.c"; $M/x86_64-w64-mingw32-clang -O2 -Wall -o "$P/due-x86_64.exe" "$T/due.c" -ld3d9 -ld3d11 -ldxgi -lopengl32 -lgdi32 -luser32 -luuid
cp "$B/opengl-processore.dylib" "$P/"; cp "$Q/finestre.sh" "$P/utente.sh"

P=$T/disegno; mkdir -p "$P"; for d in motore motore-pfx; do cp -cR "$T/finestre/$d" "$P/$d"; done
cp "$B"/blocco{64,32}.exe "$B/disegno32.exe" "$P/"; cp "$B/opengl-processore.dylib" "$P/"; cp "$Q/disegno.sh" "$P/utente.sh"

for p in velocita finestre disegno; do COPYFILE_DISABLE=1 tar czf "$U/$p.tar.gz" --uid 0 --gid 0 --uname root --gname wheel -C "$T/$p" .; done; ls -l "$U"
