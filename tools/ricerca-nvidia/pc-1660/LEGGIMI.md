# Prova della GTX 1660: a che punto è

Qui ci sono i pezzi della prova: le fasi 1-4 (schermo) di `hmlnvidia.py`, con le istruzioni in `PER-CHI-STA-AL-PC.md`, e dal ramo
`prova/gtx1660-metal` le fasi 5-7 (scheda e Metal), con `PER-CHI-STA-AL-PC-METAL.md`. Metal per i singoli programmi è la «fase 4» di
A49 (`prova/a49-nvidia-metal`, `tools/ricerca-nvidia/a49/RISULTATI.md`, § 5). Una fase si apre solo se quella prima è riuscita.

La chiavetta già consegnata (run `53015941838`, ramo `prova/gtx1660`) ha solo le fasi 1-4. Per le altre serve quella di
`gtx1660-metal-chiavetta.yml`; il disco di macOS 27 resta lo stesso, con gli esiti delle fasi scritti dentro.

## Le fasi 5, 6 e 7

| Fase | Argomenti, oltre a `nvc_60hz=1` con l'HDMI | Riuscita quando | Riavvio automatico |
|---|---|---|---|
| 5 | `nvc_gpuclient=0 nvc_gputest=1` | `nvclean.gpu` nuovo, PASS, 9 passi su 9 | 20 minuti |
| 6 | `nvc_gpuclient=0 nvc_gputest=3 nvc_gputest_fault=1` | PASS, 11 su 11; l'errore Xid 31 è voluto | 20 minuti |
| 7 | `anametal=1 kernel_stack_pages=8 nvc_clientlog=1` | tutte le parti di `m` PASS, e immagine giusta | 45 minuti |

- Nomi controllati nei sorgenti di NVClean `39f8921`: `gputest.c`, `gpuclient.cpp`, `accel.c`, `kms.c`, `AnathemaMetalNub/nub.cpp`;
  `kernel_stack_pages` è di XNU. Il test della scheda non passa dal client per i programmi: `nvc_gpuclient=0` lì può restare.
- Se il PC si è fermato dentro il test della scheda, NVClean lo salterebbe alla volta dopo: la live lo vede in `nvclean.gpu` e usa
  `nvc_gputest=2` (o `4`), che sono le stesse prove, rifatte.
- La fase 7 si prepara solo se la cartella `metal` della chiavetta è intera (SHA256) e in macOS c'è posto.

## Metal: da dove viene, chi lo mette, chi lo toglie

- `gtx1660-metal-livello.yml` lo costruisce: NVK su Linux, il resto su un Mac Intel di GitHub con lo Xcode che ha già sopra. Niente da
  Apple, niente da NVIDIA, niente AGREE: sono file aperti (MIT, Apache).
  Run `53151202131`, 1 ora: 86.600 KiB nella parte HML-PROVA (2 GiB, con 550 MB di pacchetto NVIDIA), 23,2 MB in macOS. Sul Mac di GitHub,
  senza scheda NVIDIA, le tre librerie si caricano e NVK dice «0 schede» senza cadere.
- `gtx1660-metal-lavapipe.yml` costruisce il Vulkan del processore, **solo per il simulatore**: su un disco vero non va mai.
- Lo mette in macOS chi è al PC: `PROVA-METAL.command` sulla chiavetta lancia `i` (con `METAL_FOR=26C62`: da solo accetta soltanto
  26C5056a), poi `m state gate` e `m`.
- Lo toglie la voce 5 della live (`nvidia_metal.togli`): gli stessi passi di `i undo`, ma in una transazione sola di `apfs-edit`. Vale anche per
  un'installazione interrotta. Il file che qualcuno ha cambiato dopo resta. Se prima c'era un altro Vulkan con il suo collegamento,
  si ferma e rimanda a `i undo` in macOS: `apfs-edit` non sa fare i collegamenti.
- In una partenza normale quei file non fanno niente: la collezione stabile non ha AnathemaMetalNub.
- La voce 4 legge i `metal-*.txt` nuovi (dalla chiavetta, o da `/private/var/root` se non si poteva scrivere). Nel riassunto vanno solo i nomi
  delle parti e delle prove, i numeri, il nome della scheda e i codici Xid; gli interi restano in `privati`.

## Le prove senza il PC

- `prova-gtx1660-linux.yml`, senza AGREE: «i» e «m» veri di NVClean in un contenitore, anathema-media vero, corrente tolta mentre si toglie.
- `gtx1660-metal-simulatore.yml`, con AGREE: macOS 27 vero in QEMU, **senza scheda NVIDIA**. Può dimostrare che la partenza con quegli argomenti
  arriva alla Scrivania, che macOS apre la chiavetta, che i file entrano ed escono, che il livello Metal funziona sul macOS 26C62 (disegnando
  sul processore) e che la partenza normale resta normale. **Non** può dimostrare niente di NVClean con la scheda accesa, `nvc_gputest`, NVK
  sulla TU116, HDMI o DisplayPort, velocità, blocchi della scheda. Una prova verde lì non vuol dire che Metal va sulla GTX 1660.

Mai provato da nessuno su una scheda: Metal di `39f8921` con macOS 26C62. Rischio noto: a `39f8921` manca `6b929466` (un programma che
mappa memoria mentre un altro suo filo aspetta la scheda può bloccarsi).

## Fuori da questa prova

La scrivania disegnata dalla scheda (fase 5 di A49) cambia la cache di sistema **per ogni partenza**, non per una sola: la
collezione «una sola partenza» non la protegge. Qui non si prepara.
