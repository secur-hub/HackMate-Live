#!/bin/bash
# Le pagine di un installatore: si leggono, si fotografano e si preme solo un pulsante di questo elenco. Vale anche su Linux, con un installatore finto.
# Vuole due funzioni di chi la usa: tocca (tocca.exe nell'ambiente giusto) e foto_pagina NOME.
SI='Fine|Finish|Installa|Install|Accetto|I Agree|Avanti >|Next >'
pagina() { tocca pagina "$1" | tr -d '\r' > "$T/pagina.txt"; }
campi() { cut -d'|' -f"$1" "$T/pagina.txt" | tr '\n' '|'; }
# segui_pagine PROGRAMMA SECONDI: torna 0 quando ha premuto Fine, 1 se si ferma davanti a qualcosa che non conosce. T_FINE: quando ha premuto Fine
segui_pagine() {
  local prima='' ora b x y n=0 fermo=0 i0; i0=$(date +%s)
  while [ $(($(date +%s) - i0)) -lt "$2" ]; do
    sleep 1; if ! pagina "$1"; then fermo=$((fermo + 1)); [ $fermo -lt 25 ] || { echo "FERMO: la finestra non c'è più"; return 1; }; continue; fi
    fermo=0; ora=$(campi 1,4,5); [ "$ora" != "$prima" ] || continue
    sleep 1; pagina "$1" || continue; [ "$(campi 1,4,5)" = "$ora" ] || continue      # ferma da un secondo
    b=$(grep -E "^pulsante\|[0-9]+\|[0-9]+\|libero\|($SI)\$" "$T/pagina.txt" | tail -1)
    if [ -z "$b" ]; then
      # mentre copia i file i pulsanti sono spenti: si aspetta. Un pulsante libero che non conosciamo invece ferma tutto; «Annulla», «Indietro» e «Dettagli» no
      if grep -E '^pulsante\|[0-9]+\|[0-9]+\|libero\|' "$T/pagina.txt" | cut -d'|' -f5 | grep -qvE '^(Annulla|Cancel|< Indietro|< Back|Mostra dettagli|Show details|Dettagli.*|Sfoglia.*|Browse.*|)$'; then
        foto_pagina "sconosciuta"; echo "FERMO: pagina che non conosco, non premo niente"; cut -d'|' -f1,4,5 "$T/pagina.txt" | cut -c1-90; return 1; fi
      continue; fi
    n=$((n + 1)); prima=$ora; IFS='|' read -r _ x y _ b <<< "$b"
    echo "pagina $n: $(grep -m2 '^scritta|' "$T/pagina.txt" | cut -d'|' -f5 | cut -c1-70 | tr '\n' '/') pulsanti: $(grep '^pulsante' "$T/pagina.txt" | cut -d'|' -f5 | tr '\n' ',') $(grep '^casella' "$T/pagina.txt" | cut -d'|' -f4,5)"
    ! grep -qiE 'licen[sz]|agreement|contratto|condizioni' "$T/pagina.txt" || echo "  in questa pagina ci sono le condizioni"
    foto_pagina "installatore-$n"; T_FINE=$(date +%s); tocca clicca "$x" "$y"; echo "  premuto «${b}»"
    case "$b" in Fine|Finish) return 0 ;; esac
  done; echo "FERMO: tempo finito"; return 1
}
