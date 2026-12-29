#!/bin/bash
# Compila win32u.so e winemac.so di Wine 11.23 con le correzioni di Arrack e le nostre.
# Stesso metodo di tools/arrack/wine-corretto.sh; ntdll.so e wineserver restano quelli già pronti.
#   compila.sh CARTELLA_ARRACK USCITA [patch…]      (prima serve bin/fetch-components; con un elenco di patch si usano quelle, in ordine, al posto delle nostre)
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd); arrack=$(cd "$1" && pwd); mkdir -p "$2"; uscita=$(cd "$2" && pwd); shift 2
elenco=(); for p in "$@"; do elenco+=("$(cd "$(dirname "$p")" && pwd)/$(basename "$p")"); done; [ $# -gt 0 ] || elenco=("$qui"/wine-11.23-*.patch "$qui"/esperimento-*.patch)
W="$arrack/deps-finestre"; mkdir -p "$W/lib" "$W/inc"; cd "$W"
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
for p in "${elenco[@]}"; do [ ! -f "$p" ] || { basename "$p"; patch -d wine-11.23 -p1 --forward < "$p"; }; done

command -v bison >/dev/null && bison --version | head -1
export PATH="$(brew --prefix bison)/bin:$PATH:$W/mingw/bin"
mkdir -p build; cd build
FREETYPE_CFLAGS="-I$W/freetype-2.13.3/include" FREETYPE_LIBS="-L$W/lib -lfreetype" \
INOTIFY_CFLAGS="-I$W/inc" INOTIFY_LIBS="-L$W/lib -linotify" \
ac_cv_lib_soname_freetype=libfreetype.6.dylib ac_cv_lib_soname_vulkan=libvulkan.1.dylib \
../wine-11.23/configure --enable-archs=i386,x86_64 --host=x86_64-apple-darwin --disable-tests --without-x \
    --without-gstreamer --without-gnutls --without-sdl \
    CC='/usr/bin/clang -arch x86_64 -mmacosx-version-min=15.0' CXX='/usr/bin/clang++ -arch x86_64 -mmacosx-version-min=15.0' \
    > configure.log 2>&1 || { tail -40 configure.log; exit 1; }
grep -E 'SONAME_LIB(FREETYPE|VULKAN)|HAVE_FT2BUILD_H' include/config.h
make -j"$(sysctl -n hw.ncpu)" dlls/win32u/win32u.so dlls/winemac.drv/winemac.so > make.log 2>&1 || { grep -nE 'error|Error' make.log | head -30; tail -30 make.log; exit 1; }
grep -E '(win32u|winemac.drv)/.*warning' make.log | head -20 || true

u="$uscita/lib/wine/x86_64-unix"; mkdir -p "$u"; cp dlls/win32u/win32u.so "$u/"
install_name_tool -add_rpath @loader_path/../../ "$u/win32u.so"; strip -x "$u/win32u.so"; codesign -s - -f "$u/win32u.so"

cp dlls/winemac.drv/winemac.so "$u/"; codesign -s - -f "$u/winemac.so"     # con i nomi delle funzioni, per leggere le pile

echo "== confronto con l'originale: librerie e simboli esportati"
o="$O/lib/wine/x86_64-unix/winemac.so"
diff <(otool -L "$o" | tail -n +2 | awk '{print $1}' | sort) <(otool -L "$u/winemac.so" | tail -n +2 | awk '{print $1}' | sort) && echo "  winemac: stesse librerie" || true
m=$(comm -23 <(nm -gU "$o" | awk '{print $NF}' | sort) <(nm -gU "$u/winemac.so" | awk '{print $NF}' | sort)); [ -z "$m" ] || { echo "  winemac, mancano: $m"; exit 1; }
o="$O/lib/wine/x86_64-unix/win32u.so"
diff <(otool -L "$o" | tail -n +2 | awk '{print $1}' | sort) <(otool -L "$u/win32u.so" | tail -n +2 | awk '{print $1}' | sort) && echo "  stesse librerie" || true
nm -gU "$o" | awk '{print $NF}' | sort > "$W/a.txt"; nm -gU "$u/win32u.so" | awk '{print $NF}' | sort > "$W/b.txt"
m=$(comm -23 "$W/a.txt" "$W/b.txt" | head -20); [ -z "$m" ] || { echo "  mancano: $m"; exit 1; }
echo "  $(wc -l < "$W/b.txt") simboli, nessuno mancante"
strings - "$u/win32u.so" > "$W/a.txt"; grep -E '^lib(freetype|vulkan)|__wine_foreign' "$W/a.txt"
shasum -a 256 "$u/win32u.so"
