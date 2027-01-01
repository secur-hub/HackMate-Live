#!/bin/sh
# Compila HMLProvaTexture (x86_64, macOS 13+) con clang e lld su Linux, firmato ad hoc, come HMLProvaVideo: Metal,
# IOSurface, CoreFoundation e il runtime Objective-C li prende con dlopen/dlsym, quindi si collega solo a libSystem
# (stub/libSystem.B.tbd, i soli simboli usati: nessun file Apple). Uso: build.sh [CARTELLA_DI_USCITA]
set -eu
cd "$(dirname "$0")"
out=${1:-.}
mkdir -p "$out"
LLD=$(command -v ld64.lld || command -v lld)
case "$LLD" in *ld64.lld) FL= ;; *) FL="-flavor darwin" ;; esac
clang -target x86_64-apple-macos13 -O2 -fno-stack-protector -ffreestanding -Wall -c provatexture.c -o "$out/provatexture.o"
"$LLD" $FL -arch x86_64 -execute -e _main -platform_version macos 13.0 13.0 -adhoc_codesign \
	-o "$out/HMLProvaTexture" "$out/provatexture.o" stub/libSystem.B.tbd
rm -f "$out/provatexture.o"
echo "HMLProvaTexture: $(wc -c <"$out/HMLProvaTexture") byte"
