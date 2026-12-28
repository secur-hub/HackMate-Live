#!/bin/bash
# Su un Mac: pacco.sh CARTELLA_ARRACK USCITA.tar.gz. Wine di Arrack con le correzioni, l'originale dei pezzi cambiati e le prove.
# Il ponte con Steam non c'è: la licenza dello Steamworks SDK non permette di metterlo in un file pubblico.
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); U=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); cd "$1"
[ ! -e build/bridge ] || { echo "c'è il ponte con Steam: non si impacchetta"; exit 1; }
make -s build/sync.exe > make-pacco.log 2>&1 || { tail -20 make-pacco.log; exit 1; }
P=$(mktemp -d)/p; mkdir -p "$P"; cp -cR engine/run "$P/run"
if find "$P" -iname '*lsteamclient*' | grep .; then echo "c'è il ponte con Steam: non si impacchetta"; exit 1; fi
O="engine/wine/Wine Devel.app/Contents/Resources/wine"
for f in lib/wine/x86_64-unix/ntdll.so lib/wine/x86_64-unix/win32u.so bin/wineserver; do
  mkdir -p "$P/originale/$(dirname $f)" "$P/corretto/$(dirname $f)"; cp "$O/$f" "$P/originale/$f"; cp "engine/run/$f" "$P/corretto/$f"
  if cmp -s "$P/originale/$f" "$P/corretto/$f"; then echo "$f non è corretto"; exit 1; fi
done
M=engine/mingw/bin
$M/x86_64-w64-mingw32-clang -O2 -o "$P/displays.exe" tests/displays.c -luser32 -lgdi32 -lwin32u 2>/dev/null || $M/x86_64-w64-mingw32-clang -O2 -o "$P/displays.exe" tests/displays.c -luser32 -lgdi32
$M/x86_64-w64-mingw32-clang -O2 -o "$P/finestra64.exe" "$Q/finestra.c" -luser32 -lgdi32
$M/i686-w64-mingw32-clang -O2 -o "$P/finestra32.exe" "$Q/finestra.c" -luser32 -lgdi32
cp build/sync.exe "$P/"; cp "$Q/utente.sh" "$P/"
C="clang -arch x86_64 -mmacosx-version-min=15.0 -O2 -fobjc-arc"
$C -framework Cocoa -o "$P/finestre" "$Q/finestre.m"; $C -framework Metal -framework Foundation -framework CoreGraphics -o "$P/metal" "$Q/metal.m"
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
du -sh "$P"; COPYFILE_DISABLE=1 tar czf "$U" -C "$P" .; ls -l "$U"
