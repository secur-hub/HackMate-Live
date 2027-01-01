#!/bin/bash
# Un MoltenVK pubblicato da Khronos (Apache-2.0), per confrontarlo con quello del motore.   moltenvk.sh CARTELLA [1.4.2|1.4.1]
set -euo pipefail
v=${2:-1.4.2}; case $v in 1.4.2) s=f95765a6229cb7b915990a2890ce12ebe36a730b021545d3d52ae69ce4c4024e;; 1.4.1) s=5ea0c259df7ded9a275444820f09cced54d6e5a7c7a31d262de62a5cdb7e15cf;; *) exit 1;; esac
mkdir -p "$1/tar"; curl -fsSL --retry 4 -o "$1/m.tar" "https://github.com/KhronosGroup/MoltenVK/releases/download/v$v/MoltenVK-macos.tar"
echo "$s  $1/m.tar" | shasum -a 256 -c -; tar xf "$1/m.tar" -C "$1/tar"; rm -rf "$1/include"
cp "$(find "$1/tar" -path '*macOS*' -name libMoltenVK.dylib | head -1)" "$1/libMoltenVK.dylib"; cp "$(find "$1/tar" -name LICENSE | head -1)" "$1/LICENSE"; cp -R "$(find "$1/tar" -type d -name include | head -1)" "$1/include"; rm -rf "$1/tar" "$1/m.tar"; ls -l "$1"
