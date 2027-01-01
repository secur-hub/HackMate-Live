#!/bin/bash
# Su un Mac: prova l'app come la usa una persona, con «open» al posto del doppio clic e programmi nostri.
#   prova.sh GRUPPO IMMAGINE.dmg NOSTRI      GRUPPO: base | robusta | aggiorna | componenti | script | office (finto) | office-vero (vedi office/)
# I registri restano in ./registri. Nessuna fotografia dello schermo resta su disco: servono a contare i colori.
set -uo pipefail
G=$1 DMG=$(cd "$(dirname "$2")" && pwd)/$(basename "$2") N=$(cd "$3" && pwd); Q=$(cd "$(dirname "$0")" && pwd)
R=$PWD/registri; P=$R/prova; mkdir -p "$P"; T=$(mktemp -d); APP="/Applications/Programmi Windows.app"; B="$HOME/Library/Application Support/Programmi Windows"; AVC="/Applications/Programmi Windows" AVM="$HOME/Applications/Programmi Windows"; AV=$AVC; D=$P/diario.txt; : > "$D"; : > "$R/esiti.txt"
clang -arch x86_64 -fobjc-arc -O2 -o "$T/guarda" "$Q/guarda.m" -framework Cocoa -framework UniformTypeIdentifiers -framework Vision || exit 1
g() { "$T/guarda" "$@"; }
ok() { echo "ok   $1${2:+ ($2)}" | tee -a "$R/esiti.txt"; }
no() { echo "NO   $1${2:+ ($2)}" | tee -a "$R/esiti.txt"; echo "-- diario"; tail -12 "$D"; echo "-- programmi"; ps -axo pid,etime,args | grep -iE '\.exe|wineserver|avvia|Programmi Windows' | grep -v grep | cut -c1-170 | head -20; }
prova() { local n=$1; shift; if "$@"; then ok "$n"; else no "$n"; fi; }
aspetta() { local t=$1 i=0; shift; while ! "$@" > /dev/null 2>&1; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || return 1; done; }
righe() { wc -l < "$D" | tr -d ' '; }
dopo() { grep -qE -- "$1" < <(tail -n +$((SEGNO + 1)) "$D"); }        # nel diario, dopo l'ultimo «segna»
segna() { SEGNO=$(righe); }
rispondi() { printf '%s\n' "$@" > "$P/risposte.txt"; }
comando() { echo "$*" > "$P/comando.txt"; }
vede() { local c=$1; [ "$(g colore "$c")" -ge "${2:-90}" ]; }
nonvede() { ! vede "$1" 20; }
sessione() { echo "== $1"; }
vivi() { pgrep -f "$1" | wc -l | tr -d ' '; }
app() { open "$APP"; segna0=$(righe); aspetta 60 grep -q 'app pronta' "$D"; }
chiudi_app() { osascript -e 'quit app "Programmi Windows"' > /dev/null 2>&1 || true; pkill -f 'MacOS/Programmi Windows' 2>/dev/null; aspetta 15 test "$(pgrep -f 'MacOS/Programmi Windows')" = "" || true; }
spegni() { for a in Programmi Giochi; do [ ! -d "$B/$a" ] || WINEPREFIX="$B/$a" "$APP/Contents/Resources/motore/bin/wineserver" -k 2>/dev/null; done; pkill -f 'Contents/MacOS/avvia' 2>/dev/null; sleep 3; }
avvii() { tr -d '\r' < "$1" 2>/dev/null; }
fine() { echo "== esiti"; cat "$R/esiti.txt"; { echo "### $G"; echo '```'; cat "$R/esiti.txt"; echo '```'; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
  for f in "$B"/Registri/*.log; do [ ! -f "$f" ] || cp "$f" "$R/$(basename "$f" | tr '?*"<>|:' -)"; done; chiudi_app; spegni; launchctl unsetenv HML_PROVA; launchctl unsetenv HML_COMPONENTI; ! grep -q '^NO' "$R/esiti.txt"; exit $?; }
trap fine EXIT

sw_vers | tr '\n' ' '; sysctl -n machdep.cpu.brand_string hw.ncpu | tr '\n' ' '; echo
hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$DMG" && ditto "$T/dmg/Programmi Windows.app" "$APP" && hdiutil detach -quiet "$T/dmg" || exit 1
ditto -x -k "${DMG%.dmg}.zip" "$T/zip" && diff -r "$T/zip/Programmi Windows.app" "$APP" > /dev/null && codesign --verify --strict "$T/zip/Programmi Windows.app" && ok "nel file .zip c'è la stessa app" || no "file .zip"
codesign --verify --strict "$APP" && ok "firma intera dopo la copia in Applicazioni"
launchctl setenv HML_PROVA "$P"; mkdir -p "$HOME/Downloads" "$HOME/Desktop" "$HOME/Documents"; cp "$N"/Installa*.exe "$N"/*.msi "$HOME/Downloads/"; cp "$N/portatile.exe" "$HOME/Desktop/"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"; sleep 3
PREDEFINITA=$(g predefinita docx); echo "docx si apre con: $PREDEFINITA; exe: $(g predefinita exe); msi: $(g predefinita msi)"
lista() { ls "$AV" 2>/dev/null; }

installa() { # file ambiente icona: con «open», come il doppio clic
  local t; rispondi "ambiente=$2"; segna; t=$(date +%s); open "$HOME/Downloads/$1"
  aspetta "${4:-420}" dopo "finito $1" && [ -d "$AV/$3.app" ]; local e=$?; echo "  $1: $(( $(date +%s) - t )) s"; return $e; }
apri() { open "$AV/$1.app"; aspetta "${3:-90}" vede "$2"; }          # icona colore: la finestra è davvero disegnata
chiudi_finestra() { pkill -f "$1" ; aspetta 30 nonvede "$2"; }

base() {
  sessione "ambienti da zero e installazioni"
  prova "doppio clic: exe e msi si aprono con la nostra app" test "$(g predefinita exe)|$(g predefinita msi)" = "Programmi Windows.app|Programmi Windows.app"
  prova "ambiente Programmi creato da zero e .exe installato" installa "Installa Prova Programma.exe" Programmi "Prova Programma"
  prova "ambiente Giochi non creato finché non serve" test ! -e "$B/Giochi"
  prova "ambiente Giochi creato da zero e .exe installato" installa "Installa Prova Gioco.exe" Giochi "Prova Gioco"
  prova "Giochi è una copia istantanea del modello fatto con Programmi" dopo 'ambiente Giochi copiato dal modello'; grep -E 'modello|wineboot --init di' "$D" | sed 's/^/  /'
  prova ".msi installato in Programmi" installa "Prova Pacchetto.msi" Programmi "Prova Pacchetto"
  lista; prova "solo le icone dei programmi, niente disinstallatori o guide" test "$(lista | grep -c '\.app$')" = 3
  prova "icona vera presa dal .exe" test "$(g icona "$AV/Prova Programma.app/Contents/Resources/icona.icns" | cut -d' ' -f1)" = ff00ff
  prova "niente .lnk lasciati sulla Scrivania del Mac" test -z "$(find "$HOME/Desktop" -name '*.lnk')"
  segna; rispondi "ambiente=Annulla"; open "$HOME/Downloads/Installa Prova Gioco.exe"; aspetta 60 dopo 'finito Installa Prova Gioco'; prova "la scelta è ricordata: nessuna domanda per lo stesso file" bash -c "! tail -n +$((SEGNO + 1)) '$D' | grep -q 'domanda ambiente'"
  segna; comando "foto $T/finestra.png"; aspetta 10 test -s "$T/finestra.png"; prova "icone e titoli al loro posto nella finestra" dopo 'disposizione giusta'; mkdir -p foto; cp "$T/finestra.png" foto/con-programmi.png

  sessione "un programma che ne installa un altro da solo"
  WINEPREFIX="$B/Giochi" WINEMSYNC=1 WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d' "$APP/Contents/Resources/motore/bin/wine" "$HOME/Downloads/Installa Prova Aggiunta.exe" > /dev/null 2>&1 < /dev/null
  prova "l'icona arriva da sola" aspetta 60 test -d "$AV/Prova Aggiunta.app"; prova "e il suo .lnk non resta sulla Scrivania" aspetta 10 test ! -e "$HOME/Desktop/Prova Aggiunta.lnk"; sleep 12; prova "senza ripetersi" test "$(grep -c 'nuovi 1, tolti 0' "$D")" -le 4

  sessione "avvio diretto, senza l'app"
  chiudi_app; spegni; prova "l'app è chiusa" test -z "$(pgrep -f 'MacOS/Programmi Windows')"
  prova "avviatore di Programmi: finestra disegnata" apri "Prova Programma" ff00ff
  open "$AV/Prova Gioco.app"; prova "avviatore di Giochi: finestra disegnata, e due programmi insieme" aspetta 90 eval 'vede 0000ff && vede ff00ff'
  prova "programma a 32 bit del .msi" apri "Prova Pacchetto" ffff00
  avvii "$B/Programmi/drive_c/Program Files/Prova Programma/avvii.txt"; avvii "$B/Giochi/drive_c/Program Files/Prova Gioco/avvii.txt"
  prova "Programmi usa il Direct3D di Wine, senza winemetal" grep -q 'winemetal no|wined3d si' "$B/Programmi/drive_c/Program Files/Prova Programma/avvii.txt"
  prova "Giochi carica winemetal.dll (DXMT)" grep -q 'winemetal si' "$B/Giochi/drive_c/Program Files/Prova Gioco/avvii.txt"
  prova "gli argomenti del collegamento arrivano" grep -q '/avviato da qui' "$B/Programmi/drive_c/Program Files/Prova Programma/avvii.txt"
  local n; n=$(vivi 'Prova Programma.programma.exe'); segna; open "$AV/Prova Programma.app"; aspetta 15 dopo 'riporto avanti'; sleep 2; prova "secondo clic: torna avanti la finestra, senza aprirne un'altra" test "$(vivi 'Prova Programma.programma.exe')" = "$n"

  sessione "documenti"
  mkdir -p "$HOME/Documents/Cartella d'è prova"; printf 'mio' > "$HOME/Documents/Cartella d'è prova/Perché no.docx"; sleep 2
  echo "possono aprire docx: $(g apri-con docx | tr '\n' ' ')"; prova "«Apri con» propone il programma" bash -c "'$T/guarda' apri-con docx | grep -q 'Prova Programma.app'"
  prova "il programma predefinito dei .docx non è cambiato" test "$(g predefinita docx)" = "$PREDEFINITA"
  open -a "$AV/Prova Programma.app" "$HOME/Documents/Cartella d'è prova/Perché no.docx"; prova "il documento arriva al programma, con accenti e apostrofo" aspetta 40 grep -q "Cartella d'è prova.Perché no.docx.*ultimo argomento trovato" "$B/Programmi/drive_c/Program Files/Prova Programma/avvii.txt"
  tail -1 "$B/Programmi/drive_c/Program Files/Prova Programma/avvii.txt"

  sessione "Wine tenuto pronto (F40b)"
  local W="$APP/Contents/Resources/motore/bin/wineserver" t
  pkill -f 'Prova Programma.programma.exe'; aspetta 30 nonvede ff00ff
  prova "chiuso il programma, l'avviatore esce senza aspettare Wine" aspetta 20 test -z "$(pgrep -f 'Prova Programma.app/Contents/MacOS/avvia')"
  sleep 12; prova "Wine resta pronto dopo l'ultimo programma" env WINEPREFIX="$B/Programmi" "$W" -k0
  t=$(date +%s); prova "riaperto con Wine pronto" apri "Prova Programma" ff00ff; echo "  riaperto in $(( $(date +%s) - t )) s"
  echo '{"serverAcceso": 0}' > "$B/impostazioni-avvio.json"; WINEPREFIX="$B/Programmi" "$W" -k; sleep 3
  prova "con «Spento» si apre come prima" apri "Prova Programma" ff00ff; pkill -f 'Prova Programma.programma.exe'; aspetta 30 nonvede ff00ff; sleep 12
  prova "e Wine si chiude da solo dopo pochi secondi" bash -c "! WINEPREFIX='$B/Programmi' '$W' -k0"
  rm -f "$B/impostazioni-avvio.json"; segna; app; prova "all'apertura dell'app Wine si prepara da solo" aspetta 120 dopo 'preavvio Programmi: codice 0'
  grep -E 'preavvio|server pronto' "$D" | tail -3 | sed 's/^/  /'; prova "e il programma si apre" apri "Prova Programma" ff00ff; chiudi_app

  sessione "ambienti separati"
  : > "$D"; app; rispondi "chiudi=Chiudi tutto" "forza=Aspetta"; segna; comando "chiudi Giochi"; aspetta 60 dopo 'chiusura di Giochi: tutto chiuso'; prova "«Chiudi tutto» su Giochi chiude i giochi" nonvede 0000ff; sleep 3; prova "senza falsi errori degli avviatori" bash -c "! grep -q 'domanda avviatore' '$D'"
  prova "e lascia aperti i programmi" vede ff00ff; prova "niente dell'uno nell'altro" test ! -e "$B/Giochi/drive_c/Program Files/Prova Programma" -a ! -e "$B/Programmi/drive_c/Program Files/Prova Gioco"
  comando "chiudi Programmi"; aspetta 60 dopo 'chiusura di Programmi: tutto chiuso'

  sessione "rimozione"
  rispondi "rimuovi=Rimuovi"; segna; comando "rimuovi Prova Programma"; aspetta 120 dopo 'rimozione di Prova Programma: tolto'; prova "programma .exe rimosso, icona compresa" test ! -e "$AV/Prova Programma.app" -a ! -e "$B/Programmi/drive_c/Program Files/Prova Programma/programma.exe"
  prova "gli altri restano" test -d "$AV/Prova Pacchetto.app" -a -d "$AV/Prova Gioco.app"; prova "il documento resta" test "$(cat "$HOME/Documents/Cartella d'è prova/Perché no.docx")" = mio
  segna; comando "rimuovi Prova Pacchetto"; aspetta 120 dopo 'rimozione di Prova Pacchetto: tolto'; prova "programma .msi rimosso, icona compresa" test ! -e "$AV/Prova Pacchetto.app" -a ! -e "$B/Programmi/drive_c/Program Files (x86)/Prova Pacchetto/programma.exe"

  sessione "con il mouse"      # la domanda dell'ambiente, premuta davvero attraverso l'accessibilità
  : > "$P/risposte.txt"; segna; open "$HOME/Desktop/portatile.exe"; aspetta 30 dopo 'domanda ambiente'; sleep 1
  if osascript -e 'tell application "System Events" to tell process "Programmi Windows" to click button "Giochi" of (first window whose subrole is "AXDialog" or subrole is "AXSystemDialog" or role description is "dialog")' > "$T/clic.txt" 2>&1 || osascript -e 'tell application "System Events" to tell process "Programmi Windows" to click button "Giochi" of window 1' > "$T/clic.txt" 2>&1; then
    prova "bottone «Giochi» premuto davvero, programma aperto senza installarlo" aspetta 90 vede 00ff00; prova "in Giochi" grep -q 'wine Giochi .*portatile.exe' "$D"
  else echo "clic non misurabile qui: $(cat "$T/clic.txt")" | tee -a "$R/esiti.txt"; fi
}

robusta() {
  sessione "Mac spento durante la creazione"
  rispondi "ambiente=Programmi"; segna; open "$HOME/Downloads/Installa Prova Programma.exe"; aspetta 120 dopo 'wineboot --init'; sleep 12; pkill -9 -f 'MacOS/Programmi Windows'; pkill -9 -f 'wineserver|\.exe|motore/bin/wine'; sleep 3
  prova "niente ambiente a metà" test ! -e "$B/Programmi"; ls "$B/In preparazione" | head -3; : > "$D"
  prova "al secondo tentativo si crea e si installa" installa "Installa Prova Programma.exe" Programmi "Prova Programma"; prova "i resti sono stati tolti" test -z "$(ls "$B/In preparazione")"
  sessione "Mac spento durante un'installazione"
  rispondi "ambiente=Programmi"; segna; open "$HOME/Downloads/Installa Prova Lenta.exe"; aspetta 90 test -f "$B/Programmi/drive_c/Program Files/Prova Lenta/programma.exe"; sleep 5; pkill -9 -f 'MacOS/Programmi Windows'; pkill -9 -f 'wineserver|\.exe|motore/bin/wine'; sleep 3; : > "$D"
  app; prova "l'app dice che si era interrotta" aspetta 90 grep -q 'interrotta Installa Prova Lenta' "$D"; prova "il programma di prima si apre ancora" apri "Prova Programma" ff00ff; prova "rifatta, riesce" installa "Installa Prova Lenta.exe" Programmi "Prova Lenta"
  # con l'installatore lento: quelli piccoli si chiudono in meno di un secondo, e l'app guarda una volta al secondo
  prova "l'app si accorge della finestra di installazione" dopo 'finestra di Installa Prova Lenta'
  sessione "un installatore che lascia accesi dei programmi senza finestre"
  spegni; prova "l'installazione finisce lo stesso, con l'icona" installa "Installa Prova Residua.exe" Programmi "Prova Residua" 200; prova "l'app dice che cosa è rimasto acceso, senza quelli di Windows" dopo "Installa Prova Residua.exe ha lasciato acceso: vicino orologio.exe\$"
  prova "e non chiude niente" test "$(vivi "Prova Residua.vicino orologio.exe")|$(vivi 'Prova Residua.lsass.exe')" = "1|1"
  chiudi_app; sleep 40; mv "$B/Copie del registro/Programmi" "$T/copie-di-prima"     # come se l'app si fosse chiusa prima di farle: a volte ce n'è già una, fatta mezzo minuto dopo l'installazione di prima
  prova "il registro con il programma nuovo non è ancora fra le copie" test -z "$(copie_con 'Prova Residua')"; prova "il programma si apre" apri "Prova Residua" ff00ff; prova "e aprendolo si fa la copia, anche con Wine sempre acceso" test -n "$(copie_con 'Prova Residua')"; spegni
  chiudi_app; mv "$B/Copie del registro/Programmi" "$T/copie-di-prima-2"; segna; app; prova "anche aprendo soltanto l'app, che prepara Wine da sola" aspetta 120 dopo 'preavvio Programmi: codice 0'; prova "la copia del registro si fa prima" test -n "$(copie_con 'Prova Residua')"; chiudi_app; spegni
  sessione "un installatore che alla fine apre il programma"
  prova "l'installazione finisce lo stesso, con l'icona" installa "Installa Prova Aperta.exe" Programmi "Prova Aperta" 120; prova "e il programma resta aperto" vede ff00ff; spegni
  sessione "percorsi difficili"; : > "$P/risposte.txt"
  local x="$HOME/Desktop/È l'ora d'aprire, perché no/Più giù"; mkdir -p "$x"; cp "$N/portatile.exe" "$x/Programma d'èsempio à.exe"; rm "$HOME/Desktop/portatile.exe"; rispondi "ambiente=Giochi"
  da() { segna; open "$1"; aspetta "${2:-90}" vede 00ff00; local e=$?; pkill -f "${3:-portatile}"; aspetta 30 nonvede 00ff00; aspetta 30 dopo 'finito '; return $e; }
  prova "sulla Scrivania, con spazi, accenti e apostrofi (e Giochi creato da zero)" da "$x/Programma d'èsempio à.exe" 420 'Programma d'
  avvii "$x/avvii.txt"; cp "$N/portatile.exe" "$HOME/Downloads/strano: che? nome.exe"; prova "con caratteri che Windows non ammette" da "$HOME/Downloads/strano: che? nome.exe" 90 'stra~'
  printf 'mio' > "$HOME/Documents/Relazione: bozza?.docx"; open -a "$AV/Prova Programma.app" "$HOME/Documents/Relazione: bozza?.docx"; prova "e un documento con lo stesso problema" aspetta 60 grep -q 'Rela~.*|ultimo argomento trovato' "$B/Programmi/drive_c/Program Files/Prova Programma/avvii.txt"
  cp "$N/portatile.exe" "$HOME/Downloads/a:b.exe"; rispondi "guaio=OK" "ambiente=Giochi"; segna; open "$HOME/Downloads/a:b.exe"; prova "se proprio non si può, dice di cambiare nome" aspetta 60 dopo 'ha un nome che Windows non accetta'; rispondi "ambiente=Giochi"
  mkdir "$T/disco"; cp "$N/portatile.exe" "$T/disco/setup.exe"; cp "$N/Prova Pacchetto.msi" "$T/disco/"; hdiutil makehybrid -quiet -iso -joliet -default-volume-name "DISCO È" -o "$T/disco.iso" "$T/disco"; hdiutil create -quiet -volname "Disco d'oro" -srcfolder "$T/disco" "$T/disco.dmg"
  for i in iso dmg; do v=$(hdiutil attach "$T/disco.$i" | grep -o '/Volumes/.*' | tail -1); echo "$i in $v"; prova "da un'immagine .$i montata" da "$v/setup.exe" 90 'setup.exe'; [ $i = iso ] || { cp "$v/Prova Pacchetto.msi" /dev/null; rispondi "ambiente=Giochi"; segna; open "$v/Prova Pacchetto.msi"; aspetta 120 dopo 'finito Prova Pacchetto'; prova ".msi da un'immagine montata" test -d "$AV/Prova Pacchetto.app"; }; hdiutil detach -quiet -force "$v"; done
  sessione "file che non possono partire"
  for f in per-arm.exe:ARM sedici-bit.exe:vecchio a-meta.exe:valido; do cp "$N/${f%:*}" "$HOME/Downloads/"; rispondi "guaio=OK"; segna; open "$HOME/Downloads/${f%:*}"; prova "${f%:*}: spiegato" aspetta 20 dopo "domanda guaio.*${f#*:}"; done
  sessione "un ambiente rovinato e la riparazione"
  chiudi_app; spegni; printf 'mio documento' > "$HOME/Documents/tesi.docx"; echo utile > "$B/Programmi/drive_c/mio.txt"; : > "$B/Programmi/system.reg"; rm -rf "$B/Programmi/drive_c/windows/system32/drivers"; rm -f "$B/Programmi/drive_c/windows/system32/user32.dll"; : > "$B/Programmi/drive_c/windows/syswow64/kernelbase.dll"; : > "$B/Programmi/drive_c/windows/system32/services.exe"; rm -rf "$AV/Prova Lenta.app"; : > "$D"
  rispondi "avviatore=Chiudi"; segna; open "$AV/Prova Programma.app"; prova "l'avviatore dice di riparare, senza toccare niente" aspetta 30 dopo 'va riparato'; prova "l'altro ambiente non se ne accorge" apri "Prova Pacchetto" ffff00
  app; rispondi "ripara=Ripara" "forza=Chiudi di forza"; segna; comando "ripara Programmi"; aspetta 300 dopo 'elenco Programmi|guaio Programmi'; prova "«Ripara» riesce" dopo 'riparato Programmi'; prova "registro rimesso dalla copia" dopo 'registro rimesso'
  prova "programmi, file e documenti ci sono ancora" test -f "$B/Programmi/drive_c/Program Files/Prova Programma/programma.exe" -a -f "$B/Programmi/drive_c/mio.txt" -a "$(cat "$HOME/Documents/tesi.docx")" = "mio documento"; prova "l'icona buttata è tornata" test -d "$AV/Prova Lenta.app"; prova "dopo la riparazione si apre" apri "Prova Programma" ff00ff
  sessione "un ambiente che non si ripara"
  chiudi_app; WINEPREFIX="$B/Programmi" "$APP/Contents/Resources/motore/bin/wineserver" -k; pkill -f 'Prova Programma.app/Contents/MacOS/avvia'; sleep 3; rm -rf "$B/Programmi/drive_c/windows" "$B/Programmi/copie"; echo rotto > "$B/Programmi/drive_c/windows"; : > "$D"
  app; rispondi "ripara=Ripara" "forza=Chiudi di forza" "ricomincia=Annulla"; segna; comando "ripara Programmi"; prova "lo dice, senza restare fermo" aspetta 400 dopo 'guaio Programmi'; comando ricomincia Programmi; prova "la via d'uscita c'è, e si può dire di no" aspetta 10 dopo 'risposta ricomincia: Annulla'; prova "se si annulla non succede niente" test -f "$B/Programmi/drive_c/mio.txt" -a ! -e "$B/Messi da parte/Programmi"*
  rispondi "ricomincia=Ricomincia da capo"; segna; comando ricomincia Programmi; prova "con il sì si riparte da un ambiente nuovo" aspetta 300 dopo 'creato Programmi'; prova "quello di prima è conservato" bash -c "ls '$B/Messi da parte/'*/drive_c/mio.txt"
  prova "e si installa di nuovo" installa "Installa Prova Programma.exe" Programmi "Prova Programma"
  prova "le copie del registro di prima non restano per il nuovo" bash -c "! grep -rqs 'Prova Lenta' '$B/Copie del registro/Programmi' && ls -d '$B/Messi da parte/Copie del registro di Programmi'*"
  prova "durante tutto questo Giochi è rimasto aperto" vede ffff00
}

aggiorna() {
  if [ -n "${VECCHIA:-}" ]; then   # l'immagine dell'app di prima, con il suo motore: l'aggiornamento è quello vero
    sessione "si parte dall'app di prima"; mv "$APP" "$T/nuova.app"; hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$VECCHIA" && ditto "$T/dmg/Programmi Windows.app" "$APP" && hdiutil detach -quiet "$T/dmg" || { no "app di prima"; return; }; registra     # senza, macOS a volte non sa ancora che c'è un'app per i file .exe
    echo "da: $(cat "$APP/Contents/Resources/motore/versione.txt")"; echo "a:  $(cat "$T/nuova.app/Contents/Resources/motore/versione.txt")"; prova "i due motori sono diversi" bash -c "! cmp -s '$APP/Contents/Resources/motore/versione.txt' '$T/nuova.app/Contents/Resources/motore/versione.txt'"
  fi
  local casa=no; [ -z "${VECCHIA:-}" ] || [ "${ICONE_IN_APPLICAZIONI:-no}" = si ] || casa=si; [ $casa = no ] || AV=$AVM     # le app prima della 1.14 mettevano le icone in ~/Applications
  sessione "due ambienti con la versione di adesso"
  prova "Programmi" installa "Installa Prova Programma.exe" Programmi "Prova Programma"; prova "Giochi" installa "Installa Prova Gioco.exe" Giochi "Prova Gioco"; prova "avviatore prima" apri "Prova Programma" ff00ff
  chiudi_app; local s0; s0=$(shasum "$AV/Prova Programma.app/Contents/MacOS/avvia" "$AV/Prova Programma.app/Contents/Info.plist")
  sessione "app nuova con un motore diverso, mentre un programma è aperto"
  [ -n "${VECCHIA:-}" ] || { ditto "$APP" "$T/nuova.app"; local M="$T/nuova.app/Contents/Resources/motore"; echo "$(cat "$M/versione.txt") prova-nuova" > "$M/versione.txt"; touch "$M/share/wine/wine.inf"; plutil -replace CFBundleShortVersionString -string 1.1 "$T/nuova.app/Contents/Info.plist"; codesign -s - -f "$T/nuova.app"; }
  mv "$APP" "$T/vecchia.app"; ditto "$T/nuova.app" "$APP"; pkill -f 'Contents/MacOS/avvia'; sleep 1; : > "$D"; rispondi "avviatore=Chiudi"; open "$AV/Prova Programma.app"; prova "con il programma ancora aperto chiede di chiuderlo" aspetta 40 grep -q 'Chiudi prima i programmi' "$D"; prova "il programma aperto non è stato toccato" vede ff00ff
  for a in Programmi Giochi; do WINEPREFIX="$B/$a" "$T/vecchia.app/Contents/Resources/motore/bin/wineserver" -k; done; sleep 4; : > "$D"
  prova "l'avviatore di prima funziona con l'app nuova" apri "Prova Programma" ff00ff 300; prova "l'ambiente è stato aggiornato" grep -q 'aggiornato Programmi' "$D"
  for a in system32:x86_64 syswow64:i386; do for d in d2d1 kernelbase user32 ntdll ucrtbase; do prova "${a%:*}/$d.dll è quella del motore nuovo" cmp "$B/Programmi/drive_c/windows/${a%:*}/$d.dll" "$APP/Contents/Resources/motore/lib/wine/${a#*:}-windows/$d.dll"; done; done
  prova "anche in Giochi" apri "Prova Gioco" 0000ff 300
  prova "l'avviatore non è stato rifatto" test "$s0" = "$(shasum "$AV/Prova Programma.app/Contents/MacOS/avvia" "$AV/Prova Programma.app/Contents/Info.plist")"
  [ $casa = no ] || passaggio
  app; prova "l'app nuova vede i programmi installati" bash -c "sleep 2; [ \$(grep -c '\"id\"' '$B/Programmi/programmi.json') = 1 ]"; prova "e ne installa altri" installa "Prova Pacchetto.msi" Programmi "Prova Pacchetto"
  sessione "app spostata"
  chiudi_app; spegni; mkdir -p "$HOME/Applications"; mv "$APP" "$HOME/Applications/Programmi Windows.app"; APP="$HOME/Applications/Programmi Windows.app"; prova "gli avviatori la trovano anche se è stata spostata" apri "Prova Programma" ff00ff
  sessione "app nel Cestino"
  spegni; mkdir -p "$HOME/.Trash"; mv "$APP" "$HOME/.Trash/Programmi Windows.app"; rm -rf "$T/vecchia.app" "$T/nuova.app"; open "$AV/Prova Programma.app"; sleep 6; prova "senza l'app l'avviatore lo dice" test "$(g finestre "Prova Programma")" -ge 1; pkill -f 'Contents/MacOS/avvia'; mv "$HOME/.Trash/Programmi Windows.app" "$APP"; prova "rimessa, si riparte" apri "Prova Programma" ff00ff
  chiudi_app; spegni; mv "$APP" "/Applications/Programmi Windows.app"; APP="/Applications/Programmi Windows.app"; posti
}
componenti() {   # solo con il catalogo finto (prove/componenti-finti): niente di Microsoft, nessuno scaricamento
  local C="$T/componenti"; cp -R "$Q/componenti-finti" "$C"; cp "$N/hmlfinta.dll" "$C/"; : > "$C/chiamate.txt"; launchctl setenv HML_COMPONENTI "$C"
  niente() { test ! -s "$C/chiamate.txt"; }
  togli_finta() { rm -f "$B/Programmi/drive_c/windows/system32/hmlfinta.dll" "$B/Programmi/componenti-finti/finto-vc"; : > "$C/chiamate.txt"; }
  sessione "creazione: la casella dei componenti essenziali c'è ed è spenta di base"
  prova "Programmi creato e programma installato" installa "Installa Prova Manca.exe" Programmi "Prova Manca"
  prova "la domanda aveva la casella" grep -q 'casella: Prepara anche i componenti essenziali di Windows (scaricati da Microsoft)' "$D"
  prova "spenta: non si scarica niente" niente

  sessione "riconoscimento: senza «Accetto» non si scarica niente"
  rispondi "licenza=Non ora" "avviatore=Chiudi"; segna; open "$AV/Prova Manca.app"
  prova "la DLL mancante è riconosciuta e porta al componente giusto" aspetta 90 dopo 'riconosciuto .*hmlfinta.dll.* -> .*hmlfinta.dll=finto-vc'
  prova "propone il componente con la licenza" aspetta 30 dopo 'domanda licenza: .*A «Prova Manca» serve Librerie finte \(prova\) di Microsoft. Vuoi scaricarlo da Microsoft'
  prova "risposto «Non ora»" aspetta 10 dopo 'risposta licenza: Non ora'; prova "e lo spiega" aspetta 30 dopo 'domanda avviatore: «Prova Manca» non può partire senza'
  prova "nessuno scaricamento" niente; prova "nessun consenso salvato" test ! -e "$B/componenti-di-microsoft.json"

  sessione "con «Accetto» e «da solo»: scarica, installa e riapre"
  rispondi "licenza=Accetto" "licenza.casella=1" "avviatore=Chiudi"; segna; open "$AV/Prova Manca.app"
  prova "installato da solo, con la dipendenza" aspetta 150 dopo 'installato da solo finto-base,finto-vc per Prova Manca'
  prova "prima la dipendenza, sempre con la licenza accettata" test "$(awk '{print $2, $3}' "$C/chiamate.txt" | tr '\n' ' ')" = "finto-base --accetto-licenza finto-vc --accetto-licenza "
  prova "il programma riparte e si vede" aspetta 90 vede 00ffff; pkill -f 'Prova Manca'; aspetta 30 nonvede 00ffff
  prova "consenso salvato per l'utente" grep -q '"sempre" : true' "$B/componenti-di-microsoft.json"
  prova "scelte e registri nella cartella dell'ambiente" bash -c "grep -q finto-vc '$B/Programmi/hackmate-componenti/scelte.json' && ls '$B/Programmi/hackmate-componenti/registri/'*finto-vc.log"

  sessione "la volta dopo fa da solo, senza domande"
  togli_finta; rispondi "avviatore=Chiudi"; segna; open "$AV/Prova Manca.app"
  prova "riconosciuto e installato senza chiedere" aspetta 150 dopo 'installato da solo finto-vc per Prova Manca'; prova "nessuna domanda" bash -c "! tail -n +$((SEGNO + 1)) '$D' | grep -q 'domanda licenza'"
  prova "e riparte" aspetta 90 vede 00ffff; pkill -f 'Prova Manca'; aspetta 30 nonvede 00ffff

  sessione "il consenso si toglie"
  comando "consenso-via x"; aspetta 10 grep -q 'consenso componenti tolto' "$D"; togli_finta; rispondi "licenza=Non ora" "avviatore=Chiudi"; segna; open "$AV/Prova Manca.app"
  prova "tolto il consenso, chiede di nuovo" aspetta 90 dopo 'risposta licenza: Non ora'; prova "e senza «Accetto» niente" niente

  sessione "aperto dall'app senza installarlo"
  cp "$N/manca.exe" "$HOME/Desktop/"; rispondi "ambiente=Programmi" "licenza=Non ora"; segna; open "$HOME/Desktop/manca.exe"
  prova "anche dall'app: riconosciuto" aspetta 120 dopo 'riconosciuto hmlfinta.dll'; prova "con la domanda della licenza" aspetta 30 dopo 'risposta licenza: Non ora'; prova "niente scaricato" niente

  sessione "la finestra «Componenti di Windows…»"
  segna; comando "componenti Programmi"; prova "si apre e legge l'elenco" aspetta 60 dopo 'finestra componenti Programmi: 4 nel catalogo, 1 installati'
  comando "foto $T/finestra.png"; aspetta 10 test -s "$T/finestra.png"; mkdir -p foto; cp "$T/finestra.png" foto/componenti.png
  rispondi "licenza=Non ora"; segna; comando "essenziali Programmi"; prova "a mano, senza «Accetto»: niente" aspetta 20 dopo 'componenti a mano: licenza non accettata'; prova "nessuno scaricamento" niente
  rispondi "licenza=Accetto"; segna; comando "essenziali Programmi"; prova "a mano, con «Accetto»: installa gli essenziali che mancano" aspetta 120 dopo 'finestra componenti Programmi: 4 nel catalogo, 2 installati'
  prova "solo quello che mancava" test "$(awk '{print $2, $3}' "$C/chiamate.txt" | tr '\n' ' ')" = "finto-vc --accetto-licenza "

  sessione "creazione con la casella accesa"
  : > "$C/chiamate.txt"; rispondi "ambiente=Giochi" "ambiente.casella=1" "licenza=Accetto"; segna; open "$HOME/Downloads/Installa Prova Gioco.exe"   # non con installa(): riscrive le risposte
  prova "Giochi creato e programma installato" eval 'aspetta 420 dopo "finito Installa Prova Gioco.exe" && [ -d "$AV/Prova Gioco.app" ]'; prova "con i componenti essenziali" dopo 'essenziali in Giochi: 2 di 2'
  prova "la casella accesa e la licenza chiesta" eval 'dopo "risposta ambiente: Giochi con la casella" && dopo "risposta licenza: Accetto"' 
  prova "dopo la licenza accettata" test "$(awk '{print $2, $3}' "$C/chiamate.txt" | tr '\n' ' ')" = "finto-base --accetto-licenza finto-vc --accetto-licenza "
  echo "-- chiamate agli script finti"; cat "$C/chiamate.txt"; cp "$C/chiamate.txt" "$R/"; cp -R "$B/Programmi/hackmate-componenti" "$R/componenti-Programmi" 2>/dev/null
}
script() {   # i file .bat e .cmd: scritti qui, con CRLF e accenti nella pagina dei comandi di Windows (0x8a è «è», 0x85 è «à»)
  local S="$HOME/Documents/Prove script" C X="$HOME/Downloads/scaricato.bat"; C="$S/Con spazi d'è (prova)"; mkdir -p "$C"
  printf '@echo off\r\necho ciao dal bat> scritto.txt\r\necho Perch\x8a no: citt\x85 e caff\x8a\r\necho riga di errore 1>&2\r\n' > "$S/scrive.bat"
  printf '@echo off\r\necho primo=[%%~1]\r\necho secondo=[%%~2]\r\necho tutti=%%*\r\necho cartella=%%CD%%\r\n' > "$C/mio script.cmd"
  printf '@echo off\r\necho sto per fallire\r\nexit /b 3\r\n' > "$S/fallisce.bat"
  printf '@echo off\r\necho parto\r\n:giro\r\nset /a n+=1 > nul\r\ngoto giro\r\n' > "$S/lungo.bat"
  printf '@echo off\r\necho dalla console> console.txt\r\n' > "$S/console.bat"
  sessione "doppio clic su un .bat: ambiente di base"
  prova "doppio clic: .bat e .cmd si aprono con la nostra app" test "$(g predefinita bat)|$(g predefinita cmd)" = "Programmi Windows.app|Programmi Windows.app"
  segna; open "$S/scrive.bat"
  prova ".bat aperto con «open»: Programmi creato da zero e script eseguito" aspetta 420 dopo 'script finito scrive.bat in Programmi: codice 0'
  prova "in «Programmi», senza domande e senza creare Giochi" eval '! dopo "domanda ambiente" && [ ! -e "$B/Giochi" ]'
  prova "lavora nella cartella del file" test "$(tr -d '\r' < "$S/scritto.txt")" = "ciao dal bat"
  prova "testo con accenti, scritto da cmd nella sua pagina, letto bene" dopo 'script riga: Perchè no: città e caffè'
  prova "e gli errori a parte" dopo 'script err: riga di errore'
  sessione "un .cmd con spazi e accenti nel percorso, e gli argomenti"
  segna; open "$C/mio script.cmd"
  prova ".cmd aperto con «open»" aspetta 120 dopo 'script finito mio script.cmd in Programmi: codice 0'; prova "senza argomenti" dopo 'script riga: primo=\[\]'
  prova "nella sua cartella" dopo "script riga: cartella=Z:.*Prove script.Con spazi d"; grep 'cartella=' "$D" | tail -1
  segna; comando "script $C/mio script.cmd|uno \"due tre\" quattro"
  prova "con gli argomenti di «Esegui di nuovo»" aspetta 60 dopo 'script finito mio script.cmd in Programmi: codice 0'
  prova "il primo" dopo 'script riga: primo=\[uno\]'; prova "il secondo, con lo spazio" dopo 'script riga: secondo=\[due tre\]'; prova "tutti come scritti, virgolette comprese" dopo 'script riga: tutti=uno "due tre" quattro'
  sessione "uno script che fallisce"
  segna; open "$S/fallisce.bat"; prova "codice di uscita 3" aspetta 60 dopo 'script finito fallisce.bat in Programmi: codice 3'; prova "e quello che ha scritto" dopo 'script riga: sto per fallire'
  sessione "fermare uno script"
  segna; open "$S/lungo.bat"; aspetta 60 dopo 'script riga: parto'; sleep 2; comando "foto $T/script.png"; aspetta 10 test -s "$T/script.png"; mkdir -p foto; cp "$T/script.png" foto/script.png
  comando "ferma-script x"; prova "il bottone «Ferma» lo ferma" aspetta 30 dopo 'script finito lungo.bat in Programmi: codice .*\(fermato\)'
  sessione "l'ambiente si sceglie nelle Impostazioni"
  comando "ambiente-script Giochi"; prova "«Giochi» scelto e ricordato" aspetta 10 grep -q '"ambiente" : "Giochi"' "$B/impostazioni-script.json"
  comando "foto $T/impostazioni.png"; aspetta 10 test -s "$T/impostazioni.png"; cp "$T/impostazioni.png" foto/impostazioni.png
  segna; open "$S/scrive.bat"; prova "eseguito in Giochi, creato da zero" aspetta 420 dopo 'script finito scrive.bat in Giochi: codice 0'; prova "l'ambiente Giochi c'è" test -d "$B/Giochi/drive_c"
  comando "ambiente-script chiedi"; aspetta 10 grep -q '"ambiente" : "chiedi"' "$B/impostazioni-script.json"
  rispondi "ambiente-script=Programmi"; segna; open "$S/scrive.bat"; prova "«Chiedi ogni volta»: chiede" aspetta 30 dopo 'domanda ambiente-script'; prova "ed esegue dove si è risposto" aspetta 60 dopo 'script finito scrive.bat in Programmi: codice 0'
  rispondi "ambiente-script=Annulla"; segna; open "$S/scrive.bat"; prova "chiede ancora" aspetta 30 dopo 'risposta ambiente-script: Annulla'; sleep 5; prova "e con «Annulla» non esegue" eval '! dopo "script scrive.bat in"'
  comando "ambiente-script Programmi"; prova "di nuovo «Programmi»" aspetta 10 grep -q '"ambiente" : "Programmi"' "$B/impostazioni-script.json"
  sessione "uno script scaricato da Internet"
  cp "$S/scrive.bat" "$X"; xattr -w com.apple.quarantine "0081;$(printf %x "$(date +%s)");Safari;" "$X"; rm -f "$HOME/Downloads/scritto.txt"
  rispondi "script-internet=Annulla"; segna; open "$X"; prova "chiede, con il nome" aspetta 30 dopo 'domanda script-internet: «scaricato.bat» viene da Internet'
  prova "e le prime righe" eval 'dopo "^@echo off" && dopo "^echo Perchè no: città e caffè"'; sleep 5; prova "con «Annulla» non esegue" test ! -e "$HOME/Downloads/scritto.txt"
  rispondi "script-internet=Esegui"; segna; open "$X"; prova "con «Esegui» esegue" aspetta 60 dopo 'script finito scaricato.bat in Programmi: codice 0'; prova "e scrive" test -e "$HOME/Downloads/scritto.txt"
  rispondi "script-internet=Annulla"; segna; open "$X"; prova "la volta dopo non chiede più" aspetta 60 dopo 'script finito scaricato.bat in Programmi: codice 0'; prova "nessuna domanda" eval '! dopo "domanda script-internet"'
  prova "gli script fatti sul Mac non chiedono" test "$(grep -c 'domanda script-internet' "$D")" = 2
  sessione "nella console di Wine"
  comando "uscita-script console"; prova "scelta la console" aspetta 10 grep -q '"uscita" : "console"' "$B/impostazioni-script.json"
  segna; open "$S/console.bat"; prova "si apre la console di Wine" aspetta 60 dopo 'script console.bat in Programmi \(console\)'; prova "e lo script lavora" aspetta 60 test -s "$S/console.txt"
  sleep 3; echo "finestre: $(g elenco x | grep -vi -e 'Programmi Windows' -e Dock -e Finder | head -5 | tr '\n' ';')"
  WINEPREFIX="$B/Programmi" "$APP/Contents/Resources/motore/bin/wineserver" -k; prova "chiusa la console, l'app se ne accorge" aspetta 30 dopo 'script finito console.bat in Programmi: console chiusa'
  comando "uscita-script finestra"; aspetta 10 grep -q '"uscita" : "finestra"' "$B/impostazioni-script.json"
}

copie_con() { grep -l "$1" "$B/Copie del registro/Programmi"/*/system.reg 2>/dev/null; }     # le copie del registro che conoscono già quel programma
registra() { /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"; sleep 3; }     # quello che fa il Finder quando si sposta un'app
# Le icone fatte dall'app di prima, in ~/Applications, passano in Applicazioni. Prova Programma è aperto, Prova Gioco no
passaggio() {
  local s1; sessione "le icone passano da ~/Applications ad Applicazioni"
  pkill -f 'Prova Gioco.programma.exe'; aspetta 20 test -z "$(pgrep -f 'Prova Gioco.app/Contents/MacOS/avvia')"; mv "$AVM/Prova Gioco.app" "$AVM/Il mio gioco.app"; echo mio > "$AVM/appunti.txt"; s1=$(impronte "$AVM/Il mio gioco.app")
  defaults write com.apple.dock persistent-apps -array-add "<dict><key>tile-data</key><dict><key>file-data</key><dict><key>_CFURLString</key><string>file://$(echo "$AVM/Prova Programma.app/" | sed 's/ /%20/g')</string><key>_CFURLStringType</key><integer>15</integer></dict></dict></dict>"; killall Dock; sleep 8
  prova "prima dell'app nuova sono ancora lì" test -d "$AVM/Il mio gioco.app" -a ! -e "$AVC"; app; sleep 2
  prova "l'icona rinominata è passata con il suo nome, uguale" test "$(impronte "$AVC/Il mio gioco.app")" = "$s1" -a ! -e "$AVM/Il mio gioco.app"; prova "quella del programma aperto aspetta" test -d "$AVM/Prova Programma.app" -a ! -e "$AVC/Prova Programma.app"; prova "il programma resta aperto" vede ff00ff
  chiudi_app; pkill -f 'Prova Programma.programma.exe'; sleep 6; app; sleep 2; prova "a programma chiuso passa anche lei" test -d "$AVC/Prova Programma.app" -a ! -e "$AVM/Prova Programma.app"; prova "i file dell'utente restano" test "$(cat "$AVM/appunti.txt")" = mio
  AV=$AVC; prova "senza doppioni" test "$(find "$AVC" -maxdepth 1 -name '*.app' | wc -l)" -eq 2; prova "si apre da lì" apri "Il mio gioco" 0000ff; pkill -f 'Prova Gioco.programma.exe'
  # un'icona messa nel Dock quando stava nella cartella di prima
  segna; if entro 20 osascript -e 'tell application "System Events" to tell process "Dock" to click UI element "Prova Programma" of list 1'; then aspetta 60 dopo 'avviato Prova Programma' && nota "Dock: l'icona messa prima apre ancora il programma" || nota "Dock: l'icona messa prima non apre più"; else nota "Dock: clic non misurabile qui"; fi
  killall Dock; sleep 8; echo "nel Dock: $(defaults read com.apple.dock persistent-apps | grep -o '"_CFURLString" = .*Prova.*' | tr '\n' ' ')"; segna; pkill -f 'Prova Programma.programma.exe'; sleep 5; entro 20 osascript -e 'tell application "System Events" to tell process "Dock" to click UI element "Prova Programma" of list 1'; aspetta 60 dopo 'avviato Prova Programma' && nota "Dock riavviato: apre" || nota "Dock riavviato: non apre"
  chiudi_app; mv "$AVM/appunti.txt" "$T/"; app; sleep 2; prova "la cartella di prima, vuota, sparisce" test ! -e "$AVM"; mv "$AVC/Il mio gioco.app" "$AVC/Prova Gioco.app"; chiudi_app
}
# Dove vanno le icone se la cartella in Applicazioni è di un altro utente, o se in Applicazioni non si può scrivere
posti() {
  local s1; sessione "la cartella delle icone è di un altro utente"
  chiudi_app; spegni; registra; sudo mv "$AVC" "$T/mie"; sudo mkdir "$AVC"; sudo cp -R "$T/mie/Prova Programma.app" "$AVC/"; sudo chown -R root:wheel "$AVC"; s1=$(impronte "$AVC"); : > "$D"; AV=$AVM
  prova "le nostre vanno in ~/Applications" installa "Prova Pacchetto.msi" Programmi "Prova Pacchetto"; prova "tutte" test -d "$AVM/Prova Programma.app"; prova "quelle dell'altro utente non si toccano" test "$(impronte "$AVC")" = "$s1"; prova "si aprono" apri "Prova Pacchetto" ffff00
  segna; rispondi "rimuovi=Rimuovi"; comando "rimuovi Prova Programma"; aspetta 120 dopo 'rimozione di Prova Programma: tolto'; prova "togliendo un programma sparisce solo la nostra" test ! -e "$AVM/Prova Programma.app" -a "$(impronte "$AVC")" = "$s1"
  sessione "in Applicazioni non si può scrivere"
  chiudi_app; spegni; sudo mv "$AVC" "$T/altrui"; sudo chmod 555 /Applications; prova "la prova vale: non si può scrivere" test ! -w /Applications; prova "le icone vanno in ~/Applications, senza chiedere password" installa "Installa Prova Programma.exe" Programmi "Prova Programma"; prova "niente in Applicazioni" test ! -e "$AVC"
  chiudi_app; spegni; sudo chmod 775 /Applications; app; sleep 2; AV=$AVC; prova "quando si può di nuovo, passano in Applicazioni" test -d "$AVC/Prova Programma.app" -a -d "$AVC/Prova Pacchetto.app" -a ! -e "$AVM"
  sessione "l'app e la cartella hanno lo stesso nome"
  s1=$(impronte "$AVC"); chiudi_app; ditto "$APP" "$T/copia/Programmi Windows.app"; entro 90 osascript -e "tell application \"Finder\" to duplicate (POSIX file \"$T/copia/Programmi Windows.app\" as alias) to (POSIX file \"/Applications\" as alias) with replacing" > "$T/finder.txt" 2>&1; head -2 "$T/finder.txt"
  prova "rimettendo l'app con il Finder la cartella delle icone resta" test "$(impronte "$AVC")" = "$s1" -a -d "$APP/Contents"; prova "e l'icona apre il programma" apri "Prova Programma" ff00ff
}
. "$Q/office/prova.sh"; . "$Q/office/vero.sh"
"$G"
