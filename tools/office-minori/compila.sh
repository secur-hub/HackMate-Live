#!/bin/bash
# Compila le librerie di Wine cambiate dalle patch da 60 in poi, sopra la serie per Office, a 64 e 32 bit. Linux o Mac.
#   compila.sh PATCH_ARRACK CARTELLA_MINGW LAVORO USCITA
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd); arrack=$(cd "$1" && pwd); mingw=$(cd "$2" && pwd); mkdir -p "$3" "$4"; W=$(cd "$3" && pwd); uscita=$(cd "$4" && pwd); cd "$W"
LIB="schedsvc taskschd sppc slc xmllite kernelbase wintypes user32 winhttp windowscodecs localspl winspool.drv wineps.drv dnsapi"
f=wine-11.23.tar.xz
[ -f $f ] || { curl -fsSL --retry 3 -o $f.part https://dl.winehq.org/wine/source/11.x/$f; mv $f.part $f; }
echo "b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f  $f" | shasum -a 256 -c -
tar xf $f
for p in "$arrack"/wine-11.23-{darwin-msync,display-lock}.patch "$qui"/../office-patch/patches/*.patch "$qui"/patches/*.patch; do patch -s -d wine-11.23 -p1 --forward < "$p" || { echo "non entra $(basename "$p")"; exit 1; }; done
export PATH="$mingw/bin:$PATH"; opz=()
if [ "$(uname)" = Darwin ]; then
    export PATH="$(brew --prefix bison)/bin:$PATH"; opz=(--host=x86_64-apple-darwin CC='/usr/bin/clang -arch x86_64 -mmacosx-version-min=15.0' CXX='/usr/bin/clang++ -arch x86_64 -mmacosx-version-min=15.0'); n=$(sysctl -n hw.ncpu)
else n=$(nproc); fi
mkdir -p build; cd build
CROSSCFLAGS='-O2' ../wine-11.23/configure --enable-archs=i386,x86_64 --disable-tests --without-x --without-gstreamer --without-gnutls --without-sdl --without-freetype \
    --without-krb5 --without-gssapi --enable-kerberos ${opz[@]+"${opz[@]}"} > configure.log 2>&1 || { tail -40 configure.log; exit 1; }
file() { case $1 in *.drv) echo "$1";; *) echo "$1.dll";; esac; }
b=(); for l in $LIB; do for c in x86_64 i386; do b+=("dlls/$l/$c-windows/$(file $l)"); done; done
make -k -j"$n" "${b[@]}" > make.log 2>&1 || { grep -E '(error|Error [0-9]+)( |:|$)' make.log | grep -v -- ' -c -o ' | head -80; tail -20 make.log; exit 1; }
echo "== avvisi nei file nostri"; grep -E 'warning:' make.log | grep -E 'schedsvc|taskschd|sppc|slc|scaler|registry|session|localspl|winspool|wineps|dnsapi' | sort -u | head -20 || true
for l in $LIB; do for c in x86_64 i386; do
    mkdir -p "$uscita/lib/wine/$c-windows"; d="$uscita/lib/wine/$c-windows/$(file $l)"; cp "dlls/$l/$c-windows/$(file $l)" "$d"
    head -c 200 "$d" | grep -qa 'Wine builtin DLL' || { echo "manca la firma di Wine in $d"; exit 1; }
done; done
# La stessa schedsvc senza la condizione di rete (66), per confrontarle.
patch -s -R -d ../wine-11.23 -p1 < "$qui"/patches/66-schedsvc-rete.patch
make -j"$n" dlls/schedsvc/{x86_64,i386}-windows/schedsvc.dll > make-65.log 2>&1 || { tail -30 make-65.log; exit 1; }
patch -s -d ../wine-11.23 -p1 < "$qui"/patches/66-schedsvc-rete.patch
for c in x86_64 i386; do
    mkdir -p "$uscita/senza-66/$c-windows"; cp dlls/schedsvc/$c-windows/schedsvc.dll "$uscita/senza-66/$c-windows/"
    grep -qa 'addresses, network' "$uscita/lib/wine/$c-windows/schedsvc.dll" && ! grep -qa 'addresses, network' "$uscita/senza-66/$c-windows/schedsvc.dll" || { echo "le due schedsvc non sono quelle giuste ($c)"; exit 1; }
done
# La stessa dnsapi senza la 71.
patch -s -R -d ../wine-11.23 -p1 < "$qui"/patches/71-dnsapi-nome-del-computer.patch
make -j"$n" dlls/dnsapi/{x86_64,i386}-windows/dnsapi.dll > make-senza-71.log 2>&1 || { tail -30 make-senza-71.log; exit 1; }
patch -s -d ../wine-11.23 -p1 < "$qui"/patches/71-dnsapi-nome-del-computer.patch
for c in x86_64 i386; do
    mkdir -p "$uscita/senza-71/$c-windows"; cp dlls/dnsapi/$c-windows/dnsapi.dll "$uscita/senza-71/$c-windows/"
    grep -qai 'ws2_32.dll' "$uscita/lib/wine/$c-windows/dnsapi.dll" && ! grep -qai 'ws2_32.dll' "$uscita/senza-71/$c-windows/dnsapi.dll" || { echo "le due dnsapi non sono quelle giuste ($c)"; exit 1; }
done
echo "== compilate"; du -sh "$uscita"
