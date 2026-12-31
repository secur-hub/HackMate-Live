#!/bin/bash
# L'ultimo MoltenVK pubblicato da Khronos (Apache-2.0), solo per confrontarlo con quello del motore.   moltenvk.sh CARTELLA
set -euo pipefail
mkdir -p "$1/tar"; curl -fsSL --retry 4 -o "$1/m.tar" https://github.com/KhronosGroup/MoltenVK/releases/download/v1.4.2/MoltenVK-macos.tar
echo "f95765a6229cb7b915990a2890ce12ebe36a730b021545d3d52ae69ce4c4024e  $1/m.tar" | shasum -a 256 -c -; tar xf "$1/m.tar" -C "$1/tar"
cp "$(find "$1/tar" -path '*macOS*' -name libMoltenVK.dylib | head -1)" "$1/libMoltenVK.dylib"; cp "$(find "$1/tar" -name LICENSE | head -1)" "$1/LICENSE"; rm -rf "$1/tar" "$1/m.tar"; ls -l "$1"
