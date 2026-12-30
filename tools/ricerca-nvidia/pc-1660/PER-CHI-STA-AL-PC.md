# Prova della GTX 1660 con macOS 27: che cosa fare davanti al PC

È una prova di ricerca e può andare male: va bene lo stesso. Il primo obiettivo è solo
**vedere lo schermo** con il driver NVIDIA di prova. Metal e i giochi non fanno parte di questa prova.

Sono 4 fasi, circa 45 minuti l'una: si possono fare in giorni diversi. Non serve Internet.
Tieni vicino il telefono, per le foto e per guardare l'ora.

Hai due cose USB:

- la **chiavetta** con HackMate-Live: prepara le prove e legge i risultati;
- il **disco USB** con macOS 27: è l'unico disco che la prova usa.

## 1. Prima di accendere

1. Spegni il PC e togli la spina.
2. **Fotografa i cavi dei dischi**, poi stacca il cavo dati (quello sottile, SATA) da **tutti i dischi
   interni**: Windows e l'altro macOS restano fuori e non si possono rovinare.
3. Il monitor va attaccato alla **GTX 1660**, non alla scheda madre. Meglio con un cavo **DisplayPort**:
   HDMI con questo driver non è mai stato provato.
4. Attacca il disco USB in una presa blu dietro. Rimetti la spina.

## 2. Il BIOS

Accendi e premi più volte **Canc**. **Fotografa ogni pagina prima di cambiarla**: alla fine si rimette
com'era. Se una voce non c'è, va bene così.

| Voce | Come deve essere |
|---|---|
| Secure Boot | spento |
| CSM, oppure «Legacy» | spento, solo UEFI |
| Above 4G (Decoding, Memory) | **acceso** |
| Scheda video primaria (Initiate Graphic Adapter) | PEG o PCIe, cioè la GTX |
| Grafica del processore (IGD) | spenta, com'è già |

Salva ed esci. Per scegliere da dove partire premi più volte **F11** all'accensione e scegli la voce
**UEFI** della chiavetta o del disco USB. Se dopo il cambio lo schermo resta nero anche nel BIOS, spegni e
chiedi aiuto: si torna indietro togliendo per un minuto la pila della scheda madre, a spina staccata.

## 3. La prima volta

1. Parti dalla **chiavetta**. Premi **F9** e scegli **«Prova della scheda NVIDIA con macOS 27»**.
2. Scrivi **1**: deve dire che vede la scheda e il disco. Se no, foto e fermati.
3. Scrivi **2**: compare la licenza di NVIDIA. Leggila tutta, con Invio si va avanti. Se sei d'accordo
   scrivi **ACCETTO**. Se non sei d'accordo premi Invio: macOS resta com'era e si può fare solo la fase 1.
4. Scrivi **0**, spegni il computer dalla guida e togli la chiavetta.
5. Parti dal **disco USB**: è macOS 27 normale. Scorrono molte scritte bianche: è giusto. La prima volta
   possono volerci 15 minuti. Arrivato alla Scrivania, spegni dal **menu Apple**.
   Dopo 20 minuti niente Scrivania? Foto, e fermati: la prova non si fa.

## 4. Ogni fase

1. Parti dalla **chiavetta**, F9, stessa voce, scrivi **3**, poi **PREPARA**. Aspetta «Pronta».
2. **0**, spegni, togli la chiavetta. Solo per la **fase 4**: togli anche la spina per 30 secondi.
3. Accendi dal **disco USB**. **Segna l'ora.** Vale per una partenza sola.
4. Guarda che cosa succede (tabella sotto), fai le foto.
5. Accendi ancora una volta dal **disco USB**: è macOS normale. Arrivato alla Scrivania aspetta un minuto e spegni dal
   **menu Apple**. Questa partenza serve: scrive il motivo di un eventuale blocco.
6. Parti dalla **chiavetta**, F9, stessa voce, scrivi **4** e rispondi alle domande.
   Alla fase dopo si passa solo se questa è riuscita.

| Che cosa vedi | Che cosa vuol dire | Che cosa fai |
|---|---|---|
| La Scrivania (fasi 1 e 2: uguale al solito) | Va bene | Foto. Spegni dal menu Apple **entro 15 minuti** |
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
- Se si riavvia più di tre volte senza arrivare alla Scrivania: spegni e stacca il disco USB.
- Alla fine: togli la spina, stacca il disco USB, riattacca i dischi come nella foto, rimetti il BIOS com'era. Windows e
  l'altro macOS ripartono come prima.
