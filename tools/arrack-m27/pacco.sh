#!/bin/bash
# Su un Mac: pacco.sh CARTELLA_ARRACK USCITA.tar.gz [MOTORE] (il motore da impacchettare, dentro la cartella di Arrack). Wine di Arrack con le correzioni, l'originale dei pezzi cambiati e le prove.
# Il ponte con Steam non c'è: la licenza dello Steamworks SDK non permette di metterlo in un file pubblico.
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); U=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); cd "$1"
MOTORE=${3:-engine/run}   # l'unico punto da cambiare per un motore diverso
[ ! -e build/bridge ] || { echo "c'è il ponte con Steam: non si impacchetta"; exit 1; }
make -s build/sync.exe build/d3d11.exe build/tess.exe build/doctor > make-pacco.log 2>&1 || { tail -20 make-pacco.log; exit 1; }
P=$(mktemp -d)/p; mkdir -p "$P"; cp -cR "$MOTORE" "$P/run"
if find "$P" -iname '*lsteamclient*' | grep .; then echo "c'è il ponte con Steam: non si impacchetta"; exit 1; fi
O="engine/wine/Wine Devel.app/Contents/Resources/wine"
for f in lib/wine/x86_64-unix/ntdll.so lib/wine/x86_64-unix/win32u.so bin/wineserver; do
  mkdir -p "$P/originale/$(dirname $f)" "$P/corretto/$(dirname $f)"; cp "$O/$f" "$P/originale/$f"; cp "$MOTORE/$f" "$P/corretto/$f"
  if cmp -s "$P/originale/$f" "$P/corretto/$f"; then echo "$f non è corretto"; exit 1; fi
done
M=engine/mingw/bin
$M/x86_64-w64-mingw32-clang -O2 -o "$P/displays.exe" tests/displays.c -luser32 -lgdi32 -lwin32u 2>/dev/null || $M/x86_64-w64-mingw32-clang -O2 -o "$P/displays.exe" tests/displays.c -luser32 -lgdi32
$M/x86_64-w64-mingw32-clang -O2 -o "$P/finestra64.exe" "$Q/finestra.c" -luser32 -lgdi32
$M/i686-w64-mingw32-clang -O2 -o "$P/finestra32.exe" "$Q/finestra.c" -luser32 -lgdi32
cp build/sync.exe build/d3d11.exe build/tess.exe build/doctor "$P/"; cp "$Q/utente.sh" "$P/"
for t in clear cbuffer uploads rebind loops; do $M/x86_64-w64-mingw32-clang -O2 -o "$P/$t.exe" tests/$t.c -ld3d11 -ldxgi -ld3dcompiler_47 -luuid -luser32; done
$M/x86_64-w64-mingw32-clang -O2 -Wall -o "$P/velocita11.exe" "$Q/velocita11.c" -ld3d11 -ldxgi -ld3dcompiler_47 -luuid -luser32
$M/x86_64-w64-mingw32-clang -O2 -Wall -o "$P/dx9.exe" "$Q/dx9.c" -ld3d9 -luser32
$M/i686-w64-mingw32-clang -O2 -Wall -o "$P/dx9-32.exe" "$Q/dx9.c" -ld3d9 -luser32
mkdir -p "$P/licenze"; cp LICENSE "$P/licenze/Arrack-GPL-3.0.txt"; cp LICENSES/LGPL-2.1.txt "$P/licenze/Wine-LGPL-2.1.txt"
for f in LICENSE LICENSE.OLD COPYING.LIB; do curl -fsSL --retry 5 -o "$P/licenze/DXMT-$f.txt" "https://raw.githubusercontent.com/3Shain/dxmt/v0.81/$f"; done
C="clang -arch x86_64 -mmacosx-version-min=15.0 -O2 -fobjc-arc"
$C -framework Cocoa -o "$P/finestre" "$Q/finestre.m"; $C -framework Metal -framework Foundation -framework CoreGraphics -o "$P/metal" "$Q/metal.m"; $C -framework OpenGL -o "$P/opengl" "$Q/opengl.m"
clang -arch x86_64 -mmacosx-version-min=15.0 -O2 -o "$P/carica" "$Q/carica.c"
# Le funzioni che i pezzi Mac di Wine chiedono al sistema: «file libreria funzione» (senza quelle facoltative)
( set +e +o pipefail   # una libreria senza funzioni da elencare non è un errore
for f in "$P"/run/lib/wine/x86_64-unix/*.so "$P"/run/lib/*.dylib "$P"/run/bin/wineserver; do
  [ -L "$f" ] || { otool -L "$f" | awk '/^\t\/(System|usr\/lib)/{print $1}' > lib.txt; nm -m -u "$f" 2>/dev/null | grep -v weak | sed -nE 's/.*external _([^ ]+) \(from ([^)]+)\).*/\2 \1/p' |
    awk -v f="$(basename "$f")" 'BEGIN{while((getline l < "lib.txt")>0){n=l; sub(/.*\//,"",n); p[n]=l; sub(/\..*/,"",n); p[n]=l}} ($1 in p){print f, p[$1], $2}'; }
done ) | sort > "$P/funzioni.txt"; echo "funzioni chieste a macOS: $(wc -l < "$P/funzioni.txt")"
[ "$(wc -l < "$P/funzioni.txt")" -gt 500 ] || { echo 'elenco delle funzioni troppo corto'; exit 1; }
"$P/carica" -s "$P/funzioni.txt" | tail -3; "$P/carica" "$P"/run/lib/wine/x86_64-unix/{ntdll,win32u,winemac}.so
"$P/finestre" | head -2 || true; "$P/metal" || true
du -sh "$P"; COPYFILE_DISABLE=1 tar czf "$U" --uid 0 --gid 0 --uname root --gname wheel -C "$P" .; ls -l "$U"
