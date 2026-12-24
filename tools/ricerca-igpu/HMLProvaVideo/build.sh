#!/bin/sh
# Compila con clang e lld su Linux, firmati ad hoc, come HMLMetalAdattatore (x86_64, macOS 13+):
#   HMLProvaVideo        il programma di prova; i framework video (CoreFoundation, CoreMedia, CoreVideo, VideoToolbox,
#                        IOKit) li prende con dlopen/dlsym, quindi si collega solo a libSystem;
#   HMLVideoSonda.dylib  la sonda (os_log, dlopen, IOKit, sysctl), da caricare con DYLD_INSERT_LIBRARIES;
#   HMLLanciatoreVideo   il lanciatore dei servizi XPC dei video (servizi=si), con la sonda dentro.
# Le librerie di sistema sono descrizioni testuali (stub/*.tbd) con i soli simboli usati: nessun file Apple.
# dati.h (i fotogrammi di prova) lo scrive genera-dati.py.
# Uso: build.sh [CARTELLA_DI_USCITA]
set -eu
cd "$(dirname "$0")"
out=${1:-.}
mkdir -p "$out"
LLD=$(command -v ld64.lld || command -v lld)
case "$LLD" in *ld64.lld) FL= ;; *) FL="-flavor darwin" ;; esac
CC="clang -target x86_64-apple-macos13 -O2 -fno-stack-protector -ffreestanding -Wall"
$CC -c provavideo.c -o "$out/provavideo.o"
"$LLD" $FL -arch x86_64 -execute -e _main -platform_version macos 13.0 13.0 -adhoc_codesign \
	-o "$out/HMLProvaVideo" "$out/provavideo.o" stub/libSystem.B.tbd
$CC -fPIC -c sonda.c -o "$out/sonda.o"
"$LLD" $FL -arch x86_64 -dylib -platform_version macos 13.0 13.0 -adhoc_codesign \
	-install_name /usr/local/hml-video/HMLVideoSonda.dylib \
	-o "$out/HMLVideoSonda.dylib" "$out/sonda.o" stub/libSystem.B.tbd stub/IOKit.tbd stub/CoreFoundation.tbd
$CC -c lanciatore.c -o "$out/lanciatore.o"
"$LLD" $FL -arch x86_64 -execute -e _main -platform_version macos 13.0 13.0 -adhoc_codesign \
	-o "$out/HMLLanciatoreVideo" "$out/lanciatore.o" stub/libSystem.B.tbd
rm -f "$out/provavideo.o" "$out/sonda.o" "$out/lanciatore.o"
echo "HMLProvaVideo: $(wc -c <"$out/HMLProvaVideo") byte; HMLVideoSonda.dylib: $(wc -c <"$out/HMLVideoSonda.dylib") byte;" \
	"HMLLanciatoreVideo: $(wc -c <"$out/HMLLanciatoreVideo") byte"
