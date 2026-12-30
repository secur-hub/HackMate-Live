#!/bin/sh
# Gli attrezzi del banco, dentro alpine:3.25: anathema-media e il caricatore di Anathema 0.1.5, dai sorgenti ufficiali.
# Niente di Apple e niente di NVIDIA. In /uscita: anathema-media, BOOTX64.EFI, apfsck (con la correzione di Anathema).
set -eu
REV=${ANATHEMA_REV:?}
apk add -q --no-cache bash git gcc musl-dev openssl-dev pkgconf rustup clang lld llvm make linux-headers >/dev/null
rustup-init -y --profile minimal --default-toolchain none >/dev/null 2>&1; . "$HOME/.cargo/env"
git init -q /src; cd /src
git fetch -q --depth 1 https://github.com/summythq/anathema "$REV"; git checkout -q FETCH_HEAD
rustup toolchain install >/dev/null 2>&1
cargo build -q --release --locked -p anathema-media
sh tools/build-loader.sh --locked -q
cp target/release/anathema-media /uscita/; cp target/x86_64-unknown-uefi/release/anathema-xboot.efi /uscita/BOOTX64.EFI
git init -q /apfsprogs; cd /apfsprogs
git fetch -q --depth 1 https://github.com/linux-apfs/apfsprogs b9c4cb404f88ffab6c4f260bbab29a8fb4784907; git checkout -q FETCH_HEAD
git apply /src/tools/apfsck/type8.patch; make -s -C apfsck; cp apfsck/apfsck /uscita/
ls -l /uscita
