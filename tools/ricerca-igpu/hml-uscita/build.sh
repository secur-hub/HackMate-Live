#!/bin/sh
# Compila hml-uscita (x86_64, macOS 13+) con clang e lld su Linux, firmato ad hoc. Uso: build.sh [CARTELLA_DI_USCITA]
set -eu
cd "$(dirname "$0")"
out=${1:-.}
mkdir -p "$out"
clang -target x86_64-apple-macos13 -O2 -fno-stack-protector -ffreestanding -fno-builtin -Wall -c hml-uscita.c -o "$out/hml-uscita.o"
lld -flavor darwin -arch x86_64 -execute -e _main -platform_version macos 13.0 13.0 -adhoc_codesign \
	-o "$out/hml-uscita" "$out/hml-uscita.o" stub/libSystem.B.tbd stub/CoreAudio.tbd stub/CoreFoundation.tbd
rm -f "$out/hml-uscita.o"
echo "hml-uscita: $(wc -c <"$out/hml-uscita") byte"
