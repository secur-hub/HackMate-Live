#!/usr/bin/env node
/* Fa i giri dell'installatore grafico con i dati finti (?finto=1) e ne salva le immagini dello schermo.
     node schermate.js CARTELLA [--piccole]   immagini di tutte le pagine principali (deviceScaleFactor 2), chiaro e
                                              scuro, una parte in inglese e a 1024x768; con --piccole le salva a
                                              grandezza naturale (1x), più leggere, per il repository
     node schermate.js … --giro=NOME          solo un giro (automatica, licenze, portatile, esperti, tahoe, servizi, efi)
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
const GIRI = {
  automatica: { profilo: "nuc8", passi: [
    ["vista", "lingua"], ["clic", '[data-lingua-pag="__LINGUA__"]'], ["foto", "01-lingua"], ["tasto", "Enter"],
    ["vista", "home"], ["foto", "02-home-scelta"], ["tasto", "Enter"],
    ["vista", "analisi"], ["attesa", 300], ["foto", "03-auto-piano"], ["tasto", "Enter"],
    ["vista", "disco"], ["attesa", 200], ["foto", "04-auto-disco"], ["tasto", "Enter"],
    ["vista", "accesso"], ["foto", "05-auto-utente-password"], ["tasto", "Enter"],
    ["vista", "riepilogo"], ["scrivi", "#conferma", "sda"], ["foto", "06-auto-riepilogo"], ["tasto", "Enter"],
    ["vista", "installazione"], ["js", "FINTO.imposta(9)"], ["attesa", 1400], ["foto", "07-installazione"],
    ["js", "FINTO.imposta(1000)"], ["vista", "fine"], ["attesa", 300], ["foto", "08-fine"],
    ["tasto", "Escape"], ["vista", "fine"],
  ] },
  licenze: { profilo: "fisso630", passi: [
    ["vista", "home"], ["tasto", "Enter"], ["vista", "analisi"], ["attesa", 300], ["foto", "09-auto-piano-uhd630"], ["tasto", "Enter"],
    ["vista", "disco"], ["tasto", "Enter"], ["vista", "accesso"], ["tasto", "Enter"],
    ["vista", "licenze"], ["scrivi", "#licenze", "AGREE"], ["foto", "10-auto-licenze"], ["tasto", "Enter"], ["vista", "riepilogo"],
    ["indietro-fino", "home"],
  ] },
  portatile: { profilo: "portatile", query: "&rete=no", passi: [
    ["vista", "home"], ["clic", '[data-servizio="rete"]'], ["vista", "rete"], ["attesa", 400], ["foto", "11-rete-wifi"],
    ["clic", '[data-rete="0"]'], ["scrivi", "#dlg-campo", "una-password-lunga"], ["tasto", "Enter"], ["attesa", 400], ["foto", "12-rete-collegata"],
    ["tasto", "Escape"], ["vista", "home"], ["tasto", "Enter"], ["vista", "analisi"], ["attesa", 300], ["foto", "13-auto-piano-portatile"],
    ["tasto", "Enter"], ["vista", "disco"], ["tasto", "Enter"], ["vista", "accesso"], ["foto", "14-auto-accesso-wifi"],
    ["indietro-fino", "home"],
  ] },
  esperti: { profilo: "fisso530", passi: [
    ["vista", "home"], ["clic", '[data-percorso="esperti"]'], ["foto", "15-home-esperti"], ["tasto", "Enter"],
    ["vista", "sistema"], ["attesa", 200], ["foto", "16-esperti-sistema"], ["tasto", "Enter"],
    ["vista", "computer"], ["foto", "17-esperti-computer"], ["tasto", "Enter"],
    ["vista", "disco"], ["clic", '[data-modo="partizione"]'], ["foto", "18-esperti-disco-partizione"], ["clic", '[data-modo="libero"]'], ["tasto", "Enter"],
    ["vista", "grafica"], ["foto", "19-esperti-grafica"], ["tasto", "Enter"],
    ["vista", "rete-mac"], ["scrivi", "#wifi-nome", "Rete-di-casa"], ["scrivi", "#wifi-pass", "una-password-lunga"], ["foto", "20-esperti-rete-audio"], ["tasto", "Enter"],
    ["vista", "accesso"], ["scrivi", "#password", "Una-mia-password!"], ["foto", "21-esperti-avvio-accesso"], ["tasto", "Enter"],
    ["vista", "riepilogo"], ["scrivi", "#conferma", "nvme0n1"], ["foto", "22-esperti-riepilogo"],
    ["indietro-fino", "home"],
  ] },
  tahoe: { profilo: "rx570", passi: [
    ["vista", "home"], ["tasto", "Enter"], ["vista", "analisi"], ["attesa", 300], ["foto", "23-tahoe-piano"], ["tasto", "Enter"],
    ["vista", "chiavetta"], ["clic", '[data-usb="sdc"]'], ["foto", "24-tahoe-chiavetta"], ["tasto", "Enter"],
    ["attesa", 300], ["foto", "25-tahoe-conferma"], ["clic", '[data-r="si"]'],
    ["vista", "riepilogo-t"], ["foto", "26-tahoe-riepilogo"], ["tasto", "Enter"],
    ["vista", "strumento"], ["foto", "27-tahoe-hackmate"], ["tasto", "Enter"], ["attesa", 300], ["foto", "28-tahoe-hackmate-aperto"],
    ["vista", "dopo"], ["attesa", 300], ["foto", "29-tahoe-dopo"],
  ] },
  servizi: { profilo: "nonadatto", passi: [
    ["vista", "home"], ["tasto", "Enter"], ["vista", "analisi"], ["attesa", 300], ["foto", "30-non-adatto"],
    ["clic", '[data-servizio="rapporto"]'], ["vista", "rapporto"], ["attesa", 300], ["foto", "31-rapporto"],
    ["clic", '[data-salva="/dev/sdc1"]'], ["clic", '[data-azione="salva-rapporto"]'], ["attesa", 300],
    ["js", "document.querySelector('#salva-rapporto').scrollIntoView()"], ["foto", "32-rapporto-salvato"],
    ["clic", '[data-servizio="assistenza"]'], ["vista", "assistenza"], ["attesa", 300], ["foto", "33-assistenza-spenta"],
    ["clic", '[data-azione="assist-avvia"]'], ["attesa", 300], ["foto", "34-assistenza-codice"],
    ["attesa", 2400], ["foto", "35-assistenza-collegata"], ["attesa", 6800], ["foto", "36-assistenza-domanda"], ["clic", '[data-r="no"]'],
    ["clic", '[data-servizio="strumenti"]'], ["vista", "strumenti"], ["foto", "37-strumenti"],
    ["clic", '[data-strumento="processori"]'], ["attesa", 300], ["foto", "38-strumenti-processori"], ["tasto", "Escape"],
    ["tasto", "Escape"], ["vista", "analisi"], ["indietro-fino", "home"],
  ] },
  efi: { profilo: "fisso530", passi: [
    ["vista", "home"], ["clic", '[data-percorso="esperti"]'], ["tasto", "Enter"], ["vista", "sistema"], ["clic", '[data-strada="soloefi"]'], ["tasto", "Enter"],
    ["vista", "computer"], ["tasto", "Enter"], ["vista", "efi"], ["clic", '[data-efi-dove="/dev/nvme0n1p1"]'], ["foto", "39-efi-controlla"], ["tasto", "Enter"],
    ["vista", "efi-fine"], ["attesa", 200], ["foto", "40-efi-esito"], ["indietro-fino", "home"],
  ] },
  stambha: { profilo: "rx570", passi: [
    ["vista", "home"], ["clic", '[data-percorso="esperti"]'], ["tasto", "Enter"], ["vista", "sistema"], ["clic", '[data-strada="stambha"]'], ["tasto", "Enter"],
    ["attesa", 300], ["clic", '[data-r="si"]'], ["vista", "computer"], ["tasto", "Enter"], ["vista", "internet"], ["tasto", "Enter"],
    ["vista", "chiavetta"], ["indietro-fino", "home"],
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
  await page.goto(`${base}/?finto=1&veloce=1&tema=${tema}&profilo=${g.profilo}${g.query || ""}${conLingua}`);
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
      else if (azione === "attesa") await page.waitForTimeout(a);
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
        ...["automatica", "esperti", "tahoe", "servizi"].map((nome) => ({ nome, tema: "scuro", lingua: "it", ...grande,
          solo: ["02-home-scelta", "03-auto-piano", "04-auto-disco", "06-auto-riepilogo", "07-installazione", "08-fine", "16-esperti-sistema", "19-esperti-grafica",
                 "23-tahoe-piano", "29-tahoe-dopo", "31-rapporto", "34-assistenza-codice", "37-strumenti"] })),
        { nome: "automatica", tema: "chiaro", lingua: "en", ...grande, suffisso: "-en", solo: ["01-lingua", "02-home-scelta", "03-auto-piano", "06-auto-riepilogo"] },
        { nome: "servizi", tema: "scuro", lingua: "en", ...grande, suffisso: "-en", solo: ["31-rapporto", "35-assistenza-collegata"] },
        { nome: "automatica", tema: "chiaro", lingua: "it", larghezza: 1024, altezza: 768, scala: 1, suffisso: "-1024", solo: ["02-home-scelta", "03-auto-piano", "04-auto-disco"] },
        { nome: "esperti", tema: "scuro", lingua: "en", larghezza: 1024, altezza: 768, scala: 1, suffisso: "-1024-en", solo: ["16-esperti-sistema", "19-esperti-grafica"] },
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
