#!/bin/bash
# Su un Mac: costruisci.sh CARTELLA_ARRACK USCITA. Le prove a 64 e 32 bit, due MSI e i pezzi DirectX originali di Wine (wined3d).
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); A=$(cd "$1" && pwd); mkdir -p "$2"; U=$(cd "$2" && pwd); T=$(mktemp -d)
mkdir -p "$T/mingw"; tar xf "$A"/downloads/llvm-mingw-*.tar.xz -C "$T/mingw" --strip-components=1
L="-lole32 -loleaut32 -luuid -lruntimeobject -ltaskschd -lwbemuuid -lcrypt32 -lbcrypt -lncrypt -ladvapi32 -lwintrust -lwinhttp -lws2_32 -ld3d11 -ldxgi -ld2d1 -ldwrite -lwindowscodecs -ldwmapi -lwinspool -limm32 -lshell32 -luser32 -lgdi32"
p=()
for x in "x86_64 64" "i686 32"; do set -- $x
  "$T/mingw/bin/$1-w64-mingw32-clang++" -std=c++17 -O1 -fno-exceptions -fno-rtti -static -Wno-everything -ferror-limit=60 -o "$U/prova$2.exe" "$Q/prova.cpp" $L & p+=($!); done
r=0; for i in "${p[@]}"; do wait $i || r=1; done; [ $r = 0 ]
cd "$T"; echo "prova HackMate" > leggi.txt
wixl -a x64 -D Win64=yes -D Cartella=ProgramFiles64Folder -D Codice=6E1A2B30-0001-4C5D-9E8F-101112131415 -D Componente=6E1A2B30-0002-4C5D-9E8F-101112131415 -o "$U/prova64.msi" "$Q/prova.wxs"
wixl -a x86 -D Win64=no -D Cartella=ProgramFilesFolder -D Codice=6E1A2B30-0003-4C5D-9E8F-101112131415 -D Componente=6E1A2B30-0004-4C5D-9E8F-101112131415 -o "$U/prova32.msi" "$Q/prova.wxs"
mkdir w; tar xf "$A"/downloads/wine-devel-*.tar.xz -C w
for a in x86_64 i386; do d=$(find w -type d -path "*lib/wine/$a-windows" | head -1); mkdir -p "$U/wined3d/$a-windows"; for f in d3d11 dxgi d3d10core; do cp "$d/$f.dll" "$U/wined3d/$a-windows/"; done; done
cp "$Q/prove.sh" "$U/"; find "$U" -type f | xargs ls -l | awk '{print $5,$9}'
