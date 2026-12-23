#!/bin/sh
# Compila HMLProvaVideo (x86_64, macOS 13+) con clang e lld su Linux, firmato ad hoc, come HMLMetalAdattatore.
# I framework video (CoreFoundation, CoreMedia, CoreVideo, VideoToolbox, IOKit) si prendono con dlopen/dlsym: basta
# una descrizione testuale di libSystem (stub/libSystem.B.tbd) con i soli simboli usati, nessun file Apple.
# dati.h (i fotogrammi di prova) lo scrive genera-dati.py.
# Uso: build.sh [CARTELLA_DI_USCITA]
set -eu
cd "$(dirname "$0")"
out=${1:-.}
mkdir -p "$out"
LLD=$(command -v ld64.lld || command -v lld)
clang -target x86_64-apple-macos13 -O2 -fno-stack-protector -ffreestanding -Wall -c provavideo.c -o "$out/provavideo.o"
case "$LLD" in *ld64.lld) FL= ;; *) FL="-flavor darwin" ;; esac
"$LLD" $FL -arch x86_64 -execute -e _main -platform_version macos 13.0 13.0 -adhoc_codesign \
	-o "$out/HMLProvaVideo" "$out/provavideo.o" stub/libSystem.B.tbd
rm -f "$out/provavideo.o"
echo "HMLProvaVideo: $(wc -c <"$out/HMLProvaVideo") byte"
