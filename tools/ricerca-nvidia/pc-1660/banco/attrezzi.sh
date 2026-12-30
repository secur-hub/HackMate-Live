#!/bin/sh
# Gli attrezzi del banco, dentro alpine:3.25: anathema-media e il caricatore di Anathema 0.1.5, dai sorgenti ufficiali.
# Con /hml (la cartella anathema della live) il caricatore ha le nostre correzioni, come nel disco della prova e nella 1.13.
# Niente di Apple e niente di NVIDIA. In /uscita: anathema-media, BOOTX64.EFI e la correzione di Anathema per apfsck.
set -eu
REV=${ANATHEMA_REV:?}
apk add -q --no-cache bash git gcc musl-dev openssl-dev pkgconf rustup clang lld llvm make linux-headers >/dev/null
rustup-init -y --profile minimal --default-toolchain none >/dev/null 2>&1; . "$HOME/.cargo/env"
git init -q /src; cd /src
git fetch -q --depth 1 https://github.com/summythq/anathema "$REV"; git checkout -q FETCH_HEAD
rustup toolchain install >/dev/null 2>&1
for p in /hml/patches/"$(echo "$REV" | cut -c1-7)"/*.patch; do
	! grep -qs '^+++ b/crates/anathema-xboot/src/' "$p" || { git apply "$p"; echo "caricatore: $(basename "$p")"; }; done
cargo build -q --release --locked -p anathema-media
sh tools/build-loader.sh --locked -q
cp target/release/anathema-media /uscita/; cp target/x86_64-unknown-uefi/release/anathema-xboot.efi /uscita/BOOTX64.EFI
cp tools/apfsck/type8.patch /uscita/
ls -l /uscita
