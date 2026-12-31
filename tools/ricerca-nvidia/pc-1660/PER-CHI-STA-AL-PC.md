# Prova della GTX 1660 con macOS 27: che cosa fare davanti al PC

È una prova di ricerca e può andare male: va bene lo stesso. Il primo obiettivo è solo
**vedere lo schermo** con il driver NVIDIA di prova. Metal e i giochi non fanno parte di questa prova.

Sono 4 fasi, circa 45 minuti l'una: si possono fare in giorni diversi. Non serve Internet.
Tieni vicino il telefono, per le foto e per guardare l'ora.

Hai due cose:

- la **chiavetta** con HackMate-Live: prepara le prove e legge i risultati;
- il **disco di macOS 27**: un disco USB, oppure un SSD montato dentro il PC. È l'unico disco che la prova usa.

## 1. Prima di accendere

1. Spegni il PC e togli la spina.
2. **Fotografa i cavi dei dischi**, poi stacca il cavo dati (quello sottile, SATA) da **Windows e dall'altro macOS**.
   La chiavetta non li apre mai, ma macOS 27 quando è acceso li vede: staccati non si possono rovinare.
3. Il disco di macOS 27: se è USB va in una presa blu dietro; se è un SSD interno, attacca **solo lui**.
4. Il monitor va attaccato **solo alla GTX 1660**: niente cavi sulla scheda madre o sulla RX 570. Vanno bene sia
   **DisplayPort** sia **HDMI**. Se li hai tutti e due comincia con DisplayPort: con HDMI questo driver non è mai stato
   provato, e la chiavetta sceglie da sola l'immagine più semplice (1920x1080). Durante una prova non cambiare cavo.
5. La **RX 570** può restare montata, senza monitor. Se dà problemi, la prima cosa da provare è toglierla (punto 2).
6. Rimetti la spina.

## 2. Il BIOS

Accendi e premi più volte **Canc**. **Fotografa ogni pagina prima di cambiarla**: alla fine si rimette
com'era. Se una voce non c'è, va bene così: **lasciala stare e vai avanti**.

| Voce | Come deve essere |
|---|---|
| Secure Boot | spento |
| CSM, oppure «Legacy» («Windows 8.1/10 WHQL Support» acceso lo spegne) | spento, solo UEFI |
| Scheda video primaria (Initiate Graphic Adapter) | **PEG**, cioè la GTX nello slot lungo vicino al processore |
| Above 4G (Decoding, Memory) | **non serve**: se c'è, lasciala com'è |
| Grafica del processore (IGD) | spenta, com'è già |

Salva ed esci. Per scegliere da dove partire premi più volte **F11** all'accensione e scegli la voce
**UEFI** della chiavetta o del disco di macOS 27. Se dopo il cambio lo schermo resta nero anche nel BIOS, spegni e
chiedi aiuto: si torna indietro togliendo per un minuto la pila della scheda madre, a spina staccata.

### Se la schermata d'avvio è sulla scheda sbagliata

Con due schede il PC può accendere quella sbagliata: allora la chiavetta dice **«La schermata d'avvio è sulla scheda AMD
Radeon»** e non prepara niente. Non è un guasto. In ordine:

1. Controlla che il monitor sia solo sulla GTX e che nel BIOS la scheda primaria sia **PEG**. Riparti dalla chiavetta.
2. Lo dice ancora? Spegni, togli la spina, aspetta un minuto e **togli la RX 570**: due cavetti di corrente, una vite, la
   levetta in fondo allo slot. Mettila da parte e riparti dalla chiavetta.

## 3. La prima volta

1. Parti dalla **chiavetta** con la prima voce, **«Avvia HackMate-Live»**. Quando c'è la guida premi **F9** e scegli
   **«Prova della scheda NVIDIA con macOS 27»**. Se invece hai aperto l'installazione grafica: a sinistra
   **«Strumenti (menu F9)»**, poi la stessa voce, la prima, e **«Apri la prova»**. Non usare le altre voci: qui non si installa
   niente e non serve «Apri il disco di macOS».
2. Scrivi **1**: deve dire che vede la scheda, che la schermata d'avvio è **sulla GTX** e che vede il disco. Foto. Se dice
   «COSÌ LA PROVA NON SI PUÒ FARE» leggi il motivo; se il disco manca, fermati.
   Con l'**SSD interno**, dalla voce 2 in poi la chiavetta mostra il nome del disco e chiede di **riscriverlo**. Confrontalo
   con l'etichetta dell'SSD: se è quello di Windows, dell'altro macOS o con dati tuoi, premi solo Invio.
3. Scrivi **2**: compare la licenza di NVIDIA. Leggila tutta, con Invio si va avanti. Se sei d'accordo
   scrivi **ACCETTO**. Se non sei d'accordo premi Invio: macOS resta com'era e si può fare solo la fase 1.
4. Scrivi **0**, spegni il computer dalla guida e togli la chiavetta.
5. Parti dal **disco di macOS 27**: è quello normale. Scorrono molte scritte bianche: è giusto. La prima volta
   possono volerci 15 minuti. Poi una pagina grigia chiede la **password**: è nel file **LEGGIMI.txt** arrivato con le
   immagini, scrivila su un foglio prima di cominciare. La chiede a ogni partenza. Arrivato alla Scrivania, spegni dal **menu Apple**.
   Dopo 20 minuti niente Scrivania? Foto, e fermati: la prova non si fa.

## 4. Ogni fase

1. Parti dalla **chiavetta**, F9, stessa voce, scrivi **3**, poi **PREPARA**. Aspetta «Pronta». Nelle fasi 3 e 4 può
   chiederti se il cavo del monitor è HDMI o DisplayPort: guarda la presa sulla GTX. Se non lo sai, scrivi 3.
2. **0**, spegni, togli la chiavetta. Solo per la **fase 4**: togli anche la spina per 30 secondi.
3. Accendi dal **disco di macOS 27**. **Segna l'ora.** Vale per una partenza sola.
4. Guarda che cosa succede (tabella sotto), fai le foto.
5. Accendi ancora una volta dal **disco di macOS 27**: è macOS normale. Arrivato alla Scrivania aspetta un minuto e spegni dal
   **menu Apple**. Questa partenza serve: scrive il motivo di un eventuale blocco.
6. Parti dalla **chiavetta**, F9, stessa voce, scrivi **4** e rispondi alle domande.
   Alla fase dopo si passa solo se questa è riuscita.

| Che cosa vedi | Che cosa vuol dire | Che cosa fai |
|---|---|---|
| La pagina della password, poi la Scrivania (fasi 1 e 2: uguale al solito) | Va bene | Foto. Spegni dal menu Apple **entro 15 minuti** |
| Fasi 3 e 4: nero per uno o due minuti, poi un'immagine | Il driver cambia lo schermo, oppure rinuncia e rimette quello di prima | Foto, poi come sopra |
| Colori strani, righe, immagine a pezzi | Lo schermo parte ma disegna male | Due o tre foto, poi spegni dal menu Apple se ci arrivi |
| Schermo nero che resta | Il driver non accende lo schermo | Foto della luce del monitor (fissa o lampeggiante), poi aspetta |
| Scritte ferme | Il PC si è bloccato | Foto delle **ultime righe**, poi aspetta |
| Il PC si riavvia da solo | Previsto: dopo 20 minuti lo fa sempre, dopo un errore anche prima | Lascia partire macOS normale, poi punto 5 |

## 5. Quando spegnere

- Se arrivi alla Scrivania: sempre dal **menu Apple**. Il PC può riaccendersi un attimo e poi spegnersi: è normale.
- Se è bloccato: **non toccare niente per 25 minuti** da quando l'hai acceso. Di solito si riavvia da solo.
- Solo dopo 25 minuti premi **una volta** il tasto piccolo di **reset**. Non togliere la corrente e non tenere premuto il
  tasto di accensione: si perde il registro. Se il reset non c'è, tieni premuto quello di accensione e segnalo.
- Mentre la chiavetta «prepara» o «legge» non staccare niente. Se va via la corrente non è grave: ricomincia da F9.

## 6. Le foto

Schermo intero, dritte, a fuoco, con le ultime righe leggibili e l'ora di ognuna. Servono: le pagine del BIOS, il
risultato della voce 1, quello che si vede in ogni fase, il riassunto della voce 4. Non fotografare numeri di serie.

Sulla chiavetta, nella parte **HML-PROVA**, cartella **Registri**: manda solo i file **riassunto.txt**. La cartella
«privati» ha i codici del disco e del PC: solo a chi ti aiuta, mai in gruppi o siti.

## 7. Tornare indietro

- La prova vale **una partenza**: alla successiva macOS 27 è quello normale, da solo.
- Hai cambiato idea prima di partire: chiavetta, F9, stessa voce, scrivi **5** e poi **TOGLI**.
- Se si riavvia più di tre volte senza arrivare alla Scrivania: spegni e stacca il disco di macOS 27.
- Alla fine: togli la spina, stacca il disco di macOS 27, riattacca i dischi come nella foto, rimetti la RX 570 se l'avevi
  tolta e il BIOS com'era. Windows e l'altro macOS ripartono come prima.
