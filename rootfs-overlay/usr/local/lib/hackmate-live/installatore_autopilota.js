/* Pilota automatico dell'installatore grafico, SOLO per le prove in macchina virtuale (hml.installatore=auto, con la
   modalità di prova: scrittura finta). La finestra lo aggiunge alla pagina; senza quel parametro non c'è.
   Fa i passi come una persona, con calma (le immagini dello schermo si fanno da fuori, con QEMU): benvenuto, computer,
   disco (quello con Windows e spazio libero, se c'è), opzioni, riepilogo con il nome del disco scritto, installazione. */
(() => {
  "use strict";
  const PAUSA = 6000;
  const dorme = (ms) => new Promise((r) => setTimeout(r, ms));
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => [...document.querySelectorAll(s)];
  const segna = (t) => console.log("[pilota] " + t);

  async function aspetta(prova, ms = 30000) {
    const fine = Date.now() + ms;
    while (Date.now() < fine) {
      const x = prova();
      if (x) return x;
      await dorme(300);
    }
    return null;
  }

  async function dialogo() {
    const velo = $("#velo");
    if (velo && !velo.hidden) {
      await dorme(PAUSA);
      const b = velo.querySelector(".primario") || velo.querySelector("button");
      if (b) { segna("dialogo: " + b.textContent.trim()); b.click(); }
      await dorme(1500);
    }
  }

  async function avanti() {
    const b = await aspetta(() => { const x = $('[data-azione="avanti"]'); return x && !x.disabled ? x : null; });
    if (!b) { segna("avanti non disponibile"); return false; }
    segna("avanti: " + b.textContent.trim());
    b.click();
    await dorme(1500);
    await dialogo();
    return true;
  }

  async function giro() {
    await dorme(PAUSA);                                     // benvenuto
    if (!(await avanti())) return;
    await dorme(PAUSA);                                     // il computer
    const dett = $('[data-azione="dettagli"]');
    if (dett) { dett.click(); await dorme(PAUSA); dett.click(); }
    if (!(await avanti())) return;
    const dischi = await aspetta(() => { const d = $$("[data-disco]"); return d.length ? d : null; }, 60000);
    await dorme(PAUSA);                                     // l'elenco dei dischi, come arriva
    if (dischi) {
      const win = dischi.find((b) => /Windows/i.test(b.textContent)) || dischi[0];
      win.click();
      await dorme(PAUSA);                                   // il disco scelto, con i posti possibili
      const parte = $('[data-modo="partizione"]');
      if (parte) { parte.click(); await dorme(PAUSA); }
      const libero = $('[data-modo="libero"]');
      if (libero) { libero.click(); await dorme(PAUSA); }
    }
    if (!(await avanti())) return;
    await dorme(PAUSA);                                     // le opzioni
    if (!(await avanti())) return;
    await dorme(PAUSA);                                     // il riepilogo
    const campo = await aspetta(() => $("#conferma"));
    if (campo) {
      const nome = campo.getAttribute("placeholder") || "";
      for (const c of nome) {                               // lettera per lettera, come chi scrive
        campo.value += c;
        campo.dispatchEvent(new Event("input", { bubbles: true }));
        await dorme(250);
      }
      await dorme(PAUSA);
    }
    await avanti();                                         // «Installa»: nella prova la scrittura è finta
    segna("installazione partita");
  }

  if (document.readyState === "complete") giro(); else window.addEventListener("load", giro);
})();
