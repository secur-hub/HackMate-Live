#!/bin/bash
# Outlook classico dentro l'app: gruppo «outlook» di prove/prova.sh (lo carica ALTRE_PROVE), dal giro prova-programmi-outlook.yml.
# Installa Office con anche Outlook, poi: senza posta, con il profilo vuoto di /PIM, e con una casella inventata su un server che gira nello
# stesso Mac (server.sh). Nessun account vero. Se la finestra resta ferma si legge chi aspetta. Le pagine che non si conoscono si fotografano e non si toccano. Tutto questo sta solo nella prova.
K="$(cd "$(dirname "$ALTRE_PROVE")" && pwd)"; NP=${POSTA_EXE:?}; PO="$RUNNER_TEMP/posta"; OL='C:\Program Files\Microsoft Office\root\Office16\OUTLOOK.EXE'
nome_di() { case $1 in Word) echo WINWORD ;; Excel) echo EXCEL ;; Outlook) echo OUTLOOK ;; *) echo POWERPNT ;; esac; }
classe_di() { case $1 in Word) echo OpusApp ;; Excel) echo XLMAIN ;; Outlook) echo rctrl_renwnd32 ;; *) echo PPTFrameClass ;; esac; }
posta() { entro 60 wine_qui "$NP" "$@" | tr -d '\r'; }
solo_office() { finestre_win | grep -vE '^explorer|^schermo|^ufficio' ; }
chiudi_outlook() { pkill -9 -f 'Office16.OUTLOOK.EXE'; sleep 4; }
# Come lo avvia l'app, ma con argomenti nostri e un registro di Wine da leggere se cade
avvia_outlook() { # nome argomenti…
  local n=$1; shift; REG="$R/outlook-$n.log"
  WINEPREFIX="$B/Programmi" WINEMSYNC=1 WINEDEBUG="${CANALI:-err+all,fixme+all}" WINEDLLOVERRIDES='winemenubuilder.exe=d' WINEDLLPATH_FIRST="$APP/Contents/Resources/motore/lib/wine-wined3d" DYLD_INSERT_LIBRARIES="${LIBRERIA:-}" \
    "$APP/Contents/Resources/motore/bin/wine" "$OL" "$@" > "$REG" 2>&1 < /dev/null &
}
FILI() { cat <<'P'
import re, sys          # dalle pile di winedbg solo Outlook: intero il filo che tiene le finestre, degli altri l'inizio
t = open(sys.argv[1], encoding="utf-8", errors="replace").read(); n = 0; visti = {}
for p in re.split(r"(?m)^(?=Backtracing for thread)", t)[1:]:
    if "outlook" not in p.split("\n", 1)[0].lower(): continue
    r = [re.sub(r"\(.*?\) ?|0x[0-9a-f]+ ?|\[[^\]]*\]", "", x)[:110].strip() for x in p.split("\n")[1:] if re.match(r"\s*(=>)?\d+ ", x)]
    r = [re.sub(r"^(=>)?\s*\d+ ", "", x) for x in r]; n += 1
    if n == 1: print("  filo delle finestre:"); [print("    " + x) for x in r[:45]]
    else: k = " < ".join(r[:7]); visti[k] = visti.get(k, 0) + 1
for k, q in sorted(visti.items(), key=lambda x: -x[1])[:25]: print(f"  {q} fili: {k[:420]}")
P
}
# La finestra c'è ma è vuota: Outlook lavora o aspetta, e chi?
fermo_dove() {
  local p a b; p=$(pgrep -f 'Office16.OUTLOOK.EXE' | head -1); a=$(ps -o time= -p "$p"); sleep 10; b=$(ps -o time= -p "$p"); echo "  processore usato: $a, dopo 10 s $b"
  sample "$p" 3 -mayDie 2>/dev/null | awk '/Call graph/{f=1} /Binary Images/{exit} f' | cut -c1-150 | head -45
  WINEDEBUG=-all entro 200 wine_qui winedbg --command 'bt all' > "$T/pile.txt" 2>/dev/null; echo "  pile lette: $(grep -c '^Backtracing' "$T/pile.txt")"; FILI > "$T/fili.py"; python3 -I "$T/fili.py" "$T/pile.txt"
}
perche() { # che cosa dice Wine dei pezzi che usa la posta: prima le cadute, poi le funzioni mancanti
  [ -f "${REG:-}" ] || return 0; echo "-- registro di Wine: $(basename "$REG")"; grep -aE 'Unhandled|unimplemented function|c0000005|EXCEPTION' "$REG" | cut -c1-220 | head -12
  grep -aiE ':(mapi|rpc|ole|crypt|chain|secur32|schannel|ntlm|cred|winhttp|wininet|winsock|dnsapi|webservices|combase)[a-z0-9]*:' "$REG" | sed -E 's/^[0-9a-f]+://; s/0x[0-9a-f]+|[0-9A-F]{8,}/N/g' | sort | uniq -c | sort -rn | cut -c1-210 | head -40; echo '-- e il resto, senza il disegno'; grep -aE '(fixme|err|warn):' "$REG" | grep -vE ':(d3d|d2d|dwrite|dxgi|d3d11|wincodecs|win|macdrv)' | sed -E 's/^[0-9a-f]+://; s/0x[0-9a-f]+|[0-9A-F]{8,}/N/g' | sort | uniq -c | sort -rn | cut -c1-200 | head -45; }
# Guarda per un po' che cosa mostra Outlook. Le tre pagine della privacy le passa «avanti»; davanti a tutto il resto non preme niente.
# Esce: 0 finestra principale, 1 qualcos'altro (ALTRO ha la riga), 2 niente
guarda_outlook() { # nome secondi
  local t i=0 q prima='' x; t=$(ora_ms); ALTRO=
  while [ $i -lt "$2" ]; do
    solo_office > "$T/ora.txt"; q=$(cut -c1-150 "$T/ora.txt"); [ "$q" = "$prima" ] || { echo "  $(passati "$t") s:"; echo "$q" | sed 's/^/    /'; prima=$q; }
    ALTRO=$(grep -iE '^OUTLOOK' "$T/ora.txt" | grep -vE '\[(rctrl_renwnd32|MsoSplash|SysShadow|tooltips_class32|MSO_[A-Z_]*SHADOW[A-Z_]*)\]' | head -1)
    case "$ALTRO" in *"'Microsoft rispetta la tua privacy"*|*"'Come migliorare assieme'"*|*"'Ottimizzazione delle esperienze'"*) avanti Outlook; ALTRO=; sleep 10; i=$((i + 30)); continue ;; esac
    if [ -n "$ALTRO" ] && [ $i -gt 25 ]; then nota "$1: dopo $(passati "$t") s mostra $(echo "$ALTRO" | cut -c1-120)"; x=$(echo "$ALTRO" | rett); fotografa "outlook-$1" "$x"; g leggi "$x" | cut -d' ' -f3- | cut -c1-110 | head -30; return 1; fi
    if grep -q '\[rctrl_renwnd32\]' "$T/ora.txt" && [ $i -gt 25 ]; then x=$(finestra_di Outlook | rett); g leggi "$x" > "$T/letto.txt"
      if [ "$(wc -l < "$T/letto.txt")" -ge 5 ]; then ok "Outlook, $1: finestra principale disegnata" "vista dopo $(passati "$t") s"; fotografa "outlook-$1" "$x"; cut -d' ' -f3- "$T/letto.txt" | cut -c1-90 | head -40 | tr '\n' '|'; echo; return 0; fi; fi
    [ $i -lt 20 ] || acceso Outlook || { no "Outlook, $1: è uscito da solo dopo $(passati "$t") s"; perche; return 2; }
    sleep 5; i=$((i + 7))
  done
  if grep -q '\[rctrl_renwnd32\]' "$T/ora.txt"; then no "Outlook, $1: la finestra c'è ma resta vuota per $2 s"; fermo_dove; else no "Outlook, $1: in $2 s nessuna finestra"; fi; fotografa "outlook-$1"; perche; return 2
}
nuova_finestra() { # nome titolo argomenti…: chiede una cosa a Outlook già aperto e aspetta una finestra con quel titolo
  local n=$1 q=$2 t x; shift 2; t=$(ora_ms); avvia_outlook "$n" "$@"
  if aspetta 90 finestra_di Outlook "$q"; then ok "Outlook: $n" "$(passati "$t") s"; sleep 10; x=$(finestra_di Outlook "$q" | rett); fotografa "outlook-$n" "$x"; g leggi "$x" | cut -d' ' -f3- | cut -c1-90 | head -25 | tr '\n' '|'; echo; return 0; fi
  no "Outlook: $n"; solo_office | cut -c1-150; fotografa "outlook-$n"; perche; return 1; }
# Che cosa si sono detti Outlook e il server finto: solo i nomi dei comandi e delle risposte, mai quello che c'è scritto accanto
dialogo() { echo "-- sul server, dopo la password:"; tail -n +$((RIGHE + 1)) "$PO/server.log" | grep -aoE 'CAPABILITY|LOGIN failed|LOGIN|AUTHENTICATE [A-Z0-9-]+|AUTH [A-Z0-9-]+|STARTTLS|SELECT|LIST|LOGOUT|EHLO|SSL[A-Za-z]*Exception[^,]{0,80}|certificate_[a-z]+' | sort | uniq -c | sort -rn | head -25; }
in_casella() { curl -sS -K "$PO/curl.txt" "imaps://localhost:3993/INBOX?SUBJECT%20$1" 2>/dev/null | grep -q '[0-9]'; }
quanti() { curl -sS -K "$PO/curl.txt" 'imaps://localhost:3993/' -X 'STATUS INBOX (MESSAGES)' 2>/dev/null | tr -d '\r' | head -1; }

# Ogni caso parte da Office appena installato: una copia istantanea dell'ambiente, mai aperta da nessuno
da_capo() { chiudi_app; spegni; WINEPREFIX="$B/Programmi" "$APP/Contents/Resources/motore/bin/wineserver" -w; if [ -d "$HOME/intatto" ]; then mv "$B/Programmi" "$HOME/usato-$RANDOM"; else mv "$B/Programmi" "$HOME/intatto"; fi; cp -cR "$HOME/intatto" "$B/Programmi"; }
IC="Outlook (classic)"

outlook() {
  local x e d
  PARTE=avvii installa_vero || return; prova "icona di Outlook, con il nome che le dà Microsoft" test -d "$AV/$IC.app"; prova "presa dal programma, non generica" grep -qF "icona vera per $IC" "$D"; da_capo

  sessione "dalla sua icona, senza profilo"
  segna; open "$AV/$IC.app"; sleep 3; REG=$(ls -t "$B"/Registri/*.log | head -1); guarda_outlook "senza profilo" 200; posta figli | head -40; da_capo

  sessione "profilo senza posta, /PIM"
  avvia_outlook pim /PIM Prova; guarda_outlook "profilo vuoto" 200; e=$?
  if [ $e = 0 ]; then
    sleep 60; x=$(finestra_di Outlook | sed -E "s/.*\] '(.*)' .*/\1/"); if [ -z "$x" ]; then no "Outlook: un minuto dopo la finestra non ha ancora il titolo: l'avvio non è finito"; fermo_dove; else ok "Outlook: la finestra ha il suo titolo"; fi
    nuova_finestra calendario "Calendario" /select outlook:calendar; nuova_finestra contatti "Contatti|Persone" /select outlook:contacts; nuova_finestra "messaggio nuovo" "Senza titolo|Messaggio" /c ipm.note
    d="$HOME/Documents/Prova posta.eml"; sed 's/^Subject: .*/Subject: Messaggio da file/' "$K/prova.eml" > "$d"; nuova_finestra "file .eml" "Messaggio da file" /eml "Z:$d"
    chiudi_vero Outlook "la prima volta"; chiudi_outlook; sessione "di nuovo, dalla sua icona"; open "$AV/$IC.app"; guarda_outlook "riaperto dalla sua icona" 180 && chiudi_vero Outlook "riaperto"
  else posta figli | head -40; da_capo; sessione "come sopra, ma dopo Word e le sue pagine della privacy"; apri_vero Word prima; pagine Word 100; chiudi_vero Word prima; avvia_outlook pim2 /PIM Prova; guarda_outlook "profilo vuoto dopo Word" 200
    da_capo; sessione "come sopra, in modalità provvisoria"; avvia_outlook provvisoria /safe /PIM Prova; guarda_outlook "modalità provvisoria" 200; fi
  da_capo

  sessione "server di posta nel Mac"
  bash "$K/server.sh" "$PO" 2>&1 | tee "$T/server.txt"; prova "il server da solo funziona, con curl" grep -q '^server a posto' "$T/server.txt" || return
  posta fidato 3993; posta radice "Z:$PO/ca.der"; posta fidato 3993; posta fidato 3465

  sessione "con la casella di prova"
  cp "$K/posta.prf" "$HOME/Documents/posta.prf"; avvia_outlook prf /importprf "Z:$HOME/Documents/posta.prf"; guarda_outlook "con la casella" 240; e=$?; posta figli | head -40
  if [ $e = 1 ]; then   # la password si batte solo se la chiede per il nostro server, e mai in una pagina di Microsoft
    x=$(echo "$ALTRO" | rett); g leggi "$x" > "$T/letto.txt"
    if grep -qi 'password' "$T/letto.txt" && grep -qiE 'localhost|hackmate' "$T/letto.txt" && ! grep -qi 'microsoft' "$T/letto.txt"; then nota "chiede la password del server di prova: la batto"; posta fuoco; posta scrivi "Z:$PO/password.txt"; posta fuoco; RIGHE=$(wc -l < "$PO/server.log"); posta tasto invio; sleep 12; dialogo; guarda_outlook "dopo la password" 180; e=$?
    else nota "non è la richiesta della password del nostro server: mi fermo qui"; fi; fi
  if [ $e = 0 ]; then
    legge() { local r; r=$(finestra_di Outlook | rett); [ -n "$r" ] && g leggi "$r" | grep -qi "$1"; }
    if aspetta 180 legge 'Primo messaggio'; then ok "il messaggio già in casella è arrivato"; else no "il messaggio in casella non si vede"; perche; fi; solo_office | cut -c1-150; fotografa outlook-posta "$(finestra_di Outlook | rett)"
    printf 'allegato di prova\r\n' > "$HOME/Documents/allegato.txt"; nuova_finestra "messaggio con allegato" "Secondo" /c ipm.note /a "Z:$HOME/Documents/allegato.txt" /m "prova@hackmate.test&subject=Secondo%20messaggio" && { posta tasto alt+s; sleep 15; solo_office | cut -c1-150; }
    if aspetta 120 in_casella Secondo; then ok "inviato: è arrivato nella casella del server"; curl -sS -K "$PO/curl.txt" 'imaps://localhost:3993/INBOX;MAILINDEX=2' | grep -aiE '^(subject|content-type|content-disposition|x-mailer)' | cut -c1-140; if aspetta 180 legge 'Secondo messaggio'; then ok "e Outlook lo riceve"; else no "Outlook non lo mostra"; fi
    else no "il messaggio non è uscito"; quanti; fotografa outlook-invio; perche; fi
  fi
  echo "messaggi sul server: $(quanti)"; perche; chiudi_outlook
}
