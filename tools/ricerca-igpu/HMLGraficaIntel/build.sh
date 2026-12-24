#!/bin/bash
# HMLGraficaIntel.kext (x86_64) con le intestazioni di Kernel.framework dell'SDK; su Linux si lancia attraverso
# tools/m27/kext/portable/build.sh di Anathema (clang di LLVM e anathema-kextld)
set -e
cd "$(dirname "$0")"
SDK=$(xcrun --sdk macosx --show-sdk-path); H=$SDK/System/Library/Frameworks/Kernel.framework/Headers
F="-arch x86_64 -mkernel -fno-builtin -nostdinc -I$H -DKERNEL -DKERNEL_PRIVATE -DAPPLE -DNeXT -mmacosx-version-min=12.0 -O2 -Wall -Wno-deprecated-declarations"
clang++ $F -fapple-kext -std=gnu++17 -fno-rtti -fno-exceptions -c HMLGraficaIntel.cpp -o m.o
clang++ $F -fapple-kext -std=gnu++17 -fno-rtti -fno-exceptions -c piani.cpp -o p.o
clang $F -c info.c -o i.o
clang $F -c kmod_glue.c -o k.o
clang++ -arch x86_64 -mmacosx-version-min=12.0 -nostdlib -Xlinker -kext -Xlinker -export_dynamic m.o p.o i.o k.o -o HMLGraficaIntel
rm -rf HMLGraficaIntel.kext && mkdir -p HMLGraficaIntel.kext/Contents/MacOS
cp Info.plist HMLGraficaIntel.kext/Contents/ && cp HMLGraficaIntel HMLGraficaIntel.kext/Contents/MacOS/
