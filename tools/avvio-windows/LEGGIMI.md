# Banco di prova dell'avvio dei programmi Windows

Misura quanto ci mette un programma Windows ad aprirsi nell'app «Programmi Windows» (e nel suo motore `wine-unito`),
sempre nello stesso modo, così chi prova un miglioramento (cache, prefisso, wineserver, motore, app) confronta prima e dopo
con gli stessi numeri. Workflow: `.github/workflows/prova-avvio-windows.yml` (rami `prova/f40*`).

## Come si lancia

```
gh api -X POST repos/secur-hub/HackMate-Live/actions/workflows/prova-avvio-windows.yml/dispatches -f ref=prova/f40X \
  -f 'inputs[programmi]=ciao 7zip notepadpp libreoffice' -f 'inputs[ripetizioni]=3' -f 'inputs[mac]=intel' \
  -f 'inputs[variabili]=WINEESYNC=1' -f 'inputs[opzioni]=scenari=bc etichetta=prova-esync'
```

| input | base | che cosa |
|---|---|---|
| `unito_da` | `52749995713` | run con l'artifact `wine-unito`; si usa solo se `app_da` è vuoto (l'app si costruisce nella run con quel motore e con l'app del ramo) |
| `app_da` | `52757840043` | run con l'artifact `programmi-windows` (il `.dmg`, motore compreso) |
| `programmi` | tutti | id di `programmi.tsv` |
| `ripetizioni` | 3 | giri per ogni misura; si usa la mediana |
| `mac` | `intel` | `intel` (macos-15-intel), `apple` (macos-15, app per Intel sotto Rosetta) o `entrambi` |
| `variabili` | | variabili in più per Wine, `A=1 B=2`, senza spazi nei valori. Valgono nel modo `diretto`. L'app passa a Wine solo le variabili che non cominciano con `WINE`, `DYLD_`, `DXMT`, `ARRACK`, `HML_` (per provare una cosa dell'app usa un'app costruita apposta, `app_da`, o `risposte`) |
| `prima` | | comando bash eseguito una volta, dalla cartella del repository, dopo aver messo l'app in `/Applications` |
| `preparazione` | | comando bash eseguito dopo l'installazione di ogni programma, prima delle misure; ha `PFX WINE WS MO APP PROGRAMMA EXE` |
| `opzioni` | | `scenari=abcd modi=diretto,app limite=240 dopo=45 analisi=si etichetta=NOME risposte=chiave=valore;chiave=valore` |
| `licenze_microsoft` | | `AGREE`: giro «con», l'app installa da sola i componenti gratuiti di Microsoft (HandBrake vuole .NET Desktop Runtime 10). Senza, HandBrake è «saltato» |

Con `[misura]` nel messaggio di un commit su `prova/f40*` parte anche dal push, con i valori di base.
Una run con tutti i programmi, 3 ripetizioni e i due modi dura circa 2-3 ore su un Mac Intel di GitHub.

## Che cosa si misura

Per ogni programma, quattro **scenari**:

- **a, primo avvio**: per `ciao` il prefisso non c'è ancora (nel modo diretto lo crea `wine` da solo, nel modo app lo crea l'app
  con `creaDaZero`); per gli altri il programma è appena installato e non è mai partito (il prefisso si rimette ogni volta da una copia fatta subito dopo l'installazione);
- **b, server acceso**: `wineserver -p` e i servizi di Wine già accesi, il programma aperto e chiuso una volta prima (giro 0, non conta);
- **c, server spento**: dopo `wineserver -k`, prefisso pronto, file del motore e del programma nella cache del Mac;
- **d, dopo purge**: come c, ma dopo `sudo purge` (la cache dei file del Mac vuota, come dopo un riavvio).

E due **modi**: `diretto` (wine lanciato con le stesse variabili di `Motore.variabili()` dell'app per l'ambiente Programmi) e
`app` (doppio clic sull'icona creata dall'app, cioè `open` dell'avviatore; per `ciao` e i portatili `open` del `.exe`).

Per ogni avvio, `orologio` (in `orologio.m`) fa partire il comando e guarda da fuori, come l'app: i processi del prefisso
si riconoscono dalla variabile `WINEPREFIX`, le finestre da `CGWindowList`. Tempi in millisecondi dalla partenza:

- `finestra_ms`: la prima finestra sullo schermo di un processo del prefisso, più grande di 40x40 (la stessa regola di
  `finestre(di:)` dell'app, che però guarda una volta al secondo; qui ogni 25 ms). Non conta la finestrella di `wineboot`
  («il prefisso si sta preparando»);
- `grande_ms`: la prima finestra di almeno 320x200;
- `disegnata_ms` («pronta»): il primo momento in cui nella finestra più grande Vision legge almeno `testi` scritte
  (la stessa idea della prova di Office di D, che chiede 8 scritte; la foto si cancella subito, niente titoli). Si guarda ogni 0,4 s circa;
- `quieta_ms`: dopo la finestra, l'inizio del primo secondo in cui tutti i processi del prefisso insieme (wineserver compreso)
  usano meno di un decimo di processore. Se il programma non si calma entro `dopo` secondi (45) dalla finestra resta `null`.

**Scomposizione** (con `analisi=si`, base):

- `primo_eseguibile`: `wine --version` e `wineserver --version` la prima e la seconda volta sul Mac appena acceso (su Apple Silicon la prima traduzione di Rosetta);
- `prefisso`: i pezzi della creazione del prefisso come li fa l'app: `wineboot --init`, `winecfg -v win11`, `regedit office.reg`, chiusura del server;
- `ciao`: il programma `ciao.exe` misura da dentro il caricatore (dalla creazione del processo a `wmain`), `user32`+`gdi32`,
  200 letture del registro, il primo carattere, l'elenco di tutti i caratteri, la finestra fino al primo disegno;
- per ogni programma: grandezza di `system.reg`/`user.reg` e del prefisso, `cmd /c exit` con il server spento e acceso
  (quanto costa far partire server e servizi in quel prefisso), e un avvio con `WINEDEBUG=+timestamp,+loaddll,+process`:
  DLL caricate (builtin/native), processi avviati, quando arrivano le DLL importanti (winemac.drv, mscoree, coreclr, d3d11...) e i
  buchi più lunghi fra due DLL dello stesso processo (dove il programma lavora o aspetta). Con il registro acceso tutto è più lento: conta il confronto, non il valore.
  Durante lo stesso avvio, dopo 3 secondi, `sample` (8 secondi) sul processo del prefisso che ha usato più processore: in
  `campione` le funzioni in cima alla pila con più campioni (le parti di Wine per Mac hanno i nomi, il codice Windows è `???`).

## Formato dei risultati (`avvio-windows/1`)

Artifact `avvio-intel` / `avvio-apple`, cartella `risultati/`:

- `meta.json`: `formato`, `mac` (`intel`|`apple`), `modello`, `processore`, `nucleo`, `memoria_gb`, `macos`, `motore` (versione.txt
  del motore dell'app), `giro` (`senza`|`con`), `ripetizioni`, `scenari`, `modi`, `variabili`, `risposte`, `prima`, `preparazione`,
  `etichetta`, `app_da`, `unito_da`, `run`, `sha`, `ramo`;
- `misure.jsonl`: una riga per avvio: `programma`, `scenario` (`a`|`b`|`c`|`d`; `analisi` = avvio con il registro acceso;
  `innesco` = primo avvio che installa un componente; `-` = programma saltato), `modo`, `giro` (0 = innesco di b, non conta),
  `esito` (`ok` | `nessuna finestra` | `chiuso senza finestra` | `nessun processo` | `saltato` | `non scaricato` | `non installato`),
  `finestra_ms`, `grande_ms`, `disegnata_ms`, `quieta_ms`, `cpu_ms` (processore usato dai processi del prefisso durante la misura),
  `scritte`, `scritte_max`, `processi_max`, `programmi` (nomi dei processi visti), `prima_finestra` (`w`, `h`, `livello`, `proprietario`),
  `server_acceso_prima`, `durata_ms`, `comando_finito`, `comando_codice`, e per `ciao` nel modo diretto `ciao` (i tempi da dentro, in ms);
- `scomposizione.jsonl`: righe con `tipo` = `primo_eseguibile` | `prefisso` | `programma` (campi come sopra; per `programma` anche
  `dll`, `dll_per_tipo`, `processi`, `principale`, `dll_note_ms`, `buchi_piu_lunghi`, `campione` (coppie [campioni, funzione]), `system_reg_kb`, `user_reg_kb`, `prefisso_mb`, `cmd_freddo_ms`, `cmd_caldo_ms`);
- `risultati.json`: `meta.json` più `mediane` (per programma, scenario e modo: `n`, `ok`, mediana, minimo e massimo di ogni tempo;
  per `ciao` le mediane dei tempi da dentro; per lo scenario a `primo_giro_finestra_ms`), `scomposizione`, `altre_misure`;
- `riassunto.md`: la tabella (finestra / disegnata / quieta, in secondi) che va anche nel riepilogo della run;
- `registri/`: l'uscita di Wine di ogni avvio diretto, i registri dell'app, il diario dell'app, `processi-*.txt` (chi resta acceso
  fra i giri di b), `campione.txt` (l'uscita intera di sample). Solo testo.

Confronto fra due run: `python3 tools/avvio-windows/analizza.py confronta prima/risultati.json dopo/risultati.json`.
Per un confronto giusto: stesso tipo di Mac, stesse ripetizioni, e meglio due run vicine nel tempo (i Mac di GitHub non sono tutti uguali).

## L'orologio in un'altra prova (per esempio quella di Office)

`orologio` si compila con una riga e si usa da solo, senza il resto del banco:

```
clang -O2 -fobjc-arc -o orologio tools/avvio-windows/orologio.m -framework Foundation -framework CoreGraphics -framework Vision
./orologio misura "$HOME/Library/Application Support/Programmi Windows/Programmi" 240 8 30 avvio.log -- open "$HOME/Applications/Programmi Windows/Word.app"
```

Scrive la riga JSON descritta sopra. Con la risposta di prova `debug=+timestamp,+pid,+loaddll,+process,err+all` l'app avvia
Wine con quel `WINEDEBUG` e l'uscita finisce nel registro dell'app (`Registri/*.log`), che `analizza.py loaddll` sa leggere.

## Cose da sapere sui Mac di GitHub

- Non hanno scheda grafica: quello che disegna con Direct3D/OpenGL (Office, Paint.NET) va nel processore e il disegno pesa più che su un Mac vero.
- Il disco è lento: lo scenario d (dopo `purge`) pesa molto più che su un Mac con SSD interno.
- Le macchine non sono tutte uguali: confronta run vicine nel tempo, con le stesse ripetizioni.
- Nel modo `app`, aprire un `.exe` (ciao, i portatili) passa per «Programmi Windows», che prima fa partire `strumento.exe elenco`
  per capire se il `.exe` installa qualcosa: è un costo vero di quel percorso, che le icone (avviatori) non hanno.

## File

- `banco.sh`: tutto il giro su un Mac; `orologio.m`: l'orologio (compilato nella run); `ciao.c`: il programma di riferimento
  (compilato con mingw nella run); `analizza.py`: conti, riassunto e confronto; `programmi.tsv`: programmi, indirizzi e impronte.
