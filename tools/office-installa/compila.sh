#!/bin/bash
# Su Linux: compila il Direct3D di Wine 11.23 (d3d11, d3d10core, dxgi, wined3d) con le correzioni del motore unito e poi le nostre
# in patches/, più l'elenco delle finestre.   compila.sh CORREZIONI_DEL_MOTORE USCITA
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); S=$(cd "$1" && pwd); mkdir -p "$2"; U=$(cd "$2" && pwd); L=$(mktemp -d); M="d3d11 d3d10core dxgi wined3d"
x86_64-w64-mingw32-gcc -O2 -Wall -o "$U/finestre.exe" "$Q/finestre.c" -luser32 -lgdi32
cd "$L"; curl -fsSL --retry 3 -o w.tar.xz https://dl.winehq.org/wine/source/11.x/wine-11.23.tar.xz
echo "b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f  w.tar.xz" | sha256sum -c -; tar xf w.tar.xz
for f in "$S"/*.patch "$Q"/patches/*.patch; do patch -s -d wine-11.23 -p1 --forward < "$f" || { echo "::error::non si applica: $(basename "$f")"; exit 1; }; done
mkdir c; cd c
../wine-11.23/configure --enable-archs=i386,x86_64 --disable-tests --without-x --without-freetype --without-gnutls \
  CROSSCFLAGS=-O2 CFLAGS=-O1 > conf.log 2>&1 || { tail -20 conf.log; exit 1; }
f=(); for m in $M; do for a in i386 x86_64; do f+=("dlls/$m/$a-windows/$m.dll"); done; done
make -k -j"$(nproc)" "${f[@]}" > make.log 2>&1 || { grep -n -E 'error:|undefined|No rule' make.log | head -40; exit 1; }
grep -E '(d3d11|dxgi|wined3d)/.*warning:' make.log | sort -u | head -20 || true
for x in "${f[@]}"; do a=$(basename "$(dirname "$x")"); mkdir -p "$U/$a"; cp "$x" "$U/$a/"; done
(cd "$U" && sha256sum */*.dll finestre.exe)
