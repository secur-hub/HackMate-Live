#!/bin/bash
# Su Linux: la kernelbase.dll del motore dell'app, più steamwebhelper-prova.patch. Solo per le prove.   kernelbase.sh MOTORE_UNITO USCITA
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); M=$(cd "$1" && pwd); mkdir -p "$2"; U=$(cd "$2" && pwd); cd "$(mktemp -d)"
curl -fsSL --retry 4 -O https://dl.winehq.org/wine/source/11.x/wine-11.23.tar.xz; echo "b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f  wine-11.23.tar.xz" | sha256sum -c -; tar xf wine-11.23.tar.xz
for p in "$M"/patches/*.patch "$Q/steamwebhelper-prova.patch"; do patch -s -d wine-11.23 -p1 --forward < "$p" || { echo "::error::$(basename "$p") non si applica"; exit 1; }; done
mkdir b; cd b; ../wine-11.23/configure --enable-archs=i386,x86_64 --disable-tests --without-x --without-freetype --without-gstreamer --without-gnutls --without-sdl CROSSCFLAGS=-O2 > configure.log 2>&1 || { tail -30 configure.log; exit 1; }
F=(); for c in x86_64 i386; do F+=("dlls/kernelbase/$c-windows/kernelbase.dll"); done; make -j"$(nproc)" "${F[@]}" > make.log 2>&1 || { tail -30 make.log; exit 1; }
nomi() { x86_64-w64-mingw32-objdump -p "$1" | awk '/Ordinal\/Name Pointer/{s = 1; next} s && NF >= 2 {print $NF} s && !NF {exit}' | sort -u; }
for c in x86_64 i386; do cp "dlls/kernelbase/$c-windows/kernelbase.dll" "$U/$c.dll"; x86_64-w64-mingw32-strip -g "$U/$c.dll"; n=$(nomi "$U/$c.dll" | wc -l)
  x=$(comm -23 <(nomi "$M/motore/lib/wine/$c-windows/kernelbase.dll") <(nomi "$U/$c.dll") | wc -l); echo "$c: $n funzioni, mancano $x"; [ "$x" = 0 ] && [ "$n" -gt 1000 ]
  [ "$(dd if="$U/$c.dll" bs=1 skip=64 count=16 2>/dev/null)" = 'Wine builtin DLL' ]; done
