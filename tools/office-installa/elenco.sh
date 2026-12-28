#!/bin/bash
# elenco.sh ARCHIVIO: collegamenti, permessi e impronta di ogni file del motore. Le firme del Mac stanno dentro i file: impronta uguale, firma uguale
set -euo pipefail
export LC_ALL=C; t=$(mktemp -d); tar xzf "$1" -C "$t"; cd "$t"
find run pezzi -type l -printf 'collegamento %p -> %l\n' | sort
find run pezzi -type f -printf 'permessi %m %p\n' | sort -k3
find run pezzi -type f -print0 | xargs -0 sha256sum | sort -k2
rm -rf "$t"
