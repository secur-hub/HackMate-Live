#!/bin/bash
# Su Linux compila la sola d2d1.dll con le correzioni per Office (ramo prova/office-patch) e, in più, la 59 provata qui. Stessa ricetta di a628.
#   d2d1.sh CARTELLA_DI_USCITA      in CARTELLA_DI_USCITA-misura la stessa libreria che scrive anche le misure delle forme: serve solo alla prova
#   con CONFRONTO=si invece due librerie che registrano le forme: -adesso, quella del motore 52528201098, e -nuova, con 58, 59 e 60
set -euo pipefail
U=$1 Q=$(cd "$(dirname "$0")" && pwd); mkdir -p "$U" d2d1-lavoro; U=$(cd "$U" && pwd); cd d2d1-lavoro
sudo apt-get update -qq; sudo apt-get install -qy flex bison > /dev/null
m=llvm-mingw-20261215-ucrt-ubuntu-22.04-x86_64.tar.xz; w=wine-11.23.tar.xz
curl -fsSLO --retry 3 https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/$m; curl -fsSLO --retry 3 https://dl.winehq.org/wine/source/11.x/$w
printf '%s  %s\n' 7f4e94c4c3a22644d55d161c15c3c0cb4aae2373a83af87e460bb8c0af7058be $m b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f $w | sha256sum -c -
mkdir mingw; tar xf $m -C mingw --strip-components=1; export PATH="$PWD/mingw/bin:$PATH"; Z=$PWD
for i in 1 2 3 4; do git clone -q https://github.com/idiazraz/arrack && break; sleep 20; done; git -C arrack checkout -q cdfc9b1
git clone -q --depth 1 -b prova/office-patch "https://github.com/$GITHUB_REPOSITORY" ramo || true
prepara() { # nome commit_delle_patch [59]: i sorgenti in $Z/nome/wine-11.23, pronti da compilare
  local p; mkdir "$Z/$1"; tar xf $w -C "$Z/$1"; git -C ramo fetch -q --depth 1 origin "$2"; git -C ramo checkout -q -f "$2"; cp -R ramo/tools/office-patch/patches "$Z/$1/patch"
  [ -z "${3:-}" ] || cp "$Q/59-d2d1-curve-coincidenti.patch" "$Z/$1/patch/"
  for p in arrack/patches/wine-11.23-{darwin-msync,display-lock}.patch $(ls "$Z/$1"/patch/*.patch | sort); do
    patch -s -d "$Z/$1/wine-11.23" -p1 --forward < "$p" > p.log 2>&1 || { echo "non si applica: $(basename "$p")"; head -5 p.log; case $p in *d2d1*) exit 1;; esac; }; done
  echo "$1: $(ls "$Z/$1/patch" | grep d2d1 | cut -d- -f1 | tr '\n' ' ')"; }
compila() { # nome uscita
  local a; mkdir -p "$Z/$1/build"; cd "$Z/$1/build"; [ -f Makefile ] || CROSSCFLAGS=-O2 ../wine-11.23/configure --enable-archs=i386,x86_64 --disable-tests --without-x --without-gstreamer --without-gnutls --without-sdl \
    --without-freetype --without-krb5 --without-gssapi > configure.log 2>&1 || { tail -30 configure.log; exit 1; }
  make -k -j"$(nproc)" dlls/d2d1/{x86_64,i386}-windows/d2d1.dll > make.log 2>&1 || { grep -E 'error|Error [0-9]' make.log | grep -v -- ' -c -o ' | head -40; exit 1; }
  grep 'warning:' make.log | sort | uniq -c | head || true
  for a in x86_64 i386; do mkdir -p "$2/$a-windows"; cp dlls/d2d1/$a-windows/d2d1.dll "$2/$a-windows/"; done; (cd "$2"; sha256sum */d2d1.dll); cd "$Z"; }
misura() { patch -s -d "$Z/$1/wine-11.23" -p1 < "$Q/$2"; }
prepara nuova "$PATCH_DA" 59
if [ -n "${CONFRONTO:-}" ]; then   # la stessa registrazione, che non cambia il calcolo, nelle due librerie
  prepara adesso 63e8a76f3d841cb6283a5bb3acc33a7bc9195333
  for i in nuova adesso; do misura $i registra-forme.patch; compila $i "$U-$i"; done; cp -R "$U-nuova/." "$U/"
else compila nuova "$U"; [ -n "${FINALE:-}" ] || { misura nuova misura-forme.patch; compila nuova "$U-misura"; }; fi   # nel giro finale nessuna misura dentro la libreria
