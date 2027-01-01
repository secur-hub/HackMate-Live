#!/bin/sh
# La cartella «metal» per il simulatore: al posto di NVK, il Vulkan del processore (lavapipe). MAI su una chiavetta o un disco veri.
#   metal-lavapipe.sh METAL LIBVULKAN_LVP USCITA
set -eu
rm -rf "$3"; cp -R "$1" "$3"; cp "$2" "$3/files/libvulkan_nouveau.dylib"; cd "$3"; chmod -R u+w .
s=$(sha256sum <files/libvulkan_nouveau.dylib | cut -c1-64)
sed -i "s|^[0-9a-f]\{64\}  files/libvulkan_nouveau.dylib |$s  files/libvulkan_nouveau.dylib |" sums; grep -q "^$s  files/libvulkan_nouveau.dylib " sums
find . -type f ! -name SHA256 | sort | xargs sha256sum >SHA256; echo SOLO-SIMULATORE >SOLO-SIMULATORE
