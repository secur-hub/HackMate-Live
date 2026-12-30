#!/usr/bin/env node
/* Fa i giri dell'installatore grafico con i dati finti (?finto=1) e ne salva le immagini dello schermo.
     node schermate.js CARTELLA [--piccole]   immagini di tutte le pagine principali (deviceScaleFactor 2), chiaro e
                                              scuro, una parte in inglese e a 1024x768; con --piccole le salva a
                                              grandezza naturale (1x), più leggere, per il repository
     node schermate.js … --giro=NOME          solo un giro (automatica, licenze, portatile, esperti, tahoe, servizi, efi, semplice)
     node schermate.js --prova                solo i giri, senza immagini, avanti e indietro in tutti i percorsi: esce
                                              con 1 se la console ha errori o un giro non arriva dove deve
   Serve Playwright (require('playwright')) con Chromium. Nessun accesso a Internet: la pagina è servita da qui.
   I profili dei computer finti sono in web/finto.js. */
"use strict";

const http = require("http");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const WEB = path.join(__dirname, "web");
const TIPI = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
               ".woff2": "font/woff2", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8" };

function servi() {
  const srv = http.createServer((req, res) => {
    const via = decodeURIComponent(new URL(req.url, "http://x").pathname);
    const file = path.normalize(path.join(WEB, via === "/" ? "index.html" : via));
    if (!file.startsWith(WEB) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "Content-Type": TIPI[path.extname(file)] || "application/octet-stream" });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((ok) => srv.listen(0, "127.0.0.1", () => ok(srv)));
}

// ------------------------------------------------------------------ i giri: [azione, argomenti…]
//   ["vista", id]  aspetta la pagina   ["foto", nome]  immagine   ["tasto", k]   ["clic", sel]   ["scrivi", sel, testo]
//   ["js", codice]   ["attesa", ms]   ["indietro-fino", id]  Esc finché si arriva a quella pagina
//   ["c'è", sel] / ["manca", sel] / ["testo", frase]  controlli: se non tornano, è un errore del giro
//   ["batti", testo]  tasti uno dopo l'altro (nel terminale)   ["nel-terminale", frase]  controllo sul testo del terminale attivo
const GIRI = {
  automatica: { profilo: "nuc8", passi: [
    ["vista", "lingua"], ["clic", '[data-lingua-pag="__LINGUA__"]'], ["foto", "01-lingua"], ["tasto", "Enter"],
    ["vista", "home"], ["c'è", '[data-azione="semplice"]'], ["foto", "02-home-scelta"], ["tasto", "Enter"],
    ["vista", "analisi"], ["attesa", 300], ["foto", "03-auto-computer"], ["tasto", "Enter"],
    // chiavetta completa, grafica Intel con driver: macOS 27 per primo (già scelto), HackMate come alternativa
    ["vista", "sistema"], ["attesa", 200], ["c'è", '[data-strada="anathema"][aria-checked="true"]'], ["c'è", '[data-strada="tahoe"]'],
    ["foto", "04-auto-sistema"], ["tasto", "Enter"],
    ["vista", "disco"], ["attesa", 200], ["foto", "05-auto-disco"], ["tasto", "Enter"],
    ["vista", "accesso"], ["foto", "06-auto-utente-password"], ["tasto", "Enter"],
    ["vista", "impostazioni"], ["attesa", 300], ["foto", "07-auto-impostazioni"],
    ["clic", '[data-info="metal"]'], ["js", "document.querySelector('[data-info=metal]').scrollIntoView({block: 'center'})"], ["foto", "08-auto-impostazioni-informazioni"],
    ["scrivi", "#conferma", "sda"], ["foto", "09-auto-impostazioni-conferma"], ["tasto", "Enter"],
    ["vista", "installazione"], ["js", "FINTO.imposta(9)"], ["attesa", 1400], ["foto", "10-installazione"],
    ["js", "FINTO.imposta(1000)"], ["vista", "fine"], ["attesa", 300], ["foto", "11-fine"],
    ["tasto", "Escape"], ["vista", "fine"],
  ] },
  licenze: { profilo: "fisso630", passi: [
    ["vista", "home"], ["tasto", "Enter"], ["vista", "analisi"], ["attesa", 300], ["foto", "12-auto-computer-uhd630"], ["tasto", "Enter"],
    ["vista", "sistema"], ["tasto", "Enter"], ["vista", "disco"], ["tasto", "Enter"], ["vista", "accesso"], ["tasto", "Enter"],
    ["vista", "impostazioni"], ["attesa", 300], ["clic", '[data-azione="licenze-ok"]'], ["clic", '[data-info="licenze"]'],
    ["js", "document.querySelector('[data-info=licenze]').scrollIntoView({block: 'center'})"], ["foto", "13-auto-impostazioni-licenze"],
    ["scrivi", "#conferma", "nvme0n1"], ["tasto", "Enter"], ["vista", "installazione"], ["attesa", 500], ["foto", "13b-auto-driver-licenze"],
  ] },
  portatile: { profilo: "portatile", query: "&rete=no", passi: [
    ["vista", "home"], ["clic", '[data-servizio="rete"]'], ["vista", "rete"], ["attesa", 400], ["foto", "14-rete-wifi"],
    ["clic", '[data-rete="0"]'], ["scrivi", "#dlg-campo", "una-password-lunga"], ["tasto", "Enter"], ["attesa", 400], ["foto", "15-rete-collegata"],
    ["tasto", "Escape"], ["vista", "home"], ["tasto", "Enter"], ["vista", "analisi"], ["attesa", 300], ["foto", "16-auto-computer-portatile"],
    ["tasto", "Enter"], ["vista", "sistema"], ["tasto", "Enter"], ["vista", "disco"], ["tasto", "Enter"], ["vista", "accesso"], ["tasto", "Enter"],
    ["vista", "impostazioni"], ["attesa", 300], ["js", "document.querySelector('[data-opzione=wifiStessa]').scrollIntoView({block: 'center'})"], ["foto", "17-auto-impostazioni-portatile"],
    ["indietro-fino", "home"],
  ] },
  esperti: { profilo: "fisso530", passi: [
    ["vista", "home"], ["clic", '[data-percorso="esperti"]'], ["foto", "18-home-esperti"], ["tasto", "Enter"],
    ["vista", "sistema"], ["attesa", 200], ["foto", "19-esperti-sistema"], ["tasto", "Enter"],
    ["vista", "computer"], ["foto", "20-esperti-computer"], ["tasto", "Enter"],
    ["vista", "disco"], ["clic", '[data-modo="partizione"]'], ["foto", "21-esperti-disco-partizione"], ["clic", '[data-modo="libero"]'], ["tasto", "Enter"],
    ["vista", "grafica"], ["foto", "22-esperti-grafica"], ["tasto", "Enter"],
    ["vista", "rete-mac"], ["scrivi", "#wifi-nome", "Rete-di-casa"], ["scrivi", "#wifi-pass", "una-password-lunga"], ["foto", "23-esperti-rete-audio"], ["tasto", "Enter"],
    ["vista", "accesso"], ["scrivi", "#password", "Una-mia-password!"], ["foto", "24-esperti-avvio-accesso"], ["tasto", "Enter"],
    ["vista", "riepilogo"], ["clic", '[data-azione="licenze-ok"]'], ["scrivi", "#conferma", "nvme0n1"], ["foto", "25-esperti-riepilogo"],
    ["indietro-fino", "home"],
  ] },
  tahoe: { profilo: "rx570", passi: [
    ["vista", "home"], ["tasto", "Enter"], ["vista", "analisi"], ["attesa", 300], ["foto", "26-tahoe-computer"], ["tasto", "Enter"],
    ["vista", "sistema"], ["attesa", 200], ["foto", "27-tahoe-sistema"], ["tasto", "Enter"],
    ["vista", "chiavetta"], ["clic", '[data-usb="sdc"]'], ["foto", "28-tahoe-chiavetta"], ["tasto", "Enter"],
    ["attesa", 300], ["foto", "29-tahoe-conferma"], ["clic", '[data-r="si"]'],
    ["vista", "riepilogo-t"], ["foto", "30-tahoe-riepilogo"], ["tasto", "Enter"],
    ["vista", "strumento"], ["foto", "31-tahoe-hackmate"], ["tasto", "Enter"], ["attesa", 300], ["foto", "32-tahoe-hackmate-aperto"],
    ["vista", "dopo"], ["attesa", 300], ["foto", "33-tahoe-dopo"],
  ] },
  servizi: { profilo: "nonadatto", passi: [
    ["vista", "home"], ["tasto", "Enter"], ["vista", "analisi"], ["attesa", 300], ["foto", "34-non-adatto"],
    ["clic", '[data-servizio="rapporto"]'], ["vista", "rapporto"], ["attesa", 300], ["foto", "35-rapporto"],
    ["clic", '[data-salva="/dev/sdc1"]'], ["clic", '[data-azione="salva-rapporto"]'], ["attesa", 300],
    ["js", "document.querySelector('#salva-rapporto').scrollIntoView()"], ["foto", "36-rapporto-salvato"],
    ["clic", '[data-servizio="assistenza"]'], ["vista", "assistenza"], ["attesa", 300], ["foto", "37-assistenza-spenta"],
    ["clic", '[data-azione="assist-avvia"]'], ["attesa", 300], ["foto", "38-assistenza-codice"],
    ["attesa", 2400], ["foto", "39-assistenza-collegata"], ["attesa", 6800], ["foto", "40-assistenza-domanda"], ["clic", '[data-r="no"]'],
    ["clic", '[data-servizio="strumenti"]'], ["vista", "strumenti"], ["foto", "41-strumenti"],
    ["clic", '[data-strumento="processori"]'], ["attesa", 300], ["foto", "42-strumenti-processori"], ["tasto", "Escape"],
    ["tasto", "Escape"], ["vista", "analisi"], ["indietro-fino", "home"],
  ] },
  // ISO semplice (macOS 27 non è sulla chiavetta): nell'automatica macOS 27 non si sceglie, c'è solo «Prepara» nella guida
  isosemplice: { profilo: "nuc8", query: "&iso=semplice", passi: [
    ["vista", "home"], ["tasto", "Enter"], ["vista", "analisi"], ["attesa", 300], ["tasto", "Enter"],
    ["vista", "sistema"], ["attesa", 200], ["manca", '[data-strada="anathema"]'], ["c'è", '[data-strada="tahoe"][aria-checked="true"]'],
    ["c'è", '[data-esci="anathema"]'], ["testo", "macOS Tahoe 26"], ["foto", "47-iso-semplice-sistema"], ["indietro-fino", "home"],
  ] },
  // un fisso di 6ª generazione: HackMate installa Ventura, e la scelta lo dice (non «Tahoe 26»)
  ventura: { profilo: "fisso530", passi: [
    ["vista", "home"], ["tasto", "Enter"], ["vista", "analisi"], ["attesa", 300], ["tasto", "Enter"],
    ["vista", "sistema"], ["attesa", 200], ["testo", "macOS Ventura 13"], ["foto", "48-sistema-ventura"], ["indietro-fino", "home"],
  ] },
  efi: { profilo: "fisso530", passi: [
    ["vista", "home"], ["clic", '[data-percorso="esperti"]'], ["tasto", "Enter"], ["vista", "sistema"], ["clic", '[data-strada="soloefi"]'], ["tasto", "Enter"],
    ["vista", "computer"], ["tasto", "Enter"], ["vista", "efi"], ["clic", '[data-efi-dove="/dev/nvme0n1p1"]'], ["foto", "43-efi-controlla"], ["tasto", "Enter"],
    ["vista", "efi-fine"], ["attesa", 200], ["foto", "44-efi-esito"], ["indietro-fino", "home"],
  ] },
  stambha: { profilo: "rx570", passi: [
    ["vista", "home"], ["clic", '[data-percorso="esperti"]'], ["tasto", "Enter"], ["vista", "sistema"], ["clic", '[data-strada="stambha"]'], ["tasto", "Enter"],
    ["attesa", 300], ["clic", '[data-r="si"]'], ["vista", "computer"], ["tasto", "Enter"], ["vista", "internet"], ["tasto", "Enter"],
    ["vista", "chiavetta"], ["indietro-fino", "home"],
  ] },
  // l'installatore semplice di macOS 27 (F35a), invariato, nella sua pagina
  // Strumenti → Terminale di root (F36d): comandi, colori, Ctrl+C, disco di macOS (finto), scrittura con conferma, due schede
  terminale: { profilo: "nuc8", passi: [
    ["vista", "home"], ["clic", '[data-servizio="strumenti"]'], ["vista", "strumenti"], ["c'è", '[data-strumento="terminale"]'],
    ["c'è", '[data-strumento="macos-disco"]'], ["foto", "50-strumenti-terminale"],
    ["clic", '[data-strumento="terminale"]'], ["attesa", 500], ["c'è", ".term-velo:not([hidden]) .term-avviso"],
    ["batti", "uname -a\n"], ["attesa", 300], ["batti", "lsblk\n"], ["attesa", 300], ["nel-terminale", "Linux hackmate-live"],
    ["nel-terminale", "nvme0n1p2"], ["foto", "51-terminale-comandi"],
    ["batti", "sleep 30"], ["tasto", "Control+c"], ["attesa", 200], ["nel-terminale", "^C"],
    ["clic", '[data-term="macos"]'], ["attesa", 600], ["nel-terminale", "/mnt/macos/nvme0n1p2/Dati/Users"],
    ["c'è", '[data-term="scrittura"]:not([hidden])'], ["foto", "52-terminale-disco-macos"],
    ["clic", '[data-term="scrittura"]'], ["attesa", 200], ["scrivi", "#dlg-campo", "SCRIVI"], ["foto", "53-terminale-permetti-scrittura"],
    ["clic", '#velo [data-r="si"]'], ["attesa", 500],
    ["clic", '[data-term="nuovo"]'], ["attesa", 500], ["c'è", ".term-scheda:nth-child(2)"], ["batti", "echo seconda-scheda\n"], ["attesa", 300],
    ["nel-terminale", "seconda-scheda\nseconda-scheda"], ["foto", "54-terminale-due-schede"],
    ["clic", '[data-term="chiudi"]'], ["attesa", 200], ["clic", '#velo [data-r="si"]'], ["attesa", 300],
    ["c'è", ".term-velo[hidden]"], ["vista", "strumenti"],
  ] },
  terminalevuoto: { profilo: "nuc8", query: "&macos=0", passi: [
    ["vista", "home"], ["clic", '[data-servizio="strumenti"]'], ["vista", "strumenti"],
    ["clic", '[data-strumento="macos-disco"]'], ["attesa", 900], ["nel-terminale", "macOS"], ["manca", '[data-term="scrittura"]:not([hidden])'],
    ["foto", "55-terminale-nessun-macos"], ["clic", '[data-term="chiudi"]'], ["attesa", 200], ["clic", '#velo [data-r="si"]'], ["vista", "strumenti"],
  ] },
  semplice: { profilo: "fisso530", pagina: "semplice.html", passi: [
    ["vista", "benvenuto"], ["attesa", 300], ["foto", "45-semplice-benvenuto"], ["tasto", "Enter"], ["vista", "computer"], ["tasto", "Enter"],
    ["vista", "disco"], ["attesa", 200], ["tasto", "Enter"], ["vista", "opzioni"], ["tasto", "Enter"], ["vista", "riepilogo"],
    ["scrivi", "#conferma", "nvme0n1"], ["foto", "46-semplice-riepilogo"], ["tasto", "Enter"], ["vista", "installazione"],
    ["js", "FINTO.imposta(1000)"], ["vista", "fine"],
  ] },
};

async function giro(browser, base, nome, { tema, lingua, larghezza, altezza, scala, cartella, solo, suffisso = "" }) {
  const g = GIRI[nome];
  const ctx = await browser.newContext({ viewport: { width: larghezza, height: altezza }, deviceScaleFactor: scala,
                                         reducedMotion: "reduce", colorScheme: tema === "scuro" ? "dark" : "light", locale: lingua === "en" ? "en-GB" : "it-IT" });
  const page = await ctx.newPage();
  const errori = [];
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") errori.push(`${m.type()}: ${m.text()}`); });
  page.on("pageerror", (e) => errori.push(`eccezione: ${e.message}`));
  page.on("requestfailed", (r) => errori.push(`richiesta fallita: ${r.url()}`));
  const conLingua = g.passi[0][1] === "lingua" ? "" : `&lingua=${lingua}`;
  await page.goto(`${base}/${g.pagina || ""}?finto=1&veloce=1&tema=${tema}&profilo=${g.profilo}${g.query || ""}${conLingua}`);
  await page.evaluate(() => document.fonts.ready);
  const fatte = [];
  const vista = () => page.$eval(".vista", (v) => v.dataset.passo).catch(() => "");
  try {
    for (const [azione, a, b] of g.passi) {
      if (azione === "vista") await page.waitForSelector(`.vista[data-passo="${a}"]`, { timeout: 8000 });
      else if (azione === "foto") {
        await page.waitForTimeout(260);
        if (cartella && (!solo || solo.includes(a))) {
          const file = path.join(cartella, `${a}-${tema}${suffisso}.png`);
          await page.screenshot({ path: file });
          fatte.push(file);
        }
      } else if (azione === "tasto") await page.keyboard.press(a);
      else if (azione === "clic") await page.click(a.replace("__LINGUA__", lingua));
      else if (azione === "scrivi") await page.fill(a, b);
      else if (azione === "js") await page.evaluate(a);
      else if (azione === "batti") await page.keyboard.type(a, { delay: 4 });
      else if (azione === "nel-terminale") {
        let t = "";
        for (let i = 0; i < 20 && !t.includes(a); i++) {
          t = await page.$eval(".term-box:not([hidden]) .term", (e) => e.innerText).catch(() => "");
          if (!t.includes(a)) await page.waitForTimeout(150);
        }
        if (!t.includes(a)) errori.push(`nel terminale manca «${a}»`);
      }
      else if (azione === "attesa") await page.waitForTimeout(a);
      else if (azione === "c'è" && !(await page.$(a))) errori.push(`in «${await vista()}» manca ${a}`);
      else if (azione === "manca" && (await page.$(a))) errori.push(`in «${await vista()}» c'è ${a}, che non dovrebbe esserci`);
      else if (azione === "testo" && !(await page.textContent(".vista")).includes(a)) errori.push(`in «${await vista()}» manca il testo «${a}»`);
      else if (azione === "indietro-fino") {
        for (let i = 0; i < 15 && (await vista()) !== a; i++) { await page.keyboard.press("Escape"); await page.waitForTimeout(220); }
        if ((await vista()) !== a) errori.push(`tornando indietro non si arriva a «${a}» (resta «${await vista()}»)`);
      }
      if (azione !== "foto" && azione !== "attesa") await page.waitForTimeout(120);
    }
  } catch (e) {
    errori.push(`il giro si ferma in «${await vista()}»: ${e.message.split("\n")[0]}`);
  }
  await ctx.close();
  return { errori, fatte };
}

(async () => {
  const prova = process.argv.includes("--prova");
  const piccole = process.argv.includes("--piccole");
  const cartella = prova ? "" : process.argv.slice(2).find((x) => !x.startsWith("--"));
  if (!prova && !cartella) { console.error("uso: schermate.js CARTELLA [--piccole] | --prova"); process.exit(2); }
  if (cartella) fs.mkdirSync(cartella, { recursive: true });
  const srv = await servi();
  const base = `http://127.0.0.1:${srv.address().port}`;
  const browser = await chromium.launch();
  let errori = [];
  const fatte = [];
  const S = piccole ? 1 : 2;
  const grande = { larghezza: 1440, altezza: 900, scala: S };
  try {
    const giri = prova
      ? Object.keys(GIRI).flatMap((n, i) => [{ nome: n, tema: i % 2 ? "scuro" : "chiaro", lingua: i % 3 === 2 ? "en" : "it", larghezza: 1280, altezza: 800, scala: 1 },
                                             ...(n === "automatica" || n === "esperti" ? [{ nome: n, tema: "scuro", lingua: "en", larghezza: 1024, altezza: 768, scala: 1 }] : [])])
      : [
        ...Object.keys(GIRI).filter((n) => n !== "stambha").map((nome) => ({ nome, tema: "chiaro", lingua: "it", ...grande })),
        { nome: "terminale", tema: "scuro", lingua: "it", ...grande, solo: ["51-terminale-comandi", "52-terminale-disco-macos", "54-terminale-due-schede"] },
        ...["automatica", "esperti", "tahoe", "servizi"].map((nome) => ({ nome, tema: "scuro", lingua: "it", ...grande,
          solo: ["02-home-scelta", "03-auto-computer", "04-auto-sistema", "05-auto-disco", "07-auto-impostazioni", "09-auto-impostazioni-conferma", "10-installazione",
                 "11-fine", "19-esperti-sistema", "22-esperti-grafica", "26-tahoe-computer", "33-tahoe-dopo", "35-rapporto", "38-assistenza-codice", "41-strumenti"] })),
        { nome: "automatica", tema: "chiaro", lingua: "en", ...grande, suffisso: "-en", solo: ["01-lingua", "02-home-scelta", "03-auto-computer", "04-auto-sistema", "07-auto-impostazioni"] },
        { nome: "servizi", tema: "scuro", lingua: "en", ...grande, suffisso: "-en", solo: ["35-rapporto", "39-assistenza-collegata"] },
        { nome: "automatica", tema: "chiaro", lingua: "it", larghezza: 1024, altezza: 768, scala: 1, suffisso: "-1024", solo: ["02-home-scelta", "03-auto-computer", "07-auto-impostazioni"] },
        { nome: "esperti", tema: "scuro", lingua: "en", larghezza: 1024, altezza: 768, scala: 1, suffisso: "-1024-en", solo: ["19-esperti-sistema", "22-esperti-grafica"] },
      ];
    const soloGiro = (process.argv.find((x) => x.startsWith("--giro=")) || "").slice(7);
    for (const g of giri.filter((x) => !soloGiro || x.nome === soloGiro)) {
      const r = await giro(browser, base, g.nome, { ...g, cartella });
      errori = errori.concat(r.errori.map((e) => `[${g.nome} ${g.tema} ${g.lingua} ${g.larghezza}] ${e}`));
      fatte.push(...r.fatte);
    }
  } finally {
    await browser.close();
    srv.close();
  }
  if (!prova) fatte.forEach((f) => console.log(f));
  if (errori.length) { console.error(errori.join("\n")); process.exit(1); }
  console.log(prova ? "tutti i giri completi, avanti e indietro, nessun errore nella console" : `${fatte.length} immagini`);
})().catch((e) => { console.error(e); process.exit(1); });
