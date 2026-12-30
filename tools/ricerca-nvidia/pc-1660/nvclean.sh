#!/bin/bash
# NVClean e AnathemaMetalNub (anathema-drivers 39f8921, la coppia già partita su una GTX 1650) dai sorgenti, SENZA firmware.
#   nvclean.sh CARTELLA      su Ubuntu con clang/llvm/lld 18 e Rust; in CARTELLA/ext i due .kext
# Niente di Apple (intestazioni di MacKernelSDK) e niente file binari di NVIDIA: solo i sorgenti aperti del loro modulo.
# Il driver si costruisce com'è. Ci si ferma se il risultato non è quello provato o se dentro c'è del firmware.
set -euo pipefail
W=$1; ANA=${ANATHEMA_REV:?}; DRV=39f8921173cf5e5e60e53fce853c6b78a28577e0; ID=e8c5e9b21160
mkdir -p "$W/ext"; git init -q "$W/ana"; cd "$W/ana"
git fetch -q --depth 1 https://github.com/summythq/anathema "$ANA"; git checkout -q FETCH_HEAD
rm -rf tools/m27/kext; git init -q tools/m27/kext
git -C tools/m27/kext fetch -q --depth 1 https://github.com/summythq/anathema-drivers "$DRV"; git -C tools/m27/kext checkout -q FETCH_HEAD
[ "$(git -C tools/m27/kext rev-parse HEAD)" = $DRV ]
cargo build -q --locked --release -p anathema-kc --bin anathema-kextld
export ANATHEMA_KEXTLD=$PWD/target/release/anathema-kextld NVC_WORK=$W/nvw NVC_NO_FIRMWARE=1
bash tools/m27/kext/NVClean/build.sh >"$W/nvclean.log" 2>&1 || { tail -40 "$W/nvclean.log"; exit 5; }
SDK_HEADERS=$W/nvw/MacKernelSDK/Headers bash tools/m27/kext/AnathemaMetalNub/build.sh "$W/nub" >"$W/metalnub.log" 2>&1 || { tail -40 "$W/metalnub.log"; exit 5; }
K=$W/nvw/NVClean.kext/Contents/MacOS/NVClean
grep -aq "$ID" "$K" || { echo "NVClean non è la build $ID"; exit 5; }
[ "$(grep -c incbin "$W/nvw/out/fw/firmware.s" || true)" = 0 ] || { echo "dentro NVClean c'è del firmware: ci si ferma"; exit 6; }
[ "$(stat -c %s "$K")" -lt 25000000 ] || { echo "NVClean troppo grande per essere senza firmware (atteso circa 18 MB)"; exit 6; }
rm -rf "$W/ext"/*; cp -R "$W/nvw/NVClean.kext" "$W/nub/AnathemaMetalNub.kext" "$W/ext/"
echo "NVClean $ID: $(stat -c %s "$K") byte, senza firmware; AnathemaMetalNub: $(stat -c %s "$W/ext/AnathemaMetalNub.kext/Contents/MacOS/AnathemaMetalNub") byte"
