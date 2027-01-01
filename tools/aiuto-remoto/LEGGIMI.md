# Aiuto a distanza sul Mac di un amico

Qui c'è come entrare nel Terminale del Mac di chi sta al PC, senza toccare il router e senza chiedergli la password
del Mac, e i passi dei fix di adesso, uno per PC. Vale per tutte le sessioni e per chi aiuta a distanza.

Regole:
- Non si chiede mai una password in chat. Quando serve `sudo`, la scrive chi sta al PC nella sua finestra.
- Nei file pubblici si scrive «PC di un amico», «PC B85», «PC con HD 530», «chi sta al PC»: mai nomi, numeri di serie o MAC.
- Registri e rapporti che arrivano dai PC degli amici restano privati: non vanno nel repo né negli artifact.

## 1. upterm: condividere il Terminale

upterm condivide il Terminale di chi sta al PC attraverso un server pubblico (porta 443). Chi aiuta entra con una
riga `ssh`. Basta l'approvazione di chi sta al PC: non serve la password del Mac e non serve aprire porte.

### Modo automatico (consigliato)

Si installa **una volta sola**. Chi sta al PC manda **una volta** il codice del canale (`hml-` e 24 lettere e
numeri). Poi, a ogni accensione del Mac, si apre da sola una finestra del Terminale «Aiuto a distanza acceso» e
chi sta al PC deve solo dare l'ok quando chi aiuta chiede di entrare. macOS 26/27, Mac Intel e Apple Silicon.

**Chi sta al PC, una volta sola** (nel Terminale):

```
cd ~/Downloads
curl -LO https://raw.githubusercontent.com/secur-hub/HackMate-Live/01ac9bce489b04bbaa279c1347bebf595dd0d8b5/tools/aiuto-remoto/Aiuto-a-distanza.command
shasum -a 256 Aiuto-a-distanza.command
sh Aiuto-a-distanza.command
```

Impronta: `1772bf441f1aed66230b62c55da931f8dbe38c734f7f3b3e08ec63bc106f9182`.

Il programma spiega a schermo cosa fa e installa solo se chi sta al PC scrive `SI`. Alla fine mostra grande
«Manda questo codice a chi ti aiuta: hml-…» e lo copia già negli appunti (Cmd+V in Telegram o WhatsApp). Il codice
resta sempre lo stesso. La finestra «Aiuto a distanza acceso» si apre subito e poi a ogni accesso al Mac.
Se macOS chiede se `osascript` può controllare «Terminal», si risponde OK (serve ad aprire la finestra; se si
risponde no, la finestra si apre lo stesso in un altro modo).

- `sh ~/.hackmate-aiuto/aiuto.sh stato`: dice se è installato e se adesso è acceso.
- `sh ~/.hackmate-aiuto/aiuto.sh togli`: toglie tutto (avvio automatico, cartella `~/.hackmate-aiuto`, upterm acceso).
- Rilanciare `sh Aiuto-a-distanza.command` aggiorna upterm e tiene lo stesso codice.

**Chi aiuta** (Linux o macOS), con il codice ricevuto:

```
curl -LO https://raw.githubusercontent.com/secur-hub/HackMate-Live/01ac9bce489b04bbaa279c1347bebf595dd0d8b5/tools/aiuto-remoto/entra.sh
shasum -a 256 entra.sh        # su Linux: sha256sum entra.sh
sh entra.sh hml-...
```

Impronta: `5cf4f22b0484a5eb2492f46d31cdc23fe3f2879d8a381ddd831eed86a37aa6a5`.

- `sh entra.sh hml-...`: legge l'ultima riga di accesso dal canale, scarica upterm in `~/.cache/hackmate-aiuto` se
  manca (con una chiave ssh sua) e chiede di entrare. Mostra un codice di 6 lettere: è lo stesso che chi sta al PC
  vede nella finestra dell'ok, così al telefono si controlla che sia la persona giusta.
- `sh entra.sh hml-... aspetta`: resta in ascolto finché arriva una riga nuova (per esempio il Mac si sta
  accendendo), la stampa ed esce.
- `sh entra.sh hml-... riga`: stampa solo l'ultima riga di accesso.

Come funziona l'ok: chi aiuta entra prima in una sessione dove vede solo «aspetta l'ok» e non può scrivere comandi.
Sul Mac compare una finestra «Chi ti aiuta chiede di entrare… (codice XXXXXX). Lo fai entrare?» con «Non entrare» e
«Fai entrare». Con «Fai entrare» si apre una seconda sessione dove può entrare solo la chiave di chi ha chiesto, ed
`entra.sh` ci entra da solo: lì c'è il Terminale condiviso, e chi sta al PC vede tutto nella sua finestra. Ogni
ingresso in più vuole un altro ok, se no la sessione si chiude. Chi entra non può mai lanciare comandi a parte,
copiare file o aprire porte (upterm con `--no-exec --no-sftp --no-forwarding`).

Da sapere:
- Senza l'ok di chi sta al PC nessuno entra. «Non entrare», oppure nessuna risposta in 2 minuti, vuol dire no.
- La finestra «Aiuto a distanza acceso» mostra sempre quando è acceso. Chiudendola si spegne fino al prossimo
  accesso al Mac. Se la rete cade, riprova ogni 30 secondi per al massimo 2 ore.
- Il codice del canale è segreto, ma ntfy.sh è un servizio pubblico: dentro passano solo la riga ssh, la chiave
  pubblica di chi aiuta e l'ok, mai password. Il codice non va scritto nel repo né in chat pubbliche.
- `togli` spegne e toglie tutto.
- Chi sta al PC deve sapere e volere che sia installato: lo installa lui, dopo aver letto la spiegazione.

### La prima volta (chi sta al PC, nel Terminale)

```
cd ~
curl -LO https://github.com/owenthereal/upterm/releases/latest/download/upterm_darwin_amd64.tar.gz
tar xzf upterm_darwin_amd64.tar.gz
ssh-keygen -t ed25519
```

A `ssh-keygen` si preme Invio a tutte le domande. Su un Mac con Apple Silicon il file è `upterm_darwin_arm64.tar.gz`.

### Ogni volta

1. Chi sta al PC scrive:
   ```
   cd ~
   ./upterm host
   ```
   La prima volta può chiedere «Are you sure you want to continue connecting (yes/no)?»: si scrive `yes`.
2. Compare una schermata con «Session:» e una sezione **SSH**. Chi sta al PC seleziona la riga che comincia con
   `ssh ` e contiene `@uptermd.upterm.dev`, la copia con Cmd+C e la manda **come testo** (Telegram, WhatsApp),
   non come foto.
3. Chi aiuta incolla quella riga nel proprio Terminale ed entra nel Terminale dell'amico.
4. Se upterm chiede di approvare l'accesso, chi sta al PC accetta.
5. Alla fine chi sta al PC scrive `exit` oppure chiude la finestra: la sessione finisce.

Il codice cambia **ogni volta** che si lancia `./upterm host`. Dopo un riavvio del Mac la sessione si chiude: si
rilancia `./upterm host` e si manda la riga nuova.

### Errori già visti

| Cosa si vede | Cosa fare |
|---|---|
| `no such file or directory: ./upterm` | prima `cd ~`, poi di nuovo `./upterm host` |
| `-server` non trovato, o `upterm.de` | sono errori di battitura: due trattini `--server` e `upterm.dev` con la «v» |
| il telefono cambia `--` in un trattino lungo, o le virgolette in virgolette curve | scrivere il comando a mano sulla tastiera del Mac, non incollarlo dal telefono |
| `handshake failed: EOF` | server pubblico sovraccarico o rete che disturba: riprovare con `./upterm host --server wss://uptermd.upterm.dev` |
| «Permission denied (publickey)» o chiede una password | manca la chiave di chi aiuta: anche lui fa `ssh-keygen -t ed25519` sul proprio computer e riprova |
| «nessun computer collegato con quel codice» | la sessione è chiusa o il codice è vecchio: rilanciare `./upterm host` e usare la riga nuova |
| `killed` o «cannot be opened» all'avvio di upterm | macOS non lo lascia partire: mandare la foto a chi aiuta |

Da upterm non si trascinano file. I fix qui sotto si scaricano con `curl` direttamente sul Mac dell'amico, quindi
non serve mandarglieli. Se `curl` non va, chi sta al PC li riceve su Telegram e li salva in Download.

## 2. I fix di adesso

Ogni fix si scarica da un commit preciso del repo: il file è sempre lo stesso. Dopo lo scaricamento si controlla
l'impronta (`shasum -a 256`): deve essere uguale a quella scritta qui.

### PC con HD 530 (grafica Intel): Meteo e anteprime del Finder che si chiudono

Vale per la 1.12 e la 1.13 (la 1.14 ha già la correzione). Cambia un solo file nostro,
`/usr/lib/HMLMetalAdattatore.dylib`; quello di prima va in `/Users/Shared/HackMate`.

```
cd ~/Downloads
curl -LO https://raw.githubusercontent.com/secur-hub/HackMate-Live/03f447490a168a2da3787b4e3a5a13c3bb56b604/tools/ricerca-igpu/kit-meteo/ripara-meteo-mac.sh
shasum -a 256 ripara-meteo-mac.sh
```

Impronta: `7249b213aee3098642aa7d1759612f4505fe1e50445eb063782c51fd04a9313b`.

```
sudo sh ~/Downloads/ripara-meteo-mac.sh
```

Chi sta al PC scrive la password, poi si riavvia il Mac. Dopo il riavvio:

```
sudo sh ~/Downloads/ripara-meteo-mac.sh stato
```

Per rimettere com'era: `sudo sh ~/Downloads/ripara-meteo-mac.sh ripristina`.
Per spegnere solo i ripieghi senza togliere niente: `echo spento | sudo tee /usr/local/hackmate/metal-texture`.

Se Meteo o le anteprime del Finder si chiudono ancora, si raccolgono i rapporti (vedi sotto, «Raccogli rapporti»),
subito dopo aver fatto chiudere l'app.

### PC B85 con RX 570: schermo nero sull'HDMI con i driver AMD

Si lancia dal macOS 27 del disco USB della prova (quello che si vede con la Scrivania). Prova per un avvio solo:
driver AMD senza l'acceleratore, diagnosi salvata da sola a 3, 8 e 15 minuti, poi torna tutto normale.

```
cd ~/Desktop
curl -LO https://raw.githubusercontent.com/secur-hub/HackMate-Live/8401b7033b39b1a69e64d2e84a841789e91d3c19/tools/ricerca-amd/pc-b85/kit/RX570-correzione.command
shasum -a 256 RX570-correzione.command
```

Impronta: `97f57fdd4cb73e215d07d74c3b5ce7c1b34de19123e35fbafd2e545f22e8c6f9`.

1. `sh ~/Desktop/RX570-correzione.command`: chi sta al PC scrive la password, poi `SI`.
2. Il Mac si riavvia e **upterm si chiude**: è normale. Se serve, chi sta al PC sceglie di nuovo il disco USB con F11.
3. Chi sta al PC non tocca niente per 25 minuti. Solo dopo 5 minuti stacca e riattacca il cavo HDMI dalla scheda
   video. Se vede qualcosa sullo schermo, fa una foto.
4. Dopo circa 20 minuti si riavvia da solo e torna la Scrivania. Se dopo 25 minuti non si è riavviato, preme una
   volta il tasto reset.
5. Chi sta al PC rilancia `./upterm host` e manda la riga nuova. Si aspettano 5 minuti, poi di nuovo
   `sh ~/Desktop/RX570-correzione.command`: sulla Scrivania compare `RX570-risultati.zip`, che chi sta al PC manda a
   chi aiuta (privato, non nel repo).
6. **Rendere fisso il fix**, solo se nella prova si è vista la Scrivania (foto o `schermi.txt` nello zip con il
   monitor acceso): `sh ~/Desktop/RX570-correzione.command fissa`, poi `SI`. La collezione di prima si salva in
   `anathema/xkc-stabile.bin` nella partizione di avvio, e la variante provata diventa quella di tutti gli avvii. Poi
   si riavvia. Per tornare indietro: `sh ~/Desktop/RX570-correzione.command togli-fissa`. Se dopo `fissa` il Mac non
   si vede più: dalla chiavetta HackMate (live, F9 → shell) si rimette `anathema/xkc-stabile.bin` al posto di
   `anathema/xkc.bin` nella partizione EFI del disco USB.
7. Solo se serve togliere tutto (anche il fisso): `sh ~/Desktop/RX570-correzione.command ripristina`.

Prima di tutto, per sapere a che punto è: `sh ~/Desktop/RX570-correzione.command stato` (versione del kit, prove
fatte, se la correzione è fissa). Se la versione non è `73141d85`, il file è vecchio: si riscarica.

Si può lanciare anche con un doppio clic sul file, senza upterm: i passi sono gli stessi.

### NUC8 BE: WindowServer che cade aprendo Suono (grafica)

Prova delle opzioni che usano le configurazioni dei NUC8 con OpenCore (A53, `tools/ricerca-igpu/a53/RISULTATI.md` sul
ramo `prova/a53`). Cambia pochi byte del driver dello schermo nella collezione dei driver (`\anathema\xkc.bin`). La
prima volta la collezione com'era si salva anche nella chiavetta. **Si lancia dalla live** (chiavetta, F9 → shell, già
root), non da macOS. Nel simulatore non rompe niente, ma il crash lì non si riproduce: non è sicuro che lo risolva.

Nella live upterm si scarica per Linux: `upterm_linux_amd64.tar.gz` al posto di `upterm_darwin_amd64.tar.gz`, stessi
passi (anche `ssh-keygen`, perché la live riparte pulita a ogni avvio).

```
cd /tmp
curl -LO https://raw.githubusercontent.com/secur-hub/HackMate-Live/8e86a206bd8f2cb7ec517ead1103395aff1d86f0/tools/ricerca-igpu/a53/prova-nuc.sh
curl -LO https://raw.githubusercontent.com/secur-hub/HackMate-Live/8e86a206bd8f2cb7ec517ead1103395aff1d86f0/tools/ricerca-igpu/a53/fb-nuc.py
sha256sum prova-nuc.sh fb-nuc.py
```

Impronte: `prova-nuc.sh` `88ecfaefe1b36766d7cee187fae0e020d0629c1332deb064a4ef3b413556dfa2`,
`fb-nuc.py` `bda0ca386bb907da4fac85df9379a8e8150da4aed225bbe2610ecb779296437d`.

1. `sh /tmp/prova-nuc.sh stato`: che cosa c'è adesso.
2. `sh /tmp/prova-nuc.sh online`, poi si riavvia in macOS e si apre Impostazioni → Suono.
3. Se cade ancora: di nuovo dalla live `sh /tmp/prova-nuc.sh online,p3ea50009`, riavvio, Suono.
4. Per tornare com'era: `sh /tmp/prova-nuc.sh togli`.

Dopo ogni prova, da macOS «Raccogli rapporti» (qui sotto) per avere il rapporto d'arresto.

### NUC8 BE: spegnere l'audio HDMI

Solo come prova: di base l'audio HDMI sul NUC resta acceso, perché il crash di Suono è grafico (F41). Vale per macOS 27
installato dalla live con IOAudioHDA (1.12, 1.13, 1.14). Lo script cambia pochi byte di IOAudioHDA nella collezione dei
driver (`\anathema\xkc.bin` nella partizione EFI), all'inizio di tre sue funzioni: nessuna uscita HDMI, il codec audio
della grafica non si tocca, nessuna attesa del driver dello schermo. Restano le prese del Realtek (cuffie, microfono). È lo
stesso effetto di `-iahdanohdmi` del ramo `prova/h8`, senza ricompilare IOAudioHDA e senza scaricare driver. La prima volta
la collezione com'era si salva in `/Users/Shared/HackMate`.

```
cd ~/Downloads
curl -LO https://raw.githubusercontent.com/secur-hub/HackMate-Live/8493b95d9ae29b1376599200acdd2824e6e4e584/tools/aiuto-remoto/nuc-audio-hdmi.sh
shasum -a 256 nuc-audio-hdmi.sh
```

Impronta: `b63ac9285254d5f5bf4c3b2b46f05a7e7d06ce6d3413f7f1dbb5a2a563281705`.

1. `sudo sh ~/Downloads/nuc-audio-hdmi.sh stato`: che cosa c'è adesso (non cambia niente). Chi sta al PC scrive la
   password.
2. `sudo sh ~/Downloads/nuc-audio-hdmi.sh spegni`, poi si riavvia il Mac. upterm si chiude: chi sta al PC rilancia
   `./upterm host` e manda la riga nuova.
3. Dopo il riavvio `sudo sh ~/Downloads/nuc-audio-hdmi.sh stato` dice «spento»; in Impostazioni → Suono non c'è più
   l'uscita del monitor, le cuffie sì.
4. Per riaccenderlo: `sudo sh ~/Downloads/nuc-audio-hdmi.sh accendi`, poi riavvio.

Se dopo `spegni` macOS non parte più: dalla live (chiavetta, F9 → shell, già root) gli stessi comandi senza `sudo`:
`cd /tmp`, il `curl` di sopra, `sha256sum nuc-audio-hdmi.sh`, poi `sh /tmp/nuc-audio-hdmi.sh accendi`. Da macOS, solo
se `accendi` non bastasse: `sudo sh ~/Downloads/nuc-audio-hdmi.sh ripristina` rimette tutta la collezione salvata la prima
volta (toglie anche le modifiche fatte dopo, per esempio quelle di `prova-nuc.sh`). Se lo script dice «NON FATTO» non ha
scritto niente.

## 3. Raccolta di registri (non cambiano niente)

### Raccogli rapporti (grafica Intel: Meteo, Finder, anteprime)

Rapporti d'arresto, registro degli ultimi 30 minuti di Finder, anteprime, Meteo e WindowServer, impronta
dell'adattatore Metal. Risultato: `rapporti.zip` sulla Scrivania.

```
cd ~/Desktop
curl -LO https://raw.githubusercontent.com/secur-hub/HackMate-Live/prova/f44-aiuto-remoto/tools/aiuto-remoto/Raccogli-rapporti.command
sh ~/Desktop/Raccogli-rapporti.command
```

### Registri RX 570 (PC B85)

Registri della partizione di avvio del disco USB (`anathema/*.log`, `report.txt`), rapporti di macOS, righe AMD del
registro e `system_profiler`. Risultato: `registri-rx570.zip` sulla Scrivania. Per la prova del kit qui sopra serve
`RX570-risultati.zip`, non questo.

```
cd ~/Desktop
curl -LO https://raw.githubusercontent.com/secur-hub/HackMate-Live/prova/f44-aiuto-remoto/tools/aiuto-remoto/RX570-registri.command
sh ~/Desktop/RX570-registri.command
```

Tutti e due chiedono la password (la scrive chi sta al PC). Alla fine chiedono Invio per chiudere.
