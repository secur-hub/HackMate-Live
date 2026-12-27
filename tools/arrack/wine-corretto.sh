#!/bin/bash
# Compila i pezzi di Wine cambiati dalle correzioni di Arrack (msync e display-lock): ntdll.so,
# win32u.so e wineserver. Il resto di Wine resta quello di Gcenx, così la prova misura solo le correzioni.
#   wine-corretto.sh CARTELLA_ARRACK USCITA      (Mac Intel; prima serve bin/fetch-components)
set -euo pipefail
arrack=$(cd "$1" && pwd); mkdir -p "$2"; uscita=$(cd "$2" && pwd)
W="$arrack/deps-corretto"; mkdir -p "$W/lib" "$W/inc"; cd "$W"
prendi() { # sha256 url
    local f=${2##*/}
    [ -f "$f" ] || { curl -fsSL --retry 3 -o "$f.part" "$2"; mv "$f.part" "$f"; }
    echo "$1  $f" | shasum -a 256 -c -
}
prendi b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f https://dl.winehq.org/wine/source/11.x/wine-11.23.tar.xz
prendi 0550350666d427c74daeb85d5ac7bb353acba5f76956395995311a9c6f063289 https://download.savannah.gnu.org/releases/freetype/freetype-2.13.3.tar.xz
curl -fsSL --retry 3 --create-dirs -o inc/sys/inotify.h \
  https://raw.githubusercontent.com/libinotify-kqueue/libinotify-kqueue/0de168e0a9363f6f261e59f93b9f976b57d4fab6/sys/inotify.h

echo "== compilatore Windows e Wine originale"
mkdir -p mingw originale
tar xf "$arrack"/downloads/llvm-mingw-*.tar.xz -C mingw --strip-components=1 & a=$!
tar xf "$arrack"/downloads/wine-devel-*.tar.xz -C originale & b=$!
tar xf wine-11.23.tar.xz & c=$!
tar xf freetype-2.13.3.tar.xz & d=$!
wait $a; wait $b; wait $c; wait $d
O="$W/originale/Wine Devel.app/Contents/Resources/wine"
# Le stesse librerie che il Wine di Gcenx porta con sé: a esecuzione si usano quelle.
for l in freetype.6 inotify.0; do ln -sf "$O/lib/lib$l.dylib" "lib/lib${l%.*}.dylib"; done
ls -lL lib

echo "== correzioni"
for p in darwin-msync display-lock; do patch -d wine-11.23 -p1 --forward < "$arrack/patches/wine-11.23-$p.patch"; done

command -v bison >/dev/null && bison --version | head -1
export PATH="$(brew --prefix bison)/bin:$PATH:$W/mingw/bin"
mkdir -p build; cd build
# I nomi delle librerie caricate a esecuzione sono quelli dell'originale (libfreetype.6, libvulkan.1).
FREETYPE_CFLAGS="-I$W/freetype-2.13.3/include" FREETYPE_LIBS="-L$W/lib -lfreetype" \
INOTIFY_CFLAGS="-I$W/inc" INOTIFY_LIBS="-L$W/lib -linotify" \
ac_cv_lib_soname_freetype=libfreetype.6.dylib ac_cv_lib_soname_vulkan=libvulkan.1.dylib \
../wine-11.23/configure --enable-archs=i386,x86_64 --host=x86_64-apple-darwin --disable-tests --without-x \
    --without-gstreamer --without-gnutls --without-sdl \
    CC='/usr/bin/clang -arch x86_64 -mmacosx-version-min=15.0' CXX='/usr/bin/clang++ -arch x86_64 -mmacosx-version-min=15.0' \
    > configure.log 2>&1 || { tail -40 configure.log; exit 1; }
grep -E 'SONAME_LIB(FREETYPE|VULKAN)|HAVE_SYS_INOTIFY_H|HAVE_FT2BUILD_H' include/config.h
make -j"$(sysctl -n hw.ncpu)" dlls/ntdll/ntdll.so dlls/win32u/win32u.so server/wineserver > make.log 2>&1 || { grep -nE 'error|Error' make.log | head -30; tail -30 make.log; exit 1; }

u="$uscita/lib/wine/x86_64-unix"; mkdir -p "$u" "$uscita/bin"
cp dlls/ntdll/ntdll.so dlls/win32u/win32u.so "$u/"; cp server/wineserver "$uscita/bin/"
# Gli stessi percorsi di ricerca dell'originale
for f in ntdll win32u; do install_name_tool -add_rpath @loader_path/../../ "$u/$f.so"; done
install_name_tool -add_rpath @loader_path/../lib "$uscita/bin/wineserver"
# La libreria di Gcenx si presenta senza percorso: si scrive quello che usa il suo wineserver.
vecchio=$(otool -L "$uscita/bin/wineserver" | awk '/libinotify/{print $1}')
install_name_tool -change "$vecchio" @rpath/libinotify.0.dylib "$uscita/bin/wineserver"
for f in "$u/ntdll.so" "$u/win32u.so" "$uscita/bin/wineserver"; do strip -x "$f"; codesign -s - -f "$f"; done

echo "== confronto con l'originale: librerie e simboli esportati"
confronta() { # originale nostro
    otool -L "$1" | tail -n +2 | awk '{print $1}' | sort > "$W/a.txt"; otool -L "$2" | tail -n +2 | awk '{print $1}' | sort > "$W/b.txt"
    diff "$W/a.txt" "$W/b.txt" && echo "  $(basename "$2"): stesse librerie" || true
    nm -gU "$1" | awk '{print $NF}' | sort > "$W/a.txt"; nm -gU "$2" | awk '{print $NF}' | sort > "$W/b.txt"
    # Un simbolo che manca romperebbe gli altri pezzi di Wine: qui la costruzione si ferma.
    local m; m=$(comm -23 "$W/a.txt" "$W/b.txt" | head -20)
    [ -z "$m" ] || { echo "  mancano in $(basename "$2"): $m"; return 1; }
    echo "  $(basename "$2"): $(wc -l < "$W/b.txt") simboli, nessuno mancante"
}
confronta "$O/lib/wine/x86_64-unix/ntdll.so" "$u/ntdll.so"
confronta "$O/lib/wine/x86_64-unix/win32u.so" "$u/win32u.so"
diff <(otool -L "$O/bin/wineserver" | tail -n +2 | awk '{print $1}' | sort) <(otool -L "$uscita/bin/wineserver" | tail -n +2 | awk '{print $1}' | sort) && echo "  wineserver: stesse librerie"
strings - "$uscita/bin/wineserver" > "$W/a.txt"; grep -F darwin_msync.shm "$W/a.txt"   # la correzione msync c'è
# Prova subito: deve partire al posto dell'originale.
cp -R "$O" "$W/prova"; cp -R "$uscita/" "$W/prova/"
WINEPREFIX="$W/pfx" WINEDEBUG=err+all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEMSYNC=1 "$W/prova/bin/wine" cmd /c ver > "$W/avvio.log" 2>&1 || { tail -30 "$W/avvio.log"; exit 1; }
grep -a 'Microsoft Windows' "$W/avvio.log"; WINEPREFIX="$W/pfx" "$W/prova/bin/wineserver" -k || true
strings - "$u/win32u.so" > "$W/a.txt"; grep -E '^lib(freetype|vulkan)' "$W/a.txt"
echo "== fatto"; find "$uscita" -type f -exec ls -l {} \;
