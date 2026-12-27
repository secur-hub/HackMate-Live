#!/bin/bash
# Compila d3d11.dll (64 e 32 bit) di DXMT 0.81 con la correzione di Arrack. È l'unico pezzo di DXMT che cambia.
#   dxmt-corretto.sh CARTELLA_ARRACK USCITA      (serve Xcode con metal, mingw-w64 e meson)
set -euo pipefail
arrack=$(cd "$1" && pwd); mkdir -p "$2"; uscita=$(cd "$2" && pwd)
W="$arrack/deps-dxmt"; mkdir -p "$W"; cd "$W"
rev=ca4f7fb1865e8b5bf4e09026ed1763898b2e6709   # v0.81
if [ ! -d dxmt ]; then
    git init -q dxmt
    ( cd dxmt; git remote add origin https://github.com/3Shain/dxmt
      git fetch -q --depth 1 origin $rev; git checkout -q FETCH_HEAD; git submodule update -q --init --depth 1 include/native/directx )
fi
cd dxmt; [ "$(git rev-parse HEAD)" = $rev ]
git apply --check "$arrack/patches/dxmt-0.81-split-tessellation.patch" && git apply "$arrack/patches/dxmt-0.81-split-tessellation.patch"
git diff --stat | tail -1
# Il Wine con cui DXMT si compila da sé: dà winebuild e le intestazioni.
[ -d "$W/wine" ] || { mkdir "$W/wine"; curl -fsSL --retry 3 https://github.com/3Shain/wine/releases/download/v8.16-3shain/wine.tar.gz | tar xz -C "$W/wine"; }
winebuild=$(find "$W/wine" -name winebuild -type f | head -1); [ -x "$winebuild" ]
for bit in 64 32; do
    [ $bit = 64 ] && { cart=x86_64-windows; altro="-Dnative_llvm_path=${LLVM15:?percorso di LLVM 15}"; } || { cart=i386-windows; altro=; }
    # shellcheck disable=SC2086
    meson setup "b$bit" --cross-file build-win$bit.txt $altro -Dwine_install_path="$W/wine" --buildtype release > "$W/setup$bit.log" 2>&1 || { tail -40 "$W/setup$bit.log"; exit 1; }
    ninja -C "b$bit" src/d3d11/d3d11.dll src/d3d11/d3d11.dll.postproc > "$W/ninja$bit.log" 2>&1 || { grep -nE 'error|FAILED' "$W/ninja$bit.log" | head -30; tail -20 "$W/ninja$bit.log"; exit 1; }
    mkdir -p "$uscita/lib/wine/$cart"; cp "b$bit/src/d3d11/d3d11.dll" "$uscita/lib/wine/$cart/"
    [ $bit = 64 ] && s=x86_64 || s=i686
    $s-w64-mingw32-strip -S "$uscita/lib/wine/$cart/d3d11.dll"
    # Senza questa firma Wine non la usa come sua.
    "$winebuild" --builtin "$uscita/lib/wine/$cart/d3d11.dll"
    head -c 200 "$uscita/lib/wine/$cart/d3d11.dll" | grep -qa 'Wine builtin DLL' || { echo "manca la firma di Wine in $cart/d3d11.dll"; exit 1; }
    echo "$cart: $(stat -f %z "$uscita/lib/wine/$cart/d3d11.dll") byte, firma di Wine presente"
done
