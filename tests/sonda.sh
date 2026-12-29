#!/bin/bash
# Solo prove, su un Mac di GitHub: un clic e uno Spazio veri per ogni modo di chiedere gli eventi.
cd "$(dirname "$0")" || exit 1; f() { osascript -l JavaScript mac_finestra.js "$@" 2>&1; }
for m in any esatta 32; do for c in normale nostra; do
  osascript -l JavaScript sonda_eventi.js $m $c 24 & sleep 7
  echo "$(f clicca Connect | cut -c1-80)"; sleep 2; f attiva Finder; sleep 1; echo "davanti $(f davanti)"; echo "$(f clicca Connect | cut -c1-80)"; sleep 1; f tasti 48; wait %% 2>/dev/null
done; done
