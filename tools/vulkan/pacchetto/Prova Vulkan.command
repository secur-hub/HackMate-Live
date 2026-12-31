#!/bin/bash
# HackMate-Live: controlla se su questo PC con macOS funzionano i programmi Windows che usano Vulkan.
# Sta nella cartella «Prova giochi HackMate», accanto a vulkan.tar.gz. Non tocca il sistema e non cancella niente: scrive solo nella
# cartella HackMate-Giochi della cartella Inizio, e l'esito sulla Scrivania e accanto a questo programma. Non usa Internet, non chiede password.
fine() { echo; echo "$1"; [ -n "${HML_AUTO:-}" ] || { echo; read -r -p "Premi Invio per chiudere. "; }; exit "${2:-0}"; }
qui=$(cd "$(dirname "$0")" && pwd); echo; echo "HackMate: prova di Vulkan"; echo
[ "$(uname -s)" = Darwin ] || fine "Questa prova si fa dentro macOS." 1
[ -n "${HOME:-}" ] && [ -d "$HOME" ] && [ "$HOME" != / ] || fine "Non trovo la tua cartella Inizio." 1
[ -f "$qui/vulkan.tar.gz" ] || fine "Manca il file vulkan.tar.gz: deve stare nella stessa cartella di questo programma." 1
liberi=$(df -m "$HOME" | awk 'NR==2{print $4}'); [ "${liberi:-0}" -gt 3000 ] || fine "Servono 3 GB liberi sul disco, ne restano ${liberi:-0} MB." 1
echo "Chiudi gli altri programmi. Per una decina di minuti si aprono e si chiudono da sole alcune finestre: non toccarle."
echo "Devi vedere un cubo con le facce colorate, poi un gioco. Alla fine ti chiedo che cosa hai visto."
echo "Se macOS chiede se Terminale può accedere alla Scrivania o alla chiavetta, premi Consenti (Allow)."
echo "Se il PC si blocca del tutto, riavvialo: l'esito fino a quel punto resta salvato."; echo
L="$HOME/HackMate-Giochi"; P="$L/vulkan-$(date +%Y%m%d-%H%M%S)-$$"; R="$P/registri"; E="$P/Esito-prova-vulkan.txt"; mkdir -p "$R" || fine "Non riesco a creare la cartella HackMate-Giochi." 1
caffeinate -dims -w $$ 2>/dev/null &
pulisci() { LC_ALL=C tr -d '\r' | LC_ALL=C sed -E 's#(Users[/\\]+)[^/\\ ]+#\1utente#g; s#/Volumes/[^/]+#/Volumes/disco#g' | LC_ALL=C cut -c1-400; }
scrivi() { printf '%s\n' "$*" | pulisci >> "$E"; }
salva() { cp "$E" "$HOME/Desktop/" 2>/dev/null; cp "$E" "$qui/" 2>/dev/null; sync; }
scrivi "HackMate, prova di Vulkan - $(date '+%d/%m/%Y %H:%M')"
scrivi "macOS $(sw_vers -productVersion 2>/dev/null) ($(sw_vers -buildVersion 2>/dev/null)), kernel $(uname -r)"
scrivi "processore $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.ncpu) thread, memoria $(( $(sysctl -n hw.memsize) / 1073741824 )) GB"; salva
W="$L/vulkan-motore-$(stat -f '%z' "$qui/vulkan.tar.gz")"
if [ ! -d "$W" ]; then
  echo "Copio i programmi sul disco: da una chiavetta possono volerci 10 minuti."
  mkdir -p "$P/copia" && tar xzf "$qui/vulkan.tar.gz" -C "$P/copia" && [ -x "$P/copia/run/bin/wine" ] || fine "Il file vulkan.tar.gz è rovinato: ricopialo." 1
  mv "$P/copia" "$W" || fine "Copia non riuscita." 1
fi
cd "$W" || fine "Copia non riuscita." 1
scrivi "$(cat versione.txt)"; ./metal > "$R/metal.txt" 2>&1; while read -r x; do scrivi "scheda: $x"; done < "$R/metal.txt"
export WINEMSYNC=1 WINEDEBUG=err+all,fixme-all DXMT_LOG_PATH=none WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEPREFIX="$P/windows"
cp -Rp run/template "$WINEPREFIX" || fine "Copia non riuscita." 1
wine() { DYLD_INSERT_LIBRARIES="$W/run/lib/winbridge.dylib" exec "$W/run/bin/wine" "$@"; }
spegni() { "$W/run/bin/wineserver" -k 2>/dev/null; sleep 3; }
metti() { spegni; cp "$1" run/lib/MoltenVK.nuovo && mv -f run/lib/MoltenVK.nuovo run/lib/libMoltenVK.dylib; }   # sempre un file nuovo: macOS ricorda la firma di quello vecchio
si=""; no=""
prova() { # nome secondi descrizione comando...
  local n=$1 t=$2 q=$3 i=0 rc f="" p; shift 3; printf '%s... ' "$q"; scrivi ""; scrivi "[$n] iniziata"; salva
  ( "$@" ) > "$R/$n.log" 2>&1 < /dev/null & p=$!
  while kill -0 $p 2>/dev/null; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || { f=", fermata dopo $t s"; kill -9 $p 2>/dev/null; break; }; done
  wait $p 2>/dev/null; rc=$?
  if [ $rc = 0 ]; then echo "SI"; si="$si $n"; scrivi "SI  $q ($i s)"; else echo "NO"; no="$no $n"; scrivi "NO  $q (uscita $rc$f)"; fi
  if [ -f "$R/$n.txt" ]; then sed 's/^/      /' "$R/$n.txt" | pulisci >> "$E"; fi
  LC_ALL=C grep -aE 'err:|mvk-error|ssert|page fault' "$R/$n.log" | LC_ALL=C sort | uniq -c | sort -rn | head -12 | sed 's/^/      /' | pulisci >> "$E"; salva; [ -z "$f" ] || spegni; return $rc
}
cubo() { local e; wine "prova-vulkan$1.exe" "Z:$R/$2.txt" -tieni 5; e=$?; return $e; }
gioco() { # nome: una partita registrata di LibreQuake, poi si chiude da sola quando ha finito
  local p i=0 l r=1; find "$WINEPREFIX/drive_c/users" -name qconsole.log -delete 2>/dev/null; cd vkquake || return 1
  ( wine vkQuake.exe -condebug -window -width 1024 -height 768 +vid_vsync 0 +timedemo demo1 ) & p=$!
  while kill -0 $p 2>/dev/null && [ $i -lt 150 ]; do sleep 2; i=$((i + 2)); l=$(find "$WINEPREFIX/drive_c/users" -name qconsole.log | head -1); if [ -n "$l" ] && LC_ALL=C grep -aE 'frames .*seconds .*fps' "$l" > "$R/$1.txt"; then r=0; break; fi; done
  [ $r = 0 ] || { [ -z "$l" ] || tail -8 "$l" > "$R/$1.txt"; }; sleep 2; "$W/run/bin/wineserver" -k; kill -9 $p 2>/dev/null; return $r; }
giro() { # sigla descrizione
  scrivi ""; scrivi "== MoltenVK $2"; prova "cubo64-$1" 240 "Cubo colorato, programma a 64 bit, MoltenVK $2" cubo 64 "cubo64-$1"
  prova "cubo32-$1" 240 "Cubo colorato, programma a 32 bit, MoltenVK $2" cubo 32 "cubo32-$1"; prova "gioco-$1" 200 "Un gioco vero: vkQuake con LibreQuake, MoltenVK $2" gioco "gioco-$1"; }
prova avvio 240 "Programma Windows" wine cmd /c ver
metti moltenvk/motore.dylib; giro motore "del motore"
metti moltenvk/ultimo.dylib; giro ultimo "1.4.2"; metti moltenvk/motore.dylib
prova dx12 60 "Che cosa rispondono DirectX 11 e 12" wine dodici64.exe; sed 's/^/      /' "$R/dx12.log" | grep DirectX | pulisci >> "$E"; spegni
if [ -z "${HML_AUTO:-}" ]; then echo; read -r -p "Hai visto il cubo con le facce colorate? (si/no) " a; read -r -p "Hai visto il gioco, con le immagini giuste? (si/no) " b; scrivi ""; scrivi "VISTO DA CHI PROVA: cubo ${a:-?}, gioco ${b:-?}"; fi
fps() { LC_ALL=C grep -aoE '[0-9.]+ fps' "$R/$1.txt" 2>/dev/null | tr '\n' ' '; }
scrivi ""; scrivi "NUMERI (motore | 1.4.2): cubo a 64 bit $(fps cubo64-motore)| $(fps cubo64-ultimo); a 32 bit $(fps cubo32-motore)| $(fps cubo32-ultimo); gioco $(fps gioco-motore)| $(fps gioco-ultimo)"
scrivi "riuscite:$si"; scrivi "non riuscite:${no:- nessuna}"; scrivi "FINE"; salva; [ -n "${HML_AUTO:-}" ] || open -e "$E" 2>/dev/null
fine "L'esito è nel file Esito-prova-vulkan.txt, sulla Scrivania e accanto a questo programma: manda quello.
Per togliere tutto basta buttare nel Cestino la cartella HackMate-Giochi dalla tua cartella Inizio."
