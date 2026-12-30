#!/bin/sh
# HackMate Assistenza: la finestra è uno script per osascript, il motore uno script perl. Nessun programma compilato.
qui=$(cd "$(dirname "$0")/../Resources" && pwd) || exit 1
exec /usr/bin/osascript -l JavaScript "$qui/finestra.js" "$qui"
