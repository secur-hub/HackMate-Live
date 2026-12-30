/* Dati finti per sviluppare e fare le immagini dello schermo senza il servizio vero: si usano con «?finto=1».
   Stessa forma delle risposte del servizio (API.md). Il computer è inventato: un PC fisso con una HD 530, un SSD NVMe
   con Windows e spazio libero, un SSD SATA vuoto e la chiavetta della live (non disponibile). */
"use strict";

const FINTO = (() => {
  const GB = 1e9, MiB = 2 ** 20, S = 512;
  const L = (lingua, it, en) => (lingua === "en" ? en : it);
  const veloce = /[?&]veloce=1/.test(location.search);
  let inst = null;          // installazione finta in corso: {inizio, passi, scelta, fermata}

  // spazio e partizioni dell'SSD con Windows (settori da 512 byte): EFI, MSR, Windows, ripristino, poi ~199 GB liberi
  const NV = 500_107_862_016, nvSett = NV / S;
  const parti = [
    { n: 1, inizio: 2048, fine: 2048 + 100 * MiB / S - 1, what: "FAT32 (EFI)", label: "", fs: "vfat", efi: true },
    { n: 2, inizio: 206848, fine: 206848 + 16 * MiB / S - 1, what: "Microsoft (MSR)", label: "", fs: "" },
    { n: 3, inizio: 239616, fine: 239616 + Math.round(299.4 * GB / S) - 1, what: "NTFS (Windows)", label: "Windows", fs: "ntfs" },
  ];
  const fineWin = parti[2].fine;
  parti.push({ n: 4, inizio: fineWin + 1, fine: fineWin + 1 + 650 * MiB / S - 1, what: "NTFS (ripristino)", label: "", fs: "ntfs" });
  const liberoInizio = parti[3].fine + 1, liberoFine = nvSett - 34;
  const NEED = 8_861_686 * 4096 + 2 * MiB;

  function dischi(lingua) {
    const nvme = {
      dev: "/dev/nvme0n1", name: "nvme0n1", model: "Samsung SSD 970 EVO Plus 500GB", size: NV, usb: false, kind: "nvme",
      contents: ["FAT32 105 MB (Windows)", "Microsoft (MSR) 17 MB", "NTFS Windows 299 GB", L(lingua, "NTFS 682 MB (ripristino)", "NTFS 682 MB (recovery)")],
      windows: true, macos: false, empty: false, boots: ["Windows"], unknown: false, open: [], ok: true, why: "",
      places: {
        gpt: true, why: "", table: "finto-7f3a", sector: S, total: nvSett,
        esp: { n: 1, dev: "/dev/nvme0n1p1", free: 71 * MiB },
        esp_why: L(lingua, "il caricatore di Anathema va nella partizione EFI che c'è già (/dev/nvme0n1p1), in una cartella sua (\\anathema\\)",
                   "Anathema's loader goes into the existing EFI partition (/dev/nvme0n1p1), in its own folder (\\anathema\\)"),
        free: [{ start: liberoInizio, end: liberoFine, size: (liberoFine - liberoInizio + 1) * S, ok: true, why: "" }],
        parts: parti.map((p) => {
          const size = (p.fine - p.inizio + 1) * S;
          let why = "";
          if (p.efi) why = L(lingua, "è la partizione di avvio (EFI): serve agli altri sistemi", "it is the boot (EFI) partition: other systems need it");
          else if (size < NEED) why = L(lingua, "troppo piccola (servono 36,3 GB)", "too small (36.3 GB needed)");
          return { n: p.n, dev: `/dev/nvme0n1p${p.n}`, size, what: L(lingua, p.what, p.what.replace("ripristino", "recovery")),
                   label: p.label, ok: !why, why, start: p.inizio, end: p.fine };
        }),
        need_free: NEED, need_part: NEED,
        keep: ["/dev/nvme0n1p1 FAT32 (EFI)", "/dev/nvme0n1p2 Microsoft (MSR)", "/dev/nvme0n1p3 NTFS «Windows»",
               L(lingua, "/dev/nvme0n1p4 NTFS (ripristino)", "/dev/nvme0n1p4 NTFS (recovery)")],
        bitlocker: false, raid: false,
      },
    };
    const sata = {
      dev: "/dev/sda", name: "sda", model: "Crucial MX500 250GB", size: 250_059_350_016, usb: false, kind: "sata",
      contents: [], windows: false, macos: false, empty: true, boots: [], unknown: false, open: [], ok: true, why: "",
      places: { gpt: false, why: L(lingua, "il disco è vuoto: macOS 27 prende tutto il disco", "the disk is empty: macOS 27 takes the whole disk"),
                table: "", sector: S, total: 250_059_350_016 / S, esp: null, esp_why: "", free: [], parts: [], need_free: NEED,
                need_part: NEED, keep: [], bitlocker: false, raid: false },
    };
    const live = {
      dev: "/dev/sdb", name: "sdb", model: "SanDisk Ultra USB 3.0", size: 30_752_636_928, usb: true, kind: "usb",
      contents: ["FAT32 HMLIVE 512 MB", "ext4 hackmate 29,6 GB"], windows: false, macos: false, empty: false, boots: ["HackMate-Live"],
      unknown: false, open: ["/run/live/medium"], ok: false,
      why: L(lingua, "è la chiavetta di HackMate-Live, da cui è partito il computer", "it is the HackMate-Live stick the computer started from"),
      places: null,
    };
    return [nvme, sata, live];
  }

  const hardware = (lingua) => ({
    tipo: "desktop",
    modello: L(lingua, "PC fisso · scheda madre Intel H170", "Desktop PC · Intel H170 motherboard"),
    processore: L(lingua, "Intel Core i5-6500 · 4 core · 3,2 GHz", "Intel Core i5-6500 · 4 cores · 3.2 GHz"),
    memoria: "16 GB DDR4",
    grafica: "Intel HD Graphics 530",
    righe: [
      [L(lingua, "Modello", "Model"), L(lingua, "PC fisso (scheda madre H170)", "Desktop PC (H170 motherboard)")],
      [L(lingua, "Processore", "Processor"), "Intel Core i5-6500 (Skylake), 4 core, 4 thread, AVX2"],
      [L(lingua, "Scheda grafica", "Graphics"), "Intel HD Graphics 530 [8086:1912]"],
      ["Audio", "Realtek ALC887 (HDA)"],
      [L(lingua, "Rete cablata", "Wired network"), "Intel Ethernet I219-V [8086:15b8]"],
      ["Wi-Fi", "Intel Wireless-AC 8265 [8086:24fd]"],
      [L(lingua, "Memoria", "Memory"), "16 GB DDR4-2133"],
      ["Firmware", "UEFI, Secure Boot " + L(lingua, "spento", "off")],
    ],
  });

  const driver = () => ({
    name: "Intel HD Graphics 530", model: "skl", platform: "59120000", metal: "desktop", simulated: true,
    network: "wifi", network_id: "8086:15b8", network_name: "Intel I219-V",
    wifi: "8086:24fd", wifi_name: "Intel Wireless-AC 8265", wifi_driver: "itlwm",
    audio: "ioaudiohda", audio_codec: "Realtek ALC887", laptop: false, needs_mb: 0, opengl: true,
    cpu: { sockets: 1, cores: 4, threads: 4, default: "tutti", try: true, why: "" },
  });

  function previsti(scelta) {
    const p = [["usb-pacchetti", 1], ["usb-controllo", 1]];
    if (scelta.modo !== "intero") p.push(["usb-gpt", 1]);
    p.push(["usb-disco", 9], ["usb-caricatore", 1]);
    if (scelta.driver.intel) p.push(["intel-driver", 2]);
    if (scelta.driver.metal) p.push(["metal-pezzi", 2], ["usb-metal", 1]);
    if (scelta.driver.opengl) p.push(["intel-opengl", 2], ["usb-opengl", 1]);
    if (scelta.wifi && scelta.wifi.nome) p.push(["usb-wifi", 1]);
    p.push(["usb-password", 1], ["usb-italiano", 1], ["usb-processori", 1]);
    if (scelta.modo === "intero") p.push(["usb-disco-intero", 1]);
    p.push(["usb-installato", 1]);
    return p;
  }

  function avanzamento() {
    if (!inst) return { done: [], current: "", failed: "", finished: false, running: false, tail: [], previsti: [] };
    const passo = veloce ? 400 : 4000;           // ms per «minuto» finto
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

  async function api(percorso, corpo) {
    await new Promise((r) => setTimeout(r, veloce ? 10 : 120));
    const [via, q] = percorso.split("?");
    const lingua = /lingua=en/.test(q || "") ? "en" : "it";
    switch (via) {
      case "/api/stato":
        return { fase: inst ? (avanzamento().finished ? "finito" : "installazione") : "pronto", pronto: true,
                 dove: "chiavetta", versione: "macOS 27.3 · Anathema 0.1.2", spazio_minimo: 36_507_222_016,
                 avanzamento: avanzamento() };
      case "/api/hardware": return hardware(lingua);
      case "/api/dischi": return dischi(lingua);
      case "/api/driver": return driver();
      case "/api/utente": return { utente: "anathema", password: "Hackmate2026!", quale: "base" };
      case "/api/installa":
        if (!corpo || !corpo.disco) return { ok: false, errore: "disco mancante" };
        inst = { inizio: Date.now(), passi: previsti(corpo), scelta: corpo };
        return { ok: true };
      case "/api/avanzamento": return avanzamento();
      case "/api/annulla":
        if (inst) inst.fermata = true;
        return { ok: true };
      default:
        throw new Error("percorso sconosciuto: " + via);
    }
  }

  // per le immagini dello schermo: fissa quanti «minuti» sono passati
  function imposta(minuti) { if (inst) inst.fatti = minuti; }
  return { api, imposta };
})();
