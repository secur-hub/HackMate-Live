#!/bin/bash
# Su Linux, con lo stesso Wine 11.23 (di WineHQ) e i pezzi Vulkan di Electron, liberi e gli stessi di ogni Chromium: perché manca VK_KHR_surface, e che cosa lo rimedia.
#   vulkan-linux.sh VK.exe ELECTRON
set -uo pipefail
V=$(cd "$(dirname "$1")" && pwd)/$(basename "$1"); E=$(cd "$2" && pwd); T=$(mktemp -d); export WINEPREFIX="$T/w" WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree=d;mshtml=d' WINEDEBUG=-all
# una cartella senza nessun Vulkan di Linux, come sul Mac dove il caricatore non trova niente
export VK_LOADER_DRIVERS_DISABLE='*'
W="Z:${E//\//\\}"; wine --version; wineboot -i > /dev/null 2>&1; wineserver -w
prova() { echo "== $1"; shift; WINEDEBUG=+loaddll wine "$V" "$@" > "$T/o.txt" 2> "$T/e.txt"; echo "codice $?"; tr -d '\r' < "$T/o.txt"; grep -aiE 'Loaded.*(vulkan|swiftshader)' "$T/e.txt" | sed 's/^[0-9a-f:]*//' | cut -c1-160; grep -aiE 'elevated|Located json|ICD manifest|Registry lookup|failed to create dxgi' "$T/e.txt" | cut -c1-200 | sort | uniq -c | head -8; wineserver -w; }
D='HKCU\Software\Wine\AppDefaults\vk.exe\DllOverrides'; K='HKLM\SOFTWARE\Khronos\Vulkan\Drivers'
export VK_LOADER_DEBUG=all
prova "com'è" "$W"
wine reg add "$D" /v vulkan-1 /d native /f > /dev/null 2>&1; prova "vulkan-1=native" "$W"
wine reg add "$D" /v vulkan-1 /d builtin /f > /dev/null 2>&1; prova "vulkan-1=builtin" "$W"
wine reg delete "$D" /f > /dev/null 2>&1; wine reg add "$K" /v "$W\\vk_swiftshader_icd.json" /t REG_DWORD /d 0 /f > /dev/null 2>&1; echo "nel registro: $(wine reg query "$K" 2>/dev/null | tr -d '\r' | grep -c REG_DWORD)"; prova "scheda nel registro" "$W"
wine reg add "$D" /v vulkan-1 /d native /f > /dev/null 2>&1; prova "scheda nel registro e vulkan-1=native" "$W"; prova "scheda nel registro, senza variabile" "$W" senza-variabile
wine reg delete "$D" /f > /dev/null 2>&1; wine reg delete "$K" /f > /dev/null 2>&1
# il rimedio deve valere sempre: 0 = le estensioni ci sono
wine reg add "$D" /v vulkan-1 /d native /f > /dev/null 2>&1; wine "$V" "$W" > /dev/null 2>&1; r=$?; wineserver -k; echo "rimedio: $r"; exit $r
