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

## Prove

`python3 -m unittest tests.test_hmlassist`: con PHP prova `api.php`, con node il formato della console. Per provare la console a
mano: `python3 tests/portalino_finto.py` e poi `http://127.0.0.1:8767/`.
