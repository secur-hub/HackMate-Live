/* Pilota automatico dell'installatore grafico, SOLO per le prove in macchina virtuale (hml.installatore=auto, con la
   modalità di prova: scrittura finta). La finestra lo aggiunge alla pagina; senza quel parametro non c'è.
   Fa i passi come una persona, con calma (le immagini dello schermo si fanno da fuori, con QEMU).
   Pagina completa (index.html): lingua, Automatica fino a «Impostazioni installazione» e installazione finta, poi Rete,
   Rapporto, Assistenza e Strumenti, poi «Per esperti» fino al riepilogo, infine l'installatore semplice.
   Installatore semplice (semplice.html): benvenuto, computer, disco, opzioni, riepilogo, installazione finta. */
(() => {
  "use strict";
  const PAUSA = 5000;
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

  async function dialogo(pausa = PAUSA) {
    const velo = $("#velo");
    if (velo && !velo.hidden) {
      await dorme(pausa);
      const b = velo.querySelector(".primario") || velo.querySelector("button");
      if (b) { segna("dialogo: " + b.textContent.trim()); b.click(); }
      await dorme(1500);
    }
  }

  async function avanti(ms = 30000) {
    const b = await aspetta(() => { const x = $('[data-azione="avanti"]'); return x && !x.disabled ? x : null; }, ms);
    if (!b) { segna("avanti non disponibile"); return false; }
    segna("avanti: " + b.textContent.trim());
    b.click();
    await dorme(1500);
    await dialogo();
    return true;
  }

  async function clic(sel, pausa = PAUSA) {
    const b = await aspetta(() => { const x = $(sel); return x && !x.disabled ? x : null; }, 15000);
    if (!b) { segna("non trovo " + sel); return false; }
    ($(sel) || b).click();
    await dorme(pausa);
    return true;
  }

  async function scrivi(campo, testo) {
    campo.value = "";
    for (const c of testo) {                                  // lettera per lettera, come chi scrive
      campo.value += c;
      campo.dispatchEvent(new Event("input", { bubbles: true }));
      await dorme(200);
    }
  }

  // le licenze di Apple con un clic, se la pagina le chiede (il clic lo fa la «persona»: qui il pilota della prova)
  async function licenze() {
    for (let i = 0; i < 3; i++) {
      const lic = $('[data-azione="licenze-ok"]');
      if (!lic || lic.getAttribute("aria-checked") === "true") return;
      lic.scrollIntoView({ block: "center" });
      await dorme(1500);
      const ora = $('[data-azione="licenze-ok"]');           // la pagina si ridisegna da sola: l'elemento di prima può non esserci più
      if (ora) ora.click();
      segna("licenze accettate (prova)");
      await dorme(PAUSA);
    }
  }

  async function conferma() {
    const campo = await aspetta(() => $("#conferma"));
    if (campo) { await scrivi(campo, campo.getAttribute("placeholder") || ""); await dorme(PAUSA); }
  }

  // il disco: quello con Windows (si vede che cosa si cancella), altrimenti il primo
  async function disco(modo) {
    const dischi = await aspetta(() => { const d = $$("[data-disco]"); return d.length ? d : null; }, 60000);
    await dorme(PAUSA);
    if (!dischi) return;
    (dischi.find((b) => /Windows|NTFS/i.test(b.textContent)) || dischi[0]).click();
    await dorme(PAUSA);
    if (modo) await clic(`[data-modo="${modo}"]`);
  }

  async function servizio(k) {
    if (!(await clic(`[data-servizio="${k}"]`, PAUSA + 2000))) return;
    segna("servizio " + k);
    if (k === "rapporto") {
      await clic('[data-azione="dettagli"]');
      const salva = $("#salva-rapporto");
      if (salva) { salva.scrollIntoView({ block: "center" }); await dorme(PAUSA); }
    }
    await clic('[data-azione="chiudi-servizio"]', 2000);
  }

  async function giroCompleto() {
    await dorme(PAUSA);
    if ($("[data-lingua-pag]")) {                             // lingua e tastiera
      await clic('[data-lingua-pag="it"]', 2000);
      if (!(await avanti())) return;
    }
    await dorme(PAUSA);                                       // pagina iniziale: Automatica o Per esperti
    await clic('[data-percorso="auto"]', 1000);
    if (!(await avanti())) return;
    // Automatica: il tuo computer → sistema → disco → utente → impostazioni → installazione → fine
    await dorme(PAUSA * 2);
    if (await avanti(60000)) {
      await clic('[data-strada="anathema"]');
      if (await avanti()) {
        await disco("");
        if (await avanti()) {
          await dorme(PAUSA);                                 // utente e password
          if (await avanti()) {
            await dorme(PAUSA);                               // impostazioni installazione
            await clic('[data-info="metal"]');
            await licenze();
            await conferma();
            if (await avanti()) {
              segna("installazione partita");
              await aspetta(() => /fine|done/i.test(($(".voce.attivo") || {}).textContent || "") || $(".testa-segno"), 240000);
              await dorme(PAUSA * 2);                         // pagina finale
            }
          }
        }
      }
    }
    // i servizi, sempre a sinistra
    for (const k of ["rete", "rapporto", "assistenza", "strumenti"]) await servizio(k);
    // Per esperti: da Strumenti › Ricomincia
    if (await clic('[data-servizio="strumenti"]', 2000) && await clic('[data-strumento="ricomincia"]', 1500)) {
      await dialogo(2000);
      await clic('[data-percorso="esperti"]', 2000);
      if (await avanti()) {
        await clic('[data-strada="anathema"]');
        if (await avanti()) {                                 // il tuo computer
          await dorme(PAUSA);
          if (await avanti()) {
            await disco("libero");
            for (let i = 0; i < 3; i++) { if (!(await avanti())) break; await dorme(PAUSA); }   // grafica, rete, utente
            await licenze();
            await conferma();                                 // riepilogo: si ferma qui
            segna("esperti: riepilogo");
          }
        }
      }
    }
    // l'installatore semplice, dalla pagina iniziale
    await clic('[data-servizio="strumenti"]', 2000);
    await clic('[data-strumento="semplice"]', 2000);
  }

  async function giroSemplice() {
    await dorme(PAUSA);                                       // benvenuto
    if (!(await avanti())) return;
    await dorme(PAUSA);                                       // il computer
    if (!(await avanti())) return;
    await disco("libero");
    if (!(await avanti())) return;
    await dorme(PAUSA);                                       // le opzioni
    if (!(await avanti())) return;
    await dorme(PAUSA);                                       // il riepilogo
    await conferma();
    await avanti();                                           // «Installa»: nella prova la scrittura è finta
    segna("installazione semplice partita");
  }

  const giro = /semplice\.html$/.test(location.pathname) ? giroSemplice : giroCompleto;
  if (document.readyState === "complete") giro(); else window.addEventListener("load", giro);
})();
