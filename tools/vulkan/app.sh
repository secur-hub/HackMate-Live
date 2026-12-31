#!/bin/bash
# Vulkan dentro l'app «Programmi Windows»: gruppo «vulkan_app» di prove/prova.sh (lo carica ALTRE_PROVE). VULKAN: i programmi di programmi.sh.
# Il programma si apre con un doppio clic, come fa una persona, e scrive l'esito accanto a sé.
vulkan_app() {
  local b d a; d="$HOME/Desktop/Prova di Vulkan"; mkdir -p "$d"; clang -arch x86_64 -fobjc-arc -O2 -Wno-deprecated-declarations -o "$T/colori" "$(dirname "$ALTRE_PROVE")/colori.m" -framework Cocoa || return
  prova "la scheda di MoltenVK è nell'app" test -f "$APP/Contents/Resources/motore/lib/wine/x86_64-unix/vulkan/icd.d/MoltenVK_icd.json"; prova "e la correzione è nelle licenze" grep -q vulkan-portabilita "$APP/Contents/Resources/Licenze/correzioni-di-Wine.txt"
  for a in Giochi Programmi; do for b in 64 32; do
    sessione "$a, $b bit"; mkdir -p "$d/$a"; cp "$VULKAN/prova-vulkan$b.exe" "$d/$a/Prova $a $b.exe"; rispondi "ambiente=$a"; segna; open "$d/$a/Prova $a $b.exe"
    if aspetta 480 grep -q '^    cubo fermo' "$d/$a/Prova $a $b.txt"; then sleep 3; echo "  da fuori: $("$T/colori" | grep 'Prova Vulkan')"; else no "$a $b: non arriva al cubo"; fi
    aspetta 200 grep -q '^FINE' "$d/$a/Prova $a $b.txt"; cat "$d/$a/Prova $a $b.txt"; prova "doppio clic in $a, $b bit: il cubo e tutte le misure" grep -q '^FINE.*no=0' "$d/$a/Prova $a $b.txt"; prova "e l'app vede che ha finito" aspetta 60 dopo "finito Prova $a $b.exe"
  done; done; chiudi_app; spegni; }
