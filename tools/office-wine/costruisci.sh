#!/bin/bash
# costruisci.sh LLVM_MINGW USCITA: le prove Windows a 64 e 32 bit. Il resto (MSI, wined3d, appunti) lo mette il workflow.
# appunti, su un Mac: clang -arch x86_64 -mmacosx-version-min=15.0 -O1 -fobjc-arc -framework Cocoa -o appunti appunti.m
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); M=$(cd "$1" && pwd)/bin; U=$(cd "$2" && pwd)
L="-lole32 -loleaut32 -luuid -lruntimeobject -ltaskschd -lwbemuuid -lcrypt32 -lbcrypt -lncrypt -ladvapi32 -lwintrust -lwinhttp -lws2_32 -ld3d11 -ldxgi -ld2d1 -ldwrite -lwindowscodecs -ldwmapi -lwinspool -limm32 -lshell32 -luser32 -lgdi32 -lopengl32"
O="-std=c++17 -O1 -fno-exceptions -static -Wno-everything -ferror-limit=60"
r=0; for x in "x86_64 64" "i686 32"; do set -- $x
  "$M/$1-w64-mingw32-clang++" $O -fno-rtti -o "$U/prova$2.exe" "$Q/prova.cpp" $L || r=1
  "$M/$1-w64-mingw32-clang++" $O -shared -Wl,--kill-at -o "$U/gancio$2.dll" "$Q/gancio.cpp" || r=1; done
cp "$Q/prove.sh" "$U/"; exit $r
