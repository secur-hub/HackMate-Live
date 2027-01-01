#!/bin/sh
# Per chi aiuta (Linux o macOS): entra nel Terminale del Mac di chi sta al PC, con il codice del canale che ti ha
# mandato (hml-...). Entri solo dopo che chi sta al PC ha premuto «Fai entrare».
#
#   sh entra.sh hml-...            legge l'ultima riga di accesso ed entra
#   sh entra.sh hml-... aspetta    resta in ascolto finché arriva una riga nuova, la stampa ed esce
#   sh entra.sh hml-... riga       stampa solo l'ultima riga di accesso
#
# La riga arriva da ntfy.sh (servizio pubblico): non viene mai eseguita così com'è. Se ne prendono solo il codice
# della sessione e il server, controllati, e ssh si lancia da qui, con la chiave del server di upterm.

CANALE="$1"
MODO="${2:-entra}"
NTFY="${HML_AIUTO_NTFY:-https://ntfy.sh}"
DA="${HML_AIUTO_DA:-12h}"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/hackmate-aiuto"

fine() { echo "$1" >&2; exit "${2:-1}"; }

case "$CANALE" in
    hml-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) ;;
    *) fine "Uso: sh entra.sh hml-<24 caratteri 0-9a-f> [aspetta|riga]" ;;
esac

ultima_riga() {
    curl -fsS --max-time 30 "$NTFY/$CANALE/raw?poll=1&since=$DA" 2>/dev/null | tr -d '\r' | grep '^ssh ' | tail -n 1
}

case "$MODO" in
    riga)
        r="$(ultima_riga)"
        [ -n "$r" ] || fine "Nessuna riga nel canale nelle ultime $DA: il Mac è spento o l'aiuto non è acceso."
        echo "$r"
        exit 0
        ;;
    aspetta)
        prima="$(ultima_riga)"
        echo "Aspetto una riga nuova nel canale (Ctrl-C per smettere)..." >&2
        while :; do
            sleep 5
            nuova="$(ultima_riga)"
            if [ -n "$nuova" ] && [ "$nuova" != "$prima" ]; then
                echo "$nuova"
                exit 0
            fi
        done
        ;;
    entra) ;;
    *) fine "Modo sconosciuto: $MODO (aspetta, riga o niente)" ;;
esac

r="$(ultima_riga)"
[ -n "$r" ] || fine "Nessuna riga nel canale nelle ultime $DA: il Mac è spento o l'aiuto non è acceso. Prova: sh entra.sh $CANALE aspetta"

case "$(uname -s)" in Darwin) os=darwin ;; Linux) os=linux ;; *) fine "Sistema non supportato: $(uname -s)" ;; esac
case "$(uname -m)" in x86_64|amd64) arch=amd64 ;; arm64|aarch64) arch=arm64 ;; *) fine "Processore non supportato: $(uname -m)" ;; esac

mkdir -p "$CACHE" || fine "Non riesco a creare $CACHE"
chmod 700 "$CACHE"
UPTERM="$CACHE/upterm"
if [ ! -x "$UPTERM" ] || [ ! -s "$CACHE/known_hosts" ]; then
    echo "Scarico upterm ($os $arch) in $CACHE..." >&2
    tmp="$(mktemp -d "${TMPDIR:-/tmp}/hml-entra.XXXXXX")" || fine "Non riesco a creare una cartella temporanea."
    if ! curl -fsSL --retry 3 --max-time 180 -o "$tmp/u.tar.gz" \
        "https://github.com/owenthereal/upterm/releases/latest/download/upterm_${os}_${arch}.tar.gz"; then
        rm -rf "$tmp"; fine "Non riesco a scaricare upterm."
    fi
    if ! mkdir -p "$tmp/x" || ! tar xzf "$tmp/u.tar.gz" -C "$tmp/x"; then
        rm -rf "$tmp"; fine "Pacchetto di upterm rovinato."
    fi
    [ -f "$tmp/x/upterm" ] || { rm -rf "$tmp"; fine "Pacchetto di upterm senza upterm."; }
    chmod 755 "$tmp/x/upterm"
    [ "$os" = darwin ] && xattr -d com.apple.quarantine "$tmp/x/upterm" 2>/dev/null
    mv -f "$tmp/x/upterm" "$UPTERM"
    if [ -f "$tmp/x/etc/known_hosts/uptermd.upterm.dev" ]; then
        grep -v '^#' "$tmp/x/etc/known_hosts/uptermd.upterm.dev" | grep . > "$CACHE/known_hosts"
    fi
    rm -rf "$tmp"
fi
"$UPTERM" version >/dev/null 2>&1 || fine "upterm non parte su questo computer."
[ -f "$CACHE/chiave" ] || ssh-keygen -q -t ed25519 -N '' -C hackmate-aiuto -f "$CACHE/chiave" || fine "Non riesco a creare la chiave ssh."

if [ -s "$CACHE/known_hosts" ]; then
    set -- -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$CACHE/known_hosts"
else
    set -- -o StrictHostKeyChecking=accept-new -o "UserKnownHostsFile=$CACHE/known_hosts_visti"
fi

collega() {
    # $1 = riga letta dal canale. Se ne prende solo wss://CODICE@uptermd.upterm.dev:443, controllato.
    riga_s="$1"
    shift
    url="$(printf '%s\n' "$riga_s" | grep -o 'wss://[A-Za-z0-9_-]*@uptermd\.upterm\.dev:443' | head -n 1)"
    sid="${url#wss://}"
    sid="${sid%%@*}"
    case "$sid" in
        ''|*[!A-Za-z0-9_-]*) fine "La riga del canale non è una riga di upterm: non la uso." ;;
    esac
    ssh -t -i "$CACHE/chiave" -o IdentitiesOnly=yes -o IdentityAgent=none "$@" \
        -o "ProxyCommand=\"$UPTERM\" proxy $url" -p 443 "$sid@uptermd.upterm.dev"
}

# La chiave pubblica va nel canale: chi sta al PC apre la seconda sessione solo per lei.
impronta="$(ssh-keygen -l -E sha256 -f "$CACHE/chiave.pub" | awk '{print $2}')"
codice="$(printf '%s' "$impronta" | tail -c 6)"
curl -fsS --max-time 20 --retry 3 --data-binary "chiave $(cat "$CACHE/chiave.pub")" "$NTFY/$CANALE" >/dev/null ||
    fine "Non riesco a scrivere nel canale."
partenza=$(($(date +%s) - 5))

echo "Il tuo codice è $codice: chi sta al PC lo vede nella finestra che gli chiede l'ok." >&2
echo "Aspetta che chi sta al PC prema «Fai entrare». Per uscire: exit (o Invio, ~ e punto)." >&2
collega "$r" "$@"

# Se l'ok è arrivato, la sessione si riapre solo per la tua chiave: ci si entra da soli.
i=0
while [ $i -lt 12 ]; do
    if curl -fsS --max-time 20 "$NTFY/$CANALE/raw?poll=1&since=$partenza" 2>/dev/null | tr -d '\r' | grep -qx "ok $codice"; then
        echo "Ok dato. Aspetto la sessione riservata a te..." >&2
        j=0
        while [ $j -lt 24 ]; do
            nuova="$(ultima_riga)"
            if [ -n "$nuova" ] && [ "$nuova" != "$r" ]; then
                collega "$nuova" "$@"
                exit $?
            fi
            sleep 5
            j=$((j + 1))
        done
        fine "La sessione riservata non è arrivata: riprova con sh entra.sh $CANALE"
    fi
    sleep 5
    i=$((i + 1))
done
fine "Chi sta al PC non ti ha fatto entrare (o non ha risposto)."
