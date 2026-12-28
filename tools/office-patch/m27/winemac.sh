#!/bin/bash
# Compila winemac.so di Wine 11.23 con le correzioni date, senza togliere i nomi delle funzioni: servono per leggere le pile.
#   winemac.sh CARTELLA_ARRACK CARTELLA_USCITA patch...      una winemac-0.so senza patch nostre, poi una dopo ogni patch in più: winemac-48.so, …
set -euo pipefail
arrack=$(cd "$1" && pwd); mkdir -p "$2"; uscita=$(cd "$2" && pwd); shift 2; p=(); for f in "$@"; do p+=("$(cd "$(dirname "$f")" && pwd)/$(basename "$f")"); done
W="$arrack/deps-winemac"; mkdir -p "$W/mingw" "$W/build"; cd "$W"; f=wine-11.23.tar.xz
curl -fsSL --retry 3 -o $f https://dl.winehq.org/wine/source/11.x/$f
echo "b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f  $f" | shasum -a 256 -c -
tar xf "$arrack"/downloads/llvm-mingw-*.tar.xz -C mingw --strip-components=1 & a=$!; tar xf $f; wait $a
for f in "$arrack"/patches/wine-11.23-{darwin-msync,display-lock}.patch; do echo "$(basename "$f")"; patch -s -d wine-11.23 -p1 --forward < "$f"; done
export PATH="$(brew --prefix bison)/bin:$PATH:$W/mingw/bin"; cd build
../wine-11.23/configure --enable-archs=i386,x86_64 --host=x86_64-apple-darwin --disable-tests --without-x --without-gstreamer --without-gnutls \
    --without-sdl --without-freetype --without-krb5 --without-gssapi CC='/usr/bin/clang -arch x86_64 -mmacosx-version-min=15.0' \
    CXX='/usr/bin/clang++ -arch x86_64 -mmacosx-version-min=15.0' > configure.log 2>&1 || { tail -40 configure.log; exit 1; }
o=$(ls "$arrack"/engine/wine/*/Contents/Resources/wine/lib/wine/x86_64-unix/winemac.so)
for f in "" ${p[@]+"${p[@]}"}; do
    n=0; [ -z "$f" ] || { n=$(basename "$f" | cut -d- -f1); echo "== $(basename "$f")"; patch -s -d ../wine-11.23 -p1 --forward < "$f"; }
    make -j"$(sysctl -n hw.ncpu)" dlls/winemac.drv/winemac.so > make.log 2>&1 || { grep -nE 'error|Error' make.log | head -30; tail -20 make.log; exit 1; }
    grep -E 'winemac.*warning' make.log | head || true
    u="$uscita/winemac-$n.so"; cp dlls/winemac.drv/winemac.so "$u"; codesign -s - -f "$u"; chmod 755 "$u"
    diff <(otool -L "$o" | tail -n +2 | awk '{print $1}' | sort) <(otool -L "$u" | tail -n +2 | awk '{print $1}' | sort) && echo "$n: stesse librerie dell'originale" || true
    m=$(comm -23 <(nm -gU "$o" | awk '{print $NF}' | sort) <(nm -gU "$u" | awk '{print $NF}' | sort)); [ -z "$m" ] || { echo "$n: mancano $m"; exit 1; }
done
