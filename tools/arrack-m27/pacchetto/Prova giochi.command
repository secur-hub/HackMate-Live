#!/bin/bash
# HackMate-Live: controlla se su questo PC con macOS possono girare i giochi Windows (Wine e DXMT di Arrack).
# Non tocca il sistema e non cancella niente: scrive solo nella cartella HackMate-Giochi della tua cartella Inizio, e l'esito
# sulla Scrivania e accanto a questo programma. Non usa Internet, non chiede password.
fine() { echo; echo "$1"; [ -n "${HML_AUTO:-}" ] || { echo; read -r -p "Premi Invio per chiudere. "; }; exit "${2:-0}"; }
qui=$(cd "$(dirname "$0")" && pwd)
echo; echo "HackMate: prova dei giochi Windows"; echo
[ "$(uname -s)" = Darwin ] || fine "Questa prova si fa dentro macOS." 1
[ -n "${HOME:-}" ] && [ -d "$HOME" ] && [ "$HOME" != / ] || fine "Non trovo la tua cartella Inizio." 1
[ -f "$qui/wine.tar.gz" ] || fine "Manca il file wine.tar.gz: deve stare nella stessa cartella di questo programma." 1
liberi=$(df -m "$HOME" | awk 'NR==2{print $4}')
[ "${liberi:-0}" -gt 4000 ] || fine "Servono 4 GB liberi sul disco, ne restano ${liberi:-0} MB." 1
echo "Chiudi gli altri programmi. Durante la prova si aprono e si chiudono da sole alcune finestre: non toccarle."
echo "Se macOS chiede se Terminale può accedere alla Scrivania o alla chiavetta, premi Consenti (Allow)."
echo "Se il PC si blocca del tutto, riavvialo: l'esito fino a quel punto resta salvato."; echo
L="$HOME/HackMate-Giochi"; ora=$(date +%Y%m%d-%H%M%S)-$$; P="$L/prova-$ora"; R="$P/registri"; E="$P/Esito-prova-giochi.txt"
mkdir -p "$R" || fine "Non riesco a creare la cartella HackMate-Giochi." 1
caffeinate -dims -w $$ 2>/dev/null &
pulisci() { LC_ALL=C tr -d '\r' | LC_ALL=C sed -E 's#(Users[/\\]+)[^/\\ ]+#\1utente#g; s#/Volumes/[^/]+#/Volumes/disco#g' | LC_ALL=C cut -c1-240; }
scrivi() { printf '%s\n' "$*" | pulisci >> "$E"; }
salva() { cp "$E" "$HOME/Desktop/" 2>/dev/null; cp "$E" "$qui/" 2>/dev/null; sync; }
scrivi "HackMate, prova dei giochi Windows - $(date '+%d/%m/%Y %H:%M')"
scrivi "macOS $(sw_vers -productVersion 2>/dev/null) ($(sw_vers -buildVersion 2>/dev/null)), kernel $(uname -r)"
scrivi "processore $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.ncpu) thread, memoria $(( $(sysctl -n hw.memsize) / 1073741824 )) GB"
salva   # le domande di macOS sui permessi arrivano adesso, quando sei ancora davanti al PC
# Wine si copia una volta sola; se una copia si interrompe, la prossima riparte in una cartella nuova
W="$L/wine-$(stat -f '%z' "$qui/wine.tar.gz")"
if [ ! -d "$W" ]; then
  echo "Copio Wine sul disco: da una chiavetta possono volerci 10 minuti."
  mkdir -p "$P/copia" && tar xzf "$qui/wine.tar.gz" -C "$P/copia" && [ -x "$P/copia/run/bin/wine" ] || fine "Il file wine.tar.gz è rovinato: ricopialo." 1
  mv "$P/copia" "$W" || fine "Copia non riuscita." 1
fi
cd "$W" || fine "Copia non riuscita." 1
export WINEPREFIX="$P/windows" WINEMSYNC=1 WINEDEBUG=err+all,fixme-all DXMT_LOG_PATH=none WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
cp -R run/template "$WINEPREFIX" || fine "Copia non riuscita." 1
wine() { DYLD_INSERT_LIBRARIES="$W/run/lib/winbridge.dylib" exec "$W/run/bin/wine" "$@"; }
si=""; no=""; saltate=""
prova() { # nome secondi descrizione comando...
  local n=$1 t=$2 q=$3 i=0 rc f="" p; shift 3
  [ $SECONDS -lt 1600 ] || { echo "$q... saltata, è passato troppo tempo"; scrivi ""; scrivi "SALTATA per tempo: $q"; saltate="$saltate $n"; return 1; }
  printf '%s... ' "$q"; scrivi ""; scrivi "[$n] iniziata"; salva
  ( "$@" ) > "$R/$n.log" 2>&1 < /dev/null & p=$!
  while kill -0 $p 2>/dev/null; do sleep 1; i=$((i + 1)); if [ $i -ge "$t" ]; then f=", fermata dopo $t s"; elif LC_ALL=C grep -aqE 'failed assertion|vectored_handlers_section' "$R/$n.log"; then f=", si è interrotta per un errore"; fi
    [ -z "$f" ] || { sleep 2; kill -9 $p 2>/dev/null; break; }   # dopo un errore così il programma resta appeso
  done
  wait $p 2>/dev/null; rc=$?
  if [ $rc = 0 ]; then echo "SI"; si="$si $n"; scrivi "SI  $q ($i s)"; else echo "NO"; no="$no $n"; scrivi "NO  $q (uscita $rc$f)"; fi
  LC_ALL=C grep -av '^[[:space:]]*$' "$R/$n.log" | LC_ALL=C grep -avE 'winemenubuilder|setupapi|:err:ole:' | tail -14 | sed 's/^/      /' | pulisci >> "$E"; salva
  [ -z "$f" ] || "$W/run/bin/wineserver" -k 2>/dev/null
  return $rc
}
spegni() { "$W/run/bin/wineserver" -k 2>/dev/null; sleep 3; }   # WINEMSYNC lo legge wineserver quando nasce
ha() { case " $si " in *" $1 "*) return 0 ;; esac; return 1; }
prova scheda 30 "Scheda video e Metal" ./doctor
metal=$(grep -c 'GPU .*Metal3=' "$R/scheda.log")
prova opengl 30 "OpenGL" ./opengl
prova avvio64 240 "Programma Windows a 64 bit" wine cmd /c ver
prova avvio32 120 "Programma Windows a 32 bit" wine 'C:\windows\syswow64\cmd.exe' /c ver
prova finestra64 150 "Finestra a 64 bit (rettangolo magenta per 15 secondi)" wine finestra64.exe 15
prova finestra32 150 "Finestra a 32 bit (rettangolo magenta per 15 secondi)" wine finestra32.exe 15
prova dx9 120 "DirectX 9, giochi più vecchi (triangolo arancione)" wine dx9.exe
prova dx9-32 120 "DirectX 9 a 32 bit (triangolo arancione)" wine dx9-32.exe
if [ "$metal" -gt 0 ] || [ -n "${HML_FORZA:-}" ]; then
  prova dx11 120 "DirectX 11, disegno di base" wine d3d11.exe
  prova dx11-finestra 120 "DirectX 11 in una finestra" wine d3d11.exe window
  for x in clear cbuffer uploads rebind loops; do prova "dx11-$x" 120 "DirectX 11, prova $x" wine $x.exe; done
  prova dx11-tess 120 "DirectX 11, terreni (tassellazione)" wine tess.exe
else
  scrivi ""; scrivi "DirectX 11 SALTATO: macOS non vede nessuna scheda con Metal."; echo "DirectX 11: saltato, macOS non vede nessuna scheda con Metal."
fi
echo; echo "Misure di velocità, con e senza msync (tre giri ognuna):"; scrivi ""; scrivi "== VELOCITA (m1 = con msync, m0 = senza)"
tre_volte() { for g in 1 2 3; do ( wine sync.exe speed ) || return 1; done; }
if ha dx11; then seme=$(( $(date +%s) % 9000 )); for g in 1 2; do prova shader-$g 120 "Preparazione di 40 shader, avvio $g" wine velocita11.exe shader $seme; done; fi
for m in 1 0; do
  export WINEMSYNC=$m; spegni; [ $m = 1 ] && s="con msync" || s="senza msync"
  ha avvio64 && prova lavori-m$m 90 "Lavori divisi fra i processori, $s" tre_volte
  ha dx9 && prova dx9-m$m 60 "DirectX 9, mille disegni a fotogramma, $s" wine dx9.exe velocita
  if ha dx11-finestra; then
    prova disegni-m$m 60 "DirectX 11, tremila disegni a fotogramma, $s" wine velocita11.exe disegni
    prova triangoli-m$m 60 "DirectX 11, un milione di triangoli, $s" wine velocita11.exe triangoli
    prova pixel-m$m 60 "DirectX 11, conti pesanti per punto, $s" wine velocita11.exe pixel
  fi
done
spegni
numero() { [ -f "$R/$1.log" ] && LC_ALL=C tr -d '\r' < "$R/$1.log" | LC_ALL=C sed -nE 's/^VELOCITA [^:]*: (40 in )?([0-9]+) (fps|ms).*/\2/p' | tail -1 | grep . || echo "-"; }
mezzo() { [ -f "$R/$1.log" ] && LC_ALL=C grep -aoE 'job-batches=[0-9]+' "$R/$1.log" | cut -d= -f2 | sort -n | sed -n 2p | grep . || echo "-"; }
if ha dx11 && ha dx11-finestra; then v="DirectX 11 funziona: il prossimo passo è Steam con un gioco leggero."
elif ! ha avvio64; then v="Wine non parte: servono i registri per capire perché."
elif [ "$metal" = 0 ]; then v="Wine funziona, ma macOS non usa la scheda video (niente Metal): prima va sistemato il driver, poi i giochi."
else v="Wine funziona, ma DirectX 11 no su questa scheda: servono i registri per capire perché."; fi
if ha dx9 || ha dx9-32; then v="$v DirectX 9 funziona."; fi
scrivi ""; scrivi "NUMERI (con msync/senza): lavori al secondo $(mezzo lavori-m1)/$(mezzo lavori-m0); fps DirectX 9 $(numero dx9-m1)/$(numero dx9-m0), DirectX 11 disegni $(numero disegni-m1)/$(numero disegni-m0), triangoli $(numero triangoli-m1)/$(numero triangoli-m0), pixel $(numero pixel-m1)/$(numero pixel-m0); 40 shader $(numero shader-1) ms, seconda volta $(numero shader-2) ms"
scrivi "durata $((SECONDS / 60)) minuti"; scrivi "RIASSUNTO: $v"; scrivi "riuscite:$si"; scrivi "non riuscite:${no:- nessuna}"; [ -z "$saltate" ] || scrivi "saltate per tempo:$saltate"; scrivi "FINE"; salva
[ -n "${HML_AUTO:-}" ] || open -e "$E" 2>/dev/null
fine "$v

L'esito è nel file Esito-prova-giochi.txt, sulla Scrivania e accanto a questo programma: manda quello.
Per togliere tutto basta buttare nel Cestino la cartella HackMate-Giochi dalla tua cartella Inizio."
