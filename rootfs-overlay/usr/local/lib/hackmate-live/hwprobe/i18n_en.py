"""English catalogue for hwprobe, keyed by the Italian source text.

``EN``        texts wrapped in ``_()`` / ``N_()`` in the code.
``EN_FACTS``  strings marked ``F_()``: they are stored in the facts dictionary
              in Italian and translated by ``i18n.localize()`` when shown.
              ``{placeholders}`` there are matched back from the Italian text,
              so every such template needs some fixed text around them.

Rules (enforced by tests/test_hwprobe_i18n.py): every literal in the sources
has an entry, no entry is unused, and the ``{placeholders}`` of a translation
are those of its key.  Wording: plain sentences for people who are not
experts, the option names as they appear in firmware menus (Secure Boot, CSM,
AHCI, VT-d, CFG Lock), product names untouched.
"""

from __future__ import annotations

EN: dict[str, str] = {
    # ------------------------------------------------------------------ igpu.py
    "GRAFICA INTEL (per la ricerca sui driver di Tahoe in macOS 27)":
        "INTEL GRAPHICS (for the research on Tahoe's drivers in macOS 27)",
    "Scheda: 8086:{dev} (sottosistema {sv}:{sd}, revisione {rev})":
        "Device: 8086:{dev} (subsystem {sv}:{sd}, revision {rev})",
    "Memoria riservata dal BIOS alla grafica: {mb} MB (GGC {ggc})":
        "Memory the BIOS reserves for the graphics: {mb} MB (GGC {ggc})",
    "ATTENZIONE: sono meno di {mb} MB. Se il BIOS ha la voce DVMT, conviene alzarla: ai driver di Apple può non bastare.":
        "WARNING: that is less than {mb} MB. If the BIOS has a DVMT setting, raise it: Apple's drivers may need more.",
    "Tabella video del BIOS non letta: {what}": "BIOS video table not read: {what}",
    "Tabella video del BIOS: versione {ver} (OpRegion {op}, {src})": "BIOS video table: version {ver} (OpRegion {op}, {src})",
    "canale AUX {aux}": "AUX channel {aux}",
    "convertitore LSPCON (DisplayPort -> HDMI 2.0)": "LSPCON converter (DisplayPort -> HDMI 2.0)",
    "schermo interno": "built-in screen",
    "Uscite da dichiarare HDMI per i driver di Apple (Skylake/Kaby Lake): {out}":
        "Outputs to declare HDMI for Apple's drivers (Skylake/Kaby Lake): {out}",
    "nessuna (solo DisplayPort)": "none (DisplayPort only)",
    "B, C e D (tabella incompleta)": "B, C and D (incomplete table)",
    "Il BIOS indica un convertitore LSPCON: è l'uscita HDMI che con i driver di Apple ha bisogno di una correzione.":
        "The BIOS lists an LSPCON converter: that is the HDMI output that needs a fix with Apple's drivers.",
    # ------------------------------------------------------------------ nvidia.py: NVIDIA Turing output for NVClean
    "Monitor sulla NVIDIA": "Monitor on the NVIDIA card",
    "HDMI o DVI": "HDMI or DVI",
    "nessun monitor": "no monitor",
    "non determinata": "not determined",
    "prese del driver video": "connectors of the video driver",
    "registri della scheda": "card registers",
    "prese della scheda nella VBIOS": "card outputs in the VBIOS",
    "EDID del monitor": "monitor EDID",
    "sicuro": "certain",
    "probabile": "likely",
    "modo preferito {w}x{h} a {hz} Hz, {mhz} MHz": "preferred mode {w}x{h} at {hz} Hz, {mhz} MHz",
    "per NVClean: da chiedere (HDMI: {arg})": "for NVClean: ask the user (HDMI: {arg})",
    "per NVClean: {args}": "for NVClean: {args}",
    "per NVClean: nessun argomento": "for NVClean: no argument",
    "collega il monitor alla scheda NVIDIA": "connect the monitor to the NVIDIA card",
    "Non lo so": "I don't know",
    "Il monitor è collegato alla scheda NVIDIA con un cavo HDMI o DisplayPort?":
        "Is the monitor connected to the NVIDIA card with an HDMI or a DisplayPort cable?",
    "Nessuna scheda NVIDIA Turing.": "No NVIDIA Turing card.",
    "Uscita della scheda NVIDIA Turing e argomenti di NVClean.": "Output of the NVIDIA Turing card and NVClean arguments.",
    "albero da leggere (prove)": "tree to read (tests)",
    "risultato completo in JSON": "full result as JSON",
    "aggiunge gli argomenti consigliati a FILE (xargs-try.txt)": "adds the advised arguments to FILE (xargs-try.txt)",
    "cosa fare se l'uscita non si sa (default: come HDMI)": "what to do if the output is unknown (default: as HDMI)",

    # ------------------------------------------------------------------ __main__.py
    "[BLOCCO]": "[BLOCKER]",
    "[ATTENZIONE]": "[WARNING]",
    "[NOTA]": "[NOTE]",
    "[OK]": "[OK]",
    "Rilevazione hardware a basso livello per HackMate-Live.":
        "Low-level hardware detection for HackMate-Live.",
    "output JSON. Da solo stampa i dati grezzi (facts); con --summary/--checks/--spec stampa "
    "un oggetto con le sezioni richieste":
        "JSON output. On its own it prints the raw data (facts); with --summary/--checks/--spec it prints "
        "an object with the requested sections",
    "riepilogo dell'hardware": "hardware summary",
    "controlli prima di iniziare": "checks before you start",
    "scrive il rapporto completo (facts.json, testo, tabelle ACPI/DMI)":
        "write the full report (facts.json, text, ACPI/DMI tables)",
    "esegue la scansione di HackMate, la corregge e scrive il file per 'hackmate --spec'":
        "run HackMate's scan, correct it and write the file for 'hackmate --spec'",
    "profilo/spec HackMate già esistente da correggere (al posto della scansione)":
        "existing HackMate profile/spec to correct (instead of running the scan)",
    "cartella src di HackMate (predefinita: $HACKMATE_SRC o {default})":
        "HackMate's src directory (default: $HACKMATE_SRC or {default})",
    "radice da cui leggere /sys, /proc e /dev (per alberi di prova)":
        "root to read /sys, /proc and /dev from (for test trees)",
    "lingua dei testi: it (italiano) o en (inglese). Predefinita: $HML_LANG, altrimenti it":
        "language of the texts: it (Italian) or en (English). Default: $HML_LANG, otherwise it",
    "{path}: non è un oggetto JSON": "{path}: not a JSON object",
    "{path}: campo 'profile' non valido": "{path}: invalid 'profile' field",
    "Cosa fare: {fix}": "What to do: {fix}",
    "Nessuna correzione al profilo di HackMate.": "No corrections to HackMate's profile.",
    "Correzioni al profilo di HackMate ({n}):": "Corrections to HackMate's profile ({n}):",
    "scansione di HackMate": "HackMate scan",
    "hwprobe: sorgenti di HackMate non importabili da {src}: profilo costruito dalle sole letture a basso livello":
        "hwprobe: HackMate's sources cannot be imported from {src}: profile built from the low-level readings alone",
    "nota ({field}): {reason}": "note ({field}): {reason}",
    "Spec scritto in {path}": "Spec written to {path}",
    "Rapporto scritto in {path} ({n} file)": "Report written to {path} ({n} files)",
    "hwprobe: errore interno: {error}": "hwprobe: internal error: {error}",

    # ------------------------------------------------------------------ checks.py: HackMate's own verdicts
    "Portatile con processore AMD": "Laptop with an AMD processor",
    "I processori AMD dei portatili (Ryzen serie U/H/HS) non sono coperti dalle patch AMD usate da HackMate: "
    "la chiavetta creata non si avvierebbe.":
        "AMD laptop processors (Ryzen U/H/HS series) are not covered by the AMD patches HackMate uses: "
        "the USB stick it creates would not boot.",
    "Non c'è una modifica da fare: usa un altro computer (Intel dalla 2ª alla 10ª generazione o un fisso AMD Ryzen).":
        "There is no setting to change: use another computer (Intel 2nd to 10th generation, or an AMD Ryzen "
        "desktop).",
    "Processore Atom/Celeron/Pentium su portatile": "Atom/Celeron/Pentium processor in a laptop",
    "macOS non supporta i processori Atom, Celeron e Pentium dei portatili: la chiavetta creata non si avvierebbe.":
        "macOS does not support the Atom, Celeron and Pentium processors used in laptops: the USB stick created "
        "would not boot.",
    "Non c'è una modifica da fare: serve un portatile con processore Intel Core.":
        "There is no setting to change: you need a laptop with an Intel Core processor.",
    "Grafica integrata Intel senza driver per macOS": "Intel integrated graphics with no macOS driver",
    "Dall'11ª generazione (Tiger Lake e successive) la grafica Intel Xe non ha driver macOS. Su un portatile lo "
    "schermo interno dipende da quella scheda: macOS partirebbe senza accelerazione grafica, lento e a scatti.":
        "From the 11th generation on (Tiger Lake and later), Intel Xe graphics have no macOS driver. On a laptop "
        "the built-in screen depends on that chip: macOS would start without graphics acceleration, slow and "
        "jerky.",
    "Sconsigliato proseguire su questo portatile: non esiste una correzione software.":
        "Going ahead on this laptop is not recommended: there is no software fix.",
    "Serve una scheda video AMD": "An AMD graphics card is needed",
    "Dall'11ª generazione (Rocket Lake e successive) la grafica integrata Intel non ha driver macOS e qui non "
    "c'è una scheda AMD dedicata.":
        "From the 11th generation on (Rocket Lake and later), Intel integrated graphics have no macOS driver, "
        "and this computer has no dedicated AMD card.",
    "Monta una scheda video AMD supportata (per esempio Radeon RX 570/580, RX 5500/5600/5700, RX 6600/6800/6900) "
    "e collega il monitor a quella.":
        "Fit a supported AMD graphics card (for example Radeon RX 570/580, RX 5500/5600/5700, "
        "RX 6600/6800/6900) and connect the monitor to it.",
    "La grafica integrata Intel non verrà usata": "The Intel integrated graphics will not be used",
    "La grafica integrata di questo processore non ha driver macOS: lavorerà solo la scheda AMD dedicata.":
        "This processor's integrated graphics have no macOS driver: only the dedicated AMD card will be used.",
    "Collega tutti i monitor alla scheda AMD e, se possibile, disattiva la grafica integrata nel BIOS.":
        "Connect every monitor to the AMD card and, if you can, disable the integrated graphics in the BIOS.",
    "Nessuna scheda video supportata da macOS": "No graphics card supported by macOS",
    "Nessuna delle schede video rilevate ha un driver macOS (le NVIDIA recenti, per esempio, non ne hanno). "
    "L'installazione è possibile ma senza accelerazione grafica: immagine lenta, niente trasparenze, "
    "molte applicazioni inutilizzabili.":
        "None of the graphics cards found has a macOS driver (recent NVIDIA cards, for example, have none). "
        "macOS can be installed, but without graphics acceleration: a slow display, no transparency effects "
        "and many apps unusable.",
    "Per un uso normale serve una scheda AMD supportata o un processore Intel (2ª-10ª generazione) con grafica "
    "integrata. In alternativa, finita l'installazione, attiva Condivisione schermo e usa il Mac da remoto.":
        "For normal use you need a supported AMD card, or an Intel processor (2nd to 10th generation) with "
        "integrated graphics. Alternatively, once macOS is installed, turn on Screen Sharing and use the Mac "
        "remotely.",
    "Wi-Fi Atheros: solo macOS vecchi": "Atheros Wi-Fi: old macOS versions only",
    "Le schede Wi-Fi Atheros funzionano solo fino a macOS High Sierra (10.13).":
        "Atheros Wi-Fi cards only work up to macOS High Sierra (10.13).",
    "Per installare usa il cavo di rete. Per il Wi-Fi su macOS recenti serve un'altra scheda o un adattatore USB.":
        "Use a network cable for the installation. For Wi-Fi on recent macOS versions you need a different card "
        "or a USB adapter.",
    "Wi-Fi Intel: funziona, con qualche limite": "Intel Wi-Fi: works, with some limits",
    "Il Wi-Fi Intel funziona con driver della comunità. Fino a macOS Sonoma compare nella barra dei menu come su "
    "un Mac; da Sequoia in poi si gestisce con la piccola applicazione HeliPort.":
        "Intel Wi-Fi works with community-made drivers. Up to macOS Sonoma it appears in the menu bar as on a "
        "real Mac; from Sequoia on you manage it with the small HeliPort app.",
    "Nessuna azione necessaria. Durante l'installazione è comunque più comodo il cavo di rete.":
        "No action needed. A network cable is still more convenient during the installation.",
    "Avviso di HackMate": "Warning from HackMate",
    "HackMate segnala (in inglese): {text}": "HackMate reports: {text}",
    "Leggi l'avviso prima di proseguire.": "Read the warning before going ahead.",

    # ------------------------------------------------------------------ checks.py: general
    "Un controllo non è stato eseguito": "One check could not be run",
    "Errore interno nel controllo '{name}': {error}": "Internal error in the '{name}' check: {error}",
    "Puoi proseguire; allega il rapporto hardware se chiedi assistenza.":
        "You can go ahead; attach the hardware report if you ask for help.",
    "Nessuna azione necessaria.": "No action needed.",
    "Stai usando una macchina virtuale": "You are using a virtual machine",
    "L'hardware rilevato è quello simulato dalla macchina virtuale, non quello del computer vero.":
        "The hardware detected is the one simulated by the virtual machine, not that of the real computer.",
    "Per preparare la chiavetta per un PC reale avvia HackMate-Live direttamente su quel PC.":
        "To prepare the USB stick for a real PC, boot HackMate-Live directly on that PC.",

    # ------------------------------------------------------------------ checks.py: processor
    "processore": "This processor",
    "Processore non compatibile": "Incompatible processor",
    "{name}: macOS per PC richiede un processore Intel o AMD a 64 bit.":
        "{name}: macOS on a PC requires a 64-bit Intel or AMD processor.",
    "Non c'è una modifica da fare: serve un altro computer.":
        "There is no setting to change: you need another computer.",
    "Processore di classe Atom": "Atom-class processor",
    "{name} ({arch}): i processori Intel della famiglia Atom (compresi molti Celeron e Pentium serie "
    "N e J) non sono supportati da macOS; di norma il sistema non si avvia.":
        "{name} ({arch}): Intel processors of the Atom family (including many N- and J-series Celeron and "
        "Pentium chips) are not supported by macOS; the system usually does not boot.",
    "Sconsigliato proseguire: serve un computer con processore Intel Core.":
        "Going ahead is not recommended: you need a computer with an Intel Core processor.",
    "Processore molto vecchio": "Very old processor",
    "{name} ({arch}): può far girare solo versioni vecchie di macOS e richiede regolazioni manuali "
    "che la procedura guidata non copre.":
        "{name} ({arch}): it can only run old versions of macOS and needs manual adjustments that the guided "
        "procedure does not cover.",
    "Sconsigliato per chi è alle prime armi: meglio un computer con processore Intel dal 2011 in poi.":
        "Not recommended for beginners: a computer with an Intel processor from 2011 or later is a better choice.",
    "Processore per workstation/server": "Workstation/server processor",
    "{name} ({arch}): piattaforma Xeon/Core X. Funziona con macOS ma spesso richiede regolazioni "
    "manuali del BIOS e della configurazione.":
        "{name} ({arch}): Xeon/Core X platform. It works with macOS but often needs manual adjustments to the "
        "BIOS and to the configuration.",
    "Prosegui pure; se macOS non parte, chiedi aiuto allegando il rapporto hardware.":
        "You can go ahead; if macOS does not start, ask for help and attach the hardware report.",
    "Processore riconosciuto": "Processor recognized",
    "{name}: Intel di {ordinal} generazione ({code}).": "{name}: {ordinal}-generation Intel ({code}).",
    "Processore AMD precedente a Ryzen": "AMD processor older than Ryzen",
    "{name} ({arch}): HackMate non ha una configurazione pronta per i processori AMD prima di Ryzen.":
        "{name} ({arch}): HackMate has no ready-made configuration for AMD processors older than Ryzen.",
    "Sconsigliato proseguire con la procedura guidata.":
        "Going ahead with the guided procedure is not recommended.",
    "Processore senza istruzioni SSE4.2": "Processor without SSE4.2 instructions",
    "Le versioni di macOS da Mojave (10.14) in poi richiedono SSE4.2.":
        "macOS versions from Mojave (10.14) on require SSE4.2.",
    "Si possono installare solo versioni vecchie di macOS.": "Only old versions of macOS can be installed.",
    "Processore senza istruzioni AVX2": "Processor without AVX2 instructions",
    "Da macOS 13 Ventura in poi Apple richiede AVX2: su questo processore le versioni recenti hanno "
    "bisogno di componenti aggiuntivi e possono essere meno stabili.":
        "From macOS 13 Ventura on, Apple requires AVX2: on this processor the recent versions need extra "
        "components and may be less stable.",
    "Scegli macOS 12 Monterey o precedente per un risultato più affidabile.":
        "Choose macOS 12 Monterey or earlier for a more reliable result.",

    # ------------------------------------------------------------------ checks.py: graphics
    "Grafica integrata AMD (APU)": "AMD integrated graphics (APU)",
    "La grafica integrata AMD": "The AMD integrated graphics",
    "{name}: Apple non ha mai fornito un driver per la grafica "
    "integrata dei processori AMD. L'accelerazione è possibile solo con un driver della comunità "
    "(NootedRed) che HackMate potrebbe non configurare.":
        "{name}: Apple has never provided a driver for the integrated graphics of AMD processors. Acceleration "
        "is only possible with a community-made driver (NootedRed), which HackMate may not set up.",
    "Per un risultato affidabile serve una scheda video AMD dedicata supportata.":
        "For a reliable result you need a supported dedicated AMD graphics card.",
    "La scheda NVIDIA resterà spenta": "The NVIDIA card will stay off",
    "La scheda NVIDIA": "The NVIDIA card",
    "{name}: macOS userà solo la grafica Intel integrata. Le uscite "
    "video collegate alla scheda NVIDIA (spesso HDMI o DisplayPort) potrebbero non funzionare.":
        "{name}: macOS will only use the Intel integrated graphics. Video outputs wired to the NVIDIA card "
        "(often HDMI or DisplayPort) may not work.",

    # ------------------------------------------------------------------ checks.py: Polaris and headless iGPU
    "la scheda video": "the graphics card",
    "Radeon RX 580 2048SP: macOS non ha il driver": "Radeon RX 580 2048SP: macOS has no driver for it",
    "{name} (id {ids}): è una versione ridotta della RX 580 (o una RX 590 GME). I driver AMD di "
    "macOS, fino a Tahoe (26), prendono le RX 570/580/590 con id 67DF ma non questa: macOS "
    "partirebbe senza accelerazione grafica, lento e a scatti.":
        "{name} (id {ids}): it is a cut-down RX 580 (or an RX 590 GME). The AMD drivers of macOS, up to "
        "Tahoe (26), take the RX 570/580/590 with id 67DF but not this one: macOS would start without "
        "graphics acceleration, slow and choppy.",
    "La strada sicura è una RX 570, 580 o 590 normale (id 67DF). Per provare comunque, dopo "
    "HackMate aggiungi nel config.plist, in DeviceProperties > Add > {where}, la voce device-id "
    "(Data) DF670000: è solo un esperimento, perché il driver rilegge il numero del chip dalla "
    "scheda e la comunità riferisce successi soprattutto dopo aver cambiato la VBIOS.":
        "The safe way is a regular RX 570, 580 or 590 (id 67DF). To try anyway, after HackMate add to "
        "config.plist, under DeviceProperties > Add > {where}, the key device-id (Data) DF670000: it is only an "
        "experiment, because the driver reads the chip number back from the card, and the community reports "
        "success mostly after changing the VBIOS.",
    "Radeon RX 550/540 «Lexa»: serve un cambio di identità": "Radeon RX 550/540 \"Lexa\": needs an identity change",
    "{name} (id {ids}): macOS ha il driver solo per la versione «Baffin» di questa scheda (id 67FF). "
    "HackMate non fa il cambio di identità: senza, macOS parte senza accelerazione grafica.":
        "{name} (id {ids}): macOS only has a driver for the \"Baffin\" version of this card (id 67FF). "
        "HackMate does not change the identity: without it, macOS starts without graphics acceleration.",
    "Dopo HackMate aggiungi nel config.plist, in DeviceProperties > Add > {where}, la voce "
    "device-id (Data) FF670000 (cambio provato dalla comunità sulla RX 550).":
        "After HackMate add to config.plist, under DeviceProperties > Add > {where}, the key device-id "
        "(Data) FF670000 (change tested by the community on the RX 550).",
    "La grafica integrata resterà senza schermo": "The integrated graphics will have no screen",
    "{igpu}: con la scheda {card} per i monitor, HackMate configura la grafica integrata «senza "
    "schermo»: in macOS aiuta solo con i video, e le uscite video della scheda madre restano "
    "spente.":
        "{igpu}: with the {card} driving the monitors, HackMate sets the integrated graphics up \"headless\": "
        "in macOS it only helps with video, and the motherboard's video outputs stay off.",
    "Collega i monitor alla scheda AMD. Nel BIOS metti come grafica principale la scheda PCIe (PEG); "
    "la grafica integrata può restare attiva (voce «iGPU Multi-Monitor») o essere spenta.":
        "Connect the monitors to the AMD card. In the BIOS set the PCIe card (PEG) as primary display; the "
        "integrated graphics can stay on (\"iGPU Multi-Monitor\" option) or be turned off.",
    # ------------------------------------------------------------------ checks.py: disks
    "Attenzione: se sul computer c'è Windows, cambiare questa impostazione senza preparazione gli "
    "impedisce di avviarsi (prima va avviato una volta in modalità provvisoria, oppure rimetti "
    "l'impostazione com'era per tornare a Windows).":
        "Warning: if Windows is installed on this computer, changing this setting without preparation stops "
        "Windows from starting (boot Windows once in Safe Mode first, or put the setting back as it was to "
        "return to Windows).",
    "Intel VMD attivo: macOS non vede i dischi": "Intel VMD is enabled: macOS cannot see the disks",
    "Il controller Intel VMD ({ids}) è attivo: i dischi NVMe sono nascosti dietro questo "
    "controller e macOS non ha un driver per raggiungerli.":
        "The Intel VMD controller ({ids}) is enabled: the NVMe disks are hidden behind this controller and "
        "macOS has no driver to reach them.",
    "Nel BIOS disattiva «VMD Controller» (a volte «Intel RST/VMD» o «Intel Rapid Storage Technology») e "
    "scegli la modalità AHCI/NVMe.":
        "In the BIOS, set \"VMD Controller\" (sometimes \"Intel RST/VMD\" or \"Intel Rapid Storage Technology\") "
        "to Disabled and choose AHCI/NVMe mode.",
    "Controller dischi in modalità RAID": "Disk controller in RAID mode",
    "Il controller dei dischi ({ids}) lavora in modalità RAID (Intel RST, con o senza Optane): "
    "macOS non vede i dischi collegati in questa modalità.":
        "The disk controller ({ids}) is in RAID mode (Intel RST, with or without Optane): "
        "macOS cannot see disks connected in this mode.",
    "Il controller dei dischi ({ids}) lavora in modalità RAID: "
    "macOS non vede i dischi collegati in questa modalità.":
        "The disk controller ({ids}) is in RAID mode: macOS cannot see disks connected in this mode.",
    "Nel BIOS imposta «SATA Mode» / «SATA Operation» su AHCI.":
        "In the BIOS, set \"SATA Mode\" / \"SATA Operation\" to AHCI.",
    "Disco NVMe con problemi noti": "NVMe disk with known problems",
    "Se possibile installa macOS su un altro disco (un SSD SATA o un NVMe diverso). "
    "Se macOS si blocca durante l'installazione, la causa più probabile è questo disco.":
        "If you can, install macOS on another disk (a SATA SSD or a different NVMe drive). "
        "If macOS hangs during the installation, this disk is the most likely cause.",
    "Nessun disco interno rilevato": "No internal disk detected",
    "Nessun disco interno visibile: sono quasi certamente nascosti dalla modalità RAID/VMD "
    "segnalata sopra.":
        "No internal disk is visible: they are almost certainly hidden by the RAID/VMD mode reported above.",
    "Correggi prima l'impostazione del controller dischi nel BIOS.":
        "Fix the disk controller setting in the BIOS first.",
    "Non è stato trovato alcun disco interno. La chiavetta di installazione si può creare lo "
    "stesso, ma macOS andrà installato su un disco che in questo momento non si vede.":
        "No internal disk was found. The installation USB stick can still be created, but macOS will have to "
        "be installed on a disk that is not visible right now.",
    "Controlla che il disco sia collegato e riconosciuto dal BIOS, oppure usa un disco esterno.":
        "Check that the disk is connected and detected by the BIOS, or use an external disk.",
    "Solo memoria eMMC": "eMMC storage only",
    "L'unica memoria interna è di tipo eMMC (saldata, tipica dei portatili economici): macOS non ha un "
    "driver per usarla come disco di sistema.":
        "The only internal storage is eMMC (soldered, typical of budget laptops): macOS has no driver to use "
        "it as a system disk.",
    "macOS andrebbe installato su un disco esterno USB o su un SSD aggiunto, se il computer ha lo "
    "spazio.":
        "macOS would have to be installed on an external USB disk, or on an added SSD if the computer has room "
        "for one.",
    "Disco interno piccolo": "Small internal disk",
    "Il disco interno più grande ha meno di 60 GB: le versioni recenti di macOS occupano circa 40-50 GB "
    "già appena installate.":
        "The largest internal disk is smaller than 60 GB: recent macOS versions take up about 40-50 GB as soon "
        "as they are installed.",
    "Valuta un disco più capiente.": "Consider a larger disk.",

    # ------------------------------------------------------------------ checks.py: firmware
    "Avvio in modalità Legacy (CSM)": "Booted in Legacy mode (CSM)",
    "Questo sistema è stato avviato in modalità Legacy/BIOS e non UEFI. La chiavetta creata da HackMate "
    "si avvia solo in modalità UEFI.":
        "This system was booted in Legacy/BIOS mode, not UEFI. The USB stick HackMate creates only boots in "
        "UEFI mode.",
    "Nel BIOS disattiva «CSM» / «Legacy Boot» (o scegli «UEFI only»), poi riavvia la chiavetta scegliendo "
    "la voce che inizia con «UEFI:». Se il BIOS non ha alcuna opzione UEFI, il computer è troppo vecchio "
    "per questa procedura.":
        "In the BIOS, set \"CSM\" / \"Legacy Boot\" to Disabled (or choose \"UEFI only\"), then boot the USB "
        "stick again and pick the entry that starts with \"UEFI:\". If the BIOS has no UEFI option at all, the "
        "computer is too old for this procedure.",
    "Firmware UEFI a 32 bit": "32-bit UEFI firmware",
    "Il firmware di questo computer è UEFI a 32 bit (tipico di tablet e mini-PC con Atom): "
    "OpenCore per macOS recenti richiede UEFI a 64 bit.":
        "This computer's firmware is 32-bit UEFI (typical of Atom tablets and mini PCs): "
        "OpenCore for recent macOS versions requires 64-bit UEFI.",
    "Non c'è un'impostazione da cambiare.": "There is no setting to change.",
    "Avvio UEFI": "UEFI boot",
    "Il computer è avviato in modalità UEFI.": "The computer was booted in UEFI mode.",
    "Secure Boot attivo": "Secure Boot enabled",
    "Con Secure Boot attivo il computer rifiuta di avviare la chiavetta di macOS creata da HackMate.":
        "With Secure Boot enabled, the computer refuses to boot the macOS USB stick HackMate creates.",
    "Nel BIOS, sezione «Security» o «Boot», imposta «Secure Boot» su Disabled. Si può riattivare in ogni "
    "momento; Windows continua a funzionare (se usi BitLocker tieni a portata di mano la chiave di "
    "ripristino).":
        "In the BIOS, under \"Security\" or \"Boot\", set \"Secure Boot\" to Disabled. You can turn it back on "
        "at any time; Windows keeps working (if you use BitLocker, keep the recovery key at hand).",
    "Secure Boot disattivato": "Secure Boot disabled",
    "Secure Boot non è attivo.": "Secure Boot is not enabled.",
    "CFG Lock attivo": "CFG Lock enabled",
    "Il BIOS blocca il registro MSR 0xE2 (CFG Lock). Non impedisce l'installazione: OpenCore lo aggira "
    "con un'opzione apposita, che HackMate imposta.":
        "The BIOS locks the MSR 0xE2 register (CFG Lock). This does not prevent the installation: OpenCore "
        "works around it with a dedicated option, which HackMate sets.",
    "Facoltativo: se il BIOS ha la voce «CFG Lock» (di solito in Advanced > CPU / Power Management), "
    "mettila su Disabled per una gestione dell'energia migliore.":
        "Optional: if the BIOS has a \"CFG Lock\" setting (usually under Advanced > CPU / Power Management), "
        "set it to Disabled for better power management.",
    "CFG Lock disattivato": "CFG Lock disabled",
    "Il registro MSR 0xE2 non è bloccato dal BIOS.": "The MSR 0xE2 register is not locked by the BIOS.",
    "Virtualizzazione dell'I/O attiva ({name})": "I/O virtualization enabled ({name})",
    "Di norma non dà problemi: OpenCore la nasconde a macOS con l'opzione DisableIoMapper.":
        "It normally causes no trouble: OpenCore hides it from macOS with the DisableIoMapper option.",
    "Nessuna azione necessaria. Solo se macOS si blocca all'avvio, prova a disattivare "
    "{setting} nel BIOS.":
        "No action needed. Only if macOS hangs at startup, try setting {setting} to Disabled in the BIOS.",
    "«IOMMU» / «AMD-Vi»": "\"IOMMU\" / \"AMD-Vi\"",
    "«VT-d»": "\"VT-d\"",

    # ------------------------------------------------------------------ checks.py: memory
    "Poca memoria RAM": "Not enough RAM",
    "Memoria rilevata: circa {gb} GB. macOS richiede almeno 4 GB (8 GB per le versioni "
    "recenti): con meno l'installazione è lentissima o si interrompe.":
        "Memory detected: about {gb} GB. macOS needs at least 4 GB (8 GB for recent versions): with less, the "
        "installation is extremely slow or stops.",
    "Aggiungi memoria RAM se il computer lo permette, oppure scegli una versione vecchia di macOS.":
        "Add more RAM if the computer allows it, or choose an old version of macOS.",
    "Memoria RAM appena sufficiente": "Barely enough RAM",
    "Memoria rilevata: circa {gb} GB. macOS funziona, ma le versioni recenti sono "
    "pensate per almeno 8 GB.":
        "Memory detected: about {gb} GB. macOS works, but recent versions are designed for at least 8 GB.",
    "Memoria RAM sufficiente": "Enough RAM",
    "Memoria rilevata: circa {gb} GB.": "Memory detected: about {gb} GB.",
    "Poca memoria per questa sessione": "Little memory for this session",
    "HackMate-Live lavora interamente in memoria e ne ha a disposizione solo {mb} MB: lo scaricamento "
    "e la preparazione di macOS possono interrompersi.":
        "HackMate-Live runs entirely in memory and has only {mb} MB available: downloading and preparing "
        "macOS may stop partway.",
    "Chiudi i programmi non necessari e non scollegare la chiavetta; se l'operazione fallisce, ripeti su "
    "un computer con almeno 4 GB di RAM.":
        "Close any programs you do not need and do not unplug the USB stick; if the operation fails, repeat it "
        "on a computer with at least 4 GB of RAM.",

    # ------------------------------------------------------------------ checks.py: network
    "Scheda di rete cablata non riconosciuta": "Wired network card not recognized",
    "{name} ({ids}): non è tra i modelli per "
    "cui HackMate ha un driver macOS.":
        "{name} ({ids}): not one of the models HackMate has a macOS driver for.",
    "Durante l'installazione di macOS serve Internet: tieni pronto un adattatore USB-Ethernet compatibile "
    "con il Mac o il tethering USB del telefono.":
        "The macOS installation needs Internet access: have a Mac-compatible USB-Ethernet adapter ready, or "
        "use your phone's USB tethering.",
    "Rete cablata supportata": "Wired network supported",
    "Wi-Fi non supportato da macOS": "Wi-Fi not supported by macOS",
    "{label}: per le schede {vendor} non esiste alcun driver "
    "macOS.":
        "{label}: there is no macOS driver for {vendor} cards.",
    "{label}: per le schede di questo produttore non esiste alcun driver "
    "macOS.":
        "{label}: there is no macOS driver for cards from this manufacturer.",
    "Usa il cavo di rete. Per avere il Wi-Fi in macOS serve sostituire la scheda (Intel o Broadcom "
    "compatibile) o un adattatore USB supportato.":
        "Use a network cable. To get Wi-Fi in macOS you need to replace the card (with a compatible Intel or "
        "Broadcom one) or use a supported USB adapter.",
    "Wi-Fi Realtek non supportato da macOS": "Realtek Wi-Fi not supported by macOS",
    "{label}: le schede Wi-Fi Realtek interne non hanno driver macOS; HackMate la "
    "disattiva.":
        "{label}: internal Realtek Wi-Fi cards have no macOS driver; HackMate disables it.",
    "Usa il cavo di rete, oppure sostituisci la scheda con una Intel o Broadcom compatibile.":
        "Use a network cable, or replace the card with a compatible Intel or Broadcom one.",
    "{label}: fino a macOS Ventura funziona con i driver di sistema; da macOS Sonoma richiede una "
    "modifica dopo l'installazione (OpenCore Legacy Patcher).":
        "{label}: up to macOS Ventura it works with the built-in drivers; from macOS Sonoma on it needs a "
        "change after the installation (OpenCore Legacy Patcher).",
    "Wi-Fi Broadcom {model}": "Broadcom {model} Wi-Fi",
    "Per l'installazione usa il cavo di rete.": "Use a network cable for the installation.",
    "Wi-Fi Broadcom: modello non verificato": "Broadcom Wi-Fi: model not verified",
    "{label}: solo alcuni chip Broadcom (BCM4360, BCM4352, BCM43602 e pochi altri) hanno un "
    "driver macOS, e questo non è tra quelli noti.":
        "{label}: only some Broadcom chips (BCM4360, BCM4352, BCM43602 and a few others) have a macOS driver, "
        "and this one is not among the known ones.",
    "Per l'installazione usa il cavo di rete; il Wi-Fi potrebbe non funzionare in macOS.":
        "Use a network cable for the installation; Wi-Fi may not work in macOS.",
    "Nessuna scheda di rete rilevata": "No network card detected",
    "Non è stata trovata alcuna scheda di rete, né cablata né Wi-Fi.":
        "No network card was found, neither wired nor Wi-Fi.",
    "Per scaricare macOS serve Internet: collega un adattatore USB-Ethernet o usa il tethering USB "
    "del telefono.":
        "Downloading macOS needs Internet access: connect a USB-Ethernet adapter or use your phone's USB "
        "tethering.",
    "Nessuna scheda Wi-Fi interna": "No internal Wi-Fi card",
    "Non è stata rilevata alcuna scheda Wi-Fi: macOS userà la rete cablata.":
        "No Wi-Fi card was detected: macOS will use the wired network.",

    # ------------------------------------------------------------------ checks.py: audio, computer type, probe
    "Chip audio non identificato": "Audio chip not identified",
    "Il chip audio non è leggibile da questo sistema ({note}).":
        "The audio chip cannot be read from this system ({note}).",
    "Puoi proseguire: se in macOS l'audio non funziona, si corregge dopo l'installazione.":
        "You can go ahead: if sound does not work in macOS, it can be fixed after the installation.",
    "Chip audio senza configurazione pronta": "Audio chip with no ready-made configuration",
    "{name}: HackMate non ha una configurazione audio pronta per questo chip.":
        "{name}: HackMate has no ready-made audio configuration for this chip.",
    "Puoi proseguire: l'audio potrebbe non funzionare subito e si sistema dopo l'installazione "
    "(layout di AppleALC). In alternativa funzionano cuffie o casse USB.":
        "You can go ahead: sound may not work straight away and can be fixed after the installation "
        "(AppleALC layout). USB headphones or speakers work as an alternative.",
    "Chip audio supportato": "Audio chip supported",
    "Tipo di computer incerto": "Computer type uncertain",
    "Indizi in contrasto: {reason}. Viene tenuta la valutazione di HackMate "
    "({kind}).":
        "Conflicting clues: {reason}. HackMate's own assessment ({kind}) is kept.",
    "portatile": "laptop",
    "fisso": "desktop",
    "Se HackMate ti chiede se è un portatile o un fisso, rispondi tu: è l'unica cosa che sai meglio di "
    "lui.":
        "If HackMate asks whether this is a laptop or a desktop, answer yourself: it is the one thing you know "
        "better than it does.",
    "Rilevazione hardware incompleta": "Hardware detection incomplete",
    "Alcune letture a basso livello non sono riuscite ({sections}); per quelle parti vale ciò che ha "
    "rilevato HackMate.":
        "Some low-level readings failed ({sections}); for those parts, what HackMate detected is used.",

    # ------------------------------------------------------------------ reconcile.py (reasons)
    "controllo saltato per un errore interno: {error}": "check skipped because of an internal error: {error}",
    "su Linux HackMate lascia il vendor grezzo del CPUID (es. 'genuineintel'), ma il resto del "
    "programma confronta con '{target}' come su Windows: senza questo valore salta SSDT e quirk "
    "specifici della piattaforma":
        "on Linux HackMate keeps the raw CPUID vendor string (e.g. 'genuineintel'), but the rest of the "
        "program compares against '{target}' as on Windows: without this value it skips the platform-specific "
        "SSDTs and quirks",
    "computer fisso: nessun touchpad integrato": "desktop computer: no built-in touchpad",
    "nome del processore letto da /proc/cpuinfo": "processor name read from /proc/cpuinfo",
    "CPUID {sig} identifica {arch}": "CPUID {sig} identifies {arch}",
    "CPUID {sig}: {arch}. Per questa classe di processori si lascia la valutazione di "
    "HackMate":
        "CPUID {sig}: {arch}. For this class of processors HackMate's assessment is kept",
    "CPUID {sig}: {arch}. La stessa firma copre due generazioni e il nome del processore non "
    "permette di scegliere: generazione non modificata":
        "CPUID {sig}: {arch}. The same signature covers two generations and the processor name does not "
        "settle which one: generation left unchanged",
    "CPUID {sig} identifica {arch} (HackMate non era riuscito a ricavare la generazione dal "
    "nome)":
        "CPUID {sig} identifies {arch} (HackMate could not work out the generation from the name)",
    "CPUID {sig} identifica {arch} (HackMate indicava la generazione "
    "{generation})":
        "CPUID {sig} identifies {arch} (HackMate reported generation {generation})",
    "piattaforma OpenCore ricalcolata con la regola di HackMate per l'11ª generazione":
        "OpenCore platform recalculated with HackMate's rule for the 11th generation",
    "CPUID {sig} identifica {arch}: '{current}' indicherebbe un'altra famiglia "
    "di processori (framebuffer grafico e quirk sbagliati)":
        "CPUID {sig} identifies {arch}: '{current}' would mean a different processor family "
        "(wrong graphics framebuffer and quirks)",
    "vuoto": "empty",
    "CPUID {sig} identifica {arch} (numerazione interna di HackMate per AMD)":
        "CPUID {sig} identifies {arch} (HackMate's internal numbering for AMD)",
    "piattaforma OpenCore usata da HackMate per tutti i processori AMD":
        "OpenCore platform HackMate uses for all AMD processors",
    "una scheda video non è classificabile con certezza: lasciata la scelta di HackMate":
        "one graphics card cannot be classified with certainty: HackMate's choice is kept",
    "scheda Intel dedicata (Arc): HackMate non ha un ruolo per questo caso":
        "dedicated Intel card (Arc): HackMate has no role for this case",
    "{ids} a {address}: {reason}": "{ids} at {address}: {reason}",
    "nessuna seconda scheda video presente sul bus PCI": "no second graphics card present on the PCI bus",
    "codec {vendor_id} sulla scheda audio {card}": "codec {vendor_id} on sound card {card}",
    "codec {vendor_id} sulla scheda audio {card}; HackMate aveva letto il codec "
    "HDMI/DisplayPort della scheda video":
        "codec {vendor_id} on sound card {card}; HackMate had read the graphics card's HDMI/DisplayPort codec",
    "codec {vendor_id} sulla scheda audio {card}; HackMate aveva solo gli id PCI del controller":
        "codec {vendor_id} on sound card {card}; HackMate only had the controller's PCI ids",
    "codec {vendor_id} sulla scheda audio {card}; Linux lo chiama {linux_name} "
    "(nome commerciale OEM)":
        "codec {vendor_id} on sound card {card}; Linux calls it {linux_name} (OEM marketing name)",
    "codec {vendor_id} sulla scheda audio {card}; non è il primo codec della prima scheda, "
    "l'unico che HackMate legge":
        "codec {vendor_id} on sound card {card}; it is not the first codec of the first card, the only one "
        "HackMate reads",
    "controller del codec integrato: {controller} ({ids})": "controller of the onboard codec: {controller} ({ids})",
    "il dispositivo è dietro un bridge PCIe ({addr}): i soli numeri device/funzione "
    "indicherebbero un altro dispositivo del bus 0; con -1 HackMate usa il suo percorso predefinito":
        "the device is behind a PCIe bridge ({addr}): the device/function numbers alone would point to "
        "another device on bus 0; with -1 HackMate uses its default path",
    "indirizzo PCI reale {address}": "actual PCI address {address}",
    "percorso OpenCore reale del dispositivo: {path}": "actual OpenCore path of the device: {path}",
    "nessun controller Ethernet (classe PCI 0200) presente: la voce letta da HackMate "
    "apparteneva a un altro dispositivo di rete":
        "no Ethernet controller (PCI class 0200) present: the entry HackMate read belonged to another network "
        "device",
    "id PCI {ids} a {address} ({label})": "PCI id {ids} at {address} ({label})",
    "{ids} a {address} ({label}): id non presente nella tabella dei "
    "controller con driver macOS":
        "{ids} at {address} ({label}): id not in the table of controllers that have a macOS driver",
    "classe PCI rete senza fili, produttore dall'id {ids} a {address} ({vendor})":
        "PCI class wireless network, vendor taken from id {ids} at {address} ({vendor})",
    "{ids} a {address} ({vendor}): nessun driver macOS per questo produttore":
        "{ids} at {address} ({vendor}): no macOS driver for this vendor",
    "scheda Wi-Fi {ids} a {address} ({vendor})": "Wi-Fi card {ids} at {address} ({vendor})",
    "controller NVMe (classe PCI 0108) a {address}": "NVMe controller (PCI class 0108) at {address}",
    "controller Thunderbolt/USB4: {sources}": "Thunderbolt/USB4 controller: {sources}",
    "touchpad: {detail} (indizio non conclusivo)": "touchpad: {detail} (not conclusive evidence)",
    "portatile senza touchpad identificato: valore predefinito di HackMate":
        "laptop with no touchpad identified: HackMate's default value",
    "SMBIOS (produttore della scheda madre)": "SMBIOS (motherboard manufacturer)",
    "SMBIOS (modello della scheda madre)": "SMBIOS (motherboard model)",
    "il controller LPC {ids} indica {model}; HackMate ha ricavato "
    "{current} dal nome della scheda madre":
        "the LPC controller {ids} indicates {model}; HackMate worked out {current} from the motherboard name",
    "topologia dei core da /proc/cpuinfo": "core topology from /proc/cpuinfo",
    "numero di processori logici da /proc/cpuinfo": "number of logical processors from /proc/cpuinfo",
    "Resizable BAR in uso sulla scheda {ids}: BAR di {mb} MB "
    "(registro di controllo della capability PCIe)":
        "Resizable BAR in use on card {ids}: {mb} MB BAR (control register of the PCIe capability)",
    "processore o tipo di computer corretti, ma i sorgenti di HackMate non sono importabili: "
    "modello SMBIOS non ricalcolato":
        "processor or computer type corrected, but HackMate's sources cannot be imported: "
        "SMBIOS model not recalculated",
    "modello Mac ricalcolato da HackMate dopo le correzioni":
        "Mac model recalculated by HackMate after the corrections",

    # ------------------------------------------------------------------ report.py: summary
    "Modello": "Model",
    "Processore": "Processor",
    "Scheda grafica": "Graphics card",
    "Scheda grafica {n}": "Graphics card {n}",
    "Audio": "Audio",
    "Rete cablata": "Wired network",
    "Dischi": "Disks",
    "Memoria": "Memory",
    "Tipo": "Type",
    "Mac di riferimento": "Reference Mac",
    "scheda madre {board}": "{board} motherboard",
    "{model} (scheda madre {board})": "{model} ({board} motherboard)",
    "non dichiarato dal produttore": "not stated by the manufacturer",
    "non rilevato": "not detected",
    "non rilevata": "not detected",
    "non presente": "not present",
    "non determinabile": "could not be determined",
    "non determinato": "not determined",
    "non identificato": "not identified",
    "presente": "present",
    "attivo": "enabled",
    "disattivato": "disabled",
    "non verificabile ({source})": "could not be checked ({source})",
    "{ordinal} generazione": "{ordinal} generation",
    "{cores} core / {threads} thread": "{cores}-core / {threads}-thread",
    "integrata": "integrated",
    "dedicata": "dedicated",
    "virtuale": "virtual",
    "tipo non determinato": "type not determined",
    "{codec} (per Linux: {linux_name})": "{codec} (Linux calls it {linux_name})",
    "presente, chip non identificato": "present, chip not identified",
    "adattatore USB: {name}": "USB adapter: {name}",
    "nessuno visibile (controller in modalità RAID/VMD)": "none visible (controller in RAID/VMD mode)",
    "nessuno rilevato": "none detected",
    "scheda SD": "SD card",
    "SATA, disco meccanico": "SATA hard disk",
    "USB, rimovibile": "USB, removable",
    "{size} ({n} modulo {kinds})": "{size} ({n} {kinds} module)",
    "{size} ({n} moduli {kinds})": "{size} ({n} {kinds} modules)",
    "{size} ({n} modulo)": "{size} ({n} module)",
    "{size} ({n} moduli)": "{size} ({n} modules)",
    "circa {gb} GB utilizzabili": "about {gb} GB usable",
    "modalità di avvio non determinabile": "boot mode could not be determined",
    "Secure Boot non determinabile": "Secure Boot state unknown",
    "BIOS {bios} del {date}": "BIOS {bios} dated {date}",

    # ------------------------------------------------------------------ report.py: text report
    "BLOCCO": "BLOCKER",
    "ATTENZIONE": "WARNING",
    "NOTA": "NOTE",
    "OK": "OK",
    "RAPPORTO HARDWARE — HackMate-Live": "HARDWARE REPORT — HackMate-Live",
    "Raccolto il: {when}": "Collected on: {when}",
    "Albero analizzato: {root}": "Tree analyzed: {root}",
    "RIEPILOGO": "SUMMARY",
    "CONTROLLI PRIMA DI INIZIARE": "CHECKS BEFORE YOU START",
    "(nessuno)": "(none)",
    "CORREZIONI AL PROFILO DI HACKMATE": "CORRECTIONS TO HACKMATE'S PROFILE",
    "Nessuna: la rilevazione di HackMate coincide con le letture a basso livello.":
        "None: HackMate's detection matches the low-level readings.",
    "Motivo: {reason}": "Reason: {reason}",
    "DETTAGLI TECNICI": "TECHNICAL DETAILS",
    "CPUID: {signature} — {microarch} (fonte: {source})": "CPUID: {signature} — {microarch} (source: {source})",
    "Avvio": "Boot mode",
    "{label}: {value} (fonte: {source})": "{label}: {value} (source: {source})",
    "Tipo di computer: {form} — {reason}": "Computer type: {form} — {reason}",
    "Touchpad: {name} — {detail} (attendibilità {confidence})":
        "Touchpad: {name} — {detail} (confidence: {confidence})",
    "Dispositivi PCI (indirizzo, id, classe, percorso OpenCore, nome):":
        "PCI devices (address, id, class, OpenCore path, name):",
    "Porte USB (scheda madre: {board}):": "USB ports (motherboard: {board}):",
    "(+ = occupata; hotplug = presa, hardwired = collegata dentro, not used = senza presa)":
        "(+ = in use; hotplug = socket, hardwired = wired inside, not used = no socket)",
    "Codec audio HDA:": "HDA audio codecs:",
    "scheda {card} codec {address}:": "card {card} codec {address}:",
    "Tabelle ACPI: {tables}": "ACPI tables: {tables}",
    "Letture non riuscite:": "Failed readings:",
    "NOTA SULLA RISERVATEZZA": "PRIVACY NOTE",
    "facts.json e questo rapporto non contengono numeri di serie né indirizzi MAC.":
        "facts.json and this report contain no serial numbers and no MAC addresses.",
    "Le tabelle con la chiave di Windows (MSDM, SLIC) e la tabella SMBIOS grezza (numero di serie, UUID)":
        "The tables with the Windows key (MSDM, SLIC) and the raw SMBIOS table (serial number, UUID)",
    "non vengono copiate nel rapporto.": "are not copied into the report.",
    "Rapporto non generato per un errore interno: {error}":
        "Report not generated because of an internal error: {error}",
    # ------------------------------------------------------------------ stambha.py (macOS 27)
    'macOS 27 con Stambha (sperimentale): {verdict}':
        'macOS 27 with Stambha (experimental): {verdict}',
    'macOS 27 CON STAMBHA (SPERIMENTALE)':
        'macOS 27 WITH STAMBHA (EXPERIMENTAL)',
    'Esito: {verdict} — requisiti di Stambha {version}':
        'Result: {verdict} — requirements of Stambha {version}',
    'questo processore':
        'this processor',
    'requisiti soddisfatti':
        'requirements met',
    'possibile solo con grafica sperimentale':
        'possible only with experimental graphics',
    'requisiti non soddisfatti':
        'requirements not met',
    'non verificabile':
        'could not be checked',
    '({n} da sistemare prima)':
        '({n} to fix first)',
    'Processore non adatto a Stambha':
        'Processor not suitable for Stambha',
    'Stambha funziona solo su processori Intel e AMD a 64 bit.':
        'Stambha only runs on 64-bit Intel and AMD processors.',
    'Processore troppo vecchio per Stambha':
        'Processor too old for Stambha',
    '{name}: Stambha richiede un processore di livello x86-64-v2 (Intel dal 2008, AMD dal 2011) e a questo mancano le istruzioni {missing}.':
        '{name}: Stambha requires an x86-64-v2 processor (Intel from 2008, AMD from 2011) and this one lacks the {missing} instructions.',
    "Non c'è una modifica da fare: serve un computer più recente.":
        'There is nothing to change: a newer computer is needed.',
    'Processore: istruzioni non leggibili':
        'Processor: instruction set could not be read',
    'Non ho potuto verificare se il processore è di livello x86-64-v2, richiesto da Stambha.':
        'I could not check whether the processor is x86-64-v2, which Stambha requires.',
    "Nessuna azione necessaria: Stambha lo verifica da sé all'avvio.":
        'Nothing to do: Stambha checks it by itself when it starts.',
    'AVX2 e AVX-512':
        'AVX2 and AVX-512',
    'Processore adatto':
        'Suitable processor',
    '{name}: ha anche {extra}, che Stambha usa per tradurre più in fretta.':
        '{name}: it also has {extra}, which Stambha uses to translate faster.',
    'Processore adatto, ma senza AVX2':
        'Suitable processor, but without AVX2',
    '{name}: è sufficiente, ma senza le istruzioni AVX2 la traduzione di macOS sarà più lenta.':
        '{name}: it is enough, but without the AVX2 instructions translating macOS will be slower.',
    'Scheda video supportata':
        'Supported graphics card',
    '{name}: è tra le NVIDIA che Stambha accelera (GTX 16, RTX 20/30/40/50).':
        '{name}: it is one of the NVIDIA cards Stambha accelerates (GTX 16, RTX 20/30/40/50).',
    'Portatile con due schede video':
        'Laptop with two graphics cards',
    "Stambha disegna con la scheda NVIDIA. Se lo schermo interno è collegato alla grafica integrata, l'immagine viene copiata da una scheda all'altra ed è più lenta.":
        'Stambha draws with the NVIDIA card. If the built-in screen is wired to the integrated graphics, each frame is copied from one card to the other and the picture is slower.',
    'Se il BIOS o il programma del produttore ha un selettore della grafica (MUX), scegli la modalità «solo scheda dedicata» (dGPU only).':
        'If the BIOS or the manufacturer\'s utility has a graphics switch (MUX), choose the "discrete graphics only" (dGPU only) mode.',
    '{name}: Stambha dichiara la grafica integrata dei Ryzen capace di arrivare alla scrivania di macOS su alcuni PC, ma ancora sperimentale.':
        '{name}: Stambha says Ryzen built-in graphics reach the macOS desktop on some PCs, but calls them experimental.',
    '{name}: secondo Stambha le Radeon RX 6000, 7000 e 9000 funzionano, anche se qualche app può disegnare male.':
        '{name}: according to Stambha, Radeon RX 6000, 7000 and 9000 cards work, though some apps may draw wrong.',
    '{name}: Stambha dichiara la grafica integrata Intel (Iris Xe, UHD) capace di arrivare alla scrivania di macOS, ma ancora sperimentale.':
        '{name}: Stambha says Intel built-in graphics (Iris Xe, UHD) reach the macOS desktop, but calls them experimental.',
    'Scheda video: supporto sperimentale':
        'Graphics card: experimental support',
    'Si può provare, mettendo in conto blocchi e lentezza. Il supporto pieno oggi è per le NVIDIA GTX 16 e RTX 20/30/40/50 e le Radeon RX 6000/7000/9000.':
        'You can try, expecting freezes and slowness. Full support today is for NVIDIA GTX 16 and RTX 20/30/40/50 and Radeon RX 6000/7000/9000 cards.',
    'Questa è una macchina virtuale: Stambha ha bisogno della scheda video di un PC reale.':
        'This is a virtual machine: Stambha needs the graphics card of a real PC.',
    'Non ho riconosciuto alcuna scheda video.':
        'I did not recognise any graphics card.',
    '{names}: non è tra le schede che Stambha sa usare. Le NVIDIA GTX 10 e precedenti, le AMD fino alla serie RX 5000 e le grafiche Intel più vecchie non sono previste.':
        '{names}: not one of the cards Stambha can use. NVIDIA GTX 10 and earlier, AMD up to the RX 5000 series and older Intel graphics are not covered.',
    'Scheda video non supportata da Stambha':
        'Graphics card not supported by Stambha',
    'Serve una NVIDIA GeForce GTX 16 o RTX 20/30/40/50 oppure una Radeon RX 6000/7000/9000 (in via sperimentale: grafica integrata Intel recente o dei Ryzen).':
        'An NVIDIA GeForce GTX 16 or RTX 20/30/40/50 or a Radeon RX 6000/7000/9000 is needed (experimentally: recent Intel or Ryzen built-in graphics).',
    'Poca memoria per Stambha':
        'Not enough memory for Stambha',
    'Memoria rilevata: circa {gb} GB. Stambha ne richiede almeno 8 (16 consigliati).':
        'Memory detected: about {gb} GB. Stambha requires at least 8 (16 recommended).',
    'Aggiungi memoria RAM, se il computer lo permette.':
        'Add RAM, if the computer allows it.',
    'Memoria scarsa per la grafica integrata':
        'Little memory for built-in graphics',
    'Memoria rilevata: circa {gb} GB. La grafica integrata prende in prestito parte della RAM: in questo caso Stambha ne consiglia almeno 12. Con 8 GB ora si può provare, in via sperimentale.':
        'Memory detected: about {gb} GB. Built-in graphics borrow part of the RAM: in this case Stambha recommends at least 12. With 8 GB you can now try, experimentally.',
    'Grafica Arrow Lake: problema noto':
        'Arrow Lake graphics: known problem',
    "{name}: secondo Stambha, su questa grafica (Arrow Lake) la scheda video non parte ancora e non c'è una correzione conosciuta.":
        '{name}: according to Stambha, on this graphics (Arrow Lake) the GPU does not start yet and there is no known fix.',
    'Conviene aspettare una versione di Stambha che la segnali come risolta.':
        'Better to wait for a Stambha version that reports it as fixed.',
    'Grafica Lunar Lake: problema noto':
        'Lunar Lake graphics: known problem',
    '{name}: secondo Stambha la grafica Lunar Lake ora si avvia, ma la scrivania di macOS può restare nera con il solo puntatore.':
        '{name}: according to Stambha, Lunar Lake graphics now start, but the macOS desktop can stay black with only the pointer.',
    "Si può provare, ma è probabile che non si arrivi alla scrivania.":
        'You can try, but it will probably not reach the desktop.',
    'Aggiungi memoria RAM, oppure usa una scheda video dedicata supportata (NVIDIA o Radeon).':
        'Add RAM, or use a supported discrete graphics card (NVIDIA or Radeon).',
    'Memoria sufficiente':
        'Enough memory',
    'Memoria rilevata: circa {gb} GB. Bastano, ma Stambha ne consiglia 16.':
        'Memory detected: about {gb} GB. That is enough, but Stambha recommends 16.',
    'Stambha si avvia solo su firmware UEFI a 64 bit e questo sistema è partito in modalità Legacy.':
        'Stambha only boots on 64-bit UEFI firmware and this system was started in Legacy mode.',
    'Nel BIOS disattiva «CSM» / «Legacy Boot» e avvia la chiavetta dalla voce che inizia con «UEFI:». Se il BIOS non ha alcuna opzione UEFI, il computer è troppo vecchio.':
        'In the BIOS turn off "CSM" / "Legacy Boot" and boot the stick from the entry that starts with "UEFI:". If the BIOS has no UEFI option at all, the computer is too old.',
    'Stambha richiede un firmware UEFI a 64 bit; quello di questo computer è a 32 bit.':
        "Stambha requires 64-bit UEFI firmware; this computer's is 32-bit.",
    'Firmware UEFI a 64 bit':
        '64-bit UEFI firmware',
    'È quello che Stambha richiede.':
        'This is what Stambha requires.',
    'Con Secure Boot attivo il computer rifiuta di avviare la chiavetta di Stambha.':
        'With Secure Boot on, the computer refuses to boot the Stambha stick.',
    'Nel BIOS, sezione «Security» o «Boot», imposta «Secure Boot» su Disabled (se usi BitLocker tieni a portata di mano la chiave di ripristino).':
        'In the BIOS, under "Security" or "Boot", set "Secure Boot" to Disabled (if you use BitLocker keep the recovery key at hand).',
    'Stambha usa i dischi NVMe e i dischi SATA solo in modalità AHCI.':
        'Stambha uses NVMe disks, and SATA disks only in AHCI mode.',
    "Nel BIOS imposta «SATA Mode» su AHCI. Attenzione: se c'è Windows, cambiare questa impostazione senza preparazione gli impedisce di avviarsi.":
        'In the BIOS set "SATA Mode" to AHCI. Warning: if Windows is installed, changing this setting without preparation stops it from booting.',
    'Nessun disco adatto a Stambha':
        'No disk suitable for Stambha',
    'Stambha installa macOS su un disco interno NVMe o SATA (AHCI): qui non ne vedo.':
        'Stambha installs macOS on an internal NVMe or SATA (AHCI) disk: I see none here.',
    'Controlla che il disco sia collegato e che il controller non sia in modalità RAID.':
        'Check that the disk is connected and that the controller is not in RAID mode.',
    'Spazio libero sul disco: non verificato':
        'Free space on the disk: not checked',
    'Stambha installa macOS solo in spazio non allocato: ne servono almeno 60 GB.':
        'Stambha installs macOS only into unallocated space: at least 60 GB are needed.',
    'Controlla da Windows (Gestione disco) che ci siano 60 GB non allocati.':
        'Check from Windows (Disk Management) that there are 60 GB of unallocated space.',
    'Spazio non allocato sufficiente':
        'Enough unallocated space',
    '{gb} GB non allocati su {disk}: Stambha installerà macOS lì, senza toccare le partizioni esistenti.':
        '{gb} GB unallocated on {disk}: Stambha will install macOS there, without touching the existing partitions.',
    'Serve spazio vuoto sul disco':
        'Empty space is needed on the disk',
    'Stambha installa macOS solo in spazio non allocato, cioè fuori da ogni partizione: ne servono almeno 60 GB e il tratto più grande che trovo è di {gb} GB (su {disk}).':
        'Stambha installs macOS only into unallocated space, that is outside every partition: at least 60 GB are needed and the largest run I find is {gb} GB (on {disk}).',
    'Da Windows apri «Gestione disco», clic destro sulla partizione più grande, «Riduci volume» di almeno 60 GB e lascia lo spazio «non allocato», senza crearci una partizione. Prima fai una copia dei tuoi dati.':
        'In Windows open "Disk Management", right-click the largest partition, "Shrink Volume" by at least 60 GB and leave the space "unallocated", without creating a partition in it. Back up your data first.',
    'Rete cablata adatta':
        'Suitable wired network',
    "{name}: Stambha la usa durante l'installazione.":
        '{name}: Stambha uses it during the installation.',
    'Wi-Fi supportato':
        'Supported Wi-Fi',
    '{name}: secondo Stambha funziona dal menu Wi-Fi di macOS.':
        "{name}: according to Stambha it works from macOS's own Wi-Fi menu.",
    'Wi-Fi: potrebbe funzionare':
        'Wi-Fi: it might work',
    '{name}: Stambha lo indica come sperimentale.':
        '{name}: Stambha lists it as experimental.',
    "{name}: Stambha lo usa solo con l'opzione di avvio {option} (per il Bluetooth serve anche --intel-bluetooth-rom).":
        '{name}: Stambha drives it only with the boot option {option} (its Bluetooth also needs --intel-bluetooth-rom).',
    '{name}: funziona se il modulo radio è un AX201 o un AX211; i più vecchi (9560, 9462) non sono supportati.':
        '{name}: it works if the radio module is an AX201 or an AX211; older ones (9560, 9462) are not supported.',
    "Per l'installazione è più sicuro il cavo di rete.":
        'For the installation a network cable is the safer choice.',
    'Wi-Fi non supportato da Stambha':
        'Wi-Fi not supported by Stambha',
    '{name}: Stambha non ha un driver per questa scheda.':
        '{name}: Stambha has no driver for this card.',
    'Usa il cavo di rete.':
        'Use a network cable.',
    "Rete per l'installazione da verificare":
        'Network for the installation to be checked',
    "L'installazione scarica macOS da Internet: serve una rete che Stambha sappia usare, e qui non ne vedo una sicura.":
        'The installation downloads macOS from the Internet: a network Stambha can use is needed, and I see no certain one here.',
    'Collega un adattatore Ethernet USB comune, oppure un telefono in tethering USB.':
        'Plug in a common USB Ethernet adapter, or a phone with USB tethering.',
    # speed estimate
    'Il processore non ha le istruzioni AVX2, che Stambha usa per tradurre più in fretta.':
        'The processor lacks the AVX2 instructions, which Stambha uses to translate faster.',
    'processore con AVX2 e AVX-512': 'processor with AVX2 and AVX-512',
    'processore con AVX2': 'processor with AVX2',
    'Il processore ha {n} core: pochi per tradurre un intero sistema mentre gira.':
        'The processor has {n} cores: few for translating a whole system as it runs.',
    '{n} core': '{n} cores',
    'Memoria: circa {gb} GB, e la grafica integrata ne prende in prestito una parte.':
        'Memory: about {gb} GB, and the built-in graphics borrow part of it.',
    'Memoria: circa {gb} GB. Stambha ne consiglia 16.':
        'Memory: about {gb} GB. Stambha recommends 16.',
    'circa {gb} GB di memoria': 'about {gb} GB of memory',
    'Grafica integrata: è meno potente di una scheda dedicata e usa la memoria del computer.':
        'Built-in graphics: less powerful than a dedicated card, and they use the computer\'s memory.',
    'scheda video NVIDIA supportata': 'supported NVIDIA graphics card',
    'scheda video Radeon supportata': 'supported Radeon graphics card',
    'disco NVMe': 'NVMe disk',
    'Disco meccanico (HDD): macOS si avvia e apre i programmi molto lentamente. Meglio un SSD.':
        'Mechanical disk (HDD): macOS boots and opens programs very slowly. An SSD is better.',
    'disco SSD': 'SSD disk',
    'Velocità attesa: bassa': 'Expected speed: low',
    'Velocità attesa: discreta, con qualche freno': 'Expected speed: fair, with some brakes',
    'Velocità attesa: buona, per Stambha': 'Expected speed: good, for Stambha',
    'È una stima dai componenti, non una misura: in ogni caso macOS con Stambha è più lento che su un vero Mac.':
        'It is an estimate from the parts, not a measurement: in any case macOS with Stambha is slower than on a real Mac.',
    'A favore: {list}.': 'In its favour: {list}.',
    # ------------------------------------------------------------------ cpu.py: processors for macOS 27
    "c'è un solo thread": "there is only one thread",
    "computer virtuale: il blocco IPI timeout visto sotto un hypervisor è corretto nella versione che usiamo":
        "virtual machine: the IPI timeout hang seen under a hypervisor is fixed in the version we use",
    "più processori fisici: mai provato": "several physical processors: never tried",
    "processore ibrido (core P ed E): su un PC così, con 4 o più processori, a volte l'avvio si è bloccato":
        "hybrid processor (P and E cores): on such a PC, with 4 or more processors, the start sometimes hung",
    "il contatore del tempo (TSC) non è invariante: con più processori macOS può fermarsi":
        "the time stamp counter (TSC) is not invariant: with several processors macOS may stop",
    "; mai provato su questo modello": "; never tried on this model",
    "su un processore così non è mai stato provato": "it was never tried on a processor like this",
    "Intel Haswell o più recente con TSC invariante: come i PC su cui gli autori di Anathema arrivano alla "
    "scrivania con tutti i core":
        "Intel Haswell or newer with an invariant TSC: like the PCs where Anathema's authors reach the desktop "
        "with all the cores",
    "AMD Ryzen con TSC invariante: gli autori di Anathema arrivano alla scrivania con tutti i core":
        "AMD Ryzen with an invariant TSC: Anathema's authors reach the desktop with all the cores",
    "Processori per macOS 27: {sockets} processore, {cores} core, {threads} thread; all'installazione si "
    "propone: {verdict} ({why}).":
        "Processors for macOS 27: {sockets} processor, {cores} cores, {threads} threads; proposed when "
        "installing: {verdict} ({why}).",
    "tutti": "all of them",
    "uno solo (cpus=1)": "only one (cpus=1)",
    # ------------------------------------------------------------------ anathema.py
    "anathema-segnalazione.txt": "anathema-report.txt",
    "anathema-segnalazione.html": "anathema-report.html",
    "anathema-dispositivi.txt": "anathema-devices.txt",
    "supportato (provato su un PC reale)": "supported (tried on a real PC)",
    "supportato in parte": "partly supported",
    "non ancora provato": "not tried yet",
    "non supportato": "not supported",
    "funziona (provato su un PC reale)": "works (tried on a real PC)",
    "in parte, o provato su un solo PC": "partly, or tried on one PC only",
    "c'è un driver, ma nessuno l'ha provato": "there is a driver, but nobody has tried it",
    "nessun driver": "no driver",
    "Giudizi dal database di Anathema scaricato adesso.":
        "Verdicts from Anathema's database, downloaded just now.",
    "Giudizi dalla copia del database di Anathema inclusa in HackMate-Live ({date}): "
    "senza Internet non posso aggiornarla.":
        "Verdicts from the copy of Anathema's database included in HackMate-Live ({date}): "
        "without the Internet I cannot update it.",
    "RAPPORTO HARDWARE PER ANATHEMA (macOS 27, progetto di ricerca)":
        "HARDWARE REPORT FOR ANATHEMA (macOS 27, research project)",
    "Anathema è un progetto separato, ancora sperimentale: nessuno ha ancora avviato macOS 27.3 "
    "su un PC reale. Questo rapporto serve ai suoi sviluppatori e non installa nulla.":
        "Anathema is a separate project, still experimental: nobody has booted macOS 27.3 on a real PC "
        "yet. This report is for its developers and installs nothing.",
    "Attenzione: questo è un computer virtuale. Agli sviluppatori servono rapporti da PC reali.":
        "Note: this is a virtual computer. The developers need reports from real PCs.",
    "Computer: {name}": "Computer model: {name}",
    "Scheda madre: {name}": "Motherboard: {name}",
    "Dispositivi: {s} funzionano, {p} in parte, {u} da provare, {n} senza driver.":
        "Devices: {s} work, {p} partly, {u} to be tried, {n} without a driver.",
    "Come inviarlo: da un computer con Internet apri il file «{page}» e premi il collegamento: si "
    "apre su GitHub la segnalazione già compilata (serve un account GitHub). Completa le ultime tre "
    "voci, che restano a te: che cosa hai provato, il risultato e i log. Se non hai provato Anathema, "
    "scrivi «not tried». In alternativa copia il testo qui sotto in una nuova segnalazione su "
    "{repo}/issues.":
        "How to send it: on a computer with the Internet open the file \"{page}\" and click the link: "
        "the report opens on GitHub already filled in (a GitHub account is needed). Complete the last three "
        "items, which are up to you: what you tried, the result and the logs. If you have not tried "
        "Anathema, write \"not tried\". Otherwise copy the text below into a new issue at {repo}/issues.",
    "Collegamento alla segnalazione già compilata:": "Link to the report, already filled in:",
    "Rapporto hardware per Anathema": "Hardware report for Anathema",
    "Apri la segnalazione già compilata su GitHub": "Open the filled-in report on GitHub",
    # __main__.py (--anathema)
    "rapporto hardware per Anathema (macOS 27, progetto di ricerca): solo questo, senza la "
    "scansione di HackMate":
        "hardware report for Anathema (macOS 27, research project): only this, without HackMate's scan",
    "compat.json di anathema-hwdb più recente di quello incluso":
        "an anathema-hwdb compat.json newer than the included one",
    "con --anathema, scrive anche i file da inviare (testo, pagina con il collegamento, elenco "
    "dei dispositivi)":
        "with --anathema, also writes the files to send (text, page with the link, device list)",
    "File scritti in {path}": "Files written to {path}",
    # ------------------------------------------------------------------ macos.py
    "Con la scheda AMD l'hardware andrebbe oltre {name}": "With the AMD card the hardware could go beyond {name}",
    "HackMate decide le versioni guardando solo il processore ({ordinal} generazione), ma il limite di "
    "Apple riguarda la grafica integrata, che qui non disegna lo schermo: i driver della {card} ci sono "
    "anche in macOS Sequoia (15) e Tahoe (26). HackMate però non prepara quelle versioni per questo "
    "computer, quindi per ora la scelta è {name}.":
        "HackMate picks the versions by looking at the processor only ({ordinal} generation), but Apple's limit "
        "is about the integrated graphics, which does not drive the screen here: the drivers for the {card} are "
        "also in macOS Sequoia (15) and Tahoe (26). HackMate does not prepare those versions for this computer, "
        "though, so for now the choice is {name}.",
    "nessuna: prima vanno risolti gli ostacoli segnalati": "none: the obstacles reported have to be solved first",
    "{name} (con dei limiti)": "{name} (with some limits)",
    "HackMate non propone alcuna versione per questo hardware": "HackMate offers no version for this hardware",
    "Da macOS Mojave (10.14) Apple richiede le istruzioni SSE4.2, che questo processore non ha.":
        "From macOS Mojave (10.14) on Apple requires the SSE4.2 instructions, which this processor lacks.",
    "Da macOS Ventura (13) Apple richiede le istruzioni AVX2: su questo processore le versioni più recenti hanno "
    "bisogno di componenti aggiuntivi e si aggiornano con più fatica.":
        "From macOS Ventura (13) on Apple requires the AVX2 instructions: on this processor the newer versions "
        "need extra components and are harder to keep updated.",
    "Grafica integrata Intel di {ordinal} generazione": "{ordinal} generation Intel integrated graphics",
    "{name}: Apple ha tolto il suo driver dopo {last}. Con le versioni successive lo schermo funziona "
    "senza accelerazione grafica, lento e a scatti.":
        "{name}: Apple removed its driver after {last}. On later versions the display works without graphics "
        "acceleration, slow and jerky.",
    "Scheda video AMD di vecchia generazione": "Older-generation AMD graphics card",
    "{name}: le Radeon HD 7000/8000 e R7/R9 serie 200 e 300 hanno il driver solo fino a macOS "
    "Monterey (12).":
        "{name}: the Radeon HD 7000/8000 and the R7/R9 200 and 300 series only have a driver up to macOS "
        "Monterey (12).",
    "Audio integrato: in macOS Tahoe (26) resta muto": "Built-in audio: silent in macOS Tahoe (26)",
    "{name}: in macOS Tahoe Apple ha tolto il driver audio (AppleHDA) su cui si appoggia AppleALC, "
    "quindi con la configurazione di HackMate casse, cuffie e microfono del computer restano muti; "
    "funzionano invece l'audio via HDMI/DisplayPort e le periferiche audio USB. Esiste un driver "
    "nuovo, IOAudioHDA, che su alcuni PC li fa funzionare anche in Tahoe: è sperimentale, e a fine "
    "lavoro posso provarlo sulla chiavetta.":
        "{name}: in macOS Tahoe Apple removed the audio driver (AppleHDA) that AppleALC builds on, so with "
        "HackMate's configuration the computer's speakers, headphones and microphone stay silent; audio over "
        "HDMI/DisplayPort and USB audio devices do work. A new driver, IOAudioHDA, makes them work in Tahoe on "
        "some PCs: it is experimental, and at the end I can try it on the stick.",
    "Chip audio": "Audio chip",
    "Nessuna versione avrà l'accelerazione grafica": "No version will have graphics acceleration",
    "Su questo computer manca una scheda video con driver macOS (vedi gli avvisi): "
    "cambiare versione non toglie questo limite.":
        "This computer has no graphics card with a macOS driver (see the notices): picking another version "
        "does not remove this limit.",
    "Con {name} il Wi-Fi richiede una modifica dopo l'installazione; fino a macOS Ventura (13) "
    "funziona da solo. Se il Wi-Fi integrato ti serve subito, scegli Ventura.":
        "On {name} the Wi-Fi needs a change after the installation; up to macOS Ventura (13) it works "
        "by itself. If you need the built-in Wi-Fi right away, pick Ventura.",
    "Wi-Fi Intel": "Intel Wi-Fi",
    "Con {name} il Wi-Fi si gestisce con la piccola applicazione HeliPort. Solo fino a macOS Sonoma "
    "(14) può comparire nel menu Wi-Fi come su un Mac.":
        "On {name} the Wi-Fi is managed with the small HeliPort application. Only up to macOS Sonoma "
        "(14) can it appear in the Wi-Fi menu as on a Mac.",
    "Limite di HackMate per questo hardware": "HackMate's limit for this hardware",
    "Per questo processore e questa scheda video HackMate propone al massimo {name}.":
        "For this processor and this graphics card HackMate offers {name} at most.",
    "macOS consigliato per questo computer: {name}": "Recommended macOS for this computer: {name}",
    "Perché non una versione più recente:": "Why not a newer version:",
    "HackMate propone: da {oldest} a {newest}": "HackMate offers: from {oldest} to {newest}",
    "QUALE macOS SCEGLIERE IN HACKMATE": "WHICH macOS TO PICK IN HACKMATE",
    "Consigliato per questo computer: {name}": "Recommended for this computer: {name}",
    "Perché non una versione più recente: {title}": "Why not a newer version: {title}",

    # ------------------------------------------------------------------ kexts.py
    "Base di quasi tutti gli altri kext": "Foundation of almost every other kext",
    "senza, la maggior parte dei driver non si carica e macOS non si avvia":
        "without it most drivers do not load and macOS does not start",
    "Emulazione del chip SMC dei Mac": "Emulation of the Macs' SMC chip",
    "senza, macOS non si avvia": "without it macOS does not start",
    "Scheda video: {name}": "Graphics card: {name}",
    "senza, lo schermo può restare nero o senza accelerazione":
        "without it the display may stay black or have no acceleration",
    "Rete cablata: {name}": "Wired network: {name}",
    "senza, la presa di rete non funziona e l'installazione di macOS non può scaricare "
    "i propri file":
        "without it the network socket does not work and the macOS installer cannot download its files",
    "senza, il Wi-Fi integrato non funziona in macOS": "without it the built-in Wi-Fi does not work in macOS",
    "Bluetooth Intel": "Intel Bluetooth",
    "senza, il Bluetooth integrato non funziona in macOS": "without it the built-in Bluetooth does not work in macOS",
    "Wi-Fi Broadcom": "Broadcom Wi-Fi",
    "senza, il Wi-Fi integrato può non funzionare in macOS": "without it the built-in Wi-Fi may not work in macOS",
    "Bluetooth Broadcom": "Broadcom Bluetooth",
    "Audio integrato: {name}": "Built-in audio: {name}",
    "senza, casse, cuffie e microfono del computer restano muti":
        "without it the computer's speakers, headphones and microphone stay silent",
    "Tastiera del portatile": "Laptop keyboard",
    "senza, la tastiera integrata (e spesso il touchpad) non risponde: servono tastiera "
    "e mouse USB":
        "without it the built-in keyboard (and often the touchpad) does not respond: a USB keyboard and mouse "
        "are needed",
    "Touchpad del portatile": "Laptop touchpad",
    "senza, il touchpad integrato non risponde: serve un mouse USB":
        "without it the built-in touchpad does not respond: a USB mouse is needed",
    "Batteria del portatile": "Laptop battery",
    "senza, macOS non mostra la carica della batteria": "without it macOS does not show the battery charge",
    "Disco NVMe": "NVMe drive",
    "senza, alcuni dischi NVMe consumano di più o sono meno stabili":
        "without it some NVMe drives draw more power or are less stable",
    "Porte USB": "USB ports",
    "senza, alcune porte USB possono non funzionare in macOS": "without it some USB ports may not work in macOS",
}


# Tokens that the code compares literally (so they carry no F_() mark) but
# that are also shown to the user: the confidence levels of collect.py and
# inputdev.py.
FACT_TOKENS = ("alta", "media")

EN_FACTS: dict[str, str] = {
    "alta": "high",
    "media": "medium",

    # ------------------------------------------------------------------ collect.py: laptop or desktop
    "sconosciuto": "unknown",
    "tipo di chassis SMBIOS: {chassis}, batteria presente": "SMBIOS chassis type: {chassis}, battery present",
    "tipo di chassis SMBIOS: {chassis}, sensore del coperchio presente":
        "SMBIOS chassis type: {chassis}, lid sensor present",
    "tipo di chassis SMBIOS: {chassis} (namespace ACPI non leggibile per la "
    "conferma)":
        "SMBIOS chassis type: {chassis} (the ACPI namespace could not be read to confirm it)",
    "chassis SMBIOS '{chassis}' ma nel namespace ACPI non ci sono né batteria né sensore "
    "del coperchio (tipico dei mini PC)":
        "SMBIOS chassis '{chassis}', but the ACPI namespace has neither a battery nor a lid sensor "
        "(typical of mini PCs)",
    "chassis SMBIOS '{chassis}' ma è presente una batteria di "
    "sistema":
        "SMBIOS chassis '{chassis}', but a system battery is present",
    "tipo di chassis SMBIOS: {chassis}, nessuna batteria di sistema":
        "SMBIOS chassis type: {chassis}, no system battery",
    "chassis SMBIOS non indicativo, batteria di sistema presente":
        "SMBIOS chassis type not conclusive, system battery present",
    "chassis SMBIOS non indicativo e nessuna batteria rilevata":
        "SMBIOS chassis type not conclusive and no battery detected",

    # ------------------------------------------------------------------ cpu.py: microarchitecture labels
    "Kaby Lake-U/Y (o Amber Lake-Y)": "Kaby Lake-U/Y (or Amber Lake-Y)",
    "Kaby Lake / Coffee Lake (mobile, stepping sconosciuto)": "Kaby Lake / Coffee Lake (mobile, unknown stepping)",
    "Kaby Lake / Coffee Lake (desktop, stepping sconosciuto)": "Kaby Lake / Coffee Lake (desktop, unknown stepping)",
    "famiglia {family}": "family {family}",
    "Zen/Zen 2 (modello {model})": "Zen/Zen 2 (model {model})",
    "Zen 3/Zen 4 (modello {model})": "Zen 3/Zen 4 (model {model})",
    "Zen 5 o successivo (modello {model})": "Zen 5 or later (model {model})",

    # ------------------------------------------------------------------ devices.py
    "Intel a 00:02.0 (grafica integrata del processore)": "Intel at 00:02.0 (the processor's integrated graphics)",
    "Intel dietro un bridge PCIe (scheda dedicata Arc/DG)": "Intel behind a PCIe bridge (dedicated Arc/DG card)",
    "NVIDIA: sempre scheda dedicata": "NVIDIA: always a dedicated card",
    "id PCI di una grafica integrata AMD (APU)": "PCI id of an AMD integrated GPU (APU)",
    "scheda AMD in un sistema con CPU Intel": "AMD card in a system with an Intel CPU",
    "CPU AMD senza grafica integrata": "AMD CPU without integrated graphics",
    "id non in tabella: integrata o dedicata non "
    "determinabile":
        "id not in the table: cannot tell whether it is integrated or dedicated",
    "scheda video emulata (macchina virtuale)": "emulated graphics card (virtual machine)",
    "produttore non gestito": "vendor not handled",
    "id PCI {vendor}:{device}": "PCI id {vendor}:{device}",
    "classe PCI USB4 ({address})": "PCI class USB4 ({address})",
    "id PCI del controller LPC/eSPI (00:1f.0) + pci.ids": "PCI id of the LPC/eSPI controller (00:1f.0) + pci.ids",

    # ------------------------------------------------------------------ inputdev.py: touchpad
    "PS/2 (controller i8042)": "PS/2 (i8042 controller)",
    "Synaptics RMI su SMBus (per macOS: touchpad PS/2/SMBus)":
        "Synaptics RMI over SMBus (for macOS: a PS/2/SMBus touchpad)",
    "Synaptics RMI su I2C-HID": "Synaptics RMI over I2C-HID",
    "ELAN I2C nativo, non HID ({hid})": "native ELAN I2C, not HID ({hid})",
    "I2C nativo ({hid})": "native I2C ({hid})",
    "touchpad su SMBus (per macOS: PS/2/SMBus)": "touchpad on SMBus (for macOS: PS/2/SMBus)",
    "touchpad USB/Bluetooth (esterno)": "USB/Bluetooth touchpad (external)",
    "dispositivo ACPI I2C-HID {hid} ({path}), nessun driver "
    "caricato":
        "ACPI I2C-HID device {hid} ({path}), no driver loaded",
    "dispositivo ACPI PS/2 {hid} ({path}), nessun driver "
    "caricato":
        "ACPI PS/2 device {hid} ({path}), no driver loaded",
    "namespace ACPI (_HID/_CID)": "ACPI namespace (_HID/_CID)",

    # ------------------------------------------------------------------ firmware.py: where a value came from
    "non applicabile (CPU non Intel)": "not applicable (not an Intel CPU)",
    "non letto: macchina virtuale": "not read: virtual machine",
    "/dev/cpu/0/msr assente (modulo msr non caricato)": "/dev/cpu/0/msr missing (msr module not loaded)",
    "lettura di MSR 0xE2 non riuscita": "MSR 0xE2 could not be read",
    "/sys/firmware/efi presente": "/sys/firmware/efi present",
    "/sys/firmware/efi assente": "/sys/firmware/efi missing",
    "/sys/firmware assente": "/sys/firmware missing",
    "variabile SecureBoot assente": "SecureBoot variable missing",
    "efivarfs non montato": "efivarfs not mounted",
    "variabile EFI SecureBoot": "EFI variable SecureBoot",
    "variabile EFI SetupMode": "EFI variable SetupMode",
    "avvio Legacy: Secure Boot non attivo": "Legacy boot: Secure Boot not active",
    "tabella ACPI DMAR presente": "ACPI DMAR table present",
    "tabella ACPI IVRS presente (AMD-Vi)": "ACPI IVRS table present (AMD-Vi)",
    "nessuna tabella DMAR/IVRS": "no DMAR/IVRS table",
    "tabelle ACPI non leggibili": "ACPI tables not readable",
    "/sys/class/tpm o tabella ACPI TPM2": "/sys/class/tpm or ACPI TPM2 table",
    "flag CPUID hypervisor": "CPUID hypervisor flag",
    "/proc/meminfo + SMBIOS tipo 17": "/proc/meminfo + SMBIOS type 17",
    "/sys/class/power_supply (type=Battery, esclusi dispositivi HID/USB)":
        "/sys/class/power_supply (type=Battery, HID/USB devices excluded)",

    # ------------------------------------------------------------------ audio.py, dmi.py, pci.py
    "controller gestito dal driver DSP (SOF/AVS): codec non enumerato dal driver HDA classico":
        "controller driven by the DSP driver (SOF/AVS): the codec is not enumerated by the classic HDA driver",
    "nessun driver audio caricato: codec non leggibile": "no audio driver loaded: codec not readable",
    "nessun codec HDA enumerato": "no HDA codec enumerated",
    "tabella SMBIOS tipo 3": "SMBIOS table type 3",
    "tipo {code}": "type {code}",
    "topologia non ricostruibile": "topology could not be reconstructed",
    "PciRoot(0x0) assunto (bus radice 0)": "PciRoot(0x0) assumed (root bus 0)",
    "UID del root bridge ACPI non disponibile": "ACPI root bridge UID not available",
    "indirizzo non valido nella catena": "invalid address in the chain",

    # ------------------------------------------------------------------ tables.py: NVMe drives with known problems
    "Samsung PM981/PM981a: noto per causare kernel panic con macOS":
        "Samsung PM981/PM981a: known to cause kernel panics in macOS",
    "Samsung PM991: noto per causare kernel panic con macOS": "Samsung PM991: known to cause kernel panics in macOS",
    "Samsung PM981/PM981a (MZVLB…): noto per causare kernel panic con macOS":
        "Samsung PM981/PM981a (MZVLB…): known to cause kernel panics in macOS",
    "Samsung PM991 (MZALQ…): noto per causare kernel panic con macOS":
        "Samsung PM991 (MZALQ…): known to cause kernel panics in macOS",
    "Micron 2200S: noto per causare kernel panic con macOS": "Micron 2200S: known to cause kernel panics in macOS",
    "SSD Micron OEM: alcuni modelli (2200S) danno kernel panic con macOS":
        "Micron OEM SSD: some models (2200S) cause kernel panics in macOS",
    "Intel 600p: avvio possibile ma instabile con macOS": "Intel 600p: it can boot but is unstable in macOS",
    "SK Hynix PC601: problemi di TRIM segnalati con macOS": "SK Hynix PC601: TRIM problems reported in macOS",
    "SK Hynix PC611: problemi di TRIM segnalati con macOS": "SK Hynix PC611: TRIM problems reported in macOS",
}
