# Prova dei driver video Intel sul Dell Latitude 5285

Istruzioni per la prima prova su un portatile vero: i5-7300U, Intel HD 620 (8086:5916), pannello interno eDP 1920x1280.
**È una prova di ricerca:** questi driver non sono mai stati eseguiti su un PC vero. Per usare il portatile tutti i giorni
oggi è meglio macOS Tahoe 26 con HackMate, dove la HD 620 ha già i driver di Apple.

La prova si fa in due tempi. Il primo legge soltanto dei dati e non cambia niente; il secondo installa macOS 27 e si fa
solo se i dati del primo vanno bene.

## Prima parte: leggere i dati (non cambia niente sul portatile)

Serve la chiavetta di HackMate-Live, scritta con balenaEtcher oppure con Rufus in modalità «immagine DD».

1. Avviare il portatile dalla chiavetta (F12 all'accensione per scegliere da dove partire).
2. Lasciar finire il rapporto dell'hardware e salvarlo sulla chiavetta (cartella `HackMate-Live-Rapporto`).
3. Premere F9, scegliere «Apri una shell di root» e scrivere:

   ```
   setpci -s 00:02.0 50.w
   ```

4. Annotare le quattro cifre che escono: **contano le prime due**.

| Prime due cifre | Memoria riservata alla grafica | Che cosa fare |
| --- | --- | --- |
| `02` o più, fino a `10` | 64 MB o più | si può andare avanti |
| `01` | 32 MB | **fermarsi**: il driver ne chiede 35 e macOS potrebbe bloccarsi all'avvio. Serve il driver corretto (sotto) |
| altro | da interpretare | fermarsi e mandare il valore |

Se esce `01`, guardare nel BIOS se c'è una voce sulla memoria video (di solito «Video» o «DVMT Pre-Allocated») e portarla a
64 MB. Su molti Dell quella voce non c'è: allora va prima corretto il driver.

### Il primo Latitude letto (23/12/2026, BIOS 1.16.0)

È `01`: **32 MB**. La correzione c'è ma **non è ancora stata provata con macOS**: con `HML_MEMORIA=19,9` `chiavetta-intel.sh`
fa chiedere al driver 29 MB invece di 35 (`memoria-kbl.py`, valori di WhateverGreen e Dortania per questi PC). La guida della
live non la usa ancora: finché non è provata nel simulatore, su questo portatile non si installa macOS 27 con i driver Intel.

Altri dati letti: SATA già in AHCI, Secure Boot spento; pannello Sharp LQ123N1 a 168,48 MHz, 2 corsie a 2,7 Gbit/s, luce al 50%.
La tabella video del BIOS (VBT) non si è potuta leggere: sta in una zona che il kernel della live non lascia aprire. Il
simulatore ora usa questi tempi e questi registri.

### Farlo a distanza, con la modalità assistita

La prima parte si può seguire da lontano con la modalità assistita (menu F9; serve una ISO che la contiene e Internet nella
live). Davanti al portatile serve comunque una persona, che detta il codice, accetta chi entra e conferma i passi.

- Dalla console, il controllo «Rapporto hardware» manda anche `grafica-intel.txt`.
- La console non ha una shell: il comando `setpci` lo scrive chi è davanti al portatile (F9, oppure Ctrl+Alt+F2) e ne detta il
  risultato.
- La console non trasferisce file: `vbt.bin` si prende dalla cartella del rapporto sulla chiavetta.
- L'assistenza funziona solo mentre è accesa la live. Nel BIOS e dentro macOS 27 non si vede niente da lontano: lì servono
  gli occhi, o le foto, di chi è davanti.

I dati che servono sono il valore di `setpci`, `grafica-intel.txt` e `vbt.bin`, con cui il simulatore può rifare proprio questo
pannello. `dmi/DMI.bin` non serve e contiene il numero di serie: non va condiviso.

## Seconda parte: macOS 27 con i driver Intel

### Prima di cominciare

- **Copiare altrove tutti i dati del portatile.** L'installazione cancella il disco scelto.
- Avere pronta un'altra chiavetta con cui rimettere il sistema di prima.
- Tenere il portatile attaccato all'alimentatore e aperto, con la tastiera agganciata. Non si sa che effetto abbia chiudere lo
  schermo.
- **Non collegare monitor esterni** alle prese USB-C: la prima prova riguarda solo il pannello interno.
- Rete: il Wi-Fi Intel non funziona con Anathema. Serve un adattatore USB-C → Ethernet, ma **non è verificato quale funzioni in
  macOS 27**. L'opzione «rete» dei driver Intel riguarda le schede di rete Intel interne, che questo portatile non ha. La prova
  dello schermo si può fare anche senza rete.

### Nel BIOS (F2 all'accensione)

| Voce | Valore |
| --- | --- |
| SATA Operation | **AHCI** (non RAID On). Se c'è Windows, dopo il cambio potrebbe non avviarsi più |
| Secure Boot | disattivato |
| Modalità di avvio | UEFI |

### Installazione

1. Dalla guida della live scegliere Anathema e arrivare a macOS 27 pronto.
2. **Prima di installare**, premere «Driver Intel» → «Aggiungi i driver grafici Intel». Serve Internet nella live (si scarica da
   Apple) e bisogna leggere e accettare le licenze di Apple. Per questo portatile la guida usa la piattaforma `0x59160000` e
   mostra un avviso su quanto è stata provata.
3. Controllare che la guida dica «Nel caricatore ci sono i driver grafici Intel», poi installare sul disco scelto e riavviare.

Il pulsante c'è solo nelle versioni della live che contengono i driver Intel.

### Che cosa guardare

Fare una foto dello schermo a ogni passaggio, con l'ora. Aspettare almeno 15 minuti prima di dire che è fermo.

| Che cosa si vede | Che cosa vuol dire |
| --- | --- |
| Scritte di avvio e poi la schermata di accesso, che risponde a tastiera o touchpad | riuscito |
| Schermo nero | **illuminarlo di lato con una torcia:** se si intravede l'immagine, la grafica funziona ed è spenta solo la retroilluminazione |
| Nero anche con la torcia | il pannello non riceve il segnale o non è alimentato |
| Scritta «panic», o riavvio da solo dopo il caricatore | fotografare le ultime righe: le cause più probabili sono la memoria riservata o i dati del pannello |
| Righe colorate, sfarfallio | collegamento o temporizzazioni del pannello |
| Immagine ferma, senza reazione | aspettare 15 minuti e fotografare |

Righe utili, se compaiono nelle scritte di avvio:

- `PlatformID found: 59160000`: il driver Intel è partito con la piattaforma giusta;
- `Boot pipe could not be found`: non ha ritrovato lo schermo acceso dal BIOS;
- `ReadAUX Timeout` o `WriteAUX Timeout`: il pannello non risponde;
- `busy timeout`, `Failed to wake the ME`: si è fermata la parte 3D, non lo schermo.

`AGDC not registered` e `ME PCI ACPI device not found` sono comparse anche in prove riuscite: non sono l'errore.

### Se va male

Tenere premuto il pulsante di accensione per spegnere, ripartire dalla chiavetta della live, e in Anathema premere «Driver Intel» →
«Togli i driver Intel dal caricatore». **Poi bisogna installare di nuovo macOS 27:** la scelta vale solo per i dischi installati da
quel momento in poi. Senza i driver Intel macOS disegna con il processore. Se neanche così parte, rimettere il sistema di prima
con l'altra chiavetta.

## Che cosa non aspettarsi

- **Wi-Fi:** non supportato da Anathema.
- **Touchscreen e penna, indicatore della batteria, sospensione, regolazione della luminosità:** non aspettarseli.
- **Audio (Realtek ALC3253):** da verificare.
- **Accelerazione Metal:** è un lavoro a parte, ancora in corso. Il sistema può sembrare lento anche se lo schermo funziona.
- **Privacy:** in questa versione di Anathema i permessi della privacy di macOS non proteggono ancora. Non usare dati o account
  importanti durante la prova.

## Che cosa ha già detto il simulatore

I risultati stanno in `STATO-DEI-LAVORI.md` e in `tools/simulatore-igpu/LEGGIMI.md`. Il simulatore non può dire se il pannello
vero si illumina e se i tempi di accensione sono giusti: sono le due cose da scoprire qui. Sulla memoria riservata aiuta solo in
parte: con `stolen=32` si vede se il driver ne chiede troppa, non come la usa il PC vero.
