#!/bin/sh
# Compila HMLProvaPolaris con clang e lld su Linux (x86_64, macOS 13+), firmato ad hoc, come HMLProvaGL: i framework
# (CoreFoundation, IOKit, Metal, OpenGL, VideoToolbox, libobjc) li prende con dlopen/dlsym, quindi si collega solo a
# libSystem, descritta da stub/libSystem.B.tbd con i soli simboli usati: nessun file Apple.
# Uso: build.sh [CARTELLA_DI_USCITA]
set -eu
cd "$(dirname "$0")"
out=${1:-.}
mkdir -p "$out"
LLD=$(command -v ld64.lld || command -v lld)
case "$LLD" in *ld64.lld) FL= ;; *) FL="-flavor darwin" ;; esac
CC="clang -target x86_64-apple-macos13 -O2 -fno-stack-protector -ffreestanding -fno-builtin -Wall"
$CC -c provapolaris.c -o "$out/provapolaris.o"
"$LLD" $FL -arch x86_64 -execute -e _main -platform_version macos 13.0 13.0 -adhoc_codesign \
	-o "$out/HMLProvaPolaris" "$out/provapolaris.o" stub/libSystem.B.tbd
rm -f "$out/provapolaris.o"
echo "HMLProvaPolaris: $(wc -c <"$out/HMLProvaPolaris") byte"
