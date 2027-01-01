#!/bin/sh
# Compila con clang e lld su Linux, firmati ad hoc, come HMLMetalAdattatore e HMLProvaVideo (x86_64, macOS 13+):
#   HMLProvaGL         il programma di prova; OpenGL, CoreFoundation, CoreGraphics e IOKit li prende con dlopen/dlsym,
#                      quindi si collega solo a libSystem;
#   HMLGLSonda.dylib   la sonda (os_log, dlopen, IOKit, sysctl), da caricare con DYLD_INSERT_LIBRARIES.
# Le librerie di sistema sono descrizioni testuali (stub/*.tbd) con i soli simboli usati: nessun file Apple.
# Uso: build.sh [CARTELLA_DI_USCITA]
set -eu
cd "$(dirname "$0")"
out=${1:-.}
mkdir -p "$out"
LLD=$(command -v ld64.lld || command -v lld)
case "$LLD" in *ld64.lld) FL= ;; *) FL="-flavor darwin" ;; esac
CC="clang -target x86_64-apple-macos13 -O2 -fno-stack-protector -ffreestanding -fno-builtin -Wall"
$CC -c provagl.c -o "$out/provagl.o"
"$LLD" $FL -arch x86_64 -execute -e _main -platform_version macos 13.0 13.0 -adhoc_codesign \
	-o "$out/HMLProvaGL" "$out/provagl.o" stub/libSystem.B.tbd
$CC -fPIC -c sonda.c -o "$out/sonda.o"
"$LLD" $FL -arch x86_64 -dylib -platform_version macos 13.0 13.0 -adhoc_codesign \
	-install_name /usr/local/hml-gl/HMLGLSonda.dylib \
	-o "$out/HMLGLSonda.dylib" "$out/sonda.o" stub/libSystem.B.tbd stub/IOKit.tbd stub/CoreFoundation.tbd
rm -f "$out/provagl.o" "$out/sonda.o"
echo "HMLProvaGL: $(wc -c <"$out/HMLProvaGL") byte; HMLGLSonda.dylib: $(wc -c <"$out/HMLGLSonda.dylib") byte"
