#!/bin/bash
# Compila le librerie di Wine 11.23 cambiate dalle correzioni per Office, a 64 e 32 bit, con gli stessi attrezzi
# del Wine di Gcenx, e controlla che offrano tutte le funzioni dell'originale. Il resto di Wine non cambia.
#   compila.sh CARTELLA_ARRACK USCITA      (Mac Intel; prima serve bin/fetch-components)
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd); arrack=$(cd "$1" && pwd); mkdir -p "$2"; uscita=$(cd "$2" && pwd)
W="$arrack/deps-office"; mkdir -p "$W/mingw" "$W/originale"; cd "$W"
f=wine-11.23.tar.xz
[ -f $f ] || { curl -fsSL --retry 3 -o $f.part https://dl.winehq.org/wine/source/11.x/$f; mv $f.part $f; }
echo "b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f  $f" | shasum -a 256 -c -
tar xf "$arrack"/downloads/llvm-mingw-*.tar.xz -C mingw --strip-components=1 & a=$!
tar xf "$arrack"/downloads/wine-devel-*.tar.xz -C originale & b=$!
tar xf $f & c=$!
wait $a; wait $b; wait $c
O="$W/originale/Wine Devel.app/Contents/Resources/wine"

echo "== correzioni"
for p in "$arrack"/patches/wine-11.23-{darwin-msync,display-lock}.patch "$qui"/patches/*.patch; do echo "$(basename "$p")"; patch -s -d wine-11.23 -p1 --forward < "$p"; done

LIB="d2d1 user32 combase kernel32 sppc kernelbase crypt32 ieframe wininet winhttp virtdisk dxgi appxdeploymentclient uiautomationcore colorcnv evr mf msi ole32 webservices mfsensorgroup wintrust twinapi.appcore wined3d kerberos taskschd schedsvc ncrypt ntdll d3d11 msvcrt ucrtbase xmllite msxml3 dnsapi"
PATH="$(brew --prefix bison)/bin:$PATH:$W/mingw/bin"; export PATH
mkdir -p build; cd build
CROSSCFLAGS='-O2' ../wine-11.23/configure --enable-archs=i386,x86_64 --host=x86_64-apple-darwin --disable-tests --without-x \
    --without-gstreamer --without-gnutls --without-sdl --without-freetype --without-krb5 --without-gssapi --enable-kerberos \
    CC='/usr/bin/clang -arch x86_64 -mmacosx-version-min=15.0' CXX='/usr/bin/clang++ -arch x86_64 -mmacosx-version-min=15.0' \
    > configure.log 2>&1 || { tail -40 configure.log; exit 1; }
LIB="$LIB services.exe wineboot.exe"     # i programmi di Wine esistono solo a 64 bit
arch() { case $1 in *.exe) echo x86_64;; *) echo x86_64 i386;; esac; }
dove() { case $1 in *.exe) echo "programs/${1%.exe}/$2-windows/$1";; *) echo "dlls/$1/$2-windows/$1.dll";; esac; }
b=(); for l in $LIB; do for c in $(arch $l); do b+=("$(dove $l $c)"); done; done
make -k -j"$(sysctl -n hw.ncpu)" "${b[@]}" > make.log 2>&1 || { grep -E '(error|Error [0-9]+)( |:|$)' make.log | grep -v -- ' -c -o ' | head -80; tail -20 make.log; exit 1; }
grep -E 'warning:' make.log | sort | uniq -c | sort -rn | head -20 || true

echo "== confronto con l'originale: funzioni offerte"
nomi() { "$W/mingw/bin/llvm-readobj" --coff-exports "$1" | awk '/^ *Name:/{print $2}' | sort -u; }
male=0
for l in $LIB; do for c in $(arch $l); do
    mkdir -p "$uscita/lib/wine/$c-windows"; f=$(dove $l $c); n="$uscita/lib/wine/$c-windows/${f##*/}"; v="$O/lib/wine/$c-windows/${f##*/}"
    cp "$f" "$n"
    head -c 200 "$n" | grep -qa 'Wine builtin DLL' || { echo "manca la firma di Wine in $n"; male=1; }
    nomi "$n" > "$W/n.txt"
    if [ -f "$v" ]; then nomi "$v" > "$W/v.txt"; else : > "$W/v.txt"; [ $l = mfsensorgroup ] || [ $l = kerberos ] || { echo "nell'originale non c'è $l"; male=1; }; fi
    m=$(comm -23 "$W/v.txt" "$W/n.txt" | tr '\n' ' '); g=$(comm -13 "$W/v.txt" "$W/n.txt" | tr '\n' ' ')
    printf '%-7s %-22s %5s funzioni, mancano: %s, nuove: %s\n' $c $l "$(wc -l < "$W/n.txt" | tr -d ' ')" "${m:-nessuna}" "$(echo "${g:-nessuna}" | cut -c1-120)"
    [ -z "$m" ] || male=1
done; done
[ $male = 0 ]
# d3d11, dxgi e wined3d servono solo con il Direct3D di Wine: DXMT porta le sue. Stanno a parte.
for c in x86_64 i386; do mkdir -p "$uscita/wined3d/lib/wine/$c-windows"; mv "$uscita/lib/wine/$c-windows/"{d3d11,dxgi,wined3d}.dll "$uscita/wined3d/lib/wine/$c-windows/"; done
echo "== fatto"; du -sh "$uscita"
