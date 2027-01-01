#!/bin/bash
# Steam dentro l'app com'è, con il motore che ha Vulkan e Wine tenuto pronto: le prove di prova/steam-app (STEAM_PROVE), PARTE=com-e, e alla fine
# le impostazioni che l'app mette per Steam. Ci si ferma alla pagina di accesso: nessun account, nessuna casella riempita. Di Steam non esce niente.
. "$STEAM_PROVE/steam.sh"; S=$STEAM_PROVE
steam_com_e() {
  steam_app; sessione "le impostazioni dell'app per Steam, dopo tutte le aperture"
  prova "scheda spenta per le pagine e Vulkan di Steam per il suo browser" test "$(scelta)|$(suo)" = "0x0|native"; ferma_giochi; }
