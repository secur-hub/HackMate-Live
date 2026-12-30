#!/usr/bin/env node
/* Fa il giro completo dell'installatore grafico con i dati finti (?finto=1) e ne salva le immagini dello schermo.
     node schermate.js CARTELLA        immagini di ogni passo, chiaro e scuro, 1920x1080 (x2) e due a 1024x768
     node schermate.js --prova         solo il giro, senza immagini: esce con 1 se la console ha errori o il giro
                                       non arriva alla fine
   Serve Playwright (require('playwright')) con Chromium. Nessun accesso a Internet: la pagina è servita da qui. */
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

async function giro(browser, base, { tema, lingua, larghezza, altezza, scala, cartella, solo, suffisso = "" }) {
  const ctx = await browser.newContext({ viewport: { width: larghezza, height: altezza }, deviceScaleFactor: scala,
                                         reducedMotion: "reduce", colorScheme: tema === "scuro" ? "dark" : "light" });
  const page = await ctx.newPage();
  const errori = [];
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") errori.push(`${m.type()}: ${m.text()}`); });
  page.on("pageerror", (e) => errori.push(`eccezione: ${e.message}`));
  page.on("requestfailed", (r) => errori.push(`richiesta fallita: ${r.url()}`));
  await page.goto(`${base}/?finto=1&veloce=1&tema=${tema}&lingua=${lingua}`);
  await page.evaluate(() => document.fonts.ready);
  const fatte = [];
  const scatta = async (nome) => {
    await page.waitForTimeout(250);
    if (solo && !solo.includes(nome)) return;
    if (!cartella) return;
    const file = path.join(cartella, `${nome}-${tema}${suffisso}.png`);
    await page.screenshot({ path: file });
    fatte.push(file);
  };
  const passo = async (id) => page.waitForSelector(`.vista[data-passo="${id}"]`);

  await page.waitForSelector(".eroe-stato .pillola");
  await scatta("01-benvenuto");
  await page.keyboard.press("Enter");
  await passo("computer");
  await page.waitForSelector(".elenco-comp");
  await scatta("02-computer");
  await page.keyboard.press("Enter");
  await passo("disco");
  await page.waitForSelector(".pannello");
  await scatta("03-disco-spazio-libero");
  await page.click('[data-modo="intero"]');
  await scatta("03b-disco-intero");
  await page.click('[data-modo="partizione"]').catch(() => {});
  await page.click('[data-modo="libero"]');
  await page.keyboard.press("Enter");
  await passo("opzioni");
  await page.fill("#wifi-nome", "Rete-di-casa");
  await page.fill("#wifi-pass", "una-password-lunga");
  await page.locator("#titolo").focus();
  await scatta("04-opzioni");
  await page.keyboard.press("Enter");
  await passo("riepilogo");
  await page.fill("#conferma", "nvme0n1");
  await scatta("05-riepilogo");
  await page.keyboard.press("Enter");
  await passo("installazione");
  await page.evaluate(() => FINTO.imposta(9));
  await page.waitForFunction(() => document.querySelector(".passo-i.corrente"));
  await page.waitForTimeout(1300);
  await scatta("06-installazione");
  await page.evaluate(() => FINTO.imposta(1000));
  await passo("fine");
  await page.waitForSelector(".cred-valore");
  await scatta("07-fine");
  // tastiera: Esc nel passo finale non deve tornare indietro
  await page.keyboard.press("Escape");
  const ultimo = await page.$eval(".vista", (v) => v.dataset.passo);
  await ctx.close();
  if (ultimo !== "fine") errori.push(`il giro finisce in «${ultimo}» invece che in «fine»`);
  return { errori, fatte };
}

(async () => {
  const prova = process.argv.includes("--prova");
  const cartella = prova ? "" : process.argv[2];
  if (!prova && !cartella) { console.error("uso: schermate.js CARTELLA | --prova"); process.exit(2); }
  if (cartella) fs.mkdirSync(cartella, { recursive: true });
  const srv = await servi();
  const base = `http://127.0.0.1:${srv.address().port}`;
  const browser = await chromium.launch();
  let errori = [];
  const fatte = [];
  try {
    const giri = prova
      ? [{ tema: "chiaro", lingua: "it", larghezza: 1280, altezza: 800, scala: 1 },
         { tema: "scuro", lingua: "en", larghezza: 1024, altezza: 768, scala: 1 }]
      : [{ tema: "chiaro", lingua: "it", larghezza: 1920, altezza: 1080, scala: 2 },
         { tema: "scuro", lingua: "it", larghezza: 1920, altezza: 1080, scala: 2 },
         { tema: "chiaro", lingua: "en", larghezza: 1920, altezza: 1080, scala: 2, suffisso: "-en" },
         { tema: "scuro", lingua: "en", larghezza: 1920, altezza: 1080, scala: 2, suffisso: "-en" },
         { tema: "chiaro", lingua: "it", larghezza: 1024, altezza: 768, scala: 1, suffisso: "-1024", solo: ["03-disco-spazio-libero", "05-riepilogo"] },
         { tema: "scuro", lingua: "en", larghezza: 1024, altezza: 768, scala: 1, suffisso: "-1024-en", solo: ["02-computer", "06-installazione"] }];
    for (const g of giri) {
      const r = await giro(browser, base, { ...g, cartella });
      errori = errori.concat(r.errori.map((e) => `[${g.tema} ${g.lingua} ${g.larghezza}] ${e}`));
      fatte.push(...r.fatte);
    }
  } finally {
    await browser.close();
    srv.close();
  }
  fatte.forEach((f) => console.log(f));
  if (errori.length) { console.error(errori.join("\n")); process.exit(1); }
  console.log(prova ? "giro completo, nessun errore nella console" : `${fatte.length} immagini`);
})().catch((e) => { console.error(e); process.exit(1); });
