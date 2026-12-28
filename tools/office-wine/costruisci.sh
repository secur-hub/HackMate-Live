#!/bin/bash
# Su un Mac: costruisci.sh CARTELLA_ARRACK USCITA. Le prove a 64 e 32 bit e i pezzi DirectX originali di Wine (wined3d).
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); A=$(cd "$1" && pwd); mkdir -p "$2"; U=$(cd "$2" && pwd); T=$(mktemp -d)
mkdir -p "$T/mingw"; tar xf "$A"/downloads/llvm-mingw-*.tar.xz -C "$T/mingw" --strip-components=1
L="-lole32 -loleaut32 -luuid -lruntimeobject -ltaskschd -lwbemuuid -lcrypt32 -lbcrypt -lncrypt -ladvapi32 -lwintrust -lwinhttp -lws2_32 -ld3d11 -ldxgi -ld2d1 -ldwrite -lwindowscodecs -ldwmapi -lwinspool -limm32 -lshell32 -luser32 -lgdi32 -lopengl32"
p=()
for x in "x86_64 64" "i686 32"; do set -- $x
  "$T/mingw/bin/$1-w64-mingw32-clang++" -std=c++17 -O1 -fno-exceptions -fno-rtti -static -Wno-everything -ferror-limit=60 -o "$U/prova$2.exe" "$Q/prova.cpp" $L & p+=($!)
  "$T/mingw/bin/$1-w64-mingw32-clang++" -std=c++17 -O1 -shared -static -fno-exceptions -Wno-everything -Wl,--kill-at -o "$U/gancio$2.dll" "$Q/gancio.cpp"; done
r=0; for i in "${p[@]}"; do wait $i || r=1; done; [ $r = 0 ]
cd "$T"; mkdir w; tar xf "$A"/downloads/wine-devel-*.tar.xz -C w
for a in x86_64 i386; do d=$(find w -type d -path "*lib/wine/$a-windows" | head -1); mkdir -p "$U/wined3d/$a-windows"; for f in d3d11 dxgi d3d10core; do cp "$d/$f.dll" "$U/wined3d/$a-windows/"; done; done
clang -arch x86_64 -mmacosx-version-min=15.0 -O1 -fobjc-arc -framework Cocoa -o "$U/appunti" "$Q/appunti.m"
cp "$Q/prove.sh" "$U/"; find "$U" -type f | xargs ls -l | awk '{print $5,$9}'
