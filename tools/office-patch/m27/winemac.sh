#!/bin/bash
# Compila winemac.so di Wine 11.23 con le correzioni date, senza togliere i nomi delle funzioni: servono per leggere le pile.
#   winemac.sh CARTELLA_ARRACK USCITA patch...
set -euo pipefail
arrack=$(cd "$1" && pwd); uscita=$2; shift 2; p=(); for f in "$@"; do p+=("$(cd "$(dirname "$f")" && pwd)/$(basename "$f")"); done
W="$arrack/deps-winemac"; mkdir -p "$W/mingw" "$W/build"; cd "$W"; f=wine-11.23.tar.xz
curl -fsSL --retry 3 -o $f https://dl.winehq.org/wine/source/11.x/$f
echo "b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f  $f" | shasum -a 256 -c -
tar xf "$arrack"/downloads/llvm-mingw-*.tar.xz -C mingw --strip-components=1 & a=$!; tar xf $f; wait $a
for f in "$arrack"/patches/wine-11.23-{darwin-msync,display-lock}.patch ${p[@]+"${p[@]}"}; do echo "$(basename "$f")"; patch -s -d wine-11.23 -p1 --forward < "$f"; done
export PATH="$(brew --prefix bison)/bin:$PATH:$W/mingw/bin"; cd build
../wine-11.23/configure --enable-archs=i386,x86_64 --host=x86_64-apple-darwin --disable-tests --without-x --without-gstreamer --without-gnutls \
    --without-sdl --without-freetype --without-krb5 --without-gssapi CC='/usr/bin/clang -arch x86_64 -mmacosx-version-min=15.0' \
    CXX='/usr/bin/clang++ -arch x86_64 -mmacosx-version-min=15.0' > configure.log 2>&1 || { tail -40 configure.log; exit 1; }
make -j"$(sysctl -n hw.ncpu)" dlls/winemac.drv/winemac.so > make.log 2>&1 || { grep -nE 'error|Error' make.log | head -30; tail -20 make.log; exit 1; }
grep -E 'cocoa_(event|opengl).*warning' make.log | head || true
cp dlls/winemac.drv/winemac.so "$uscita.nuovo"; codesign -s - -f "$uscita.nuovo"
o=$(ls "$arrack"/engine/wine/*/Contents/Resources/wine/lib/wine/x86_64-unix/winemac.so)
echo "== librerie: originale e nostra"; diff <(otool -L "$o" | tail -n +2 | awk '{print $1}' | sort) <(otool -L "$uscita.nuovo" | tail -n +2 | awk '{print $1}' | sort) && echo "le stesse" || true
m=$(comm -23 <(nm -gU "$o" | awk '{print $NF}' | sort) <(nm -gU "$uscita.nuovo" | awk '{print $NF}' | sort)); [ -z "$m" ] || { echo "mancano: $m"; exit 1; }
chmod 755 "$uscita.nuovo"; mv -f "$uscita.nuovo" "$uscita"
