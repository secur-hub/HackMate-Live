#!/bin/bash
# Compila ntdll.so, win32u.so, dnsapi.so e wineserver più volte, ogni volta con un gruppo diverso di modifiche.
#   wine-varianti.sh CARTELLA_ARRACK USCITA nome="opzioni del compilatore"...
# Parole speciali fra le opzioni:  h = anche una copia per processori con AVX2 (Haswell e Zen in su), nello stesso file:
#   macOS sceglie da solo.
# Preparazione uguale a tools/arrack/wine-corretto.sh; qui ci sono in più le modifiche di veloce.patch.
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd); arrack=$(cd "$1" && pwd); mkdir -p "$2"; uscita=$(cd "$2" && pwd); shift 2
W="$arrack/deps-corretto"; mkdir -p "$W/lib" "$W/inc"; cd "$W"; n=$(sysctl -n hw.ncpu)
prendi() { local f=${2##*/}; [ -f "$f" ] || { curl -fsSL --retry 3 -o "$f.part" "$2"; mv "$f.part" "$f"; }; echo "$1  $f" | shasum -a 256 -c -; }
prendi b3eeee8837383b3eefb65e5b95851a2568d1dc54702cb100207dd0082b1a227f https://dl.winehq.org/wine/source/11.x/wine-11.23.tar.xz
prendi 0550350666d427c74daeb85d5ac7bb353acba5f76956395995311a9c6f063289 https://download.savannah.gnu.org/releases/freetype/freetype-2.13.3.tar.xz
curl -fsSL --retry 3 --create-dirs -o inc/sys/inotify.h \
  https://raw.githubusercontent.com/libinotify-kqueue/libinotify-kqueue/0de168e0a9363f6f261e59f93b9f976b57d4fab6/sys/inotify.h
mkdir -p mingw originale
tar xf "$arrack"/downloads/llvm-mingw-*.tar.xz -C mingw --strip-components=1 & a=$!
tar xf "$arrack"/downloads/wine-devel-*.tar.xz -C originale & b=$!
tar xf wine-11.23.tar.xz & c=$!
tar xf freetype-2.13.3.tar.xz & d=$!
wait $a; wait $b; wait $c; wait $d
O="$W/originale/Wine Devel.app/Contents/Resources/wine"
for l in freetype.6 inotify.0; do ln -sf "$O/lib/lib$l.dylib" "lib/lib${l%.*}.dylib"; done
for p in "$arrack"/patches/wine-11.23-{darwin-msync,display-lock}.patch "$qui"/veloce.patch; do patch -s -d wine-11.23 -p1 --forward < "$p"; done
export PATH="$(brew --prefix bison)/bin:$PATH:$W/mingw/bin"
mkdir -p build; cd build
FREETYPE_CFLAGS="-I$W/freetype-2.13.3/include" FREETYPE_LIBS="-L$W/lib -lfreetype" \
INOTIFY_CFLAGS="-I$W/inc" INOTIFY_LIBS="-L$W/lib -linotify" \
ac_cv_lib_soname_freetype=libfreetype.6.dylib ac_cv_lib_soname_vulkan=libvulkan.1.dylib \
../wine-11.23/configure --enable-archs=i386,x86_64 --host=x86_64-apple-darwin --disable-tests --without-x \
    --without-gstreamer --without-gnutls --without-sdl \
    CC='/usr/bin/clang -arch x86_64 -mmacosx-version-min=15.0' CXX='/usr/bin/clang++ -arch x86_64 -mmacosx-version-min=15.0' \
    > configure.log 2>&1 || { tail -40 configure.log; exit 1; }

pezzi="dlls/ntdll/ntdll.so dlls/win32u/win32u.so dlls/dnsapi/dnsapi.so server/wineserver"
costruisci() { # cartella opzioni...   ricompila solo i pezzi per il Mac
    local d=$1; shift
    find dlls/ntdll/unix dlls/win32u dlls/dnsapi server -name '*.o' -not -path '*-windows/*' -delete 2>/dev/null || true
    rm -f $pezzi; mkdir -p "$d"
    make -j"$n" CFLAGS="-g $*" $pezzi > make.log 2>&1 || { grep -nE 'error|rror:|ndefined' make.log | head -20; tail -5 make.log; return 1; }
    cp $pezzi "$d/"
    grep -c 'warning:' make.log | sed 's/^/  avvisi: /' || true; grep 'warning:' make.log | grep -E 'msync|fd\.c|sync\.c|libresolv|freetype|signal_x86|syscall\.c' | sort -u | head -8 || true
}
for v in "$@"; do
    nome=${v%%=*}; opz=" ${v#*=} "; h=0; case "$opz" in *" h "*) h=1; opz=${opz/ h / } ;; esac
    echo "== $nome:$opz$([ $h = 1 ] && echo '+ copia AVX2')"; t0=$SECONDS; p="$W/pezzi/$nome"
    costruisci "$p" $opz || { echo "::warning::la variante $nome non si compila"; [ "$nome" != nostro ] || exit 1; continue; }
    if [ $h = 1 ]; then
        costruisci "$p-h" $opz -march=haswell || continue
        for f in ntdll.so win32u.so dnsapi.so wineserver; do
            # Il secondo pezzo si presenta come x86_64h: sottotipo 8 al posto di 3 nell'intestazione Mach-O.
            python3 - "$p-h/$f" <<'P'
import sys; f=open(sys.argv[1],'r+b'); b=f.read(12); assert b[:8]==bytes.fromhex('cffaedfe07000001'),b.hex(); s=int.from_bytes(b[8:12],'little'); f.seek(8); f.write(((s&0xff000000)|8).to_bytes(4,'little'))
P
        done
    fi
    u="$uscita/$nome/lib/wine/x86_64-unix"; mkdir -p "$u" "$uscita/$nome/bin"
    for k in $([ $h = 1 ] && echo "$p $p-h" || echo "$p"); do
        for f in ntdll win32u; do install_name_tool -add_rpath @loader_path/../../ "$k/$f.so"; done
        install_name_tool -add_rpath @loader_path/../lib "$k/wineserver"
        vecchio=$(otool -L "$k/wineserver" | awk '/libinotify/{print $1}'); install_name_tool -change "$vecchio" @rpath/libinotify.0.dylib "$k/wineserver"
        for f in ntdll.so win32u.so dnsapi.so wineserver; do strip -x "$k/$f"; done
    done
    for f in ntdll.so win32u.so dnsapi.so wineserver; do
        dove="$u/$f"; [ $f = wineserver ] && dove="$uscita/$nome/bin/$f"
        if [ $h = 1 ]; then lipo -create "$p/$f" "$p-h/$f" -output "$dove"; lipo -archs "$dove"; else cp "$p/$f" "$dove"; fi
        codesign -s - -f "$dove" 2>/dev/null
    done
    for f in ntdll win32u dnsapi; do # un simbolo che manca romperebbe gli altri pezzi di Wine
        comm -23 <(nm -gU "$O/lib/wine/x86_64-unix/$f.so" | awk '{print $NF}' | sort -u) <(nm -gU "$u/$f.so" | awk '{print $NF}' | sort -u) > "$W/mancano.txt"
        [ ! -s "$W/mancano.txt" ] || { echo "::warning::$nome: in $f.so mancano $(head -5 "$W/mancano.txt" | tr '\n' ' ')"; }
    done
    ls -l "$u" "$uscita/$nome/bin" | awk 'NF>8{print "  " $5, $9}'; echo "  in $((SECONDS - t0)) secondi"
done
ls "$uscita"
