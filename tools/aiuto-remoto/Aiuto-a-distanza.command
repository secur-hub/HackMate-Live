#!/bin/bash
# Aiuto a distanza (modo automatico) per il Mac di chi sta al PC.
#
# Si lancia UNA volta con doppio clic. Dopo, a ogni accesso al Mac si apre una finestra del Terminale visibile che
# accende upterm: chi aiuta può chiedere di entrare, ma entra solo se chi sta al PC preme «Fai entrare» nella
# finestra di dialogo che compare sullo schermo. La riga di accesso (ssh) va su un canale privato di ntfy.sh.
#
#   Aiuto-a-distanza.command           installa o aggiorna, e mostra il codice del canale
#   Aiuto-a-distanza.command stato     dice se è installato e acceso
#   Aiuto-a-distanza.command togli     toglie tutto (avvio automatico, cartella, upterm acceso)
#
# Solo per i test: --prova (nessuna domanda SI, nessun avvio automatico caricato, ok dato con un file).

VERSIONE=1
CARTELLA="$HOME/.hackmate-aiuto"
ETICHETTA="org.hackmate.aiuto"
PLIST="$HOME/Library/LaunchAgents/$ETICHETTA.plist"
SERVER="${HML_AIUTO_SERVER:-wss://uptermd.upterm.dev}"
NTFY="${HML_AIUTO_NTFY:-https://ntfy.sh}"
MINUTI_RIPROVA=120

PROVA=0
COMANDO=""
for a in "$@"; do
    case "$a" in
        --prova) PROVA=1 ;;
        *) [ -z "$COMANDO" ] && COMANDO="$a" ;;
    esac
done

pausa() {
    # Con il doppio clic la finestra resta aperta finché non si preme Invio.
    if [ "$PROVA" = 0 ] && [ -t 0 ] && [ -z "$HML_AIUTO_NO_PAUSA" ]; then
        echo
        printf 'Premi Invio per chiudere. '
        read -r _
    fi
}

esci() { echo; echo "$1"; pausa; exit "${2:-1}"; }

sistema() {
    case "$(uname -s)" in
        Darwin) OS=darwin ;;
        Linux) OS=linux ;;
        *) OS="" ;;
    esac
    case "$(uname -m)" in
        x86_64|amd64) ARCH=amd64 ;;
        arm64|aarch64) ARCH=arm64 ;;
        *) ARCH="" ;;
    esac
}

canale_leggi() { [ -f "$CARTELLA/canale" ] && head -n 1 "$CARTELLA/canale"; }

pid_acceso() {
    # Stampa il pid della finestra accesa, se c'è.
    [ -f "$CARTELLA/acceso.pid" ] || return 1
    p="$(head -n 1 "$CARTELLA/acceso.pid")"
    case "$p" in ''|*[!0-9]*) return 1 ;; esac
    kill -0 "$p" 2>/dev/null || return 1
    echo "$p"
}

# ---------------------------------------------------------------- installazione

spiega() {
    clear 2>/dev/null
    cat <<'TESTO'
==================================================================
                     AIUTO A DISTANZA
==================================================================

Questo programma serve a farti aiutare a distanza sul Terminale
di questo Mac, senza rifare ogni volta la procedura.

Cosa fa, se scrivi SI:
  - mette il programma upterm nella cartella .hackmate-aiuto
    della tua cartella utente;
  - a ogni accensione del Mac (quando entri con il tuo utente)
    apre da solo una finestra del Terminale con la scritta
    «Aiuto a distanza acceso»;
  - manda la riga per collegarsi a un canale privato su ntfy.sh
    (un servizio pubblico di notifiche): il nome del canale è un
    codice segreto che ti mostro alla fine e che mandi UNA volta
    a chi ti aiuta. Nel canale passa solo quella riga, mai password;
  - quando chi ti aiuta chiede di entrare, ti compare sullo schermo
    una finestra con due pulsanti: entra SOLO se premi
    «Fai entrare». Se premi «Non entrare», o non rispondi entro
    2 minuti, non entra. Quando è dentro vedi tutto quello che fa
    nella finestra del Terminale.

Come si spegne:
  - per oggi: chiudi la finestra «Aiuto a distanza acceso»;
  - per sempre: lancia di nuovo questo file con «togli»
    (sh Aiuto-a-distanza.command togli), toglie tutto.

Installalo solo se sei tu a volerlo.
TESTO
    echo
    printf 'Per installare scrivi SI e premi Invio (altro = esci): '
    read -r risposta
    case "$risposta" in
        SI|Si|si|sì|Sì|SÌ) ;;
        *) esci "Non ho installato niente." 0 ;;
    esac
}

scarica_upterm() {
    sistema
    [ -n "$OS" ] && [ -n "$ARCH" ] || esci "Questo computer non è supportato ($(uname -s) $(uname -m))."
    tmp="$(mktemp -d "${TMPDIR:-/tmp}/hml-aiuto.XXXXXX")" || esci "Non riesco a creare una cartella temporanea."
    url="https://github.com/owenthereal/upterm/releases/latest/download/upterm_${OS}_${ARCH}.tar.gz"
    echo "Scarico upterm ($OS $ARCH)..."
    if ! curl -fsSL --retry 3 --max-time 180 -o "$tmp/upterm.tar.gz" "$url"; then
        rm -rf "$tmp"
        esci "Non riesco a scaricare upterm: controlla che Internet funzioni e riprova."
    fi
    mkdir -p "$tmp/x"
    if ! tar xzf "$tmp/upterm.tar.gz" -C "$tmp/x" || [ ! -f "$tmp/x/upterm" ]; then
        rm -rf "$tmp"
        esci "Il file di upterm scaricato non è giusto: riprova più tardi."
    fi
    chmod 755 "$tmp/x/upterm"
    if [ "$OS" = darwin ]; then
        xattr -d com.apple.quarantine "$tmp/x/upterm" 2>/dev/null
    fi
    if ! "$tmp/x/upterm" version >/dev/null 2>&1; then
        rm -rf "$tmp"
        esci "upterm non parte su questo Mac: manda una foto di questa finestra a chi ti aiuta."
    fi
    mv -f "$tmp/x/upterm" "$CARTELLA/upterm"
    if [ -f "$tmp/x/etc/known_hosts/uptermd.upterm.dev" ]; then
        # Chiave del server di upterm, così non chiede «Are you sure you want to continue connecting».
        grep -v '^#' "$tmp/x/etc/known_hosts/uptermd.upterm.dev" | grep . > "$CARTELLA/known_hosts"
    fi
    rm -rf "$tmp"
    echo "upterm pronto: $("$CARTELLA/upterm" version 2>/dev/null | head -n 1)"
}

scrivi_plist() {
    mkdir -p "$HOME/Library/LaunchAgents"
    cat > "$PLIST" <<FINE
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>$ETICHETTA</string>
	<key>ProgramArguments</key>
	<array>
		<string>/bin/bash</string>
		<string>$CARTELLA/aiuto.sh</string>
		<string>finestra</string>
	</array>
	<key>RunAtLoad</key>
	<true/>
	<key>LimitLoadToSessionType</key>
	<string>Aqua</string>
	<key>StandardOutPath</key>
	<string>$CARTELLA/avvio.txt</string>
	<key>StandardErrorPath</key>
	<string>$CARTELLA/avvio.txt</string>
</dict>
</plist>
FINE
}

installa() {
    sistema
    if [ "$PROVA" = 0 ]; then
        [ "$OS" = darwin ] || esci "Questo file è per macOS."
        spiega
    fi
    case "$CARTELLA" in
        *\"*|*\&*|*\<*|*\>*|*\'*) esci "Il nome della cartella utente ha caratteri che non so gestire." ;;
    esac
    mkdir -p "$CARTELLA" || esci "Non riesco a creare $CARTELLA."
    chmod 700 "$CARTELLA"
    scarica_upterm
    if [ ! -f "$CARTELLA/chiave" ]; then
        ssh-keygen -q -t ed25519 -N '' -C hackmate-aiuto -f "$CARTELLA/chiave" || esci "Non riesco a creare la chiave ssh."
    fi
    if [ ! -s "$CARTELLA/canale" ]; then
        c="hml-$(od -An -N12 -tx1 /dev/urandom | tr -d ' \n')"
        case "$c" in hml-????????????????????????) ;; *) esci "Non riesco a creare il codice del canale." ;; esac
        echo "$c" > "$CARTELLA/canale"
        chmod 600 "$CARTELLA/canale"
    fi
    # Il programma stesso resta nella cartella: lo usano l'avvio automatico e la finestra.
    if [ "$0" != "$CARTELLA/aiuto.sh" ]; then
        cp -f "$0" "$CARTELLA/aiuto.sh" || esci "Non riesco a copiare il programma in $CARTELLA."
    fi
    chmod 755 "$CARTELLA/aiuto.sh"
    printf '#!/bin/bash\nexec /bin/bash "%s/aiuto.sh" avvia\n' "$CARTELLA" > "$CARTELLA/avvia.sh"
    chmod 755 "$CARTELLA/avvia.sh"
    if [ "$PROVA" = 1 ]; then
        echo "solo per i test: l'ok si dà con un file" > "$CARTELLA/prova"
    else
        rm -f "$CARTELLA/prova"
    fi
    if [ "$OS" = darwin ]; then
        scrivi_plist
        plutil -lint "$PLIST" >/dev/null || esci "Il file dell'avvio automatico non è giusto."
        if [ "$PROVA" = 0 ]; then
            uid="$(id -u)"
            launchctl bootout "gui/$uid/$ETICHETTA" 2>/dev/null
            # Caricandolo parte subito (se non è già acceso) e poi a ogni accesso.
            launchctl bootstrap "gui/$uid" "$PLIST" 2>/dev/null || launchctl load -w "$PLIST" 2>/dev/null
        fi
    fi
    c="$(canale_leggi)"
    echo
    echo "=================================================================="
    echo
    echo "   Manda questo codice a chi ti aiuta:"
    echo
    printf '          \033[1m%s\033[0m\n' "$c"
    echo
    echo "=================================================================="
    if command -v pbcopy >/dev/null 2>&1 && printf '%s' "$c" | pbcopy 2>/dev/null; then
        echo "Il codice è già copiato: incollalo (Cmd+V) in un messaggio a chi ti aiuta."
    fi
    echo "Basta mandarlo una volta: resta lo stesso."
    echo
    echo "Installato. A ogni accensione si apre la finestra «Aiuto a distanza acceso»."
    echo "Chi ti aiuta entra solo se premi «Fai entrare». Per togliere tutto:"
    echo "  sh ~/.hackmate-aiuto/aiuto.sh togli"
    pausa
    exit 0
}

# ---------------------------------------------------------------- stato e togli

stato() {
    echo "Aiuto a distanza, versione $VERSIONE"
    if [ ! -d "$CARTELLA" ]; then
        echo "Non installato."
        pausa
        exit 0
    fi
    echo "Cartella: $CARTELLA"
    echo "Codice del canale: $(canale_leggi)"
    if [ -x "$CARTELLA/upterm" ]; then
        echo "upterm: $("$CARTELLA/upterm" version 2>/dev/null | head -n 1)"
    else
        echo "upterm: manca"
    fi
    [ -f "$CARTELLA/chiave" ] && echo "Chiave ssh: c'è" || echo "Chiave ssh: manca"
    if [ -f "$PLIST" ]; then
        echo "Avvio automatico: installato ($PLIST)"
        if [ "$(uname -s)" = Darwin ]; then
            if launchctl print "gui/$(id -u)/$ETICHETTA" >/dev/null 2>&1; then
                echo "Avvio automatico: caricato"
            else
                echo "Avvio automatico: non caricato (si carica al prossimo accesso)"
            fi
        fi
    else
        echo "Avvio automatico: no"
    fi
    if p="$(pid_acceso)"; then
        echo "Adesso: ACCESO (finestra aperta)"
    else
        echo "Adesso: spento"
    fi
    if [ -x "$CARTELLA/upterm" ]; then
        "$CARTELLA/upterm" session list 2>/dev/null | grep -i "hackmate-aiuto" | sed 's/^/  sessione: /'
    fi
    [ -f "$CARTELLA/prova" ] && echo "(installazione di prova: l'ok si dà con un file)"
    pausa
    exit 0
}

togli() {
    echo "Tolgo l'aiuto a distanza..."
    if [ "$(uname -s)" = Darwin ]; then
        launchctl bootout "gui/$(id -u)/$ETICHETTA" 2>/dev/null || launchctl unload "$PLIST" 2>/dev/null
    fi
    rm -f "$PLIST"
    c="$(canale_leggi)"
    if p="$(pid_acceso)"; then
        kill "$p" 2>/dev/null
        sleep 1
    fi
    if [ -x "$CARTELLA/upterm" ]; then
        for n in $("$CARTELLA/upterm" session list 2>/dev/null | grep -o 'hackmate-aiuto-[0-9a-z]*' | sort -u); do
            "$CARTELLA/upterm" session stop "$n" >/dev/null 2>&1
        done
    fi
    if [ -n "$c" ]; then
        curl -fsS --max-time 15 -d "spento: aiuto a distanza tolto" "$NTFY/$c" >/dev/null 2>&1
    fi
    if [ -d "$CARTELLA" ]; then
        rm -rf "$HOME/.hackmate-aiuto"
    fi
    echo "Fatto: niente più avvio automatico, cartella tolta, upterm chiuso."
    pausa
    exit 0
}

# ---------------------------------------------------------------- finestra visibile (avvio automatico)

finestra() {
    # Lanciato a ogni accesso: apre la finestra visibile, se non è già aperta.
    if pid_acceso >/dev/null; then
        echo "$(date): già acceso"
        exit 0
    fi
    echo "$(date): apro la finestra"
    if ! /usr/bin/osascript \
        -e "tell application \"Terminal\" to do script \"/bin/bash '$CARTELLA/avvia.sh'\"" \
        -e 'tell application "Terminal" to activate' >/dev/null; then
        echo "$(date): osascript non va, provo con open"
        cp -f "$CARTELLA/avvia.sh" "$CARTELLA/Aiuto-acceso.command"
        chmod 755 "$CARTELLA/Aiuto-acceso.command"
        open -a Terminal "$CARTELLA/Aiuto-acceso.command"
    fi
    exit 0
}

# ---------------------------------------------------------------- avvia (dentro la finestra visibile)

avvia() {
    [ -x "$CARTELLA/upterm" ] || { echo "upterm manca: rilancia Aiuto-a-distanza.command."; exit 1; }
    if p="$(pid_acceso)" && [ "$p" != "$$" ]; then
        echo "L'aiuto a distanza è già acceso in un'altra finestra."
        sleep 5
        exit 0
    fi
    echo "$$" > "$CARTELLA/acceso.pid"
    NOME=""
    # Finestra chiusa: la sessione non deve restare accesa senza finestra.
    trap 'rm -f "$CARTELLA/acceso.pid"; [ -n "$NOME" ] && "$CARTELLA/upterm" session stop "$NOME" >/dev/null 2>&1' EXIT
    trap 'exit 129' HUP
    trap 'exit 143' TERM
    printf '\033]0;Aiuto a distanza acceso\007'
    clear 2>/dev/null
    echo "=================================================================="
    echo " Aiuto a distanza acceso: chi ti aiuta può chiedere di entrare;"
    echo " entra solo se accetti. Per spegnere chiudi questa finestra."
    echo "=================================================================="
    echo
    inizio=$(date +%s)
    rm -f "$CARTELLA/ammesso.pub"
    while :; do
        [ -x "$CARTELLA/upterm" ] || exit 0     # tolto con «togli»
        rm -f "$CARTELLA/sessione-su"
        # Chiave del server presa dal pacchetto di upterm; se manca, la prima la accetta e la ricorda.
        kh="--skip-host-key-check"
        [ -s "$CARTELLA/known_hosts" ] && kh="--known-hosts=$CARTELLA/known_hosts"
        NOME="hackmate-aiuto-$(od -An -N2 -tx1 /dev/urandom | tr -d ' \n')"
        # --accept: niente domanda «Start the session?» in inglese (i file restano spenti da --no-sftp).
        # Comandi, file e porte per chi entra: sempre no (--no-exec --no-sftp --no-forwarding).
        if [ -s "$CARTELLA/ammesso.pub" ]; then
            # Seconda sessione: entra solo la chiave di chi hai accettato, entro 5 minuti; poi il Terminale.
            "$CARTELLA/upterm" host --server "$SERVER" -i "$CARTELLA/chiave" "$kh" \
                --accept --no-exec --no-sftp --no-forwarding --name "$NOME" \
                --authorized-keys "$CARTELLA/ammesso.pub" --join-timeout 5m \
                -- /bin/bash "$CARTELLA/aiuto.sh" dentro
            rc=$?
            rm -f "$CARTELLA/ammesso.pub"
        else
            # Prima sessione: chi entra vede solo l'attesa; «porta» chiede l'ok con la finestra di dialogo.
            "$CARTELLA/upterm" host --server "$SERVER" -i "$CARTELLA/chiave" "$kh" \
                --accept --no-exec --no-sftp --no-forwarding --name "$NOME" \
                -- /bin/bash "$CARTELLA/aiuto.sh" porta
            rc=$?
        fi
        case "$rc" in
            129|130|143|254) exit 0 ;;   # finestra chiusa o Ctrl-C
            20) [ -s "$CARTELLA/ammesso.pub" ] && continue ;;   # ok dato: subito la seconda sessione
        esac
        rm -f "$CARTELLA/ammesso.pub"
        adesso=$(date +%s)
        if [ -f "$CARTELLA/sessione-su" ]; then
            inizio=$adesso
        fi
        if [ "$rc" = 1 ] || [ ! -f "$CARTELLA/sessione-su" ]; then
            if [ $((adesso - inizio)) -ge $((MINUTI_RIPROVA * 60)) ]; then
                echo
                echo "Da 2 ore non riesco a collegarmi: mi fermo. Si riaccende al prossimo accesso."
                echo "(oppure chiudi questa finestra e lancia: sh ~/.hackmate-aiuto/avvia.sh)"
                exit 0
            fi
            echo
            echo "$(date '+%H:%M') Sessione chiusa o rete assente: riprovo tra 30 secondi."
            sleep 30 &
            wait $!
        else
            echo
            echo "$(date '+%H:%M') Sessione finita: ne apro una nuova (con un ok nuovo per chi entra)."
            sleep 3
        fi
    done
}

# ---------------------------------------------------------------- porta e dentro (nelle sessioni upterm)

info() { "$CARTELLA/upterm" session current -o go-template="$1" 2>/dev/null; }

ospiti() {
    n="$(info '{{.GuestCount}}')"
    case "$n" in ''|*[!0-9]*) echo "-1" ;; *) echo "$n" ;; esac
}

chiedi_ok() {
    # $1 = codice di chi chiede (le ultime 6 lettere della sua chiave, entra.sh le mostra uguali).
    # Ritorna 0 solo se chi sta al PC dice di sì. Tutto il resto (No, nessuna risposta, errore) è no.
    msg="Chi ti aiuta chiede di entrare nel Terminale di questo Mac (codice $1). Lo fai entrare?"
    if [ ! -f "$CARTELLA/prova" ] && [ -x /usr/bin/osascript ]; then
        afplay /System/Library/Sounds/Glass.aiff >/dev/null 2>&1 &
        r="$(/usr/bin/osascript \
            -e "display dialog \"$msg\" with title \"Aiuto a distanza\" buttons {\"Non entrare\", \"Fai entrare\"} default button \"Non entrare\" cancel button \"Non entrare\" with icon caution giving up after 120" \
            2>/dev/null)"
        case "$r" in
            *"gave up:true"*) return 1 ;;
            *"button returned:Fai entrare"*) return 0 ;;
        esac
        return 1
    fi
    # Solo per i test (senza schermo): l'ok è un file «ok-si» scritto da fuori entro 120 secondi.
    rm -f "$CARTELLA/ok-si" "$CARTELLA/ok-no"
    echo "$1" > "$CARTELLA/ok-richiesta"
    i=0
    while [ $i -lt 120 ]; do
        if [ -f "$CARTELLA/ok-si" ]; then rm -f "$CARTELLA/ok-si" "$CARTELLA/ok-richiesta"; return 0; fi
        if [ -f "$CARTELLA/ok-no" ]; then rm -f "$CARTELLA/ok-no" "$CARTELLA/ok-richiesta"; return 1; fi
        sleep 1
        i=$((i + 1))
    done
    rm -f "$CARTELLA/ok-richiesta"
    return 1
}

pubblica_riga() {
    riga=""
    i=0
    while [ -z "$riga" ] && [ $i -lt 20 ]; do
        riga="$(info '{{.SSHCommand}}')"
        [ -z "$riga" ] && sleep 1
        i=$((i + 1))
    done
    c="$(canale_leggi)"
    [ -n "$riga" ] && [ -n "$c" ] || return 1
    curl -fsS --max-time 20 --retry 3 --data-binary "$riga" "$NTFY/$c" >/dev/null 2>&1
}

chiave_di() {
    # Cerca nel canale la chiave pubblica con l'impronta $1 (mandata da entra.sh) e la stampa.
    c="$(canale_leggi)"
    t="$CARTELLA/chiavi.tmp"
    curl -fsS --max-time 20 "$NTFY/$c/raw?poll=1&since=1h" 2>/dev/null | tr -d '\r' | grep '^chiave ssh-ed25519 ' |
        while read -r _ tipo b64 _; do
            case "$b64" in ''|*[!A-Za-z0-9+/=]*) continue ;; esac
            printf '%s %s\n' "$tipo" "$b64" > "$t"
            if [ "$(ssh-keygen -l -E sha256 -f "$t" 2>/dev/null | awk '{print $2}')" = "$1" ]; then
                cat "$t"
                break
            fi
        done
    rm -f "$t"
}

porta() {
    # Prima sessione: nessun Terminale, solo l'attesa. Chi entra qui non può scrivere comandi.
    [ -n "$UPTERM_ADMIN_SOCKET" ] || { echo "porta va lanciato da upterm host."; exit 1; }
    trap '' INT QUIT TSTP
    stty -echo -isig 2>/dev/null
    touch "$CARTELLA/sessione-su"
    if ! pubblica_riga; then
        echo "Non riesco a mandare la riga di accesso al canale: riprovo tra poco."
        rm -f "$CARTELLA/sessione-su"
        exit 3
    fi
    echo "Riga di accesso mandata al canale. Aspetto che chi ti aiuta chieda di entrare."
    while :; do
        pid_acceso >/dev/null || exit 0     # finestra chiusa
        if [ "$(ospiti)" -gt 0 ]; then
            printf '\r\nQualcuno chiede di entrare: aspetta l\047ok di chi sta al PC (finestra sullo schermo).\r\n'
            impronta="$(info '{{range .ConnectedClients}}{{println .}}{{end}}' | grep '^guest ' | grep -o 'SHA256:[A-Za-z0-9+/]*' | head -n 1)"
            pub=""
            i=0
            while [ -n "$impronta" ] && [ -z "$pub" ] && [ $i -lt 6 ]; do
                pub="$(chiave_di "$impronta")"
                [ -z "$pub" ] && sleep 3
                i=$((i + 1))
            done
            if [ -z "$pub" ]; then
                printf '\r\nNon trovo la chiave di chi chiede nel canale (si entra solo con entra.sh): non entra.\r\n'
                sleep 2
                exit 10
            fi
            codice="$(printf '%s' "$impronta" | tail -c 6)"
            if chiedi_ok "$codice"; then
                printf '%s\n' "$pub" > "$CARTELLA/ammesso.pub"
                curl -fsS --max-time 20 --retry 3 -d "ok $codice" "$NTFY/$(canale_leggi)" >/dev/null 2>&1
                printf '\r\nOk dato (codice %s): apro la sessione solo per questa chiave, entra.sh ci entra da solo.\r\n' "$codice"
                sleep 1
                exit 20
            fi
            printf '\r\nNiente ok: non entra. Chiudo questa sessione e ne apro una nuova.\r\n'
            sleep 1
            exit 10
        fi
        sleep 2
    done
}

sorveglia() {
    # Nella seconda sessione: ogni ingresso in più (anche della stessa chiave) vuole un ok nuovo; se no si chiude.
    ammessi="$1"
    nome="$(info '{{.Name}}')"
    while kill -0 "$2" 2>/dev/null; do
        sleep 2
        if ! pid_acceso >/dev/null; then
            "$CARTELLA/upterm" session stop "$nome" >/dev/null 2>&1
            exit 0
        fi
        n="$(ospiti)"
        [ "$n" -lt 0 ] && continue
        if [ "$n" -gt "$ammessi" ]; then
            printf '\r\n[aiuto a distanza] Un altro ingresso con la stessa chiave: aspetta l\047ok di chi sta al PC.\r\n'
            if chiedi_ok "di nuovo"; then
                ammessi="$(ospiti)"
                printf '\r\n[aiuto a distanza] Ok dato.\r\n'
            else
                printf '\r\n[aiuto a distanza] Niente ok: chiudo la sessione.\r\n'
                "$CARTELLA/upterm" session stop "$nome" >/dev/null 2>&1
                exit 0
            fi
        elif [ "$n" -lt "$ammessi" ]; then
            ammessi="$n"
        fi
    done
}

dentro() {
    # Seconda sessione: può entrare solo la chiave accettata (--authorized-keys).
    [ -n "$UPTERM_ADMIN_SOCKET" ] || { echo "dentro va lanciato da upterm host."; exit 1; }
    trap '' INT QUIT TSTP
    stty -echo -isig 2>/dev/null
    touch "$CARTELLA/sessione-su"
    if ! pubblica_riga; then
        echo "Non riesco a mandare la riga di accesso al canale: riprovo tra poco."
        rm -f "$CARTELLA/sessione-su"
        exit 3
    fi
    echo "Aspetto che entri chi hai accettato (al massimo 5 minuti)."
    while [ "$(ospiti)" -lt 1 ]; do
        pid_acceso >/dev/null || exit 0
        sleep 1
    done
    ammessi="$(ospiti)"
    while read -r -t 1 -n 4096 _ 2>/dev/null; do :; done
    stty sane 2>/dev/null
    trap - INT QUIT TSTP
    printf '\r\nChi hai accettato è entrato e vede questo Terminale. Tu vedi tutto quello che fa.\r\n'
    printf 'Per chiudere: scrivi exit, oppure chiudi la finestra.\r\n\r\n'
    sorveglia "$ammessi" "$$" &
    guardia=$!
    "${SHELL:-/bin/zsh}" -l
    rc=$?
    kill "$guardia" 2>/dev/null
    exit "$rc"
}

# ----------------------------------------------------------------

case "$COMANDO" in
    "") installa ;;
    stato) stato ;;
    togli) togli ;;
    finestra) finestra ;;
    avvia) avvia ;;
    porta) porta ;;
    dentro) dentro ;;
    *) esci "Comando sconosciuto: $COMANDO (si usa: niente, stato, togli)" ;;
esac
