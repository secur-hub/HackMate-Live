#!/bin/bash
# I programmi di prova per Vulkan, a 64 e 32 bit, compilati su Linux dai sorgenti liberi; e vkQuake con LibreQuake, già pronti.   programmi.sh USCITA
# Versioni e impronte sono fisse. Niente programmi chiusi.
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd); mkdir -p "$1"; U=$(cd "$1" && pwd); L=$(mktemp -d); cd "$L"
T=vulkan-sdk-1.4.350.0      # come il caricatore di Khronos che c'è nel motore
prendi() { git clone -q --depth 1 -b $T "https://github.com/$1" "$2"; [ "$(git -C "$2" rev-parse HEAD)" = "$3" ] || { echo "$1: commit diverso"; exit 1; }; echo "$1 $T $3"; }
prendi KhronosGroup/Vulkan-Headers h 8864cdc896bbc2a9b6eb36b3218fc9ef57908d77      # Apache-2.0 o MIT
prendi KhronosGroup/Vulkan-Tools t 1cb3a319969cf0d3e2315b0a87a27447f55b4167        # Apache-2.0
prendi zeux/volk v 3ca312a4f38baa63d8006b6905abbeeb89c8087d                       # MIT
for s in vert frag; do glslangValidator -V --target-env vulkan1.0 --vn cubo_$s -o cubo.$s.h "$qui/cubo.$s"; done
for a in x86_64:64 i686:32; do
    G=${a%:*}-w64-mingw32; b=${a#*:}; X=$(command -v $G-g++-posix || command -v $G-g++)
    $G-gcc -std=gnu11 -O2 -Wall -Wextra -Wno-cast-function-type -Wno-missing-field-initializers -Wno-missing-braces -static -s -Ih/include -I. -o "$U/prova-vulkan$b.exe" "$qui/prova-vulkan.c" -lgdi32 -luser32
    # vkcube va verso WinMain: un programma con finestra, senza console
    $G-gcc -std=gnu11 -O2 -w -static -s -mwindows -DVK_USE_PLATFORM_WIN32_KHR -DVK_NO_PROTOTYPES -DUNICODE -D_UNICODE -DWIN32_LEAN_AND_MEAN -Ih/include -Iv -It/cube -o "$U/vkcube$b.exe" t/cube/cube.c v/volk.c -lgdi32 -luser32 -municode 2> cube.log \
        || $G-gcc -std=gnu11 -O2 -w -static -s -mwindows -DVK_USE_PLATFORM_WIN32_KHR -DVK_NO_PROTOTYPES -DWIN32_LEAN_AND_MEAN -Ih/include -Iv -It/cube -o "$U/vkcube$b.exe" t/cube/cube.c v/volk.c -lgdi32 -luser32 || { cat cube.log; exit 1; }
    $X -std=c++17 -O2 -w -static -s -DVK_ENABLE_BETA_EXTENSIONS -DVK_NO_PROTOTYPES -DVK_USE_PLATFORM_WIN32_KHR -DWIN32_LEAN_AND_MEAN -D_CRT_SECURE_NO_WARNINGS -Ih/include -It/vulkaninfo -It/vulkaninfo/generated -o "$U/vulkaninfo$b.exe" t/vulkaninfo/vulkaninfo.cpp -lgdi32 -luser32
done
giu() { curl -fsSL --retry 4 -o "$2" "$3"; echo "$1  $2" | sha256sum -c -; }
giu 816d983d15ea61ceba1e2fdb0d9c42740beacd36022c353a88c10f23d23cb903 q.zip https://github.com/Novum/vkQuake/releases/download/1.38.0/vkQuake-1.38.0_windows_x64.zip      # GPL-2.0
giu 428e736b2f01d953e09a08c60bee975bdc4a0ac2219e97fa095c8af41754da83 lq.zip https://github.com/lavenderdotpet/LibreQuake/releases/download/v0.09-beta/lite.zip            # BSD a tre punti, dati liberi
mkdir q lq; unzip -q q.zip -d q; unzip -q lq.zip -d lq
cp -R "$(dirname "$(find q -iname 'vkquake.exe' | head -1)")" "$U/vkquake"; cp -R "$(dirname "$(find lq -iname 'pak0.pak' | head -1)")" "$U/vkquake/id1"
find "$U" -type f | sort | xargs ls -l | awk '{print $5, $9}'; echo "== licenze"; find q lq -type f \( -iname '*licen*' -o -iname '*copying*' -o -iname '*readme*' \) | while read -r f; do echo "-- $f"; head -c 1500 "$f"; echo; done
