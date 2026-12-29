# Modalità assistita

Una persona di fiducia segue la live dalla sua console web e sceglie controlli e passi; chi è davanti al computer
conferma ogni passo.

| Pezzo | Dove |
| --- | --- |
| Agente della live e funzioni per la guida | `rootfs-overlay/usr/local/lib/hackmate-live/hmlassist.py` |
| Codice, cifratura, dialogo col portalino | `.../hmlassist_rete.py` (lo stesso formato è in `portalino/console.js`) |
| Comandi e file del controllo completo | `.../hmlcomandi.py` |
| Copia dello schermo di HackMate e Stambha | `.../hmlschermo.py`, usato da `hml-run-*` solo ad assistenza accesa |
| Schermate e conferme | `guide.py`: `AssistScreen`, `AssistCommandsScreen`, `Guide.assist_tick` |
| Lo stesso dal macOS 27 installato | `.../anathema/nel-disco/assistenza/` |
| Portalino: caselle (PHP) e console (pagina web) | `portalino/` |

## Mettere il portalino su uno spazio web

Bastano PHP 5.6 o più recente e HTTPS; niente database. `carica.ps1` copia i file con FTP cifrato:

```powershell
powershell -ExecutionPolicy Bypass -File tools\assistenza\carica.ps1 -Server ftp.esempio.it -Cartella www.esempio.it/assistenza -Sito https://www.esempio.it/assistenza/
```

Se il server FTP ha un certificato con un altro nome (su Aruba succede), in `-Server` va quello del certificato. Il file
`.htaccess` evita che le regole del resto del sito riscrivano l'indirizzo di `api.php`.

Aprendo `.../assistenza/api.php` deve comparire `"cartella":"scrivibile"`. I messaggi stanno in `hml-dati`, che si crea da
sola: le sessioni ferme si cancellano dopo un giorno (due ore se nessuno è entrato), quando ne comincia un'altra.

L'indirizzo si mette nella ISO con la variabile `HML_ASSIST_URL` (repository, Settings > Secrets and variables > Actions >
Variables); senza, la guida lo chiede.

## Sicurezza

- Il codice (78 bit, nuovo a ogni avvio) non arriva mai al portalino: da lì si ricavano nome della casella e chiavi. I
  messaggi sono cifrati e firmati, con numeri crescenti contro le ripetizioni.
- Chi conosce il codice deve comunque essere accettato sul computer; prima parte solo «qualcuno chiede di entrare».
- L'agente riconosce solo gli identificativi di `controlli()` e `passi()`: per aggiungerne uno che cambia qualcosa si passa da
  `passi()`, cioè dalla conferma.
- Un sì vale per una richiesta sola: l'agente le dà un numero a caso (`rid`, che non esce dal computer; l'`id` della console
  serve solo a riferirle l'esito) e riceve dalla guida l'impronta di passo e testo mostrati, che ricontrolla prima di
  eseguire. Una richiesta alla volta; quando scade o cambia, la domanda sparisce dallo schermo.
- Il **controllo completo** (`hmlcomandi.py`, passo `comandi`; chiesto dal proprietario il 23/12) esegue comandi liberi come
  root. È spento in partenza e lo accende solo chi è davanti al computer, scrivendo una parola. Vale finché la guida
  scrive in `vista` che il riquadro `AssistCommandsScreen` è sullo schermo: se sparisce, l'agente lo spegne. Un comando alla
  volta, 30 minuti al massimo; si accettano solo caratteri che si vedono (`ammesso()`), senza lunghi vuoti: il testo mostrato è
  quello eseguito. Quelli lunghi si mostrano interi e aspettano un sì; di un file si mostra il percorso vero.
  `pericoloso()` fa chiedere ancora, ma è un aiuto contro gli sbagli e non una barriera. Allo spegnimento si fermano
  tutti i processi del loro cgroup e quelli con la marca nell'ambiente. Root può comunque sottrarsi o falsare i file di
  stato: dopo averlo acceso l'unica interruzione sicura è spegnere il computer o staccare la rete. Ogni comando resta in `/var/log/hml-assistenza.log`.
- I testi che escono passano da `pulisci()`, tranne VBT ed EDID. I file copiati con il controllo completo partono come sono;
  «Copia tutti i rapporti» lascia fuori `dmi/` (numero di serie) e la tabella MSDM (licenza di Windows).
- Chi può modificare i file del portalino può cambiare la console e leggere i codici che ci si scrivono: lo spazio web va
  protetto come un account personale.

## Dal macOS installato

**HackMate Assistenza**, in Applicazioni, si collega allo stesso portalino e alla stessa console con gli stessi messaggi. Sono
solo script per programmi di macOS: `finestra.js` (`osascript`) è la finestra, `motore.pl` (`perl`) fa il resto, `curl` va in rete.

- Non parte mai da sola e non lascia servizi. Il motore vive finché è aperto il suo stdin: se la finestra si chiude o cade,
  ferma quello che ha avviato ed esce. Un processo che si stacca apposta può sfuggire.
- Il rapporto parte da solo appena si fa entrare qualcuno e resta in `/Users/Shared/HackMate`, salvato un pezzo alla volta. Senza
  rete lo fa il pulsante «Salva un rapporto».
- **Il controllo completo non è una barriera.** Chi scrive ACCETTO dà le chiavi del Mac a chi lo assiste. Partono senza chiedere
  solo i comandi di un elenco che legge e basta (`%LEGGE` in `motore.pl`); tutti gli altri aspettano un sì. I filtri aiutano contro
  gli sbagli, non contro chi vuole fare danni: un comando accettato può fare tutto quello che può fare l'utente, anche mostrare
  finestre finte. Per questo **la password non si scrive mai in finestre che compaiono da sole**, ma solo subito dopo aver letto
  nella finestra dell'assistenza un comando che comincia con `sudo` e che si vuole davvero.
- Il sì vale per il testo mostrato: ogni domanda ha un numero a caso scelto dal motore, e la finestra rimanda il testo che ha nel
  riquadro. Se è diverso non parte niente. Lo stato va alla finestra in un tubo, non in un file che un comando potrebbe riscrivere.
- La password di amministratore la chiede la finestra di macOS; i comandi che potrebbero chiederla o leggerla si rifiutano, come
  quelli da amministratore troppo lunghi per leggersi tutti nella richiesta.
- **La password proposta dalla guida è pubblica**: finché apre questo Mac il controllo completo non si accende, e restano i controlli
  e il rapporto. Il programma prova quella e nessun'altra (`dscl . -authonly`), per chi usa il Mac e per ogni amministratore, quando
  si chiede il controllo completo (al massimo una volta ogni 30 secondi) e di nuovo dopo ACCETTO. Vale come cambiata solo con `eDSAuthFailed`; ogni altra risposta blocca.
  `/usr/local/hackmate/accesso.conf` (`hana.write_access()`) dice solo che cosa ha messo la guida; con `copia` il blocco resta,
  perché quella password non è scritta sul Mac e non si può provare. Non coperti: un amministratore rinominato, gli amministratori
  dentro gruppi annidati, una password rimessa a quella pubblica mentre il controllo completo è già acceso.
- I comandi che danno una password a `su`, `osascript`, `dscl`, `security` e simili si rifiutano, e `sudo` vale solo come prima
  parola del comando. Anche questo aiuta contro gli sbagli e non è una barriera: un testo si può sempre scrivere in un altro modo.
- Se non si riesce a sapere se lo schermo è sbloccato, o se la finestra non si vede bene, il controllo completo si spegne.
- `pulisci_live()` ripete le regole di `hmlassist.pulisci()` e `usciti_male()` è in tutti e due: vanno cambiate insieme.
- Con macOS spento, dalla live, il controllo `macos` legge gli stessi registri dal suo disco con `anathema-media`, senza montarlo.
- L'indirizzo si legge da `/usr/local/hackmate/assistenza.conf` o da `Contents/Resources/assistenza.conf` (riga
  `HML_ASSIST_URL=...`): li scrive `hana.write_assist_conf()` durante «Installa su un disco» e nella copia su chiavetta del menu
  F9. Senza, lo chiede la finestra.

## Prove

`python3 -m unittest tests.test_hmlassist`: con PHP prova `api.php`, con node il formato della console. Per provare la console a
mano: `python3 tests/portalino_finto.py` e poi `http://127.0.0.1:8767/`.

`python3 -m unittest tests.test_assistenza_macos`: il motore per macOS contro i moduli della live (serve perl; il dialogo intero
solo su Linux e macOS). `tests/prova_finestra.py` preme la finestra vera su un Mac di GitHub.
