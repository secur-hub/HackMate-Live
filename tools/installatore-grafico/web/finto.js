/* Dati finti per sviluppare e fare le immagini dello schermo senza il servizio vero: si usano con «?finto=1».
   Stessa forma delle risposte del servizio (API.md). I computer sono inventati; si sceglie con «&profilo=»:
     nuc8       mini PC Intel NUC8 con UHD 620, NVMe con Windows pieno e un SSD SATA vuoto (macOS 27 Golden Gate (Anatema), automatica)
     fisso630   PC fisso con UHD 630, NVMe con Windows e spazio libero; i driver vanno scaricati (licenze)
     fisso530   PC fisso con HD 530 (il PC dei primi dati finti): Metal provato su un PC vero
     portatile  portatile con UHD 620 e Wi-Fi Intel, la live collegata in Wi-Fi, batteria non in carica
     rx570      PC fisso con Radeon RX 570: macOS 27 Golden Gate (Anatema) no, la strada è Tahoe 26 con HackMate e OpenCore
     nonadatto  PC fisso con processore AMD FX e GeForce GTX 760: nessuna strada automatica
   Altre opzioni: «&veloce=1» (tutto più rapido), «&rete=no» (senza Internet), «&assist=1» (assistenza già accesa). */
"use strict";

const FINTO = (() => {
  const qs = new URLSearchParams(location.search);
  const GB = 1e9, MiB = 2 ** 20, S = 512;
  const L = (lingua, it, en) => (lingua === "en" ? en : it);
  const veloce = qs.has("veloce");
  const NOMI = ["nuc8", "fisso630", "fisso530", "portatile", "rx570", "nonadatto"];
  const profilo = NOMI.includes(qs.get("profilo")) ? qs.get("profilo") : "nuc8";
  const NEED = 8_861_686 * 4096 + 2 * MiB;
  let inst = null;          // installazione finta in corso: {inizio, passi, scelta, fermata}
  let online = qs.get("rete") !== "no";
  const pronto27 = qs.get("iso") !== "semplice";     // &iso=semplice: la ISO semplice, macOS 27 non è sulla chiavetta
  let viaWifi = profilo === "portatile" && online ? "Casa" : "";
  let assist = qs.has("assist") ? { inizio: Date.now() - 60_000 } : null;
  let indirizzo = "https://aiuto.esempio.org";
  let strumento = null;     // HackMate o Stambha aperti: {inizio, nome}
  let valori = null;        // gli interruttori di «Impostazioni installazione» (POST /api/impostazioni)

  // ------------------------------------------------------------------ dischi
  function discoWindows(lingua, { dev = "nvme0n1", model = "Samsung SSD 970 EVO Plus 500GB", size = 500_107_862_016, winGB = 299.4, libero = true } = {}) {
    const sett = size / S;
    const parti = [
      { n: 1, inizio: 2048, fine: 2048 + 100 * MiB / S - 1, what: "FAT32 (EFI)", label: "", efi: true },
      { n: 2, inizio: 206848, fine: 206848 + 16 * MiB / S - 1, what: "Microsoft (MSR)", label: "" },
    ];
    const winFine = libero ? 239616 + Math.round(winGB * GB / S) - 1 : sett - 34 - 650 * MiB / S - 1;
    parti.push({ n: 3, inizio: 239616, fine: winFine, what: "NTFS (Windows)", label: "Windows" });
    parti.push({ n: 4, inizio: winFine + 1, fine: winFine + 650 * MiB / S, what: "NTFS (ripristino)", label: "" });
    const liberoInizio = parti[3].fine + 1, liberoFine = sett - 34;
    const p = (x) => `/dev/${dev}${dev.startsWith("nvme") ? "p" : ""}${x}`;
    const winTesto = `NTFS Windows ${Math.round((winFine - 239616 + 1) * S / GB)} GB`;
    return {
      dev: `/dev/${dev}`, name: dev, model, size, usb: false, kind: dev.startsWith("nvme") ? "nvme" : "sata",
      contents: ["FAT32 105 MB (Windows)", "Microsoft (MSR) 17 MB", winTesto, L(lingua, "NTFS 682 MB (ripristino)", "NTFS 682 MB (recovery)")],
      windows: true, macos: false, empty: false, boots: ["Windows"], unknown: false, open: [], ok: true, why: "",
      places: {
        gpt: true, why: "", table: "finto-7f3a", sector: S, total: sett,
        esp: { n: 1, dev: p(1), free: 71 * MiB },
        esp_why: L(lingua, `il caricatore di Anathema va nella partizione EFI che c'è già (${p(1)}), in una cartella sua (\\anathema\\)`,
                   `Anathema's loader goes into the existing EFI partition (${p(1)}), in its own folder (\\anathema\\)`),
        free: libero ? [{ start: liberoInizio, end: liberoFine, size: (liberoFine - liberoInizio + 1) * S, ok: true, why: "" }] : [],
        parts: parti.map((x) => {
          const sz = (x.fine - x.inizio + 1) * S;
          let why = "";
          if (x.efi) why = L(lingua, "è la partizione di avvio (EFI): serve agli altri sistemi", "it is the boot (EFI) partition: other systems need it");
          else if (sz < NEED) why = L(lingua, "troppo piccola (servono 36,3 GB)", "too small (36.3 GB needed)");
          return { n: x.n, dev: p(x.n), size: sz, what: L(lingua, x.what, x.what.replace("ripristino", "recovery")), label: x.label,
                   ok: !why, why, start: x.inizio, end: x.fine };
        }),
        need_free: NEED, need_part: NEED,
        keep: [`${p(1)} FAT32 (EFI)`, `${p(2)} Microsoft (MSR)`, `${p(3)} NTFS «Windows»`, L(lingua, `${p(4)} NTFS (ripristino)`, `${p(4)} NTFS (recovery)`)],
        bitlocker: false, raid: false,
      },
    };
  }
  function discoVuoto(lingua, { dev = "sda", model = "Crucial MX500 250GB", size = 250_059_350_016 } = {}) {
    return {
      dev: `/dev/${dev}`, name: dev, model, size, usb: false, kind: "sata",
      contents: [], windows: false, macos: false, empty: true, boots: [], unknown: false, open: [], ok: true, why: "",
      places: { gpt: false, why: L(lingua, "il disco è vuoto: macOS 27 Golden Gate (Anatema) prende tutto il disco", "the disk is empty: macOS 27 Golden Gate (Anatema) takes the whole disk"),
                table: "", sector: S, total: size / S, esp: null, esp_why: "", free: [], parts: [], need_free: NEED,
                need_part: NEED, keep: [], bitlocker: false, raid: false },
    };
  }
  function discoDati(lingua) {
    const size = 1_000_204_886_016, sett = size / S;
    return {
      dev: "/dev/sda", name: "sda", model: "WDC WD10EZEX 1TB", size, usb: false, kind: "sata",
      contents: [L(lingua, "NTFS Dati 1000 GB", "NTFS Data 1000 GB")], windows: false, macos: false, empty: false, boots: [],
      unknown: false, open: [], ok: true, why: "",
      places: { gpt: true, why: "", table: "finto-91c2", sector: S, total: sett, esp: null,
                esp_why: L(lingua, "su questo disco non c'è una partizione EFI: ne faccio una da 300 MB", "this disk has no EFI partition: I make a 300 MB one"),
                free: [], parts: [{ n: 1, dev: "/dev/sda1", size: size - 2 * MiB, what: "NTFS", label: L(lingua, "Dati", "Data"), ok: true, why: "", start: 2048, end: sett - 34 }],
                need_free: NEED, need_part: NEED, keep: [], bitlocker: false, raid: false },
    };
  }
  function chiavettaLive(lingua) {
    return {
      dev: "/dev/sdb", name: "sdb", model: "SanDisk Ultra USB 3.0", size: 30_752_636_928, usb: true, kind: "usb",
      contents: ["FAT32 HMLIVE 512 MB", "ext4 hackmate 29,6 GB"], windows: false, macos: false, empty: false, boots: ["HackMate-Live"],
      unknown: false, open: ["/run/live/medium"], ok: false,
      why: L(lingua, "è la chiavetta di HackMate-Live, da cui è partito il computer", "it is the HackMate-Live stick the computer started from"),
      places: null,
    };
  }

  // ------------------------------------------------------------------ i profili
  const P = {
    nuc8: {
      tipo: "mini", modello: ["Mini PC Intel NUC8 (NUC8i5BEK)", "Intel NUC8 mini PC (NUC8i5BEK)"],
      processore: ["Intel Core i5-8259U · 4 core, 8 thread · 2,3 GHz", "Intel Core i5-8259U · 4 cores, 8 threads · 2.3 GHz"],
      memoria: "16 GB DDR4", grafica: "Intel UHD Graphics 620",
      righe: [["Processore", "Processor", "Intel Core i5-8259U (Coffee Lake), 4 core, 8 thread, AVX2"],
              ["Scheda grafica", "Graphics", "Intel UHD Graphics 620 [8086:3ea0]"], ["Audio", "Audio", "Realtek ALC235 (HDA)"],
              ["Rete cablata", "Wired network", "Intel Ethernet I219-V [8086:15be]"], ["Wi-Fi", "Wi-Fi", "Intel Wireless-AC 9560 [8086:9df0]"],
              ["Memoria", "Memory", "16 GB DDR4-2400"], ["Dischi", "Disks", "NVMe Kingston NV2 250 GB, SSD SATA Crucial MX500 250 GB"],
              ["Firmware", "Firmware", "UEFI, Secure Boot spento / off"]],
      driver: { name: "Intel UHD Graphics 620", model: "cfl", platform: "3ea50009", metal: "desktop", simulated: true,
                network: "anawifi", network_id: "8086:15be", network_name: "Intel I219-V", wifi: "8086:9df0", wifi_name: "Intel Wireless-AC 9560",
                wifi_driver: "anawifi", audio: "ioaudiohda", audio_codec: "Realtek ALC235", laptop: false, needs_mb: 0, opengl: true,
                cpu: { sockets: 1, cores: 4, threads: 8, default: "tutti", try: true, why: "" } },
      pronti: true, metalSicuro: false,
      dischi: (l) => [discoWindows(l, { model: "Kingston NV2 250GB", size: 250_059_350_016, libero: false }), discoVuoto(l), chiavettaLive(l)],
      checks: [["ok", "Processore Intel di 8ª generazione con AVX2", "8th-gen Intel processor with AVX2"],
               ["ok", "Avvio UEFI, Secure Boot spento", "UEFI boot, Secure Boot off"],
               ["ok", "Dischi in modalità AHCI", "Disks in AHCI mode"],
               ["info", "Wi-Fi Intel 9560: in macOS 27 Golden Gate (Anatema) con i suoi driver", "Intel 9560 Wi-Fi: in macOS 27 Golden Gate (Anatema) with its driver",
                "Provato solo con schede finte in un simulatore.", "Tested only with emulated cards in a simulator."]],
      macos: { status: "ok", recommended: "macOS Tahoe 26", position: 1, available: ["macOS Tahoe 26", "macOS Sequoia 15", "macOS Sonoma 14", "macOS Ventura 13"] },
      stambha: "experimental",
    },
    fisso630: {
      tipo: "desktop", modello: ["PC fisso · scheda madre ASUS PRIME B365M", "Desktop PC · ASUS PRIME B365M motherboard"],
      processore: ["Intel Core i5-9400 · 6 core · 2,9 GHz", "Intel Core i5-9400 · 6 cores · 2.9 GHz"],
      memoria: "16 GB DDR4", grafica: "Intel UHD Graphics 630",
      righe: [["Processore", "Processor", "Intel Core i5-9400 (Coffee Lake), 6 core, 6 thread, AVX2"],
              ["Scheda grafica", "Graphics", "Intel UHD Graphics 630 [8086:3e92]"], ["Audio", "Audio", "Realtek ALC887 (HDA)"],
              ["Rete cablata", "Wired network", "Realtek RTL8111H [10ec:8168]"], ["Wi-Fi", "Wi-Fi", "—"],
              ["Memoria", "Memory", "16 GB DDR4-2666"], ["Firmware", "Firmware", "UEFI, Secure Boot spento / off"]],
      driver: { name: "Intel UHD Graphics 630", model: "cfl", platform: "3e9b0007", metal: "desktop", simulated: true,
                network: "re", network_id: "10ec:8168", network_name: "Realtek RTL8111H", wifi: "", wifi_name: "", wifi_driver: "",
                audio: "ioaudiohda", audio_codec: "Realtek ALC887", laptop: false, needs_mb: 0, opengl: true,
                cpu: { sockets: 1, cores: 6, threads: 6, default: "tutti", try: true, why: "" } },
      pronti: false, metalSicuro: false,
      dischi: (l) => [discoWindows(l), discoDati(l), chiavettaLive(l)],
      checks: [["ok", "Processore Intel di 9ª generazione con AVX2", "9th-gen Intel processor with AVX2"],
               ["ok", "Grafica integrata accesa nel BIOS", "Integrated graphics enabled in the BIOS"],
               ["warn", "CFG Lock acceso", "CFG Lock on", "Il BIOS blocca un registro del processore.", "The BIOS locks a processor register.",
                "Nel BIOS: Advanced › CPU Configuration › CFG Lock: Disabled, se c'è.", "In the BIOS: Advanced › CPU Configuration › CFG Lock: Disabled, if present."]],
      macos: { status: "ok", recommended: "macOS Tahoe 26", position: 1, available: ["macOS Tahoe 26", "macOS Sequoia 15", "macOS Sonoma 14"] },
      stambha: "ok",
    },
    fisso530: {
      tipo: "desktop", modello: ["PC fisso · scheda madre Intel H170", "Desktop PC · Intel H170 motherboard"],
      processore: ["Intel Core i5-6500 · 4 core · 3,2 GHz", "Intel Core i5-6500 · 4 cores · 3.2 GHz"],
      memoria: "16 GB DDR4", grafica: "Intel HD Graphics 530",
      righe: [["Processore", "Processor", "Intel Core i5-6500 (Skylake), 4 core, 4 thread, AVX2"],
              ["Scheda grafica", "Graphics", "Intel HD Graphics 530 [8086:1912]"], ["Audio", "Audio", "Realtek ALC887 (HDA)"],
              ["Rete cablata", "Wired network", "Intel Ethernet I219-V [8086:15b8]"], ["Wi-Fi", "Wi-Fi", "Intel Wireless-AC 8265 [8086:24fd]"],
              ["Memoria", "Memory", "16 GB DDR4-2133"], ["Firmware", "Firmware", "UEFI, Secure Boot spento / off"]],
      driver: { name: "Intel HD Graphics 530", model: "skl", platform: "19120000", metal: "desktop", simulated: true,
                network: "wifi", network_id: "8086:15b8", network_name: "Intel I219-V", wifi: "8086:24fd", wifi_name: "Intel Wireless-AC 8265",
                wifi_driver: "itlwm", audio: "ioaudiohda", audio_codec: "Realtek ALC887", laptop: false, needs_mb: 0, opengl: true,
                cpu: { sockets: 1, cores: 4, threads: 4, default: "tutti", try: true, why: "" } },
      pronti: true, metalSicuro: true,
      dischi: (l) => [discoWindows(l), discoVuoto(l), chiavettaLive(l)],
      checks: [["ok", "Processore Intel di 6ª generazione con AVX2", "6th-gen Intel processor with AVX2"],
               ["ok", "Avvio UEFI, Secure Boot spento", "UEFI boot, Secure Boot off"]],
      macos: { status: "ok", recommended: "macOS Ventura 13", position: 1, available: ["macOS Ventura 13", "macOS Monterey 12"] },
      stambha: "ok",
    },
    portatile: {
      tipo: "laptop", modello: ["Portatile · Intel Core di 8ª generazione, 14 pollici", "Laptop · 8th-gen Intel Core, 14 inch"],
      processore: ["Intel Core i5-8250U · 4 core, 8 thread · 1,6 GHz", "Intel Core i5-8250U · 4 cores, 8 threads · 1.6 GHz"],
      memoria: "8 GB DDR4", grafica: "Intel UHD Graphics 620",
      righe: [["Processore", "Processor", "Intel Core i5-8250U (Kaby Lake R), 4 core, 8 thread, AVX2"],
              ["Scheda grafica", "Graphics", "Intel UHD Graphics 620 [8086:5917]"], ["Audio", "Audio", "Realtek ALC3246 (HDA)"],
              ["Rete cablata", "Wired network", "—"], ["Wi-Fi", "Wi-Fi", "Intel Wireless 8265 [8086:24fd]"],
              ["Batteria", "Battery", "41 %, non in carica / not charging"], ["Memoria", "Memory", "8 GB DDR4-2400"]],
      driver: { name: "Intel UHD Graphics 620", model: "kbl", platform: "591b0000", metal: "shaders", simulated: true,
                network: "wifi", network_id: "", network_name: "", wifi: "8086:24fd", wifi_name: "Intel Wireless 8265", wifi_driver: "itlwm",
                audio: "ioaudiohda", audio_codec: "Realtek ALC3246", laptop: true, needs_mb: 0, opengl: true,
                cpu: { sockets: 1, cores: 4, threads: 8, default: "tutti", try: true, why: "" } },
      pronti: true, metalSicuro: false, batteria: 41,
      dischi: (l) => [discoWindows(l, { model: "SK hynix BC501 512GB", size: 512_110_190_592, winGB: 330 }), chiavettaLive(l)],
      checks: [["ok", "Processore Intel di 8ª generazione con AVX2", "8th-gen Intel processor with AVX2"],
               ["warn", "Batteria al 41% e alimentatore staccato", "Battery at 41% and charger unplugged", "", "",
                "Collega l'alimentatore prima di installare.", "Plug in the charger before installing."],
               ["info", "Touchpad I2C", "I2C touchpad", "In macOS 27 Golden Gate (Anatema) con i suoi driver per i portatili, provati solo in un simulatore.", "In macOS 27 Golden Gate (Anatema) with its laptop drivers, tested only in a simulator."]],
      macos: { status: "ok", recommended: "macOS Sequoia 15", position: 2, available: ["macOS Tahoe 26", "macOS Sequoia 15", "macOS Sonoma 14"] },
      stambha: "experimental",
    },
    rx570: {
      tipo: "desktop", modello: ["PC fisso · scheda madre MSI B250M", "Desktop PC · MSI B250M motherboard"],
      processore: ["Intel Core i7-7700 · 4 core, 8 thread · 3,6 GHz", "Intel Core i7-7700 · 4 cores, 8 threads · 3.6 GHz"],
      memoria: "16 GB DDR4", grafica: "AMD Radeon RX 570",
      righe: [["Processore", "Processor", "Intel Core i7-7700 (Kaby Lake), 4 core, 8 thread, AVX2"],
              ["Scheda grafica", "Graphics", "AMD Radeon RX 570 [1002:67df]"],
              ["Audio", "Audio", "Realtek ALC892 (HDA)"], ["Rete cablata", "Wired network", "Intel Ethernet I219-V [8086:15b8]"],
              ["Memoria", "Memory", "16 GB DDR4-2400"], ["Firmware", "Firmware", "UEFI, Secure Boot spento / off"]],
      driver: {}, pronti: true,
      dischi: (l) => [discoWindows(l), chiavettaLive(l)],
      checks: [["ok", "Radeon RX 570 (id 67DF): macOS la guida da solo fino a Tahoe 26", "Radeon RX 570 (id 67DF): macOS drives it by itself up to Tahoe 26"],
               ["ok", "Rete Intel I219-V", "Intel I219-V network"],
               ["info", "macOS 27 Golden Gate (Anatema): nessun driver per le schede AMD", "macOS 27 Golden Gate (Anatema): no driver for AMD cards",
                "Anathema per ora sa usare solo la grafica integrata Intel, che qui è spenta.", "For now Anathema can only use Intel integrated graphics, which is off here."]],
      macos: { status: "ok", recommended: "macOS Tahoe 26", position: 1, available: ["macOS Tahoe 26", "macOS Sequoia 15", "macOS Sonoma 14", "macOS Ventura 13"] },
      stambha: "no",
    },
    nonadatto: {
      tipo: "desktop", modello: ["PC fisso · scheda madre Gigabyte 970A", "Desktop PC · Gigabyte 970A motherboard"],
      processore: ["AMD FX-6300 · 6 core · 3,5 GHz", "AMD FX-6300 · 6 cores · 3.5 GHz"],
      memoria: "8 GB DDR3", grafica: "NVIDIA GeForce GTX 760",
      righe: [["Processore", "Processor", "AMD FX-6300 (Piledriver), 6 core, senza AVX2 / no AVX2"],
              ["Scheda grafica", "Graphics", "NVIDIA GeForce GTX 760 [10de:1187]"], ["Audio", "Audio", "Realtek ALC887 (HDA)"],
              ["Rete cablata", "Wired network", "Realtek RTL8111E [10ec:8168]"], ["Firmware", "Firmware", "BIOS con CSM (avvio Legacy) / BIOS with CSM (Legacy boot)"]],
      driver: {}, pronti: true,
      dischi: (l) => [discoWindows(l), chiavettaLive(l)],
      checks: [["block", "GeForce GTX 760: i macOS recenti non hanno il driver", "GeForce GTX 760: recent macOS has no driver",
                "Le schede NVIDIA Kepler funzionano solo fino a macOS Big Sur (11).", "NVIDIA Kepler cards only work up to macOS Big Sur (11).",
                "Monta una scheda video AMD supportata (per esempio Radeon RX 570/580).", "Fit a supported AMD graphics card (for example a Radeon RX 570/580)."],
               ["block", "Processore AMD FX senza AVX2", "AMD FX processor without AVX2",
                "macOS 13 e successivi vogliono AVX2.", "macOS 13 and later need AVX2.", "Serve un processore più recente.", "A newer processor is needed."],
               ["warn", "Avvio Legacy (CSM) acceso", "Legacy (CSM) boot on", "", "", "Nel BIOS spegni CSM e usa solo UEFI.", "In the BIOS turn CSM off and use UEFI only."],
               ["ok", "Rete Realtek RTL8111E", "Realtek RTL8111E network"]],
      macos: { status: "blocked" }, stambha: "no",
    },
  }[profilo];

  // ------------------------------------------------------------------ risposte
  const lin = (lingua, coppia) => (Array.isArray(coppia) ? L(lingua, coppia[0], coppia[1]) : coppia);
  const hardware = (lingua) => ({
    tipo: P.tipo, modello: lin(lingua, P.modello), processore: lin(lingua, P.processore), memoria: P.memoria, grafica: P.grafica,
    righe: [[L(lingua, "Modello", "Model"), lin(lingua, P.modello)], ...P.righe.map(([it, en, v]) => [L(lingua, it, en), v])],
  });

  function controlli(lingua) {
    const checks = P.checks.map(([level, it, en, dit, den, fit, fen]) => ({
      level, title: L(lingua, it, en), detail: dit ? L(lingua, dit, den) : "", fix: fit ? L(lingua, fit, fen) : "" }));
    const ordine = { block: 0, warn: 1, info: 2, ok: 3 };
    const worst = checks.reduce((a, c) => (ordine[c.level] < ordine[a] ? c.level : a), "ok");
    const m = P.macos;
    const macos = m.status === "blocked" ? { status: "blocked" } : {
      status: m.status, recommended: { name: m.recommended }, position: m.position, available: m.available.map((name) => ({ name })),
      reasons: m.position > 1 ? [{ title: L(lingua, "Con Tahoe 26 il Wi-Fi Intel non ha ancora un driver stabile", "On Tahoe 26 the Intel Wi-Fi has no stable driver yet"), detail: "" }] : [],
      notes: [] };
    const sv = P.stambha;
    return {
      errore: "", esito: worst === "info" ? "ok" : worst, controlli: checks, macos,
      stambha: { verdict: sv, version: "0.3", todo: 0,
                 items: sv === "no" ? [{ level: "block", title: L(lingua, "Grafica non supportata da Stambha", "Graphics not supported by Stambha"), detail: "", fix: "" }] : [] },
      correzioni: profilo === "nuc8" ? 2 : 0,
    };
  }

  // gli interruttori di «Impostazioni installazione» (GET/POST /api/impostazioni di F36b): tutto acceso dove vale per questo PC
  function impostazioni(lingua) {
    const d = P.driver;
    if (!d.name) return { impostazioni: [], installa: null, chiedi: [] };
    const metalOk = !["no", "never"].includes(d.metal || "never");
    const metalAcceso = d.metal === "desktop";
    const glPosto = profilo !== "nuc8";          // sulla chiavetta completa di solito non c'è posto
    const base = { driver_intel: true, metal: metalAcceso, opengl: !!d.opengl && glPosto, rete: true, audio: true,
                   processori: d.cpu.default === "tutti", attesa: true, assistenza: true, disco_intero: true,
                   ...(d.laptop ? { portatile: true } : {}), lingua_mac: lingua === "it" };
    if (!valori) valori = { ...base };
    const v = valori;
    const voce = (id, it, en, iit, ien, modificabile = true) => ({ id, titolo: L(lingua, it, en), acceso: !!v[id], modificabile, info: L(lingua, iit, ien) });
    const lista = [
      voce("driver_intel", "Driver grafici Intel", "Intel graphics drivers", `Per ${d.name}: risoluzione giusta e schermo fluido. Su questo modello provati in un simulatore.`, `For ${d.name}: proper resolution and a smooth screen. On this model tested in a simulator.`),
      voce("metal", "Metal (accelerazione grafica)", "Metal (graphics acceleration)", "Finestre, video e programmi più veloci. Su un PC vero provato con la HD 530; su questo modello nel simulatore: se lo schermo resta nero, reinstalla con Metal spento.", "Faster windows, video and programs. On a real PC tested with the HD 530; on this model in the simulator: if the screen stays black, install again with Metal off.", metalOk),
      voce("opengl", "OpenGL accelerato", "Accelerated OpenGL", glPosto ? "Per i programmi che usano OpenGL. La live scarica da Apple circa 1,7 GB (il programma di installazione di macOS 26) e ne usa il driver: servono Internet e il tuo sì alle licenze." : "Qui non si può aggiungere: sulla chiavetta completa non c'è posto per i 1,7 GB che servono.", glPosto ? "For programs that use OpenGL. The live downloads about 1.7 GB from Apple (the macOS 26 installer) and uses its driver: the Internet and your yes to the licenses are needed." : "It cannot be added here: the complete stick has no room for the 1.7 GB needed.", !!d.opengl && glPosto),
      ...(d.network_id || d.wifi ? [voce("rete", "Rete e Wi-Fi", "Network and Wi-Fi", [d.network_name, d.wifi_name].filter(Boolean).join(" e ") + ". Il Wi-Fi di macOS si sceglie qui e resta scritto sul disco.", [d.network_name, d.wifi_name].filter(Boolean).join(" and ") + ". The macOS Wi-Fi is chosen here and stays written on the disk.")] : []),
      ...(d.audio ? [voce("audio", "Audio", "Sound", `${d.audio_codec}: altoparlanti, cuffie e uscite della scheda madre.`, `${d.audio_codec}: speakers, headphones and motherboard outputs.`)] : []),
      voce("processori", "Tutti i processori", "All processors", "Più veloce. Se macOS si blocca all'avvio: Strumenti › «macOS 27 Golden Gate (Anatema) non parte?», senza reinstallare.", "Faster. If macOS hangs at start: Tools › «macOS 27 Golden Gate (Anatema) does not start?», without reinstalling."),
      ...(d.laptop ? [voce("portatile", "Driver del portatile", "Laptop drivers", "Batteria, alimentatore, coperchio, tastiera e touchpad con i driver di Anathema. Provati solo nel simulatore: se macOS si comporta male, spegnili e reinstalla.", "Battery, charger, lid, keyboard and touchpad with Anathema's drivers. Tested only in the simulator: if macOS misbehaves, switch them off and install again.")] : []),
      voce("lingua_mac", "macOS in italiano", "macOS in Italian", "Lingua italiana, paese Italia, fuso orario di Roma e, se in questa live usi la tastiera italiana, anche quella. Spento: macOS in inglese, come esce dalla copia.", "Italian language, Italy as region, Rome time zone and, if this live uses the Italian keyboard, that keyboard too. Off: macOS in English, as it comes from the copy."),
      voce("attesa", "Attesa della grafica accorciata", "Shorter graphics wait", "Toglie le pause di 10 secondi quando apri un programma. Si toglie dopo da Strumenti, se serve.", "Removes the 10-second pauses when you open a program. It can be removed later from Tools, if needed."),
      voce("assistenza", "Assistenza a distanza", "Remote assistance", "Installata in macOS e spenta: la apri tu se ti serve aiuto.", "Installed in macOS and off: you open it if you need help."),
      voce("disco_intero", "Usa tutto il disco", "Use the whole disk", "macOS prende tutto il disco scelto (si cancella quello che c'è). Spento: solo lo spazio libero, se c'è.", "macOS takes the whole chosen disk (what is there is erased). Off: only the free space, if any."),
    ];
    const chiedi = ["disco", "password", ...((!P.pronti && v.driver_intel) || (v.opengl && v.driver_intel) ? ["licenze"] : []), ...(d.wifi && !d.network_id && v.rete ? ["wifi"] : []), ...(!v.disco_intero ? ["posto"] : [])];
    return { impostazioni: lista, chiedi, installa: { driver: { intel: v.driver_intel, metal: v.driver_intel && v.metal, opengl: v.driver_intel && v.opengl },
             rete: v.rete, audio: v.audio, attesa: v.attesa, assistenza: v.assistenza, processori: v.processori ? "tutti" : "1", modo: v.disco_intero ? "intero" : "libero",
             ...(d.laptop ? { portatile: v.driver_intel && v.portatile } : {}), lingua_mac: v.lingua_mac } };
  }
  function pezzi(lingua) {
    const d = P.driver, h = hardware(lingua), imp = impostazioni(lingua), v = valori || {};
    const riga = (re) => ((h.righe.find(([k]) => re.test(k)) || [])[1] || "").replace(/\s*\[[0-9a-f:]+\]\s*$/i, "");
    const dischi = P.dischi(lingua).map((x) => ({ tipo: "disco", nome: `${x.model} ${x.dev}`, cosa: x.ok ? L(lingua, "si può installare qui", "macOS can go here") : L(lingua, "niente", "nothing"),
                                               stato: x.ok ? "da_scegliere" : "no", motivo: x.ok ? "" : x.why, interruttore: x.ok ? "disco_intero" : "" }));
    if (!d.name || !pronto27) {
      const tahoe = P.macos.status !== "blocked";
      const cosa = L(lingua, `lo prepara HackMate per ${P.macos.recommended}`, `HackMate prepares it for ${P.macos.recommended}`);
      const no = L(lingua, "su questo computer non c'è un sistema che si possa installare", "no system can be installed on this computer");
      return [["processore", h.processore], ["grafica", h.grafica], ["rete", riga(/rete cablata|wired/i)], ["audio", riga(/^audio/i)]]
        .filter(([, n]) => n && n !== "—").map(([tipo, nome]) => ({ tipo, nome, cosa: tahoe ? cosa : "", stato: tahoe ? "si" : "no", motivo: tahoe ? "" : no, interruttore: "" }));
    }
    const out = [
      { tipo: "processore", nome: h.processore.split(" · ")[0], cosa: v.processori ? L(lingua, `tutti i ${d.cpu.threads} processori`, `all ${d.cpu.threads} processors`) : L(lingua, "un processore", "one processor"), stato: "si", motivo: "", interruttore: "processori" },
      { tipo: "grafica", nome: d.name, cosa: v.driver_intel ? (v.metal ? L(lingua, "driver grafici con Metal", "graphics drivers with Metal") : L(lingua, "driver grafici", "graphics drivers")) + (v.opengl ? " + OpenGL" : "") : "",
        stato: v.driver_intel ? "si" : "no", motivo: v.driver_intel ? "" : L(lingua, "spento nelle impostazioni", "turned off in the settings"), interruttore: "driver_intel" },
      d.network_id ? { tipo: "rete", nome: d.network_name, cosa: L(lingua, "driver di rete", "network driver"), stato: v.rete ? "si" : "no", motivo: v.rete ? "" : L(lingua, "spento nelle impostazioni", "turned off in the settings"), interruttore: "rete" }
        : { tipo: "rete", nome: riga(/rete cablata|wired/i) || L(lingua, "nessuna scheda", "no card"), cosa: "", stato: "no", motivo: L(lingua, "vanno gli adattatori USB-Ethernet", "USB-Ethernet adapters work"), interruttore: "" },
      d.wifi ? { tipo: "wifi", nome: d.wifi_name, cosa: L(lingua, "driver Wi-Fi", "Wi-Fi driver"), stato: v.rete ? "si" : "no", motivo: v.rete ? "" : L(lingua, "spento nelle impostazioni", "turned off in the settings"), interruttore: "rete" }
        : { tipo: "wifi", nome: L(lingua, "nessuna scheda Wi-Fi", "no Wi-Fi card"), cosa: "", stato: "no", motivo: L(lingua, "non c'è", "not present"), interruttore: "" },
      { tipo: "audio", nome: d.audio_codec, cosa: L(lingua, "driver audio", "sound driver"), stato: v.audio ? "si" : "no", motivo: v.audio ? "" : L(lingua, "spento nelle impostazioni", "turned off in the settings"), interruttore: "audio" },
      ...(d.laptop ? [{ tipo: "portatile", nome: L(lingua, "Batteria, coperchio, tastiera e touchpad", "Battery, lid, keyboard and touchpad"), cosa: L(lingua, "driver del portatile", "laptop drivers"),
                        stato: v.portatile && v.driver_intel ? "si" : "no", motivo: v.portatile && v.driver_intel ? "" : L(lingua, "spento nelle impostazioni", "turned off in the settings"), interruttore: "portatile" }] : []),
    ];
    return [...out, ...dischi];
  }

  // il piano dell'installazione automatica, nella forma di hmlpiano.piano() (API.md di F36b)
  function piano(lingua) {
    const d = P.driver, ctl = controlli(lingua);
    const dischi = P.dischi(lingua).filter((x) => x.ok);
    const vuoti = dischi.filter((x) => x.empty), conLibero = dischi.filter((x) => x.places && (x.places.free || []).some((f) => f.ok));
    const cons = vuoti[0] || conLibero[0] || dischi[0];
    const libero = cons && !cons.empty && cons.places && (cons.places.free || []).find((f) => f.ok);
    const disco = cons ? { dev: cons.dev, modo: libero ? "libero" : "intero", inizio: libero ? libero.start : null, fine: libero ? libero.end : null,
                           partizione: null, deciso: dischi.length === 1 && cons.empty,
                           perche: dischi.length > 1 ? L(lingua, `Ci sono ${dischi.length} dischi adatti: scegli tu. Ti proponiamo ${cons.model}${cons.empty ? ", che è vuoto" : libero ? ", nello spazio libero" : ""}.`,
                                                                  `There are ${dischi.length} suitable disks: you choose. We suggest ${cons.model}${cons.empty ? ", which is empty" : libero ? ", in the free space" : ""}.`)
                                                        : L(lingua, "Un solo disco adatto.", "Only one suitable disk.") } : null;
    if (d.name && pronto27) {
      const metal = !["no", "never"].includes(d.metal || "never") && !!P.metalSicuro;
      const chiedi = ["disco", "password", ...(P.pronti ? [] : ["licenze"]), ...(d.wifi && !d.network_id ? ["wifi"] : [])];
      const installa = { disco: disco.dev, modo: disco.modo, inizio: disco.inizio, fine: disco.fine,
                         driver: { intel: true, metal, opengl: false }, processori: d.cpu.default, assistenza: true };
      const imp = impostazioni(lingua);
      return {
        adatto: true, esito: P.checks.some((c) => c[0] === "warn") ? "avvisi" : "ok", strada: "anathema", sistema: "macOS 27 Golden Gate (Anatema)",
        impostazioni: imp.impostazioni, valori: { ...valori }, pezzi: pezzi(lingua),
        strada_perche: L(lingua, `macOS 27 Golden Gate (Anatema) è già pronto su questa chiavetta e la grafica ${d.name} ha i suoi driver.`,
                         `macOS 27 Golden Gate (Anatema) is already ready on this stick and the ${d.name} graphics has its drivers.`),
        driver: { intel: true, metal, opengl: false, scelta: metal ? "metal" : "schermo", pronti: !!P.pronti,
                  perche: metal ? L(lingua, "Metal è stato provato fino alla scrivania su un PC vero con questa grafica.", "Metal was tested up to the desktop on a real PC with this graphics.")
                    : L(lingua, "Metal è stato provato solo nel simulatore su questa grafica: si aggiunge solo nel modo per esperti.", "Metal was tested only in the simulator on this graphics: it is added only in the expert mode.") },
        rete: { tipo: d.network, wifi: !!d.wifi, wifi_driver: d.wifi_driver, wifi_live: viaWifi || "",
                perche: d.network_id ? L(lingua, `Rete via cavo ${d.network_name}${d.wifi ? ` e Wi-Fi ${d.wifi_name}` : ""}.`, `Wired network ${d.network_name}${d.wifi ? ` and Wi-Fi ${d.wifi_name}` : ""}.`)
                  : L(lingua, `Wi-Fi Intel ${d.wifi} con itlwm (mai provato con una scheda vera), più gli adattatori USB-Ethernet.`, `Intel Wi-Fi ${d.wifi} with itlwm (never tested with a real card), plus USB-Ethernet adapters.`) },
        audio: { driver: d.audio, perche: L(lingua, `${d.audio_codec}, per le prese della scheda madre.`, `${d.audio_codec}, for the motherboard's jacks.`) },
        processori: { valore: d.cpu.default, perche: L(lingua, `Tutti i ${d.cpu.threads}: Intel recente con contatore del tempo invariante.`, `All ${d.cpu.threads}: recent Intel with an invariant time counter.`) },
        disco: { ...disco, modo: "intero" }, assistenza: true, chiedi: imp.chiedi,
        avvisi: profilo === "fisso630" ? [L(lingua, "Il monitor va collegato a una DisplayPort: le prese HDMI di questa scheda madre restano spente.", "Connect the monitor to a DisplayPort: this motherboard's HDMI outputs stay off.")] : [],
        esperti: P.macos.status !== "blocked" ? [P.macos.recommended] : [],      // la versione che HackMate installa qui
        installa,
        // come hmlpiano.licenze_voci: la misura solo dove si sa
        licenze_voci: !(imp.chiedi || []).includes("licenze") ? [] : [
          { nome: L(lingua, "Intestazioni del kernel dall'SDK di macOS", "Kernel headers from the macOS SDK"), dimensione: 0 },
          { nome: L(lingua, "Kit di sviluppo del kernel (KDK) di macOS 27", "macOS 27 Kernel Debug Kit (KDK)"), dimensione: 0 },
          { nome: L(lingua, "Kit di sviluppo del kernel (KDK) di macOS Tahoe 26", "macOS Tahoe 26 Kernel Debug Kit (KDK)"), dimensione: 0 },
          ...((imp.installa || {}).driver && imp.installa.driver.metal ? [{ nome: L(lingua, "Pezzi del driver Metal da macOS Tahoe 26", "Metal driver parts from macOS Tahoe 26"), dimensione: 0 }] : []),
          ...((imp.installa || {}).driver && imp.installa.driver.opengl ? [{ nome: L(lingua, "Programma di installazione di macOS Tahoe 26 (a pezzi, per il driver OpenGL)", "macOS Tahoe 26 installer (in pieces, for the OpenGL driver)"), dimensione: 1.7 * GB }] : [])],
      };
    }
    if (P.macos.status !== "blocked") {
      return { adatto: true, esito: "ok", strada: "hackmate", sistema: P.macos.recommended, pezzi: pezzi(lingua),
               strada_perche: d.name ? L(lingua, `Consiglio ${P.macos.recommended}: macOS 27 Golden Gate (Anatema) non è pronto su questa chiavetta.`,
                                         `I recommend ${P.macos.recommended}: macOS 27 Golden Gate (Anatema) is not ready on this stick.`)
                 : L(lingua, `Per macOS 27 Golden Gate (Anatema) non c'è un driver per la ${P.grafica}; con ${P.macos.recommended} e OpenCore funziona da sola.`,
                                `There is no macOS 27 Golden Gate (Anatema) driver for the ${P.grafica}; with ${P.macos.recommended} and OpenCore it works by itself.`),
               driver: {}, rete: {}, audio: {}, processori: {}, disco: null, assistenza: false, chiedi: ["chiavetta"], avvisi: [], esperti: [], installa: null,
               macos_tahoe: P.macos.recommended };
    }
    return { adatto: false, esito: "non_adatto", strada: "",
             strada_perche: L(lingua, "Su questo computer né macOS 27 Golden Gate (Anatema) né le versioni fino a Tahoe 26 possono partire così com'è.",
                              "On this computer neither macOS 27 Golden Gate (Anatema) nor the versions up to Tahoe 26 can start as it is."),
             driver: {}, rete: {}, audio: {}, processori: {}, disco: null, assistenza: false, chiedi: [], avvisi: [], esperti: [], installa: null };
  }

  function driverEsteso(lingua) {
    const d = P.driver;
    if (!d.name) return {};
    const metalOk = !["no", "never"].includes(d.metal || "never");
    return { ...d,
      scelte: [...(metalOk ? [{ id: "metal", testo: L(lingua, "Driver grafici Intel con Metal, la rete e l'audio", "Intel graphics drivers with Metal, networking and sound"), pronta: P.pronti, licenze: !P.pronti, spazio: "" }] : []),
               { id: "schermo", testo: L(lingua, "Driver grafici Intel, la rete e l'audio, senza Metal", "Intel graphics drivers, networking and sound, without Metal"), pronta: P.pronti, licenze: !P.pronti, spazio: "" },
               { id: "solo", testo: L(lingua, "Solo i driver grafici Intel", "Only the Intel graphics drivers"), pronta: false, licenze: true, spazio: "" }],
      opengl_possibile: !!d.opengl, opengl_spazio: "",
      note: [L(lingua, "Su questo modello sono stati provati solo in un simulatore, mai su un computer vero.", "On this model they were tested only in a simulator, never on a real computer.")],
      licenze_testo: L(lingua, "I driver Intel per questo computer non sono già sulla chiavetta: arrivano dai kit di sviluppo del kernel di macOS 26 e 27 e dalle intestazioni dell'SDK, che la live scarica da Apple. L'SDK di norma si può usare solo su computer Apple. Se hai letto le licenze e le accetti, scrivi AGREE.",
                       "The Intel drivers for this computer are not already on the stick: they come from the macOS 26 and 27 Kernel Debug Kits and the SDK headers, which the live downloads from Apple. The SDK may normally be used on Apple computers only. If you have read the licenses and accept them, type AGREE."),
      hdmi_spente: profilo === "fisso630" ? "BCD" : "" };
  }

  function rete(lingua) {
    const wifi = !["fisso630", "nonadatto", "rx570"].includes(profilo);
    const cavo = profilo !== "portatile";
    const schede = [...(cavo ? [{ name: "enp0s31f6", wifi: false, carrier: online && !viaWifi, ip: online && !viaWifi ? "192.168.1.23" : "", driver: "e1000e" }] : []),
                    ...(wifi ? [{ name: "wlan0", wifi: true, carrier: !!viaWifi, ip: viaWifi ? "192.168.1.24" : "", driver: "iwlwifi" }] : [])];
    return { internet: online ? { ok: true, stage: "ok", message: "", clock_fixed: profilo === "fisso630" ? "2026-12-30 15:42" : "", apple: true }
                              : { ok: false, stage: "nolink", message: L(lingua, "Nessun cavo collegato e nessuna rete Wi-Fi scelta.", "No cable plugged in and no Wi-Fi network chosen."), clock_fixed: "", apple: false },
             schede, wifi: wifi ? "wlan0" : "", bloccato: { soft: false, hard: false }, collegata: viaWifi };
  }
  const RETI = [
    { ssid: "Casa", signal: -48, tacche: 4, freq: 5180, security: "psk" }, { ssid: "Casa-2.4", signal: -55, tacche: 4, freq: 2437, security: "psk" },
    { ssid: "Vicino-5G", signal: -71, tacche: 2, freq: 5500, security: "sae" }, { ssid: "Ospiti", signal: -76, tacche: 1, freq: 2412, security: "open" },
    { ssid: "Ufficio", signal: -83, tacche: 1, freq: 2462, security: "eap" },
  ];

  function destinazioni(lingua) {
    return { chiavette: [
      { part: "/dev/sdc1", disk: "sdc", label: "KINGSTON", fstype: "exfat", model: "Kingston DataTraveler 32GB", size: 31_004_295_168, ok: true, why: "", todo: "", live: false },
      { part: "/dev/sdb1", disk: "sdb", label: "HMLIVE", fstype: "vfat", model: "SanDisk Ultra USB 3.0", size: 536_870_912, ok: true, why: "", todo: "", live: true },
      { part: "", disk: "sdd", label: "", fstype: "", model: "Verbatim Store'n'Go 16GB", size: 16_008_609_792, ok: false,
        why: L(lingua, "ha solo partizioni Linux (ext4)", "it only has Linux partitions (ext4)"),
        todo: L(lingua, "Usa un'altra chiavetta formattata FAT32, exFAT o NTFS.", "Use another stick formatted FAT32, exFAT or NTFS."), live: false }],
      anathema: { pronto: true, testo: "", istruzioni: "" } };
  }
  function strade(lingua) {
    const pi = piano(lingua), m = P.macos, sv = P.stambha;
    const consigliata = pi.strada || "";
    return { consigliata, strade: [
      { id: "anathema", titolo: "macOS 27 Golden Gate (Anatema)", sottotitolo: L(lingua, "su un disco di questo computer", "on a disk of this computer"),
        info: L(lingua, "Usa Anathema, un progetto di ricerca. Alcuni driver sono stati provati solo in un simulatore.", "Uses Anathema, a research project. Some drivers were tested only in a simulator."), esito: consigliata === "anathema" ? "consigliata" : "non_adatta", sperimentale: true,
        perche: consigliata === "anathema" ? pi.strada_perche : L(lingua, "Anathema per ora guida solo la grafica integrata Intel.", "For now Anathema only drives Intel integrated graphics.") },
      { id: "hackmate", titolo: P.macos.recommended, sottotitolo: L(lingua, "con OpenCore, su una chiavetta", "with OpenCore, on a USB stick"), sperimentale: false,
        info: L(lingua, "Si prepara con HackMate una chiavetta OpenCore su misura; poi macOS si installa da lì.", "HackMate prepares a tailored OpenCore stick; then macOS installs from it."),
        esito: m.status === "blocked" ? "non_adatta" : consigliata === "hackmate" ? "consigliata" : "possibile",
        perche: m.status === "blocked" ? L(lingua, "Ci sono ostacoli seri: leggi il rapporto.", "There are serious obstacles: read the report.") : L(lingua, `Per questo computer consiglio ${m.recommended}.`, `For this computer I recommend ${m.recommended}.`) },
      { id: "stambha", titolo: "macOS 27", sottotitolo: L(lingua, "su una chiavetta, altro metodo di avvio", "on a USB stick, another way to start"), sperimentale: true,
        info: L(lingua, "Usa Stambha, che traduce il macOS dei Mac con processore Apple: più lento, non sempre parte.", "Uses Stambha, which translates the Apple-processor Mac macOS: slower, does not always start."), esito: sv === "ok" ? "possibile" : sv === "experimental" ? "sperimentale" : "non_adatta",
        perche: sv === "ok" ? L(lingua, "Requisiti soddisfatti.", "Requirements met.") : sv === "experimental" ? L(lingua, "Si può provare, con una grafica sperimentale.", "It can be tried, with experimental graphics.") : L(lingua, "Questo computer non ha i requisiti.", "This computer does not qualify.") },
      { id: "soloefi", titolo: L(lingua, "Ho già macOS: solo la cartella EFI", "I already have macOS: only the EFI folder"), esito: "possibile", sperimentale: false,
        perche: L(lingua, "Prepara o controlla la cartella EFI di OpenCore.", "Prepares or checks the OpenCore EFI folder.") }] };
  }
  function chiavetteUsb(lingua, strada) {
    const min = strada === "stambha" ? 8e9 : 4e9;
    const voce = (name, model, size, boot, contenuto) => {
      const piccola = size < min;
      return { name, dev: `/dev/${name}`, model, size, boot, contenuto, ok: !piccola,
               why: piccola ? L(lingua, `è troppo piccola: servono almeno ${min / 1e9} GB`, `it is too small: at least ${min / 1e9} GB are needed`) : "",
               avviso: boot ? L(lingua, "Se la scegli, HackMate-Live verrà cancellato dalla chiavetta: continua a funzionare fino allo spegnimento, perché è in memoria.", "If you choose it, HackMate-Live will be erased from the stick: it keeps working until power-off, because it is in memory.") : "" };
    };
    return { live: "ram", spiegazione: L(lingua, "HackMate-Live sta funzionando dalla memoria: la chiavetta da cui hai avviato è libera.", "HackMate-Live is running from memory: the stick you booted from is free."),
             chiavette: [voce("sdc", "Kingston DataTraveler 32GB", 31_004_295_168, false, L(lingua, "exFAT «KINGSTON» 31 GB", "exFAT «KINGSTON» 31 GB")),
                         voce("sdb", "SanDisk Ultra USB 3.0", 30_752_636_928, true, "HackMate-Live"),
                         voce("sdd", "USB Flash 2GB", 2_013_265_920, false, "FAT32 2 GB")] };
  }
  function dopo() {
    return { strada: (strumento && strumento.nome) || "hackmate",
             chiavetta: { found: true, part: "/dev/sdc1", opencore: true, config: true, recovery: true,
                          kexts: ["Lilu.kext", "WhateverGreen.kext", "AppleALC.kext", "IntelMausi.kext", "NVMeFix.kext"], audio: null } };
  }
  let aggiorna = null;
  function dischiMacos27(lingua, conAttesa) {
    return [{ dev: "/dev/sda1", model: "Crucial MX500 250GB", size: 250_059_350_016, usb: false, cpus: "tutti", try: null, tried: null,
              ...(conAttesa ? { attesa: "corretta" } : {}) }];
  }
  function assistenza() {
    if (!assist) return { attiva: false, indirizzo, domanda: null, controllo_completo: false };
    const t = (Date.now() - assist.inizio) / 1000;
    const collegato = t > (veloce ? 2.5 : 6);
    const domanda = collegato && !assist.risposta && t > (veloce ? 9 : 15)
      ? { rid: "r7", tipo: "passo", passo: "vai-computer", testo: "Chi ti assiste chiede di aprire la pagina «Il tuo computer». Va bene?" } : null;
    return { attiva: true, fase: collegato ? "collegato" : "attesa", codice: "4821-7730", chi: collegato ? "Assistente" : "", errore: "", indirizzo,
             messaggi: collegato ? [{ n: 1, testo: "Ciao! Vedo il rapporto: va tutto bene, puoi continuare." }] : [],
             fatti: collegato ? ["Ha letto il rapporto hardware", "Ha guardato l'elenco dei dischi"] : [], domanda, controllo_completo: false };
  }

  // ------------------------------------------------------------------ installazione finta
  function previsti(scelta) {
    const p = [["usb-pacchetti", 1], ["usb-controllo", 1]];
    if (scelta.licenze) p.push(["intel-scarica", 4]);
    if (scelta.modo !== "intero") p.push(["usb-gpt", 1]);
    p.push(["usb-disco", 9], ["usb-caricatore", 1]);
    if (scelta.driver.intel) p.push(["intel-driver", 2]);
    if (scelta.driver.metal) p.push(["metal-pezzi", 2], ["usb-metal", 1]);
    if (scelta.driver.opengl) p.push(["intel-opengl", 2], ["usb-opengl", 1]);
    if (scelta.wifi && (scelta.wifi.nome || scelta.wifi.stessa_della_live)) p.push(["usb-wifi", 1]);
    p.push(["usb-password", 1], ["usb-italiano", 1], ["usb-processori", 1]);
    if (scelta.assistenza) p.push(["usb-assistenza", 1]);
    if (scelta.modo === "intero") p.push(["usb-disco-intero", 1]);
    p.push(["usb-installato", 1]);
    return p;
  }
  function avanzamento() {
    if (!inst) return { done: [], current: "", failed: "", finished: false, running: false, tail: [], previsti: [] };
    const passo = veloce ? 300 : 4000;           // ms per «minuto» finto
    const trascorsi = inst.fatti !== undefined ? inst.fatti : Math.floor((Date.now() - inst.inizio) / passo);
    const done = [];
    let t = 0, current = "";
    for (const [id, min] of inst.passi) {
      if (t + min <= trascorsi) { done.push([id, "OK", min]); t += min; } else { current = id; break; }
    }
    const finished = !current && !inst.fermata;
    return { done, current: inst.fermata ? "" : current, failed: "", finished, running: !finished && !inst.fermata,
             tail: [], previsti: inst.passi, fermata: !!inst.fermata };
  }
  const no = (lingua, it, en, codice = "") => ({ ok: false, codice, errore: L(lingua, it, en) });

  // ------------------------------------------------------------------ terminale finto (Strumenti → Terminale)
  // Una shell finta che capisce pochi comandi (uname, lsblk, ls, cd, pwd, echo, clear, exit), con i colori di bash:
  // basta per vedere la finestra e per le prove; nella live c'è la shell vera (hmlterminale.py).
  const terminali = {};
  let nTerm = 0;
  const T_ROSSO = "\x1b[1;31m", T_BLU = "\x1b[1;34m", T_VERDE = "\x1b[32m", T_CIANO = "\x1b[36m", T_FINE = "\x1b[0m";
  const disco = { aperto: false, scrittura: false };
  const macosC = qs.get("macos") !== "0";
  function tPrompt(x) { return `${T_ROSSO}root@hackmate-live${T_FINE}:${T_BLU}${x.cwd === "/root" ? "~" : x.cwd}${T_FINE}# `; }
  function tUscita(x, s) { x.uscita += s; const w = x.attesa; x.attesa = null; if (w) w(); }
  const LSBLK = (cosa) => [
    "NAME        MAJ:MIN RM   SIZE RO TYPE MOUNTPOINTS",
    "sr0          11:0    1 663,2M  0 rom  /media/cdrom",
    "nvme0n1     259:0    0   128G  0 disk ",
    ...(macosC ? ["├─nvme0n1p1 259:1    0   300M  0 part ", `└─nvme0n1p2 259:2    0 127,7G  0 part ${cosa || ""}`] : []),
    "sda           8:0    0    64G  0 disk ",
    "├─sda1        8:1    0   100M  0 part ",
    "├─sda2        8:2    0    16M  0 part ",
    "└─sda3        8:3    0  63,9G  0 part "];
  function tComando(x, riga) {
    const [cmd, ...arg] = riga.trim().split(/\s+/);
    const out = [];
    if (!cmd) { /* niente */ }
    else if (cmd === "uname") out.push(arg.includes("-a") ? "Linux hackmate-live 6.18.4-0-lts #1-Alpine SMP PREEMPT_DYNAMIC 2026-12-20 x86_64 Linux" : "Linux");
    else if (cmd === "lsblk") out.push(...LSBLK(disco.aperto ? "/mnt/macos/nvme0n1p2/Sistema" : ""));
    else if (cmd === "pwd") out.push(x.cwd);
    else if (cmd === "echo") out.push(arg.join(" "));
    else if (cmd === "whoami") out.push("root");
    else if (cmd === "clear") { tUscita(x, "\x1b[H\x1b[2J\x1b[3J"); }
    else if (cmd === "cd") x.cwd = arg[0] && arg[0] !== "~" ? (arg[0].startsWith("/") ? arg[0] : `${x.cwd}/${arg[0]}`).replace(/\/+$/, "") || "/" : "/root";
    else if (cmd === "ls") {
      const c = x.cwd;
      const voci = c === "/mnt/macos/nvme0n1p2" ? [[T_BLU, "Dati"], [T_BLU, "Sistema"]]
        : c.endsWith("/Sistema") ? [[T_BLU, "Applications"], [T_BLU, "Library"], [T_BLU, "System"], [T_BLU, "Users"], [T_BLU, "bin"], [T_BLU, "private"], [T_BLU, "usr"]]
        : c.endsWith("/Dati") ? [[T_BLU, "Library"], [T_BLU, "Users"], [T_BLU, "private"]]
        : c === "/root" ? [[T_VERDE, "prova.sh"], ["", "note.txt"], [T_CIANO, "live"]]
        : [[T_BLU, "bin"], [T_BLU, "etc"], [T_BLU, "mnt"], [T_BLU, "root"], [T_BLU, "usr"]];
      out.push(voci.map(([col, n]) => (col ? `${col}${n}${T_FINE}` : n)).join("  "));
    } else if (cmd === "exit") { tUscita(x, "logout\r\n"); x.chiuso = true; x.codice = 0; return; }
    else out.push(`bash: ${cmd}: command not found`);
    if (out.length) tUscita(x, out.join("\r\n") + "\r\n");
  }
  function tScrivi(x, dati) {
    for (const ch of dati) {
      if (ch === "\r") { tUscita(x, "\r\n"); tComando(x, x.riga); x.riga = ""; if (!x.chiuso) tUscita(x, tPrompt(x)); }
      else if (ch === "\x7f") { if (x.riga) { x.riga = x.riga.slice(0, -1); tUscita(x, "\b \b"); } }
      else if (ch === "\x03") { x.riga = ""; tUscita(x, "^C\r\n" + tPrompt(x)); }
      else if (ch === "\x0c") tUscita(x, "\x1b[H\x1b[2J" + tPrompt(x) + x.riga);
      else if (ch >= " " && ch !== "\x1b") { x.riga += ch; tUscita(x, ch); }
    }
  }
  function tMacos(lingua, c) {
    const x = terminali[c.id];
    if (!macosC) {
      const r = { ok: false, trovato: false, volumi: [], cartella: "", problemi: [], messaggio: L(lingua, "Nessun macOS trovato sui dischi (nessuna partizione APFS o HFS+).", "No macOS found on the disks (no APFS or HFS+ partition).") };
      if (x) { tUscita(x, " cat /run/hml/macos-disco.txt\r\n" + r.messaggio + "\r\n" + tPrompt(x)); }
      return r;
    }
    disco.aperto = true;
    const volumi = [
      { dev: "/dev/nvme0n1p2", fs: "apfs", indice: 0, tipo: "sistema", versione: "macOS 27.3", dove: "/mnt/macos/nvme0n1p2/Sistema", utenti: [] },
      { dev: "/dev/nvme0n1p2", fs: "apfs", indice: 1, tipo: "dati", versione: "", dove: "/mnt/macos/nvme0n1p2/Dati", utenti: ["anathema"] }];
    const r = { ok: true, trovato: true, volumi, cartella: "/mnt/macos/nvme0n1p2", problemi: [],
                messaggio: L(lingua, "Disco di macOS aperto in sola lettura in /mnt/macos/nvme0n1p2.", "macOS disk opened read-only in /mnt/macos/nvme0n1p2.") };
    if (x) {
      x.cwd = r.cartella;
      tUscita(x, ` cd -- '${r.cartella}' && cat /run/hml/macos-disco.txt && ls\r\n` + [r.messaggio,
        `  ${L(lingua, "Sistema", "System").padEnd(16)} /mnt/macos/nvme0n1p2/Sistema   (macOS 27.3)`,
        `  ${L(lingua, "Dati", "Data").padEnd(16)} /mnt/macos/nvme0n1p2/Dati`,
        `  ${L(lingua, "Utenti", "Users").padEnd(16)} /mnt/macos/nvme0n1p2/Dati/Users: anathema`,
        L(lingua, "Sola lettura. I programmi di macOS non si eseguono da Linux: qui si leggono (e, se permesso, si cambiano) solo file.",
          "Read-only. macOS programs cannot run from Linux: here you can only read (and, if allowed, change) files."),
        `${T_BLU}Dati${T_FINE}  ${T_BLU}Sistema${T_FINE}`].join("\r\n") + "\r\n" + tPrompt(x));
    }
    return r;
  }
  async function tLeggi(args) {
    const x = terminali[args.get("id")];
    if (!x) throw new Error("/api/terminale/leggi: HTTP 404");
    if (!x.uscita && !x.chiuso) await new Promise((ok) => { x.attesa = ok; setTimeout(ok, veloce ? 400 : 2000); });
    const da = Number(args.get("da")) || 0;
    const byte = new TextEncoder().encode(x.uscita);
    x.uscita = "";
    let bin = ""; byte.forEach((b) => { bin += String.fromCharCode(b); });
    return { da, fino: da + byte.length, dati: btoa(bin), perso: false, chiuso: !!x.chiuso, codice: x.codice ?? null };
  }

  async function api(percorso, corpo) {
    await new Promise((r) => setTimeout(r, veloce ? 10 : 120));
    const [via, q] = percorso.split("?");
    const args = new URLSearchParams(q || "");
    const lingua = args.get("lingua") === "en" ? "en" : "it";
    const c = corpo || {};
    switch (via) {
      case "/api/inizio": {
        const finito = strumento && Date.now() - strumento.inizio > (veloce ? 2500 : 5000);
        return { lingua, lingue: [["it", "Italiano"], ["en", "English"]], lingua_scelta: qs.has("lingua"),
                 tastiera: "it", tastiere: [["it", L(lingua, "Italiana", "Italian")], ["us", L(lingua, "Americana (US)", "American (US)")], ["uk", L(lingua, "Inglese (UK)", "British (UK)")], ["de", L(lingua, "Tedesca", "German")], ["fr", L(lingua, "Francese", "French")]],
                 modo: "", strada: strumento ? strumento.nome : "", prova: true, versione: "HackMate-Live 1.14",
                 dopo_strumento: finito ? strumento.nome : "", batteria: P.batteria ? { laptop: true, ac: false, percent: P.batteria } : { laptop: false, ac: null, percent: null } };
      }
      case "/api/lingua": return { ok: true, lingua: c.lingua };
      case "/api/tastiera": return { ok: true, tastiera: c.codice };
      case "/api/modo": return { ok: true, modo: c.modo };
      case "/api/stato":
        return { fase: inst ? (avanzamento().finished ? "finito" : "installazione") : pronto27 ? "pronto" : "costruzione", pronto: pronto27, dove: "chiavetta",
                 versione: "macOS 27.3 · Anathema 0.1.2", spazio_minimo: 36_507_222_016, avanzamento: avanzamento() };
      case "/api/hardware": return hardware(lingua);
      case "/api/dischi": return P.dischi(lingua);
      case "/api/driver": return driverEsteso(lingua);
      case "/api/piano": return piano(lingua);
      case "/api/controlli": return controlli(lingua);
      case "/api/impostazioni":
        if (corpo) {
          const imp0 = impostazioni(lingua);
          for (const [k, val] of Object.entries(c.valori || {})) {
            const voce = imp0.impostazioni.find((x) => x.id === k);
            if (!voce || typeof val !== "boolean") return no(lingua, "Interruttore sconosciuto.", "Unknown switch.", "interruttore");
            if (!voce.modificabile && val !== voce.acceso) return no(lingua, "Questo non si può cambiare.", "This cannot be changed.", "non_modificabile");
            valori[k] = val;
          }
          return { ok: true, ...impostazioni(lingua) };
        }
        return impostazioni(lingua);
      case "/api/pezzi": return pezzi(lingua);
      case "/api/controlli/rifai": return { ok: true };
      case "/api/accesso": return { utente: "anathema", password_proposta: "Hackmate2026!", minimo: 8, massimo: 64, tastiera_italiana: lingua === "it",
                                    utente_modificabile: false,      // come il servizio: l'utente è quello della copia
                                    avviso: L(lingua, "Quella proposta è scritta in un progetto pubblico: la conoscono tutti.", "The suggested one is written in a public project: everybody knows it.") };
      case "/api/accesso/controlla": {
        const pw = c.password || "";
        if (pw.length < 8 || pw.length > 64) return { ok: false, errore: L(lingua, "Servono da 8 a 64 caratteri.", "It must be 8 to 64 characters long."), tasti_spostati: "", avviso: "" };
        return { ok: true, errore: "", tasti_spostati: "", avviso: "" };
      }
      case "/api/utente": {
        const a = (inst && inst.scelta) || {};
        return { utente: (a.accesso && a.accesso.utente) || "anathema", password: a.password || "Hackmate2026!", quale: a.password && a.password !== "Hackmate2026!" ? "scelta" : "base" };
      }
      case "/api/driver/prepara":
        if (c.usa_impostazioni && !(impostazioni(lingua).chiedi || []).includes("licenze")) return { ok: true };
        if (c.licenze !== "AGREE") return { ok: false, codice: "licenze", errore: L(lingua, "Servono le licenze.", "The licenses are needed."), domanda: "" };
        inst = { inizio: Date.now(), passi: [["intel-scarica", 4], ["intel-driver", 2]], scelta: { driver: {} } };
        return { ok: true };
      case "/api/installa":
        if (!c.disco) return no(lingua, "Disco mancante.", "Disk missing.");
        inst = { inizio: Date.now(), passi: previsti(c), scelta: c };
        return { ok: true };
      case "/api/avanzamento": return avanzamento();
      case "/api/annulla": if (inst) inst.fermata = true; return { ok: true };
      case "/api/rete": return rete(lingua);
      case "/api/wifi/reti": return RETI;
      case "/api/wifi/collega": {
        const net = RETI.find((n) => n.ssid === c.ssid);
        if (!net) return no(lingua, "Rete non trovata.", "Network not found.");
        if (net.security === "eap") return no(lingua, "Le reti aziendali (WPA2-Enterprise) non sono supportate.", "Enterprise networks (WPA2-Enterprise) are not supported.");
        if (!["open", "owe"].includes(net.security) && (c.password || "").length < 8) return no(lingua, "Password sbagliata: la rete non mi ha accettato.", "Wrong password: the network did not accept me.");
        online = true; viaWifi = net.ssid;
        return { ok: true, messaggio: L(lingua, `Collegato a «${net.ssid}».`, `Connected to «${net.ssid}».`) };
      }
      case "/api/rapporto/destinazioni": return destinazioni(lingua);
      case "/api/rapporto/salva": {
        const ch = destinazioni(lingua).chiavette.find((x) => x.part === c.part && x.ok);
        if (!ch) return no(lingua, "Scegli una chiavetta.", "Pick a stick.");
        const cartella = c.cosa === "anathema" ? "Anathema-Rapporto" : "HackMate-Live-Rapporto";
        return { ok: true, messaggio: L(lingua, `Salvato su «${ch.label || ch.model}», cartella «${cartella}». Puoi togliere la chiavetta.`,
                                        `Saved on «${ch.label || ch.model}», folder «${cartella}». You can unplug the stick.`) };
      }
      case "/api/strade": return strade(lingua);
      case "/api/strada": {
        const st = strade(lingua).strade.find((x) => x.id === c.strada);
        if (st && st.esito === "non_adatta" && !c.anche_se_non_adatta) {
          return { ok: false, codice: "conferma", errore: L(lingua, "Questo computer non ha i requisiti", "This computer does not qualify"),
                   domanda: L(lingua, "Qui non si avvierebbe: i motivi sono nel rapporto. Ha senso continuare solo se userai il risultato su un altro PC che ha i requisiti.",
                              "It would not start here: the reasons are in the report. Going on only makes sense if you will use the result on another PC that qualifies.") };
        }
        return { ok: true };
      }
      case "/api/chiavette": return chiavetteUsb(lingua, args.get("strada"));
      case "/api/chiavetta": {
        const ch = chiavetteUsb(lingua, "hackmate").chiavette.find((x) => x.dev === c.dev);
        if (!ch || !ch.ok) return no(lingua, "Questa chiavetta non si può usare.", "This stick cannot be used.");
        if (!c.conferma) return { ok: false, codice: "conferma", errore: L(lingua, "Usare questa chiavetta?", "Use this stick?"),
                                  domanda: L(lingua, `${ch.model} (${ch.dev}): tutto quello che contiene verrà cancellato quando darai la conferma finale dentro HackMate.`,
                                             `${ch.model} (${ch.dev}): everything on it will be erased when you give the final confirmation inside HackMate.`) };
        return { ok: true, altri_usb: [] };
      }
      case "/api/esci":
        if (["hackmate", "stambha"].includes(c.verso)) strumento = { inizio: Date.now(), nome: c.verso };
        return { ok: true };
      case "/api/dopo": return dopo();
      case "/api/processori/dischi": return { dischi: dischiMacos27(lingua, false), danneggiati: [] };
      case "/api/pause/dischi": return dischiMacos27(lingua, true);
      case "/api/aggiorna/dischi": return [{ ...dischiMacos27(lingua, false)[0], installato: "1.12", stato: "normale", volume: "" }];
      case "/api/aggiorna": {
        if (!corpo) return aggiorna && Date.now() < aggiorna.fine ? { corso: true, testo: "", fine: null } : { corso: false, testo: "", fine: aggiorna ? aggiorna.esito : null };
        if (c.azione !== "guarda" && !c.conferma) return { ok: false, codice: "conferma", errore: "", domanda: "" };
        aggiorna = { fine: Date.now() + (veloce ? 300 : 2500), esito: c.azione === "guarda"
          ? { ok: true, testo: L(lingua, "Adesso: HackMate-Live 1.12 (Anathema d7a1104)\nDopo: HackMate-Live 1.15 (Anathema 070cf06)\n\nI tuoi file, i programmi, le scelte e il Wi-Fi restano.", "Now: HackMate-Live 1.12 (Anathema d7a1104)\nAfter: HackMate-Live 1.15 (Anathema 070cf06)\n\nYour files, programs, choices and Wi-Fi stay."),
              scelte: [{ k: "prova", testo: L(lingua, "Aggiorna, con una partenza di prova", "Update, with one test start") }] }
          : { ok: true, testo: L(lingua, "Pronto per la prova. Riavvia dalla chiavetta e nel suo menu scegli «Prova macOS 27 aggiornato».", "Ready for the test. Restart from the stick and in its menu choose “Test the updated macOS 27”."), scelte: [] } };
        return { ok: true };
      }
      case "/api/processori":
        return { ok: true, messaggio: L(lingua, "Fatto: alla prossima accensione macOS 27 Golden Gate (Anatema) parte con un processore. Ora riavvia e togli la chiavetta.", "Done: at the next start macOS 27 Golden Gate (Anatema) boots with one processor. Now restart and unplug the stick.") };
      case "/api/pause":
        if (!c.conferma) return { ok: false, codice: "conferma", errore: "", domanda: "" };
        return { ok: true, messaggio: L(lingua, "Fatto. Ora riavvia e togli la chiavetta.", "Done. Now restart and unplug the stick.") };
      case "/api/soloefi":
        return [{ part: "/dev/nvme0n1p1", usb: false, esp: true, fstype: "vfat", size: 104_857_600, label: "EFI",
                  descrizione: L(lingua, "Disco interno Samsung SSD 970 EVO Plus 500GB, partizione EFI", "Internal disk Samsung SSD 970 EVO Plus 500GB, EFI partition") },
                { part: "/dev/sdc1", usb: true, esp: false, fstype: "vfat", size: 31_004_295_168, label: "KINGSTON",
                  descrizione: L(lingua, "Chiavetta Kingston DataTraveler 32GB", "Kingston DataTraveler 32GB stick") }];
      case "/api/soloefi/controlla":
        return { ok: true, error: "", part: c.part, efi: "/EFI/OC", opencore: true, kexts: ["Lilu.kext", "WhateverGreen.kext", "AppleALC.kext", "VirtualSMC.kext", "IntelMausi.kext"],
                 kext_check: {}, doctor: { problemi: [L(lingua, "SecureBootModel è «Default»: con una scheda Wi-Fi non Apple meglio «Disabled».", "SecureBootModel is «Default»: with a non-Apple Wi-Fi card «Disabled» is better.")] },
                 model: "iMac19,1", other: [] };
      case "/api/assistenza":
        if (!corpo) return assistenza();
        if (c.azione === "avvia") {
          if (c.indirizzo) indirizzo = c.indirizzo;
          if (!/^https:\/\//.test(indirizzo)) return no(lingua, "L'indirizzo non è valido: serve https://...", "The address is not valid: https://... is needed");
          assist = { inizio: Date.now() };
        }
        if (c.azione === "ferma") assist = null;
        if (c.azione === "indirizzo") indirizzo = c.indirizzo;
        return { ok: true };
      case "/api/assistenza/rispondi":
        if (assist) assist.risposta = c.si ? "si" : "no";
        return { ok: true, vai: c.si ? "vai-computer" : "" };
      case "/api/assistenza/copia":
        return { ok: true, messaggio: L(lingua, "HackMate Assistenza è sulla chiavetta. Da macOS 27 Golden Gate (Anatema) trascinalo in Applicazioni.", "HackMate Assistance is on the stick. From macOS 27 Golden Gate (Anatema) drag it into Applications.") };
      case "/api/riavvia": return { ok: true };
      case "/api/terminale/apri": {
        if (Object.values(terminali).filter((x) => !x.chiuso).length >= 4) return no(lingua, "Al massimo 4 terminali insieme.", "At most 4 terminals at once.", "troppi");
        const id = "finto" + (++nTerm);
        terminali[id] = { id, cwd: "/root", riga: "", uscita: "", chiuso: false };
        tUscita(terminali[id], tPrompt(terminali[id]));
        return { ok: true, id, righe: c.righe, colonne: c.colonne };
      }
      case "/api/terminale/leggi": return tLeggi(args);
      case "/api/terminale/scrivi": if (terminali[c.id]) tScrivi(terminali[c.id], c.dati || ""); return { ok: true };
      case "/api/terminale/misura": return { ok: true };
      case "/api/terminale/chiudi": if (terminali[c.id]) { terminali[c.id].chiuso = true; delete terminali[c.id]; } return { ok: true, chiuso: true };
      case "/api/macos": return { aperto: disco.aperto, scrittura: disco.scrittura, volumi: [], prova: true };
      case "/api/macos/apri": return tMacos(lingua, c);
      case "/api/macos/scrittura": {
        const x = terminali[c.id];
        const r = c.conferma !== "SCRIVI" ? no(lingua, "Per permettere la scrittura serve la conferma.", "Confirmation is needed to allow writing.")
          : { ok: false, messaggio: L(lingua, "Modalità di prova: il disco di macOS resta in sola lettura.", "Test mode: the macOS disk stays read-only.") };
        if (x) tUscita(x, " cat /run/hml/macos-disco.txt\r\n" + (r.messaggio || r.errore) + "\r\n" + tPrompt(x));
        return r;
      }
      case "/api/macos/chiudi": {
        disco.aperto = false; disco.scrittura = false;
        const x = terminali[c.id];
        if (x) { x.cwd = "/root"; tUscita(x, " cd /root\r\n" + tPrompt(x)); }
        return { ok: true, messaggio: L(lingua, "Disco di macOS chiuso.", "macOS disk closed.") };
      }
      default:
        throw new Error("percorso sconosciuto: " + via);
    }
  }

  // per le immagini dello schermo: fissa quanti «minuti» sono passati
  function imposta(minuti) { if (inst) inst.fatti = minuti; }
  return { api, imposta, profilo };
})();
