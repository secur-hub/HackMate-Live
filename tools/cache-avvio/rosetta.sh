#!/bin/bash
# Su un Mac con Apple Silicon: quanto costa la traduzione di Rosetta al primo avvio del motore, e se resta.   rosetta.sh MOTORE ELENCO USCITA
# Il motore è per Intel: Rosetta lo traduce la prima volta che parte ogni file e tiene la traduzione nella sua cache di sistema.
set -uo pipefail
MOT=$(cd "$1/motore" && pwd); O=$(mkdir -p "$3" && cd "$3" && pwd); Q=$(cd "$(dirname "$0")" && pwd); S=$O/rosetta.txt; : > "$S"
say() { echo "$*" | tee -a "$S"; }
ms() { perl -MTime::HiRes=time -e 'printf "%.0f\n", time*1000'; }
uname -m | tee -a "$S"; sw_vers | tr '\n' ' ' | tee -a "$S"; echo | tee -a "$S"
if ! arch -x86_64 /usr/bin/true 2>/dev/null; then say "Rosetta manca: la installo (licenza di Apple accettata per le prove)"; sudo softwareupdate --install-rosetta --agree-to-license > /dev/null 2>&1; fi
arch -x86_64 /usr/bin/true && say "Rosetta c'è" || { say "Rosetta non c'è"; exit 1; }
for i in 1 2 3; do t=$(ms); "$MOT/bin/wine" --version > /dev/null 2>&1; say "wine --version, volta $i: $(( $(ms) - t )) ms"; done
for i in 1 2 3; do t=$(ms); WINEPREFIX=$O/vuoto "$MOT/bin/wineserver" -k > /dev/null 2>&1; say "wineserver (senza niente da fermare), volta $i: $(( $(ms) - t )) ms"; done
bash "$Q/misura.sh" "$1" "$2" "$O"
# un secondo ambiente nuovo: se la traduzione è rimasta nella cache, wineboot --init ci mette meno del primo (in sommario.txt)
for i in 2 3; do P=$(mktemp -d)/p; t=$(ms); WINEPREFIX=$P WINEDEBUG=-all perl -e 'alarm 900; exec @ARGV' "$MOT/bin/wine" wineboot --init > /dev/null 2>&1; WINEPREFIX=$P "$MOT/bin/wineserver" -w; say "wineboot --init, ambiente nuovo numero $i: $(( $(ms) - t )) ms"; done
