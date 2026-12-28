#!/bin/bash
# Su Linux: compila i moduli «Windows» di Wine 11.23 elencati in moduli.txt, con la serie di tools/office-patch
# (ramo prova/office-patch, cartella passata) e poi le nostre in patches/, più l'elenco delle finestre.
#   compila.sh SERIE USCITA
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); S=$(cd "$1" && pwd); mkdir -p "$2"; U=$(cd "$2" && pwd); L=$(mktemp -d)
x86_64-w64-mingw32-gcc -O2 -o "$U/finestre.exe" "$Q/finestre.c" -luser32
cd "$L"; curl -fsSL --retry 3 -o w.tar.xz https://dl.winehq.org/wine/source/11.x/wine-11.23.tar.xz
echo "b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f  w.tar.xz" | sha256sum -c -; tar xf w.tar.xz
# La 57 prende il posto della 13 della serie
for f in "$S"/*.patch "$Q"/patches/*.patch; do case $(basename "$f") in 13-*) continue;; esac; patch -s -d wine-11.23 -p1 < "$f" || { echo "non si applica: $(basename "$f")"; exit 1; }; done
mkdir c; cd c
../wine-11.23/configure --enable-archs=i386,x86_64 --disable-tests --without-x --without-freetype --without-gnutls \
  CROSSCFLAGS=-O2 CFLAGS=-O1 > conf.log 2>&1 || { tail -20 conf.log; exit 1; }
tutti() { for m in $(cat "$Q/moduli.txt"); do case $m in *.exe) echo "x86_64 programs/${m%.exe}/x86_64-windows/$m";; *) for a in i386 x86_64; do echo "$a dlls/$m/$a-windows/$m.dll"; done;; esac; done; }
make -k -j"$(nproc)" $(tutti | cut -d' ' -f2) > make.log 2>&1 || { grep -n -E 'error:|undefined|No rule' make.log | head -40; exit 1; }
tutti | while read -r a f; do mkdir -p "$U/$a-windows"; cp "$f" "$U/$a-windows/"; done
(cd "$U" && sha256sum */*.dll */*.exe finestre.exe)
