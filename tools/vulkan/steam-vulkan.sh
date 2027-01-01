#!/bin/bash
# Steam per Windows con il motore che ha Vulkan: serve ancora «vulkan-1=native» per steamwebhelper.exe? Usa le prove di prova/steam-app (STEAM_PROVE),
# gruppo «steam_app» con PARTE=vulkan. Ci si ferma alla pagina di accesso: nessun account, nessuna casella riempita. Di Steam non esce niente.
. "$STEAM_PROVE/steam.sh"; S=$STEAM_PROVE
prova_varianti() { # installazione e primo avvio come li fa l'utente, poi lo stesso Steam con e senza l'impostazione dell'app, alternati
  prova "le impostazioni di Steam dell'app ci sono ancora nel motore nuovo" grep -q vulkan-portabilita "$APP/Contents/Resources/Licenze/correzioni-di-Wine.txt"
  segui_pagine_steam || return; prova "impostazioni messe dall'app" test "$(scelta)|$(suo)" = "0x0|native"
  if fino_accesso primo 600; then ok "primo avvio dall'app: pagina di accesso disegnata" "$QUANDO s; $MIS"; else no "primo avvio: niente pagina di accesso" "$QUANDO s; $MIS"; fi
  ferma_giochi; chiudi_app; giochi_qui "$N/steam/vk.exe" 'C:\windows\system32' senza-variabile | tr -d '\r'
  local i; DB=err+all,fixme-all,+loaddll
  for i in 1 2 3 4; do
    vulkan_suo si; variante "impostazione-dell-app-$i"; quale_vulkan
    vulkan_suo no; GUARDA=1 variante "vulkan-del-motore-$i"; quale_vulkan
  done
  accelerate 1; vulkan_suo no; variante "scheda-accesa-vulkan-del-motore"; quale_vulkan; vulkan_suo si; variante "scheda-accesa-vulkan-di-steam"; quale_vulkan; accelerate 0
  vulkan_suo si; variante "impostazione-dell-app-fine"; quale_vulkan; }
