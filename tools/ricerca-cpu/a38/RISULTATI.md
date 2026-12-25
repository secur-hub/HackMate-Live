# A38: più processori sotto macOS 27, proposta per la live (per C)

25/12, solo codice e test locali, **nessuna run di GitHub**. Ramo `prova/a38`, partito da `origin/guida/metal-intel`
(`6616ffe`, la base della chiavetta completa che ha il PC di un amico). La live non è stata toccata: qui c'è solo una
proposta, che C può applicare se vuole.

## In breve

Oggi tutte le nostre chiavette Anathema partono con `cpus=1`, quindi macOS 27 usa un solo thread. Il valore viene dal
passo 70 di Anathema (`70-stick-portable.sh`, riga 439 alla `8083935`); `M27_CPUS=0` lo toglie (vedi A35). La proposta
aggiunge tre cose:

1. **Un interruttore `HML_CPUS`** (`1`, `tutti` o un numero), che arriva fino a `M27_CPUS` del passo 70. Il valore di
   base lo decide `hwprobe` ed è **per ora sempre `1`**: nessun PC cambia comportamento. La scelta però è pronta.
2. **Nella guida, il pulsante «Processori»** nella schermata di Anathema. Compare quando la live trova un disco con il
   caricatore di Anathema (una chiavetta già fatta o un disco già installato). Da lì si fa una **prova con tutti i
   processori per una sola partenza**, la si rende fissa o si torna a un processore. Testi in italiano e inglese.
3. **Nel rapporto hardware per Anathema** (`hwprobe --anathema`), una riga con processori, core, thread e se la prova è
   consigliata.

## 1. Le due basi: `guida/metal-intel` e `prossima-versione`

| | `guida/metal-intel` (`6616ffe`) | `prossima-versione` (`2da9710`) |
| --- | --- | --- |
| Base comune | `7fb49b6` | `7fb49b6` |
| Commit solo qui | 6: Metal per la grafica Intel nella live (`429461b`), guida inglese per Metal (`cf950d4`), elenco di ciò che è pronto (`6aeb447`), chiavetta completa con driver Intel e Metal già pronti (`ec74d36`), due aggiornamenti della guida sul simulatore (`d4863e1`, `6616ffe`) | 2: rapporto hardware senza chiave di Windows né SMBIOS grezza (`0250346`), nomi ripuliti, USB completo, porte PCIe, ACPI (`2da9710`) |
| File diversi | 45 (+4899 −769): soprattutto `guide.py`, `hmlanathema.py`, `costruisci-in-alpine.sh`, `hwprobe/*`, `tools/ricerca-igpu/HMLMetalAdattatore/*` | |
| `ANATHEMA_REV` | `808393528dd1…` (0.1.0) | uguale |

Le due basi si uniscono senza conflitti (`git merge origin/guida/metal-intel` su `prossima-versione`: prova fatta in un
worktree temporaneo, poi buttato).

## 2. Che cosa cambia, file per file

| File | Cambio |
| --- | --- |
| `rootfs-overlay/.../anathema/costruisci-in-alpine.sh` | tre funzioni nuove: `cpu_valore` (ripulisce `HML_CPUS`: vuoto, `1`, `tutti`/`all`/`0`, un numero; altro = errore), `xargs_cpu` (la stessa riga degli argomenti con `cpus=` tolto o messo dopo `dart=0`, come il passo 70), `cpu_caricatore` (cambia `\anathema\xargs.txt` in un'immagine FAT con mtools, anche all'offset `@@20480`, e lo rilegge). **Fase `completa`:** con `tutti` o un numero, `export M27_CPUS=0` prima di `passo 70-stick`; con un numero anche `passo 70-processori` subito dopo. **Fase `scrivi`:** se `HML_CPUS` è impostata, `passo usb-processori` sul disco appena scritto (solo lì: la copia nell'area resta com'è). Un errore qui non ferma l'installazione: il disco parte come prima |
| `rootfs-overlay/.../hmlanathema.py` | `start()` passa `HML_CPUS=cpu_default()` alle fasi `completa` e `scrivi` (non a `intel`, `importa`, `corredo`). Nuove: `cpu_advice()`, `cpu_default()`, `args_cpus()`, `args_with_cpus()`, `cpu_disks()`, `cpu_try()`, `cpu_cancel()`, `cpu_keep()`, `cpu_back()` |
| `rootfs-overlay/.../guide.py` | pulsante `#cpu` «Processori»/«Processors» (quarto pulsante, solo se c'è un disco con Anathema e non si sta scrivendo un disco); una riga di stato quando una prova è pronta o è appena stata fatta; due finestre di scelta (quale disco, che cosa fare); nomi dei passi `usb-processori` e `70-processori` |
| `rootfs-overlay/.../hwprobe/cpu.py` | `flags` ha anche `constant_tsc` e `nonstop_tsc`; nuove `macos27_cpus()` e `macos27_cpus_line()`. Rinominata una variabile `_` in `_eax` (il test di i18n non vuole `_` riassegnato) |
| `rootfs-overlay/.../hwprobe/anathema.py` | `report()` ha la chiave `cpus`; `render_text()` scrive la riga. La segnalazione su GitHub per gli autori di Anathema **non cambia** |
| `rootfs-overlay/.../hwprobe/i18n_en.py` | 11 testi inglesi |
| `tests/test_hmlanathema.py` | classi `Processors` (6 test) e `ProcessorsOnTheDisk` (5 test) |
| `tests/test_hwprobe_anathema.py` | classe `Processors` (4 test) |
| `tests/test_guide.py` | 6 test «processors»; `cpu_disks` e `cpu_advice` finti in `setUp` (mai una partizione EFI vera nei test) |

### 2.1 Il valore di base (`hwprobe`)

`macos27_cpus(cpu, virtual)` dà `{"sockets", "cores", "threads", "default": "1", "try", "why"}`. **`default` è sempre `"1"`.**
`try` (prova consigliata) è vero solo se:
- ci sono almeno 2 thread, un solo processore fisico, nessun hypervisor;
- non è un processore ibrido (core P ed E: sul portatile Raptor Lake degli autori si blocca con `cpus=4` o più);
- il TSC non è dichiarato non invariante (`constant_tsc` e `nonstop_tsc`; se manca la riga dei flag non si blocca);
- è un Intel «client» di 4ª generazione o più recente (Haswell+), oppure un AMD Zen.

Per il PC di un amico (i5-6600) la riga è:

```
Processori per macOS 27: 1 processore, 4 core, 4 thread; di base ne parte uno (cpus=1). Prova con tutti: consigliata (Intel Haswell o più recente con TSC invariante: come i PC su cui gli autori di Anathema arrivano alla scrivania con tutti i core).
```

Quando ci saranno risultati dal PC vero, per cambiare il valore di base basta che `macos27_cpus()` restituisca
`"tutti"` dove `try` è vero (una riga). Lo script e la guida sono già pronti.

### 2.2 La prova dalla guida, e il caricatore 0.1.0

Codice letto alla `8083935` (`crates/anathema-xboot/src/main.rs`):
- `take_try()` (righe 1659-1674), chiamata alla riga 1912 con `\anathema\xargs-try.txt` e `\anathema\xargs-tried.txt`:
  legge il file di prova, ne scrive una copia `xargs-tried.txt`, cancella `xargs-try.txt` e usa la riga **solo se la
  cancellazione è riuscita**. Tutto avviene prima di avviare il kernel: se macOS si blocca, la partenza dopo usa di nuovo
  `xargs.txt`. Sullo schermo: `TEST BOOT: ... used once, now \anathema\xargs-tried.txt; the next boot is back on the stable file`.
- Righe 2836-2840: dopo una partenza di prova il caricatore scrive anche `\anathema\boot-try.log` (la partenza normale
  dopo sovrascrive `boot.log`, non questo).
- Riga 1876: anche il controllo delle copie usa `xargs-try.txt`, se c'è.

Che cosa fa la live (la partizione EFI si monta solo per il tempo dell'operazione, poi si smonta):

| Azione | Quando si offre | Che cosa scrive |
| --- | --- | --- |
| «Prova con tutti i processori (una sola partenza)» | `xargs.txt` ha `cpus=` e non c'è già una prova pronta | `xargs-try.txt` = la riga di `xargs.txt` senza `cpus=1`; cancella `xargs-tried.txt` e `boot-try.log` della prova di prima, così dopo si capisce se la prova è partita |
| «Togli la prova non ancora fatta» | c'è `xargs-try.txt` | cancella `xargs-try.txt` |
| «Usa sempre tutti i processori» | dopo una prova (`xargs-tried.txt` senza `cpus=`) | `xargs-prima.txt` = la riga di prima (una volta sola), poi `xargs.txt` senza `cpus=1` |
| «Torna a un solo processore» | `xargs.txt` senza `cpus=1` | rimette `xargs-prima.txt` (se c'è e ha `cpus=1`), altrimenti aggiunge `cpus=1` dopo `dart=0` |

Ogni scrittura passa da un file temporaneo, `fsync`, cambio di nome e rilettura: mai un `xargs.txt` a metà. Niente si
scrive mentre una costruzione o un'installazione è in corso. La partizione EFI della live non si guarda mai.
`xargs-prima.txt` e `xargs-hml.tmp` sono nomi che il caricatore non legge (controllato in `main.rs`).

## 3. Test

Lanciati sul ramo (Python 3.13, Textual 8.2.8, mtools e dosfstools presenti):

| Test | Esito |
| --- | --- |
| `tests/test_hmlanathema.py` (82, di cui 11 nuovi; uno scrive davvero su una FAT da 2 MB all'offset 20480 con mtools) | OK |
| `tests/test_hwprobe_anathema.py` (32, di cui 4 nuovi), `test_hwprobe_i18n.py`, `test_hwprobe_collect.py` | OK |
| `tests/test_guide.py -k processors` (6 nuovi) e `-k intel` | OK |
| **suite intera** `python3 -m unittest discover -s tests` | **OK: 634 test in 330 s, 17 saltati** (gli stessi che si saltano senza HackMate o senza dati veri) |

La stessa proposta adattata a `prossima-versione` (vedi § 4) passa `test_hmlanathema`, `test_hwprobe_*` (202 test) e
`test_guide -k processors -k anathema -k intel` (32 test).

## 4. Come C la può applicare a `prossima-versione`

Ci sono due file:
- `proposta-cpu.patch`: differenza rispetto a `guida/metal-intel` (solo live e test, 9 file);
- `proposta-cpu-prossima-versione.patch`: la stessa, già adattata a `prossima-versione` senza Metal. Cambiano solo tre
  punti di `guide.py` e uno di `tests/test_guide.py`, dove la versione Metal ha righe in più.

Strada A, se C vuole anche Metal in `prossima-versione` (le due basi si uniscono senza conflitti):

```
git checkout prossima-versione
git merge origin/guida/metal-intel
git apply tools/ricerca-cpu/a38/proposta-cpu.patch     # dal ramo prova/a38
cd tests && python3 -m unittest test_hmlanathema test_hwprobe_anathema test_hwprobe_i18n test_guide
```

Strada B, solo i processori:

```
git checkout prossima-versione
git apply tools/ricerca-cpu/a38/proposta-cpu-prossima-versione.patch
```

Tutte e due le patch si applicano pulite (`git apply --check`, provato il 25/12 su `origin/prossima-versione` `2da9710`,
su `origin/guida/metal-intel` `6616ffe` e sulla loro unione). Per la chiavetta completa non serve rifare nessuna copia:
il passo 70 conta solo per le costruzioni nuove, mentre `scrivi` e il pulsante lavorano sui dischi.

## 5. Rischi

- **Su macOS:** la prova con tutti i processori non è mai stata fatta su uno Skylake vero. Rischi e motivi sono in A35
  (§ 3) e A37: panic «Non-monotonic time» se il firmware lascia i contatori TSC sfasati (la correzione `7d2d31f9` non è
  nella 0.1.0), «IPI timeout» (finora solo in macchina virtuale), blocchi lunghi (sul Dell una pausa di circa due
  minuti), crash di programmi tradotti. In ogni caso la partenza dopo torna da sola a `cpus=1`.
- **Sulla live:**
  - la guida monta in sola lettura ogni partizione FAT dei dischi (non quella della live) per cercare `\anathema\xargs.txt`.
    Lo fa solo quando la schermata di Anathema si aggiorna e mai mentre si scrive un disco. Un ESP di Windows montato in
    sola lettura non cambia;
  - la partizione si smonta subito, quindi il disco di macOS 27 non resta «in uso» e si può ancora scegliere per
    un'installazione nuova;
  - con `HML_CPUS=1` ogni installazione ha un passo in più (`usb-processori`, «processori: già 1»).
- **Valore di base:** resta `1`. Il giorno in cui diventa `tutti`, anche `completa` cambia (`M27_CPUS=0`), e i dischi
  installati da allora partono con tutti i processori. Per tornare indietro c'è il pulsante, oppure `xargs-try.txt` con
  `cpus=1` come dice `docs/one-cpu-fallback.md` degli autori.
- **Hyper-Threading:** non si usa `\anathema\xnosmt`. Secondo A37, su un Intel con HT acceso dovrebbe dare un panic: per un
  thread per core si spegne l'HT nel BIOS. Con `HML_CPUS` = un numero (per esempio `cpus=4` su un 4C/8T) si limita il
  numero di thread, ma non si sceglie quali.

## 6. Cosa provare sul PC di un amico

Con la chiavetta di oggi, senza la proposta: le istruzioni a mano di A35 (§ 3.1, `xargs-try.txt` con `sed`). Prima conviene
lanciare `raccogli-cpu.sh` di A37 (ramo `prova/a37`): legge `TSC_ADJUST` e le righe «TSC ADJUST»/«TSC warp» di `dmesg`.

Con una live che ha la proposta: F9 → Anathema → «Processori» → «Prova con tutti i processori». Riavviare e scegliere il
disco di macOS 27, aspettare almeno 5 minuti. Poi da macOS, nel Terminale, `sysctl hw.activecpu hw.ncpu`: deve dire 4.
Tornare nella live: la schermata dice «la prova è stata fatta». Se macOS era arrivato alla scrivania e andava bene, si
sceglie «Usa sempre tutti i processori». Da mandare: `\anathema\boot-try.log` (solo testo) e che cosa si è visto.

## 7. Idee per dopo (non fatte)

- In `hwprobe`, leggere anche `tsc_adjust` e le righe «TSC ADJUST»/«TSC warp» di `dmesg` (A37): se ci sono, niente prova
  con la 0.1.0.
- Un ingresso `processori` in `anathema-prova.yml` e in `chiavetta-completa.yml`, che passa `HML_CPUS` alla fase
  `completa` o `scrivi`. Oggi i workflow non lo passano, quindi non cambia niente.
- Quando `ANATHEMA_REV` passerà al `main` di Anathema (TSC corretto), rivedere il valore di base.
