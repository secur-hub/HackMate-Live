#!/bin/sh
# Compila HMLMetalAdattatore.dylib (x86_64, macOS 13+) con clang e lld su Linux, firmato ad hoc, e
# HMLLanciatoreCompilatore (il lanciatore di MTLCompilerService per metal=si-servizio, vedi lanciatore.c).
# Uso: build.sh [CARTELLA_DI_USCITA]
set -eu
cd "$(dirname "$0")"
out=${1:-.}
mkdir -p "$out"
# HML_F41C=1: i ripieghi F41c (f41c.c) accesi di base (solo per le prove); altrimenti servono HMLMetalAdattatoreF41c=1
# HML_F41C_NO=sel,sel: le domande di capacità a cui rispondere NO se manca HMLMetalAdattatoreF41cNo (solo per le prove)
case ${HML_F41C_NO:-} in *[!A-Za-z0-9:,]*) echo "HML_F41C_NO non valido"; exit 1 ;; esac
clang -target x86_64-apple-macos13 -O2 -fPIC -fno-stack-protector -ffreestanding -fblocks $([ "${HML_F41C:-0}" = 1 ] && echo -DHML_F41C) \
	${HML_F41C_NO:+"-DHML_F41C_NO=\"$HML_F41C_NO\""} \
	-c adattatore.c -o "$out/adattatore.o"
# schermo.c: la diagnosi HML_SCHERMO=1 (acceleratore dello schermo e compositore), un file a parte
clang -target x86_64-apple-macos13 -O2 -fPIC -fno-stack-protector -ffreestanding -fno-builtin -Wall -c schermo.c -o "$out/schermo.o"
# Si collega a libSystem e libobjc tramite due descrizioni testuali (stub/*.tbd) con i soli simboli usati: nessun
# file Apple serve per costruirlo.
lld -flavor darwin -arch x86_64 -dylib -platform_version macos 13.0 13.0 \
	-install_name /usr/lib/HMLMetalAdattatore.dylib -adhoc_codesign \
	-o "$out/HMLMetalAdattatore.dylib" "$out/adattatore.o" "$out/schermo.o" stub/libSystem.B.tbd stub/libobjc.A.tbd stub/IOKit.tbd stub/CoreFoundation.tbd
rm -f "$out/adattatore.o" "$out/schermo.o"
echo "HMLMetalAdattatore.dylib: $(wc -c <"$out/HMLMetalAdattatore.dylib") byte"
clang -target x86_64-apple-macos13 -O2 -fno-stack-protector -ffreestanding -c lanciatore.c -o "$out/lanciatore.o"
lld -flavor darwin -arch x86_64 -execute -e _main -platform_version macos 13.0 13.0 -adhoc_codesign \
	-o "$out/HMLLanciatoreCompilatore" "$out/lanciatore.o" stub/libSystem.B.tbd
rm -f "$out/lanciatore.o"
echo "HMLLanciatoreCompilatore: $(wc -c <"$out/HMLLanciatoreCompilatore") byte"
