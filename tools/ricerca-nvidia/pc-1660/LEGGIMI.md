# Prova della GTX 1660: a che punto è, e che cosa manca per Metal

Qui ci sono i pezzi della prova dello **schermo** (le 4 fasi di `hmlnvidia.py`; istruzioni per chi sta al PC in
`PER-CHI-STA-AL-PC.md`). Metal per i singoli programmi è la «fase 4» di A49 (`prova/a49-nvidia-metal`,
`tools/ricerca-nvidia/a49/RISULTATI.md`, § 5). **Non è attiva**: nessuna voce della live la prepara. Si comincia solo se le 4
fasi di qui sono riuscite.

I numeri non sono gli stessi: la fase 2 di A49 (lo schermo) sono le nostre 3 e 4; la fase 3 di A49 (test della GPU) qui non c'è ancora.

## Che cosa c'è già

- La collezione di prova ha già NVClean `39f8921` (`e8c5e9b21160`) **e AnathemaMetalNub** della stessa versione: è quella che A49
  chiede. Per Metal non serve rifarla né scaricare altro da Apple. Senza `anametal=1` il nub non parte.
- `nvc_gpuclient=0`, che chiude la scheda ai programmi, è solo un argomento delle fasi 3 e 4, non della collezione.
- I file di Metal starebbero nel volume M27: la live riconosce il disco da partizioni, caricatore e collezione stabile, quindi lo
  accetterebbe ancora. La collezione stabile non ha il nub: in una partenza normale quei file non farebbero niente.
- Il macOS di prova ha un utente con password nota, che serve per `sudo`.

## Che cosa manca

1. **Test della GPU nel driver**, prima di Metal: due partenze di prova, `nvc_gputest=1` (atteso 9 su 9) e poi `nvc_gputest=3`
   (11 su 11, contando anche `nvc_gputest_fault=1`). Vanno aggiunte a `FASI`; il risultato è in `nvclean.gpu`, che la live salva già.
2. **Una fase con gli argomenti di Metal**: `anametal=1 kernel_stack_pages=8 nvc_clientlog=1`, **senza** `nvc_gpuclient=0`, con
   `nvc_60hz=1` se il monitor è in HDMI. Oggi `della_fase` aggiunge `nvc_60hz=1` dalla fase 3 in poi: resta giusto.
3. **Più tempo prima del riavvio automatico**: `GUARDIANO` riavvia sempre dopo 20 minuti. Installazione e test di Metal, con chi
   scrive i comandi a mano, possono non starci: per quella fase va allungato (per esempio 45 minuti).
4. **La cartella `metal`** (10 file, installatore `i`, test `m`): NVK si costruisce su Linux ed è riuscito; il livello Metal vuole una
   macchina macOS di GitHub con Xcode e **non è mai stato costruito fino in fondo** (run `52797225407`: annullato, nessuna macchina
   libera). Sono file aperti, senza niente di Apple dentro. Vanno nella partizione HML-PROVA della chiavetta (2 GiB, 550 MB
   per il pacchetto NVIDIA): la grandezza della cartella è da misurare.
5. **Le istruzioni**: qui la chiavetta si toglie prima di avviare macOS; per Metal va rimessa a Scrivania aperta, e servono il
   Terminale di macOS e `sudo env METAL_FOR=26C62 sh /Volumes/HML-PROVA/metal/i` (l'installatore accetta da solo soltanto 26C5056a),
   poi `m state gate` e `m`. Si torna indietro con `sudo sh /private/var/db/anathema-metal/i undo`.
6. **I registri `metal-*.txt`** restano sulla chiavetta, ma la voce 4 della live non li riassume.

Mai provato da nessuno su una scheda: Metal di `39f8921` con macOS 26C62 (solo in macchina virtuale, con un'altra scheda).

## Fuori da questa prova

La scrivania disegnata dalla scheda (fase 5 di A49) cambia la cache di sistema **per ogni partenza**, non per una sola: la
collezione «una sola partenza» non la protegge. Qui non si prepara.
