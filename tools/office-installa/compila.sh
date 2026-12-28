#!/bin/bash
# Su Linux: compila i moduli «Windows» di Wine 11.23 toccati da patches/ (elencati in moduli.txt) e l'elenco delle finestre.
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); mkdir -p "$1"; U=$(cd "$1" && pwd); L=$(mktemp -d)
x86_64-w64-mingw32-gcc -O2 -o "$U/finestre.exe" "$Q/finestre.c" -luser32
cd "$L"; curl -fsSL --retry 3 -o w.tar.xz https://dl.winehq.org/wine/source/11.x/wine-11.23.tar.xz
echo "b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f  w.tar.xz" | sha256sum -c -; tar xf w.tar.xz
for f in "$Q"/patches/*.patch; do echo "correzione $(basename "$f")"; patch -s -d wine-11.23 -p1 < "$f"; done
mkdir c; cd c
../wine-11.23/configure --enable-archs=i386,x86_64 --disable-tests --without-x --without-freetype --without-gnutls --with-krb5 --with-gssapi \
  CROSSCFLAGS=-O2 CFLAGS=-O1 > conf.log 2>&1 || { tail -20 conf.log; exit 1; }
T=; for m in $(cat "$Q/moduli.txt"); do for a in i386 x86_64; do T="$T dlls/$m/$a-windows/$m.dll"; done; done
make -j"$(nproc)" $T > make.log 2>&1 || { grep -n -E 'error|Error|No rule' make.log | head -30; exit 1; }
for m in $(cat "$Q/moduli.txt"); do for a in i386 x86_64; do mkdir -p "$U/$a-windows"; cp "dlls/$m/$a-windows/$m.dll" "$U/$a-windows/"; done; done
(cd "$U" && sha256sum */*.dll finestre.exe)
