# Core e audio insieme (H6)

Ramo `prova/h6`: l'audio di `prova/h5` (H1-H4 riuniti) più i processori di A35-A38. Niente è acceso di base: senza scelte
la chiavetta e la live fanno quello che facevano prima (un processore, niente audio).

## Che cosa c'è

- **Audio** (vedi `tools/ricerca-audio/h3/RISULTATI.md` e `h4/PIANO.md`):
  - `HML_AUDIO=ioaudiohda` (IOAudioHDA corretto: prese della scheda madre e HDMI) oppure `anathemahda` (AnathemaHDA, solo
    prese, con la correzione dell'ALC892/897);
  - domanda «Audio» nella guida dopo i driver Intel;
  - `hml-audio-info` e la voce F9 per salvare i dati del codec.
- **Processori:**
  - `HML_CPUS` (`1`, `tutti` o un numero) in `costruisci-in-alpine.sh` e in `chiavetta-intel.sh`, con gli stessi valori;
  - pulsante «Processori» nella guida, che sul disco di macOS scrive la prova con tutti i processori per una sola partenza
    (A38);
  - riga sui processori nel rapporto hardware;
  - script `tools/ricerca-cpu/a37/raccogli-cpu.sh` per controllare dalla live che i contatori dei core siano allineati;
  - istruzioni a mano in `tools/ricerca-cpu/a35/RISULTATI.md` § 3.
- **Prove nel simulatore** (`prova-igpu-macos.yml`): l'input `cpu` (4 = quattro core, 4x2 = otto) si usa insieme a `audio`
  e `metal`.

## Prova sul PC di un amico, in ordine

1. Dalla live: `hml-audio-info` (o F9 → «Dati audio di questo PC sulla chiavetta») e `raccogli-cpu.sh`. Si mandano i due
   riassunti, mai l'archivio delle tabelle ACPI.
2. macOS come oggi, con un processore e senza audio: è il punto di partenza.
3. Processori: dalla guida, «Processori» → «Prova con tutti i processori (una sola partenza)». Sotto macOS
   `sysctl hw.ncpu hw.activecpu` (attesi 4 e 4) e l'ora giusta dopo mezz'ora. Se si blocca, si spegne e si riaccende:
   la partenza dopo torna da sola a un processore. Se va bene: «Usa sempre tutti i processori».
4. Audio: «Driver Intel» → driver → «Audio» → IOAudioHDA (casse del monitor HDMI e prese) oppure AnathemaHDA (solo prese).
   Sotto macOS: `system_profiler SPAudioDataType`, `afplay /System/Library/Sounds/Ping.aiff`, le cuffie infilate davanti.
   Se l'audio dà problemi, si rifanno i driver con «Niente audio».
