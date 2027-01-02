#!/bin/bash
# Un solo motore Wine 11.23: Arrack, velocità, finestre di altri processi, Office. Compila solo i pezzi che cambiano e li
# mette sopra il Wine di Gcenx; accanto ci sono DXMT (giochi) e il Direct3D di Wine (Office).
#   compila.sh CARTELLA_ARRACK PEZZI_ALTRI DXMT_CORRETTO USCITA      (Mac Intel; prima serve bin/fetch-components)
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd); arrack=$(cd "$1" && pwd); altri=$(cd "$2" && pwd); dxmt=$(cd "$3" && pwd); mkdir -p "$4"; uscita=$(cd "$4" && pwd)
W="$arrack/deps-unito"; mkdir -p "$W"/{lib,inc,mingw,originale}; cd "$W"
prendi() { local f=${2##*/}; [ -f "$f" ] || { curl -fsSL --retry 3 -o "$f.part" "$2"; mv "$f.part" "$f"; }; echo "$1  $f" | shasum -a 256 -c -; }
prendi b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f https://dl.winehq.org/wine/source/11.x/wine-11.23.tar.xz
prendi 0550350666d427c74daeb85d5ac7bb353acba5f76956395995311a9c6f063289 https://download.savannah.gnu.org/releases/freetype/freetype-2.13.3.tar.xz
curl -fsSL --retry 3 --create-dirs -o inc/sys/inotify.h \
  https://raw.githubusercontent.com/libinotify-kqueue/libinotify-kqueue/0de168e0a9363f6f261e59f93b9f976b57d4fab6/sys/inotify.h
tar xf "$arrack"/downloads/llvm-mingw-*.tar.xz -C mingw --strip-components=1 & a=$!
tar xf "$arrack"/downloads/wine-devel-*.tar.xz -C originale & b=$!
tar xf wine-11.23.tar.xz & c=$!
tar xf freetype-2.13.3.tar.xz & d=$!
wait $a; wait $b; wait $c; wait $d
O="$W/originale/Wine Devel.app/Contents/Resources/wine"
for l in freetype.6 inotify.0; do ln -sf "$O/lib/lib$l.dylib" "lib/lib${l%.*}.dylib"; done

echo "== correzioni, in quest'ordine"
mkdir -p "$uscita/patches"; n=0; cambiati=""
# Qui il nome di quelle da lasciare fuori, fra spazi. Se la prova del nome o quella delle attività torna rossa escono insieme:
# 66-schedsvc-rete.patch 71-dnsapi-nome-del-computer.patch 72-wineboot-nome-del-computer.patch
# La 57 (programmi a 32 bit che cadono sui processori AMD) è dentro dal giro 52438555777: per toglierla si scrive qui 57-wow64cpu-stack-su-amd.patch
FUORI="  "
for p in "$arrack"/patches/wine-11.23-{darwin-msync,display-lock}.patch "$qui/../arrack-velocita/veloce.patch" "$altri/wine-finestre/wine-11.23-foreign-windows.patch" \
         "$altri"/office-patch/patches/*.patch "$altri"/office-minori/patches/*.patch \
         "$altri"/wine-finestre/riaggancio/riaggancio-{win32u,winemac}.patch "$altri/disegno-wined3d/wined3d-misura-prima-della-copia.patch" "$qui/scelta-direct3d.patch" "$qui/caratteri-originali.patch" \
         "$qui/services-lsass-quando-serve.patch" "$qui/mac-ultimo-disegno.patch" "$qui/cartelle-utente.patch" "$qui/finally-una-volta.patch" "$qui/servizi-dopo.patch" "$qui/cache-caratteri.patch" "$qui/cache-certificati.patch" "$qui/vulkan-portabilita.patch" "$qui/vulkan-macchina-virtuale.patch" "$qui/serrature-finestre.patch" "$qui/superficie-in-ordine.patch" \
         "$altri"/d2d1/office-patch/patches/58-d2d1-shader-condivisi.patch "$altri"/d2d1/office-installa/59-d2d1-curve-coincidenti.patch "$altri"/d2d1/office-patch/patches/60-d2d1-shader-piccoli.patch; do
    case "$FUORI" in *" $(basename "$p") "*) echo "lasciata fuori: $(basename "$p")"; continue;; esac
    patch -s -d wine-11.23 -p1 --forward < "$p" || { echo "::error::$(basename "$p") non si applica"; exit 1; }
    n=$((n+1)); cp "$p" "$uscita/patches/$(printf %02d $n)-$(basename "$p")"
    cambiati+=" $(sed -n 's#^+++ b/dlls/\([^/]*\)/.*#\1#p; s#^+++ b/programs/\([^/]*\)/.*#\1.exe#p' "$p" | sort -u | tr '\n' ' ')"
done
echo "$n correzioni"; [ -z "$(find wine-11.23 -name '*.rej')" ]

UNIX="dlls/ntdll/ntdll.so dlls/win32u/win32u.so dlls/dnsapi/dnsapi.so dlls/winemac.drv/winemac.so server/wineserver"
# Le librerie Windows toccate dalle correzioni; le msvcr hanno lo stesso sorgente di msvcrt, quindi la stessa correzione.
LIB="d2d1 user32 combase kernel32 sppc kernelbase crypt32 ieframe wininet winhttp virtdisk appxdeploymentclient uiautomationcore colorcnv evr mf msi ole32 webservices
 mfsensorgroup wintrust twinapi.appcore kerberos taskschd schedsvc ncrypt ntdll msvcrt ucrtbase xmllite msxml3 ntoskrnl.exe msvcr80 msvcr90 msvcr100 msvcr110 msvcr120
 crtdll msvcr70 msvcr71 msvcrtd services.exe slc wintypes windowscodecs localspl winspool.drv wineps.drv dnsapi wineboot.exe"
case " $cambiati " in *" wow64cpu "*) LIB+=" wow64cpu";; esac     # solo con la 57
OFFICE="d3d11 d3d10core dxgi wined3d"
for d in $cambiati; do case " $(echo $LIB $OFFICE) win32u winemac.drv " in *" $d "*) ;; *) echo "::error::$d cambia ma non si compila"; exit 1;; esac; done
arch() { case $1 in services.exe|wineboot.exe|wow64cpu) echo x86_64;; crtdll|msvcr7*|msvcrtd) echo i386;; *) echo x86_64 i386;; esac; }
nome() { case $1 in *.exe|*.drv) echo "$1";; *) echo "$1.dll";; esac; }
dove() { case $1 in services.exe|wineboot.exe) echo "programs/${1%.exe}/$2-windows/$1";; *) echo "dlls/$1/$2-windows/$(nome "$1")";; esac; }
b=(); for l in $LIB $OFFICE; do for c in $(arch $l); do b+=("$(dove $l $c)"); done; done

export PATH="$(brew --prefix bison)/bin:$PATH:$W/mingw/bin"
mkdir -p build; cd build
# V_NOME e la 72 tolgono la stessa attesa in due punti: con un nome in .local risponde subito V_NOME e il mezzo secondo della 72 non si usa;
# con gli altri nomi V_NOME non fa niente e ci pensano la 71 e la 72.
VELOCE="-DV_SEGNALI -DV_PAUSA=4000 -DV_ATTESA=20000 -DV_UNO -DV_ABB -DV_CORSIA -DV_SLEEP -DV_NOME -DV_FONT"
FREETYPE_CFLAGS="-I$W/freetype-2.13.3/include" FREETYPE_LIBS="-L$W/lib -lfreetype" \
INOTIFY_CFLAGS="-I$W/inc" INOTIFY_LIBS="-L$W/lib -linotify" CROSSCFLAGS='-O2' \
ac_cv_lib_soname_freetype=libfreetype.6.dylib ac_cv_lib_soname_vulkan=libvulkan.1.dylib \
../wine-11.23/configure --enable-archs=i386,x86_64 --host=x86_64-apple-darwin --disable-tests --without-x \
    --without-gstreamer --without-gnutls --without-sdl --without-krb5 --without-gssapi --enable-kerberos \
    CC='/usr/bin/clang -arch x86_64 -mmacosx-version-min=15.0' CXX='/usr/bin/clang++ -arch x86_64 -mmacosx-version-min=15.0' \
    > configure.log 2>&1 || { tail -40 configure.log; exit 1; }
make -k -j"$(sysctl -n hw.ncpu)" CFLAGS="-g -O2 $VELOCE" $UNIX "${b[@]}" > make.log 2>&1 \
    || { grep -E '(error|Error [0-9]+|ndefined)( |:|$)' make.log | grep -v -- ' -c -o ' | head -60; tail -20 make.log; exit 1; }
grep 'warning:' make.log | sort -u | head -20 || true

m="$uscita/motore"; u="$m/lib/wine/x86_64-unix"; mkdir -p "$u" "$m/bin"; cp $UNIX "$u/"; mv "$u/wineserver" "$m/bin/"
for f in ntdll win32u; do install_name_tool -add_rpath @loader_path/../../ "$u/$f.so"; done
install_name_tool -add_rpath @loader_path/../lib "$m/bin/wineserver"
install_name_tool -change "$(otool -L "$m/bin/wineserver" | awk '/libinotify/{print $1}')" @rpath/libinotify.0.dylib "$m/bin/wineserver"
for f in "$u"/*.so "$m/bin/wineserver"; do strip -x "$f"; codesign -s - -f "$f" 2>/dev/null; done
# Vulkan: il caricatore di Khronos (libvulkan) cerca la scheda di MoltenVK accanto al programma che gira, cioè qui, non in share/vulkan.
# Il percorso scritto dentro si conta dalla cartella della scheda.
mkdir -p "$u/vulkan/icd.d"; sed 's#"library_path": *"[^"]*"#"library_path": "../../../../libMoltenVK.dylib"#' "$O/share/vulkan/icd.d/MoltenVK_icd.json" > "$u/vulkan/icd.d/MoltenVK_icd.json"
# MoltenVK 1.4.2 di Khronos al posto dell'1.4.0 di Gcenx: con quello i programmi a 32 bit non possono creare né un buffer né un'immagine
# (la 1.4.0 rifiuta la memoria data dal programma, che Wine usa per restare sotto i 4 GB).
bash "$qui/../vulkan/moltenvk.sh" "$W/moltenvk" 1.4.2; mkdir -p "$m/lib"; cp "$W/moltenvk/libMoltenVK.dylib" "$m/lib/"; lipo "$m/lib/libMoltenVK.dylib" -verify_arch x86_64
# Da qui in poi gli errori si contano e si dicono alla fine: il motore si carica lo stesso, per poterlo guardare.
male=0; sbaglio() { echo "::error::$*"; male=1; }
python3 - "$u" <<'P' || sbaglio "nel motore manca una delle correzioni"
import sys; n=open(sys.argv[1]+"/ntdll.so","rb").read(); w=open(sys.argv[1]+"/win32u.so","rb").read()
sys.exit(not (b"WINEDLLPATH_FIRST" in n and b"__wine_foreign" in w and "macfonts.dat".encode("utf-16le") in w))
P

echo "== librerie del Mac usate"; for f in "$u"/*.so "$m/bin/wineserver"; do echo "$(basename "$f") $(lipo -archs "$f"): $(otool -L "$f" | awk 'NR>1{print $1}' | sed 's#.*/##' | sort | tr '\n' ' ')"; done
echo "== confronto con l'originale: funzioni offerte"
nomi() { "$W/mingw/bin/llvm-readobj" --coff-exports "$1" | awk '/^ *Name:/{print $2}' | sort -u; }
for f in ntdll win32u dnsapi winemac; do
    x=$(comm -23 <(nm -gU "$O/lib/wine/x86_64-unix/$f.so" | awk '{print $NF}' | sort -u) <(nm -gU "$u/$f.so" | awk '{print $NF}' | sort -u) | tr '\n' ' ')
    echo "$f.so mancano: ${x:-nessuna}"; [ -z "$x" ] || male=1
done
for l in $LIB $OFFICE; do for c in $(arch $l); do
    case " $OFFICE " in *" $l "*) d="$m/lib/wine-wined3d/$c-windows";; *) d="$m/lib/wine/$c-windows";; esac
    mkdir -p "$d"; n="$d/$(nome $l)"; v="$O/lib/wine/$c-windows/$(nome $l)"; cp "$(dove $l $c)" "$n"; nomi "$n" > "$W/n.txt"
    if [ -f "$v" ]; then nomi "$v" > "$W/v.txt"; else : > "$W/v.txt"; case $l in mfsensorgroup|kerberos) ;; *) sbaglio "nell'originale non c'è $l $c";; esac; fi
    x=$(comm -23 "$W/v.txt" "$W/n.txt" | tr '\n' ' '); [ -z "$x" ] || male=1
    printf '%-7s %-22s %5s funzioni, mancano: %s, nuove: %s\n' $c $l "$(wc -l < "$W/n.txt" | tr -d ' ')" "$(echo "${x:-nessuna}" | cut -c1-300)" "$(comm -13 "$W/v.txt" "$W/n.txt" | wc -l | tr -d ' ')"
done; done
[ $male = 0 ] || sbaglio "qualche libreria offre meno funzioni dell'originale"

grep -q '"\.\./\.\./\.\./\.\./libMoltenVK.dylib"' "$u/vulkan/icd.d/MoltenVK_icd.json" && [ -f "$m/lib/libMoltenVK.dylib" ] && [ -e "$O/lib/libvulkan.1.dylib" ] || sbaglio "Vulkan: scheda o libreria di MoltenVK fuori posto"
echo "== DXMT 0.81 con la correzione, per i giochi"
mkdir -p "$W/dxmt"; tar xf "$arrack"/downloads/dxmt-*.tar.gz -C "$W/dxmt" --strip-components=1
for d in x86_64-windows i386-windows x86_64-unix; do cp "$W/dxmt/$d"/* "$m/lib/wine/$d/"; done
cp -R "$dxmt/lib" "$m/"
# Ogni libreria Windows deve portare la firma che Wine mette alle proprie: niente file di altri, qualunque nome abbiano.
while read -r l; do
    [ "$(dd if="$l" bs=1 skip=64 count=16 2>/dev/null)" = 'Wine builtin DLL' ] || sbaglio "$l non ha la firma di Wine"
done < <(find "$m" -type f \( -name '*.dll' -o -name '*.exe' \))
if find "$m" | grep -iE 'steam|msvcp|vcruntime'; then echo "::error::file che non devono esserci"; exit 1; fi

mkdir -p "$uscita/licenze"; cp "$altri"/office-patch/licenze/* "$uscita/licenze/"
cp "$arrack/LICENSE" "$uscita/licenze/GPL-3.0-arrack.txt"; cp "$arrack/LICENSES/LGPL-2.1.txt" "$uscita/licenze/LGPL-2.1.txt"; cp "$W/wine-11.23/LICENSE" "$uscita/licenze/LGPL-2.1-wine.txt"
cp "$W/moltenvk/LICENSE" "$uscita/licenze/Apache-2.0-moltenvk.txt"
curl -fsSL --retry 3 -o "$uscita/licenze/LICENZA-dxmt.txt" https://raw.githubusercontent.com/3Shain/dxmt/v0.81/LICENSE
cp "$qui"/{monta.sh,office.sh,LEGGIMI.txt} "$uscita/"; bash "$qui/office-reg.sh" "$altri/office-patch/office.reg" > "$uscita/office.reg"
bash "$qui/caratteri.sh" "$uscita"
python3 "$qui/elenco.py" "$uscita/patches" > "$uscita/PATCH.txt"; wc -l "$uscita/PATCH.txt"
(cd "$uscita" && find motore -type f | sort | xargs shasum -a 256 > SHA256.txt); du -sh "$uscita"; [ $male = 0 ]
