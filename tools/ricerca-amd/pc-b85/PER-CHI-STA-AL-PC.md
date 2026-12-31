# Prova della RX 570: che cosa fare davanti al PC

> **31/12, correzione per lo schermo nero (file `RX570-correzione.command`).** Si usa lo stesso disco USB, niente di
> nuovo da scrivere. Basta il foglio `LEGGIMI.txt` che arriva insieme al file (5 righe): doppio clic, password, SI; 25
> minuti senza toccare niente tranne staccare e riattaccare l'HDMI dopo 5 minuti; poi di nuovo doppio clic per lo zip
> dei risultati. Il resto di questa pagina (BIOS, primo avvio, reset) vale come prima.

Serve circa un'ora. Il PC parte da un disco USB a parte: gli altri dischi restano
staccati, quindi non si possono rovinare. È una prova: può andare male, e va bene
lo stesso. Tieni vicino il telefono, per le foto e per guardare l'ora.

## 1. Prima di accendere

1. Spegni il PC e togli la spina dalla presa.
2. Apri il PC e **fotografa i cavi dei dischi**. Poi stacca il cavo dati (quello
   sottile, SATA) da **tutti i dischi interni**. Togli anche chiavette e altri dischi USB.
3. Il monitor va attaccato alla **scheda video RX 570**, non alla scheda madre.
4. Attacca il disco USB della prova, meglio in una presa blu dietro. Rimetti la spina.

## 2. Il BIOS

Accendi e premi più volte **Canc**. **Fotografa ogni pagina prima di cambiarla**: alla fine
si rimette com'era. Se una voce non c'è, va bene così.

| Voce | Come deve essere |
|---|---|
| Secure Boot | spento |
| CSM, oppure «Legacy» | spento, solo UEFI |
| Above 4G (Decoding, Memory) | spento |
| Resizable BAR, Smart Access Memory | spento |
| SATA Mode | AHCI |
| Grafica del processore (Intel, IGD) | spenta, com'è già |

Salva ed esci. Per scegliere il disco USB premi più volte **F11** (o F8, F12) all'accensione
e scegli la voce **UEFI** con il nome del disco USB.

## 3. Primo avvio: quello normale

Sullo schermo scorrono molte scritte bianche: è giusto. La prima volta possono
volerci 15 minuti. Poi compare la richiesta della password: è nel foglio LEGGIMI.

- **Arrivi alla Scrivania:** guarda se vanno mouse, tastiera e Internet, poi passa al punto 4.
- **Tastiera o mouse non vanno:** spegni, cambia presa USB, riaccendi.
- **Dopo 20 minuti niente Scrivania:** fai una foto e fermati qui. La prova non si fa.

## 4. La prova

1. Apri **Terminale** (Applicazioni, Utility) e scrivi, poi premi Invio:

   `sudo /usr/local/hackmate/prova-rx570.sh`

2. Scrivi la password (non si vede mentre la scrivi) e premi Invio. Poi scrivi **SI**.
3. Il PC si riavvia. **Segna l'ora.** Se serve, scegli di nuovo il disco USB con F11.

Da adesso **non toccare niente per 25 minuti**, qualunque cosa succeda, tranne che nel primo
caso. Dopo circa 20 minuti il PC si riavvia da solo **sempre, anche se è andata bene**.

| Che cosa vedi | Che cosa vuol dire | Che cosa fai |
|---|---|---|
| La Scrivania | I driver AMD vanno | Foto dello schermo. Nel Terminale scrivi `sudo /usr/local/hackmate/prova-rx570.sh stato` e fai la foto. Poi prova una finestra e Safari, e aspetta il riavvio |
| La Scrivania con colori o righe strane | Partono, ma disegnano male | Due o tre foto, poi aspetta |
| Scritte ferme | Il PC aspetta | Foto delle **ultime righe**, poi aspetta |
| Schermo nero | Il driver ha preso lo schermo ma non lo accende | Segna l'ora, foto della luce del monitor (fissa o lampeggiante), poi aspetta |
| Il PC si riavvia da solo prima del tempo | Il driver si è fermato con un errore | Niente: è previsto. Se fai in tempo, foto delle scritte |

## 5. Quando premere reset

**Solo se sono passati 25 minuti e il PC non si è riavviato da solo.** Premi **una volta** il
tasto piccolo di reset. **Non togliere la corrente e non tenere premuto il tasto di accensione**:
si perderebbe il registro che dice che cosa è successo. Solo se il reset non c'è o non fa niente,
tieni premuto il tasto di accensione finché si spegne, e segna che hai fatto così.

## 6. Dopo

- Torna da solo macOS **normale**, come al punto 3: i driver AMD valgono per un avvio solo.
- Entra e lascia acceso **5 minuti**: i registri si salvano da soli dentro il disco.
- Spegni dal menu Apple. Il PC può riaccendersi un attimo e poi spegnersi: è normale.
- **Non ripetere la prova** prima di aver parlato con chi ti aiuta.
- Se si riavvia di continuo, più di tre volte, senza Scrivania: spegni e stacca il disco USB.
- Alla fine togli la spina, riattacca i dischi come nella foto e rimetti il BIOS com'era.

## Le foto

Schermo intero, dritte, a fuoco, con le ultime righe leggibili. Scrivi l'ora di ognuna. Mandale solo a
chi ti aiuta, non in gruppi o siti. Non fotografare numeri di serie: non servono.
