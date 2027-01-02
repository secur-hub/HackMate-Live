/* HackMate-Live con la grafica dell'installatore: tutto quello che fa la guida testuale, in pagine.
   Pagina singola senza librerie: parla con il servizio locale (API.md) oppure, con «?finto=1», con i dati finti.

   Percorsi (S.percorso):
     null       lingua, poi la pagina iniziale con le due scelte
     "auto"     installazione automatica: la live decide (piano), la persona sceglie disco, utente e password
     "esperti"  tutte le opzioni, in pagine ordinate, per la strada scelta (S.strada)
   Strade: "anathema" (macOS 27 su un disco), "tahoe" (chiavetta OpenCore con HackMate), "stambha", "soloefi".
   Pagine di servizio (S.servizio), raggiungibili da ogni pagina: rete, rapporto, assistenza, strumenti. */
"use strict";

(() => {
  const qs = new URLSearchParams(location.search);
  const FINTA = qs.has("finto");
  const ICONA_PAGINA = {
    lingua: "lingua", home: "benvenuto", analisi: "bacchetta", sistema: "strade", computer: "computer", disco: "disco",
    grafica: "grafica", "rete-mac": "wifi", accesso: "utente", impostazioni: "opzioni", riepilogo: "riepilogo",
    installazione: "installa", fine: "fine", internet: "rete", chiavetta: "usb", "riepilogo-t": "riepilogo",
    strumento: "strumento", dopo: "fine", efi: "cartella", "efi-fine": "fine",
  };
  const SERVIZI = [["rete", "wifi"], ["rapporto", "rapporto"], ["assistenza", "assistenza"], ["strumenti", "strumenti"]];
  const BASE_PW = "Hackmate2026!";
  const NOME_27 = "macOS 27 Golden Gate (Anatema)";    // il nome del sistema scelto dal proprietario
  const meta = (n) => (document.querySelector(`meta[name="${n}"]`) || {}).content || "";
  const TOKEN = meta("hml-token");       // il servizio lo mette nella pagina a ogni avvio (API.md)

  const S = {
    lingua: qs.get("lingua") || meta("hml-lang") || localStorage.getItem("hml-lingua") || (navigator.language || "it").slice(0, 2),
    tema: qs.get("tema") || localStorage.getItem("hml-tema") ||
          (matchMedia("(prefers-color-scheme: dark)").matches ? "scuro" : "chiaro"),
    pagina: qs.has("lingua") || localStorage.getItem("hml-lingua") ? "home" : "lingua",
    percorso: null, sceltaHome: "auto", strada: "", servizio: null,
    scelta: { disco: "", modo: "intero", libero: 0, parte: 0, toccato: false },
    opzioni: { intel: true, metal: false, opengl: false, wifiNome: "", wifiPass: "", mostra: false, proc: "tutti",
               assistMac: true, wifiStessa: false, reteAudio: true, laptop: true, attesa: true, italiano: true },
    accesso: { utente: "anathema", password: BASE_PW, mostra: true },
    licenzeOk: false, info: {}, usb: "", efi: { cosa: "controlla", dove: "" }, tastiera: "", domandaVista: "",
    conferma: "", prog: null, timer: 0, dettagli: false, dialogo: null, errore: "", occupato: false,
    avviso: null,            // {livello, testo} nella pagina corrente (es. dopo un salvataggio)
    tipoRapporto: "hackmate", salvaSu: "", indirizzo: "",
  };
  if (!TESTI[S.lingua]) S.lingua = "it";
  const D = {};              // dati del servizio: stato, hardware, driver, dischi, piano, rapporto, rete, wifi, chiavette…

  // ------------------------------------------------------------------ utilità
  const $ = (sel, el = document) => el.querySelector(sel);
  const h = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function t(chiave, valori = {}) {
    const s = (TESTI[S.lingua] && TESTI[S.lingua][chiave]) ?? TESTI.it[chiave] ?? chiave;
    return s.replace(/\{(\w+)\}/g, (_, k) => (k in valori ? valori[k] : `{${k}}`));
  }
  const ic = (nome, cls = "") => `<span class="icona ${cls}">${ICONE[nome] || ""}</span>`;
  function misura(byte) {
    const n = Number(byte) || 0;
    const f = (x, d) => new Intl.NumberFormat(S.lingua === "en" ? "en-GB" : "it-IT", { maximumFractionDigits: d }).format(x);
    if (n >= 1e12) return `${f(n / 1e12, 1)} TB`;
    if (n >= 100e9) return `${f(Math.round(n / 1e9), 0)} GB`;
    if (n >= 1e9) return `${f(n / 1e9, 1)} GB`;
    return `${f(Math.round(n / 1e6), 0)} MB`;
  }
  function annuncia(testo) { const a = $("#annuncio"); a.textContent = ""; setTimeout(() => { a.textContent = testo; }, 30); }

  async function api(percorso, corpo) {
    const via = percorso + (percorso.includes("?") ? "&" : "?") + "lingua=" + S.lingua;
    if (FINTA) return FINTO.api(via, corpo);
    const tok = TOKEN ? { "X-HML-Token": TOKEN } : {};
    const r = await fetch(via, corpo === undefined ? { cache: "no-store", headers: tok } :
      { method: "POST", headers: { "Content-Type": "application/json", ...tok }, body: JSON.stringify(corpo) });
    if (!r.ok) throw new Error(`${percorso}: HTTP ${r.status}`);
    return r.json();
  }
  // carica un dato una volta sola (forza: di nuovo); se la chiamata manca nel servizio resta null
  async function serve(chiave, via, forza = false) {
    if (!forza && D[chiave] !== undefined) return D[chiave];
    try { D[chiave] = await api(via); } catch (e) { console.warn(e); D[chiave] = null; }
    return D[chiave];
  }
  const VIE = { inizio: "/api/inizio", stato: "/api/stato", hardware: "/api/hardware", driver: "/api/driver", dischi: "/api/dischi",
                piano: "/api/piano", controlli: "/api/controlli", accesso: "/api/accesso", strade: "/api/strade", rete: "/api/rete",
                dest: "/api/rapporto/destinazioni", dopo: "/api/dopo", assist: "/api/assistenza", processori: "/api/processori/dischi",
                pause: "/api/pause/dischi", soloefi: "/api/soloefi?tipo=controlla", imp: "/api/impostazioni", pezzi: "/api/pezzi" };
  const viaUsb = () => "/api/chiavette?strada=" + (strada() === "stambha" ? "stambha" : "hackmate");
  const viaWifi = () => "/api/wifi/reti?scheda=" + encodeURIComponent((D.reteRaw || {}).wifi || "");
  const IN_LINGUA = ["inizio", "hardware", "dischi", "piano", "controlli", "accesso", "strade", "reteRaw", "dest", "usb", "dopo", "processori", "pause", "soloefi", "imp", "pezzi"];

  // ------------------------------------------------------------------ percorsi e pagine
  // il piano di hmlpiano (API.md di F36b), letto nella forma che usano le pagine
  function piano() {
    const r = D.piano;
    if (r && r.strada !== undefined && r.adatto !== undefined) {
      const d = D.driver || {}, ctl = D.controlli || {}, m = ctl.macos || {}, ac = D.accesso || {};
      const rr = r.rete || {};
      const cavo = !!d.network_id && !!d.network;
      return {
        strada: !r.adatto || !r.strada ? "nessuna" : r.strada === "hackmate" ? "tahoe" : r.strada,
        adatto: r.adatto, perche: [r.strada_perche || ""], avvisi: r.avvisi || [], esperti: r.esperti || [],
        driver: r.driver || {}, metal: d.metal, metal_sicuro: !!(r.driver || {}).metal, metal_perche: (r.driver || {}).perche || "",
        rete: { tipo: cavo ? "cavo" : rr.wifi || d.wifi ? "wifi" : "usb", nome: cavo ? (d.network_name || d.network_id) : (d.wifi_name || d.wifi || ""),
                perche: rr.perche || "", wifi_live: rr.wifi_live || "" },
        audio: (r.audio || {}).driver ? { nome: d.audio_codec || "HDA", perche: r.audio.perche } : null, portatile: !!d.laptop,
        processori: (r.processori || {}).valore === "tutti" || !(r.processori || {}).valore ? "tutti" : "1",
        processori_perche: (r.processori || {}).perche || "", processori_n: (d.cpu || {}).threads,
        licenze: { servono: (r.chiedi || []).includes("licenze") || (r.driver || {}).pronti === false, voci: r.licenze_voci || [],
                   testo: (S.opzioni.opengl && d.licenze_testo_opengl) || d.licenze_testo || "" },
        assistenza_mac: r.assistenza !== false, disco: r.disco || null, installa: r.installa || null,
        utente: ac.utente || "anathema", password_base: ac.password_proposta || BASE_PW, utente_modificabile: !!ac.utente_modificabile,
        tahoe: { versione: r.macos_tahoe || (m.recommended || {}).name || "macOS", riga: m.position || 1, chiavetta_min: 4e9 },
        ostacoli: (ctl.controlli || []).filter((c) => c.level === "block").map((c) => ({ titolo: c.title, testo: c.detail, fare: c.fix })),
      };
    }
    // /api/piano non ha risposto (o sta arrivando): nessuna proposta, la persona sceglie da sé
    return { strada: "nessuna", adatto: false, perche: [], ostacoli: [] };
  }
  const strada = () => S.strada || (piano().strada === "nessuna" ? "anathema" : piano().strada);
  const online = () => !!(rete() && rete().online);
  // GET /api/rete di F36b, letta come la usano le pagine
  function rete() {
    const r = D.reteRaw;
    if (!r) return r;
    const net = r.internet, schede = r.schede || [];
    const attiva = schede.find((x) => x.ip);
    return { online: net ? !!net.ok : !!attiva, via: attiva && attiva.wifi ? "wifi" : "cavo", ssid: r.collegata || "",
             stage: net ? net.stage : "", messaggio: net ? net.message : "", orologio_corretto: !!(net && net.clock_fixed),
             apple: net ? net.apple !== false : true, wifi: { presente: !!r.wifi, spento: !!(r.bloccato || {}).hard },
             cavo: { presente: schede.some((x) => !x.wifi), collegato: schede.some((x) => !x.wifi && x.carrier) } };
  }
  // GET /api/controlli più le righe di /api/hardware: il rapporto hardware
  function rapporto() {
    const c = D.controlli;
    if (!c) return c;
    return { worst_level: c.esito || "ok", checks: c.controlli || [], summary: (D.hardware || {}).righe || [], macos: c.macos || {},
             stambha: c.stambha || {}, correzioni: Number(c.correzioni) || 0, errore: c.errore || "" };
  }
  const batteria = () => ((D.inizio || {}).batteria || {});
  function servonoLicenze() {
    const d = D.driver || {};
    if (S.percorso === "auto" && D.imp && Array.isArray(D.imp.chiedi)) return D.imp.chiedi.includes("licenze");
    if (!S.opzioni.intel || !d.name) return false;
    if (S.opzioni.opengl) return true;
    const scelta = (d.scelte || []).find((x) => x.id === (S.opzioni.metal ? "metal" : "schermo"));
    return scelta ? !!scelta.licenze : !!((piano().licenze || {}).servono);
  }
  const licenzeOk = () => !!S.licenzeOk;

  function passi() {
    if (!S.percorso) return ["lingua", "home"];
    const st = strada();
    if (S.percorso === "auto") {
      if (piano().strada === "nessuna" && !S.strada) return ["analisi"];
      if (st === "anathema") return ["analisi", "sistema", "disco", "accesso", "impostazioni", "installazione", "fine"];
      if (st === "tahoe") return ["analisi", "sistema", ...(online() && S.pagina !== "internet" ? [] : ["internet"]), "chiavetta", "riepilogo-t", "strumento", "dopo"];
      return ["analisi"];
    }
    if (st === "anathema") return ["sistema", "computer", "disco", "grafica", "rete-mac", "accesso", "riepilogo", "installazione", "fine"];
    if (st === "tahoe" || st === "stambha") return ["sistema", "computer", "internet", "chiavetta", "riepilogo-t", "strumento", "dopo"];
    return ["sistema", "computer", "efi", "efi-fine"];
  }
  const indice = () => passi().indexOf(S.pagina);
  const bloccato = () => ["installazione", "fine", "dopo"].includes(S.pagina) ||
    (S.pagina === "strumento" && !!D.strumentoAperto);

  // ------------------------------------------------------------------ dischi (come in F35a)
  const disco = () => (D.dischi || []).find((d) => d.dev === S.scelta.disco) || null;
  const posti = (d) => (d && (d.places || (d.free && !Array.isArray(d.free) ? d.free : null))) || null;
  const minimo = () => (D.stato && D.stato.spazio_minimo) || 36_507_222_016;

  function modiPossibili(d) {
    const p = posti(d);
    const liberi = p && p.gpt ? (p.free || []).filter((x) => x.ok) : [];
    const parti = p && p.gpt && S.percorso !== "auto" ? (p.parts || []).filter((x) => x.ok) : [];
    return { intero: true, libero: liberi.length > 0, partizione: parti.length > 0, liberi, parti, p };
  }
  function sceltaDove() {
    const d = disco();
    if (!d) return null;
    const m = modiPossibili(d);
    if (S.scelta.modo === "libero" && m.libero) return { modo: "libero", spazio: m.liberi[Math.min(S.scelta.libero, m.liberi.length - 1)] };
    if (S.scelta.modo === "partizione" && m.partizione) return { modo: "partizione", parte: m.parti.find((x) => x.n === S.scelta.parte) || m.parti[0] };
    return { modo: "intero" };
  }
  // il disco consigliato nell'automatica: vuoto, poi con spazio libero (non si cancella niente), poi il primo
  function discoConsigliato() {
    const ok = (D.dischi || []).filter((d) => d.ok);
    return ok.find((d) => d.empty && !d.usb) || ok.find((d) => modiPossibili(d).libero && !d.usb) || ok.find((d) => d.empty) ||
      ok.find((d) => modiPossibili(d).libero) || ok[0] || null;
  }
  function testoParte(p) { return [p.dev, p.what, p.label ? `«${p.label}»` : "", misura(p.size)].filter(Boolean).join(" "); }

  // ------------------------------------------------------------------ componenti (il tuo computer)
  function componenti() {
    const d = D.driver || {}, hw = D.hardware || {};
    const c = [];
    if (d.name) {
      c.push({ icona: "grafica", titolo: t("c_grafica"), nome: d.name, stato: d.needs_mb ? "sp" : "ok",
               testo: d.needs_mb ? t("g_memoria", { nome: d.name, mb: d.needs_mb }) : t("g_ok", { nome: d.name }) });
      const metal = d.metal || "never";
      c.push({ icona: "grafica", titolo: t("c_metal"), nome: "Metal", stato: metal === "no" || metal === "never" ? "no" : "sp",
               testo: metal === "no" ? t("m_no") : metal === "never" ? t("m_mai") : t("m_si") });
    } else {
      c.push({ icona: "grafica", titolo: t("c_grafica"), nome: hw.grafica || "—", stato: "no", testo: t("g_no") });
    }
    const reteNome = d.network_name || (d.network === "re" ? "Realtek" : d.network === "alc" ? "Killer / Atheros" : "Ethernet");
    const conCavo = d.network && d.network_id;
    c.push({ icona: "rete", titolo: t("c_rete"), nome: conCavo ? reteNome : "—", stato: conCavo ? "ok" : "no",
             testo: conCavo ? t("r_ok", { nome: reteNome }) : t("r_no") });
    c.push({ icona: "wifi", titolo: t("c_wifi"), nome: d.wifi ? (d.wifi_name || d.wifi) : "—", stato: d.wifi ? "ok" : "assente",
             testo: d.wifi ? t("w_ok", { nome: d.wifi_name || "Wi-Fi" }) : t("w_no") });
    c.push({ icona: "audio", titolo: t("c_audio"), nome: d.audio ? (d.audio_codec || "HDA") : "—", stato: d.audio ? "ok" : "sp",
             testo: d.audio ? t("a_ok", { nome: d.audio_codec || "HDA" }) : t("a_no") });
    const cpu = d.cpu || {};
    const n = cpu.threads || cpu.cores || 0;
    const tutti = (cpu.default || "tutti") === "tutti";
    c.push({ icona: "processore", titolo: t("c_processori"), nome: hw.processore || "", stato: tutti ? "ok" : "sp",
             testo: tutti ? t("p_ok", { n: n || "?" }) : t("p_uno") });
    return c;
  }
  const STATO_ICONA = { ok: "ok", sp: "attenzione", no: "no", assente: "niente", info: "niente" };
  const STATO_TESTO = { ok: "s_ok", sp: "s_sperimentale", no: "s_no", assente: "s_assente", info: "s_info" };
  const LIVELLO = { ok: "ok", warn: "sp", block: "no", info: "info" };

  function schedaPc() {
    const hw = D.hardware || {};
    return `<div class="scheda-pc">
        <span class="scheda-pc-icona">${ic("computer")}</span>
        <div><div class="scheda-pc-nome">${h(hw.modello || "")}</div>
          <div class="scheda-pc-sotto">${[hw.processore, hw.memoria, hw.grafica].filter(Boolean).map(h).join('<span class="punto">·</span>')}</div></div>
      </div>`;
  }
  function avvisoBatteria() {
    const b = batteria();
    if (!b.laptop || b.ac !== false) return "";
    return `<div class="avviso">${ic("batteria")}<div>${h(t("h_batteria", { pc: b.percent ?? "?" }))}</div></div>`;
  }
  function interruttore(chiave, on, disattivo = false) {
    return `<button class="interruttore" role="switch" aria-checked="${on}" data-opzione="${chiave}" ${disattivo ? "disabled" : ""}>
      <span class="manopola"></span></button>`;
  }
  const caricamento = () => `<div class="vuoto-stato"><span class="ruota grande"></span><p>${h(t("caricamento"))}</p></div>`;

  // ------------------------------------------------------------------ pagine: lingua e inizio
  function vistaLingua() {
    const voce = (l, nome, sotto) => `<button class="scelta-grande ${S.lingua === l ? "scelta" : ""}" role="radio" aria-checked="${S.lingua === l}" data-lingua-pag="${l}">
        <span class="scelta-sigla">${l.toUpperCase()}</span><span class="scelta-testo"><strong>${nome}</strong><span>${sotto}</span></span>
        <span class="radio" aria-hidden="true"></span></button>`;
    const tastiere = ((D.inizio || {}).tastiere || []).slice(0, 6);
    return `<div class="eroe">
      <div class="eroe-logo">${ICONE.logo}</div>
      <h1 class="eroe-titolo" id="titolo" tabindex="-1">Benvenuto · Welcome</h1>
      <p class="eroe-testo">${h(t("lg_testo"))}</p>
      <div class="scelte-lingua" role="radiogroup" aria-label="${h(t("lingua"))}">
        ${voce("it", "Italiano", "macOS in italiano")}${voce("en", "English", "macOS in English")}
      </div>
      ${tastiere.length ? `<div class="tastiere"><span class="tastiere-titolo">${h(t("lg_tastiera"))}</span>
        <div class="segm" role="radiogroup" aria-label="${h(t("lg_tastiera"))}">${tastiere.map(([k, nome]) => `<button class="segm-voce ${S.tastiera === k ? "attiva" : ""}" role="radio" aria-checked="${S.tastiera === k}" data-tastiera="${h(k)}" tabindex="${S.tastiera === k ? 0 : -1}">${h(nome)}</button>`).join("")}</div></div>` : ""}
      <p class="nota-legale">${h(t("b_nota"))}</p></div>`;
  }

  function vistaHome() {
    const st = D.stato || {}, re = rete(), b = batteria();
    const chip = (ok, testo, livello) => `<span class="pillola ${ok ? "verde" : livello || "gialla"}">${ic(ok ? "ok" : "attenzione")}${h(testo)}</span>`;
    const chips = [
      st.pronto !== undefined ? chip(st.pronto, st.pronto ? (st.dove === "area" ? t("b_pronto_area") : t("b_pronto")) : t("h_non_pronto")) : "",
      re ? chip(re.online, re.online ? t(re.via === "wifi" ? "h_rete_wifi" : "h_rete_cavo", { nome: re.ssid || "" }) : t("h_rete_no")) : "",
      b.laptop && b.ac === false ? chip(false, t("h_batteria_breve", { pc: b.percent ?? "?" })) : "",
    ].join("");
    const carta = (k, icona, titolo, punti, etichetta) => `
      <button class="percorso ${S.sceltaHome === k ? "scelto" : ""}" role="radio" aria-checked="${S.sceltaHome === k}" data-percorso="${k}">
        <span class="percorso-testa"><span class="percorso-icona tinta-${k === "auto" ? "blu" : "verde"}">${ic(icona)}</span>
          ${etichetta ? `<span class="etichetta e-verde">${h(etichetta)}</span>` : ""}<span class="radio" aria-hidden="true"></span></span>
        <strong class="percorso-titolo">${h(titolo)}</strong>
        <ul class="percorso-punti">${punti.map((p) => `<li>${ic("ok")}<span>${h(p)}</span></li>`).join("")}</ul>
      </button>`;
    return `<div class="eroe eroe-home">
      <h1 class="eroe-titolo piccolo-titolo" id="titolo" tabindex="-1">${h(t("h_titolo"))}</h1>
      <p class="eroe-testo">${h(t("h_testo"))}</p>
      <div class="eroe-stato">${chips}</div>
      <div class="percorsi" role="radiogroup" aria-label="${h(t("h_titolo"))}">
        ${carta("auto", "bacchetta", t("h_auto"), [t("h_auto_1"), t("h_auto_2"), t("h_auto_3")], t("o_consigliato"))}
        ${carta("esperti", "esperti", t("h_esperti"), [t("h_esperti_1"), t("h_esperti_2"), t("h_esperti_3")])}
      </div>
      <p class="nota-legale">${h(t("h_servizi"))}</p>
      <p class="nota-legale"><button class="collegamento in-linea" data-azione="semplice">${ic("installa")}${h(t("h_semplice"))}</button></p></div>`;
  }

  // ------------------------------------------------------------------ automatica: il piano
  function rigaPiano(icona, titolo, valore, perche, stato, et) {
    return `<li class="comp stato-${stato}"><span class="comp-icona">${ic(icona)}</span>
      <div class="comp-testo"><div class="comp-riga"><span class="comp-titolo">${h(titolo)}</span><span class="comp-nome">${h(valore)}</span></div>
      ${perche ? `<p>${h(perche)}</p>` : ""}</div>
      <span class="distintivo d-${stato}">${ic(STATO_ICONA[stato])}${h(et || t(stato === "ok" ? "a_acceso" : stato === "assente" ? "a_spento" : STATO_TESTO[stato]))}</span></li>`;
  }

  // ------------------------------------------------------------------ il tuo computer: ogni pezzo e cosa si installa
  function rigaHw(re) {
    const r = ((D.hardware || {}).righe || []).find(([k]) => re.test(k));
    return r && r[1] && r[1] !== "—" ? r[1].replace(/\s*\[[0-9a-f:]+\]\s*$/i, "") : "";
  }
  // GET /api/piano «pezzi» (richiesta a F36b); senza, le stesse regole qui, dalle scelte accese
  function pezzi() {
    const pi = piano(), d = D.driver || {}, hw = D.hardware || {}, o = S.opzioni, st = strada();
    const dalServizio = Array.isArray(D.pezzi) ? D.pezzi : (D.piano || {}).pezzi;
    if (Array.isArray(dalServizio) && dalServizio.length && strada() === (piano().strada === "nessuna" ? strada() : piano().strada)) {
      // GET /api/pezzi di F36b: stato «si», «no» (con motivo) o «da_scegliere» (i dischi)
      return dalServizio.map((x) => ({ icona: { processore: "processore", grafica: "grafica", rete: "rete", wifi: "wifi", audio: "audio", disco: "disco", portatile: "batteria" }[x.tipo] || "computer",
        titolo: t("pz_" + x.tipo), nome: x.nome || "", azione: x.cosa || "", ok: x.stato !== "no", scegliere: x.stato === "da_scegliere", perche: x.motivo || "" }));
    }
    const out = [];
    const n = (d.cpu || {}).threads || (d.cpu || {}).cores || "";
    const ana = st === "anathema" && pi.strada !== "nessuna" || (st === "anathema" && !!d.name);
    if (pi.strada === "nessuna") {
      out.push({ icona: "processore", titolo: t("pz_processore"), nome: hw.processore || "", ok: !(pi.ostacoli || []).some((x) => /AVX|processor/i.test(x.titolo)), azione: "", perche: "" });
      out.push({ icona: "grafica", titolo: t("pz_grafica"), nome: hw.grafica || "", ok: false, azione: "", perche: ((pi.ostacoli || [])[0] || {}).titolo || t("pz_no_grafica") });
    } else if (ana) {
      out.push({ icona: "processore", titolo: t("pz_processore"), nome: hw.processore || "", ok: true,
                 azione: o.proc === "tutti" ? t("pz_proc_tutti", { n }) : t("pz_proc_uno") });
      out.push(d.name ? { icona: "grafica", titolo: t("pz_grafica"), nome: d.name, ok: o.intel,
                          azione: o.intel ? (o.metal ? t("pz_grafica_metal") : t("pz_grafica_driver")) + (o.opengl ? " + OpenGL" : "") : "", perche: o.intel ? "" : t("pz_spento") }
                      : { icona: "grafica", titolo: t("pz_grafica"), nome: hw.grafica || "", ok: false, perche: t("pz_no_grafica") });
      const cavo = d.network_id ? (d.network_name || d.network_id) : rigaHw(/rete cablata|wired/i);
      out.push({ icona: "rete", titolo: t("pz_rete"), nome: cavo || "—", ok: !!d.network_id && o.reteAudio && o.intel,
                 azione: d.network_id && o.reteAudio && o.intel ? t("pz_rete_driver") : "",
                 perche: !d.network_id ? (cavo ? t("pz_rete_no") : t("pz_rete_usb")) : t("pz_spento") });
      const wf = d.wifi ? (d.wifi_name || d.wifi) : rigaHw(/wi-?fi/i);
      out.push({ icona: "wifi", titolo: t("pz_wifi"), nome: wf || "—", ok: !!d.wifi && o.reteAudio && o.intel,
                 azione: d.wifi && o.reteAudio && o.intel ? t("pz_wifi_driver") : "", perche: !d.wifi ? (wf ? t("pz_wifi_no") : t("pz_assente")) : t("pz_spento") });
      out.push({ icona: "audio", titolo: t("pz_audio"), nome: d.audio_codec || rigaHw(/^audio/i) || "—", ok: !!d.audio && o.reteAudio && o.intel,
                 azione: d.audio && o.reteAudio && o.intel ? t("pz_audio_driver") : "", perche: !d.audio ? t("pz_audio_no") : t("pz_spento") });
      if (d.laptop) out.push({ icona: "batteria", titolo: t("pz_portatile"), nome: t("pz_portatile_nome"), ok: o.laptop && o.intel, azione: o.laptop && o.intel ? t("pz_portatile_driver") : "", perche: t("pz_spento") });
    } else {
      // Tahoe con OpenCore: quello che la chiavetta prepara da sola
      out.push({ icona: "processore", titolo: t("pz_processore"), nome: hw.processore || "", ok: true, azione: t("pz_tahoe_ok", { nome: (pi.tahoe || {}).versione || "macOS Tahoe 26" }) });
      out.push({ icona: "grafica", titolo: t("pz_grafica"), nome: hw.grafica || "", ok: true, azione: t("pz_tahoe_grafica") });
      const cavo = rigaHw(/rete cablata|wired/i);
      if (cavo) out.push({ icona: "rete", titolo: t("pz_rete"), nome: cavo, ok: true, azione: t("pz_rete_driver") });
      const au = rigaHw(/^audio/i);
      if (au) out.push({ icona: "audio", titolo: t("pz_audio"), nome: au, ok: true, azione: t("pz_audio_driver") });
    }
    const dischi = (D.dischi || []).filter((x) => x.ok);
    if (st === "anathema" && pi.strada !== "nessuna" && D.dischi) {
      out.push({ icona: "disco", titolo: t("pz_dischi"), nome: dischi.map((x) => x.model).join(", ") || "—", ok: dischi.length > 0,
                 azione: dischi.length ? t("pz_dischi_scegli") : "", perche: t("d_nessuno", { gb: misura(minimo()) }) });
    }
    return out;
  }

  function vistaAnalisi() {
    if (!D.hardware || D.piano === undefined || D.driver === undefined) return caricamento();
    const pi = piano(), st = strada();
    let verdetto;
    if (pi.strada === "nessuna") {
      verdetto = `<div class="verdetto no">${ic("no")}<div><strong>${h(t("a_v_nessuna"))}</strong><span>${h((pi.perche || [])[0] || "")}</span></div></div>`;
    } else {
      const nome = st === "tahoe" ? ((pi.tahoe || {}).versione || "macOS Tahoe 26") : NOME_27;
      verdetto = `<div class="verdetto ok">${ic("ok")}<div><strong>${h(t("a_v_puo", { nome }))}</strong><span>${h(t("a_v_puo_testo"))}</span></div></div>`;
    }
    const righe = pezzi().map((x) => `
      <li class="pezzo ${x.ok ? "si" : "no"}"><span class="comp-icona">${ic(x.icona)}</span>
        <div class="pezzo-cosa"><span class="comp-titolo">${h(x.titolo)}</span><span class="comp-nome">${h(x.nome)}</span></div>
        <span class="pezzo-freccia">${ic("freccia")}</span>
        <div class="pezzo-azione">${x.ok && x.azione ? `${ic(x.scegliere ? "disco" : "ok", x.scegliere ? "c-blu" : "c-verde")}<span>${h(x.azione)}</span>` : `${ic("niente")}<span class="tenue">${h(x.perche || t("pz_niente"))}</span>`}</div></li>`).join("");
    const avvisiPiano = (pi.avvisi || []).map((x) => `<div class="avviso">${ic("attenzione")}<div>${h(x)}</div></div>`).join("");
    const bottoni = pi.strada === "nessuna" ? `<div class="bottoni-riga">
        <button class="bottone" data-servizio="assistenza">${ic("assistenza")}${h(t("a_chiedi_aiuto"))}</button>
        <button class="bottone" data-azione="a-esperti">${ic("esperti")}${h(t("a_prova_esperti"))}</button></div>` : "";
    return `${schedaPc()}${avvisoBatteria()}${verdetto}${avvisiPiano ? `<div class="avvisi sotto-verdetto">${avvisiPiano}</div>` : ""}
      <div class="pezzi-testa"><span>${h(t("pz_trovato"))}</span><span>${h(t("pz_installo"))}</span></div>
      <ul class="pezzi">${righe}</ul>
      <div class="legenda"><button class="bottone piccolo-b" data-servizio="rapporto">${ic("rapporto")}${h(t("a_rapporto_completo"))}</button>
        ${pi.strada !== "nessuna" && S.percorso === "auto" ? `<span class="tenue spinto">${h(t("a_cambia_nota"))}</span>
        <button class="collegamento" data-azione="a-esperti">${h(t("a_cambia"))} ${ic("freccia")}</button>` : ""}</div>${bottoni}`;
  }

  // ------------------------------------------------------------------ la scelta del sistema: solo i nomi
  function vistaSistema() {
    if (D.controlli === undefined || D.strade === undefined) return caricamento();
    const pi = piano(), st = D.stato || {}, d = D.driver || {};
    const sv = {};
    ((D.strade || {}).strade || []).forEach((x) => { sv[x.id === "hackmate" ? "tahoe" : x.id] = x; });
    const consigliata = pi.strada === "nessuna" ? "" : pi.strada;
    const nonQui = { anathema: !st.pronto ? t("s_27_non_pronto") : !d.name ? t("s_27_no_grafica") : "",
                     tahoe: (sv.tahoe || {}).esito === "non_adatta" ? t("s_26_no") : "" };
    const carta = (k, nome, testo) => {
      const sel = S.strada === k;
      return `<button class="percorso sistema-carta ${sel ? "scelto" : ""}" role="radio" aria-checked="${sel}" data-strada="${k}" tabindex="${sel ? 0 : -1}">
        <span class="percorso-testa"><span class="sistema-nome">${h(nome)}</span><span class="radio" aria-hidden="true"></span></span>
        ${consigliata === k ? `<span class="etichetta e-verde sistema-tag">${h(t("s_per_te"))}</span>` : ""}
        <span class="sistema-testo">${h(testo)}</span>
        ${nonQui[k] ? `<span class="sistema-no">${ic("attenzione")}${h(nonQui[k])}</span>` : ""}</button>`;
    };
    const altre = S.percorso === "esperti" ? `<h2 class="titoletto">${h(t("s_altre"))}</h2>
      <div class="strade" role="radiogroup">${[["stambha", "strade", t("s_stambha_breve"), t("s_stambha_breve_testo")], ["soloefi", "cartella", t("s_soloefi"), t("s_soloefi_testo")]].map(([k, icona, titolo, testo]) => `
        <button class="strada ${S.strada === k ? "scelta" : ""}" role="radio" aria-checked="${S.strada === k}" data-strada="${k}" tabindex="${S.strada === k ? 0 : -1}">
          <span class="disco-icona">${ic(icona)}</span><span class="disco-testo"><span class="disco-riga"><span class="disco-nome">${h(titolo)}</span></span>
          <span class="disco-meta">${h(testo)}</span></span><span class="radio" aria-hidden="true"></span></button>`).join("")}</div>` : "";
    // nell'automatica macOS 27 si sceglie solo se si può installare davvero (copia pronta e grafica Intel con i driver);
    // con la ISO semplice al suo posto c'è solo il collegamento alla guida testuale, dove si costruisce o si importa
    const auto27no = S.percorso === "auto" && !!nonQui.anathema;
    if (auto27no && S.strada === "anathema") S.strada = consigliata === "tahoe" ? "tahoe" : "";
    const nome26 = (sv.tahoe || {}).titolo || (pi.tahoe || {}).versione || "macOS Tahoe 26";
    return `<div class="percorsi sistemi" role="radiogroup" aria-label="${h(t("p_sistema"))}">
        ${auto27no ? "" : carta("anathema", NOME_27, t("s_27_testo"))}${carta("tahoe", nome26, t("s_26_testo"))}</div>
      ${auto27no ? `<div class="avvisi"><div class="avviso tenue">${ic("attenzione")}<div>${h(nonQui.anathema)}
        ${!st.pronto ? `<button class="collegamento in-linea" data-esci="anathema">${h(t("s_prepara_27"))}</button>` : ""}</div></div></div>` : ""}
      ${!auto27no && S.strada === "anathema" && !st.pronto ? `<div class="avvisi"><div class="avviso">${ic("attenzione")}<div>${h(t("s_anathema_prepara"))}
        <button class="collegamento in-linea" data-esci="anathema">${h(t("s_apri_guida"))}</button></div></div></div>` : ""}
      ${altre}`;
  }

  // ------------------------------------------------------------------ il tuo computer (esperti)
  function vistaComputer() {
    if (strada() !== "anathema") return vistaRapporto(false);
    if (!D.hardware || D.driver === undefined) return caricamento();
    const hw = D.hardware || {};
    const righe = componenti().map((c) => `
      <li class="comp stato-${c.stato}">
        <span class="comp-icona">${ic(c.icona)}</span>
        <div class="comp-testo">
          <div class="comp-riga"><span class="comp-titolo">${h(c.titolo)}</span><span class="comp-nome">${h(c.nome)}</span></div>
          <p>${h(c.testo)}</p>
        </div>
        <span class="distintivo d-${c.stato}">${ic(STATO_ICONA[c.stato])}${h(t(STATO_TESTO[c.stato]))}</span>
      </li>`).join("");
    const dettagli = (hw.righe || []).map(([k, v]) => `<div class="dett-riga"><dt>${h(k)}</dt><dd>${h(v)}</dd></div>`).join("");
    return `${schedaPc()}
      <ul class="elenco-comp">${righe}</ul>
      <div class="legenda">
        <span>${ic("ok", "c-verde")}${h(t("c_legenda_ok"))}</span>
        <span>${ic("attenzione", "c-giallo")}${h(t("c_legenda_sp"))}</span>
        <span>${ic("no", "c-rosso")}${h(t("c_legenda_no"))}</span>
        <button class="collegamento" data-azione="dettagli" aria-expanded="${S.dettagli}">${h(t("c_dettagli"))} ${ic("freccia", S.dettagli ? "giu" : "")}</button>
      </div>
      ${S.dettagli ? `<dl class="dettagli">${dettagli}</dl>` : ""}`;
  }

  // ------------------------------------------------------------------ disco
  function tipoSegmento(p) {
    const w = (p.what || "").toLowerCase();
    if (/efi|msr|ripristino|recovery|swap/.test(w)) return "sys";
    if (/ntfs|bitlocker|exfat/.test(w)) return "win";
    if (/apfs|hfs/.test(w)) return "mac";
    if (/ext|btrfs|xfs|linux/.test(w)) return "lin";
    return "alt";
  }
  function barra(d) {
    const p = posti(d);
    const dove = sceltaDove();
    let seg = [];
    if (p && p.gpt && (p.parts || []).length) {
      seg = p.parts.map((x) => ({ k: tipoSegmento(x), nome: x.label || x.what, size: x.size, start: x.start, parte: x }));
      (p.free || []).forEach((x, i) => seg.push({ k: "libero", nome: t("d_spazio"), size: x.size, start: x.start, libero: x, i }));
      seg.sort((a, b) => a.start - b.start);
    } else {
      seg = [{ k: d.empty ? "libero" : "alt", nome: d.empty ? t("d_vuoto") : (d.contents[0] || ""), size: d.size }];
    }
    if (dove.modo === "intero") seg = [{ k: "nuovo", nome: t("d_qui"), size: d.size, nuovo: true }];
    const tot = seg.reduce((a, s) => a + s.size, 0) || 1;
    let pesi = seg.map((s) => Math.max(1.4, (s.size / tot) * 100));
    const somma = pesi.reduce((a, b) => a + b, 0);
    pesi = pesi.map((x) => (x / somma) * 100);
    const celle = seg.map((s, i) => {
      const nuovo = s.nuovo || (dove.modo === "libero" && s.libero && s.libero === dove.spazio) ||
                    (dove.modo === "partizione" && s.parte && s.parte === dove.parte);
      const k = nuovo ? "nuovo" : s.k;
      const etichetta = pesi[i] > 11 ? `<span class="seg-nome">${h(nuovo && !s.nuovo ? t("d_qui") : s.nome)}</span><span class="seg-misura">${h(misura(s.size))}</span>` : "";
      return `<div class="seg seg-${k}" data-base="${pesi[i].toFixed(3)}" title="${h(s.nome + " · " + misura(s.size))}">${etichetta}</div>`;
    }).join("");
    const legenda = dove.modo === "intero" ? "" : seg.filter((s, i) => pesi[i] <= 11).map((s) =>
      `<span class="leg"><i class="pallino seg-${s.k}"></i>${h(s.nome)} · ${h(misura(s.size))}</span>`).join("");
    return `<div class="barra" role="img" aria-label="${h(seg.map((s) => s.nome + " " + misura(s.size)).join(", "))}">${celle}</div>
      ${legenda ? `<div class="barra-legenda">${legenda}</div>` : ""}`;
  }
  function vistaDisco() {
    const dischi = D.dischi;
    if (!dischi) return caricamento();
    if (!dischi.some((d) => d.ok)) {
      return `<div class="vuoto-stato">${ic("disco")}<p>${h(t("d_nessuno", { gb: misura(minimo()) }))}</p>
        <button class="bottone" data-azione="cerca">${h(t("d_cerca"))}</button></div>`;
    }
    const cons = S.percorso === "auto" ? discoConsigliato() : null;
    const schede = dischi.map((d) => {
      const icona = d.kind === "usb" ? "usb" : d.kind === "nvme" ? "nvme" : "ssd";
      const sel = d.dev === S.scelta.disco;
      const chips = [];
      if (cons && cons.dev === d.dev) chips.push(`<span class="etichetta e-verde">${h(t("o_consigliato"))}</span>`);
      if (d.windows) chips.push(`<span class="etichetta e-win">${h(t("d_con_windows"))}</span>`);
      if (d.macos) chips.push(`<span class="etichetta e-mac">${h(t("d_con_macos"))}</span>`);
      if (d.empty) chips.push(`<span class="etichetta e-vuoto">${h(t("d_vuoto"))}</span>`);
      if (!d.ok) chips.push(`<span class="etichetta e-no">${ic("lucchetto")}${h(t("d_non_disponibile"))}</span>`);
      const sotto = d.ok ? (d.contents || []).join(" · ") : d.why;
      return `<button class="disco ${sel ? "scelto" : ""} ${d.ok ? "" : "spento"}" role="radio" aria-checked="${sel}"
          ${d.ok ? `data-disco="${h(d.dev)}" tabindex="${sel || (!S.scelta.disco && d === dischi[0]) ? 0 : -1}"` : 'disabled aria-disabled="true"'}>
        <span class="disco-icona">${ic(icona)}</span>
        <span class="disco-testo">
          <span class="disco-riga"><span class="disco-nome">${h(d.model || d.name)}</span>${chips.join("")}</span>
          <span class="disco-meta">${h(misura(d.size))}<span class="punto">·</span>${h(t("tipo_" + (d.kind || "sata")))}<span class="punto">·</span><span class="mono">${h(d.name)}</span></span>
          ${sotto ? `<span class="disco-sotto ${d.ok ? "" : "perche"}">${h(sotto)}</span>` : ""}
        </span>
        ${d.ok ? '<span class="radio" aria-hidden="true"></span>' : ""}
      </button>`;
    }).join("");
    const pd = S.percorso === "auto" ? piano().disco : null;
    return `${pd && pd.perche ? `<div class="avviso tenue primo-avviso">${ic("bacchetta")}<div>${h(pd.perche)}</div></div>` : ""}
      <div class="dischi" role="radiogroup" aria-label="${h(t("p_disco"))}">${schede}</div>${pannelloDisco()}
      <p class="tenue piccolo nota-sotto">${h(t("d_manca"))}</p>`;
  }
  function pannelloDisco() {
    const d = disco();
    if (!d) return "";
    const m = modiPossibili(d);
    const dove = sceltaDove();
    const modi = S.percorso === "auto" ? ["intero", "libero"] : ["intero", "libero", "partizione"];
    const segm = modi.map((k) => {
      const ok = m[k];
      const on = dove.modo === k;
      return `<button class="segm-voce ${on ? "attiva" : ""}" role="radio" aria-checked="${on}" data-modo="${k}"
        ${ok ? `tabindex="${on ? 0 : -1}"` : 'disabled aria-disabled="true"'}>${h(t("d_" + k))}</button>`;
    }).join("");
    let scelte = "";
    if (dove.modo === "libero" && m.liberi.length > 1) {
      scelte = `<div class="righe-scelta" role="radiogroup">${m.liberi.map((x, i) => `
        <button class="riga-scelta ${dove.spazio === x ? "scelta" : ""}" role="radio" aria-checked="${dove.spazio === x}" data-libero="${i}">
          <span class="radio"></span>${h(t("d_spazio_n", { gb: misura(x.size) }))}</button>`).join("")}</div>`;
    }
    if (dove.modo === "partizione") {
      scelte = `<div class="righe-scelta" role="radiogroup">${(m.p.parts || []).map((x) => {
        const on = dove.parte && dove.parte.n === x.n;
        return `<button class="riga-scelta ${on ? "scelta" : ""} ${x.ok ? "" : "spenta"}" role="radio" aria-checked="${!!on}"
          ${x.ok ? `data-parte="${x.n}"` : "disabled"}><span class="radio"></span>
          <span class="riga-scelta-testo"><span>${h(testoParte(x))}</span>${x.ok ? "" : `<small>${h(x.why)}</small>`}</span></button>`;
      }).join("")}</div>`;
    }
    const avvisi = [];
    const p = m.p;
    if (dove.modo === "intero") {
      if (!d.empty) avvisi.push(`<div class="avviso rosso">${ic("cestino")}<div><strong>${h(t("d_tutto_via"))}</strong>` +
        `${d.windows ? ` ${h(t("d_via_windows"))}` : ""}${d.macos ? ` ${h(t("d_via_macos"))}` : ""}` +
        `${(d.contents || []).length ? `<span class="sotto">${h(d.contents.join(" · "))}</span>` : ""}</div></div>`);
      if (p && !p.gpt && p.why && !d.empty) avvisi.push(`<div class="avviso">${ic("attenzione")}<div>${h(t("d_solo_intero", { perche: p.why }))}</div></div>`);
      if (S.percorso === "auto" && !d.empty && !m.libero) avvisi.push(`<div class="avviso tenue">${ic("esperti")}<div>${h(t("d_auto_partizione"))}</div></div>`);
    } else {
      const resta = (p.keep || []).filter((k) => !(dove.modo === "partizione" && dove.parte && k.startsWith(dove.parte.dev + " ")));
      if (dove.modo === "partizione") {
        avvisi.push(`<div class="avviso rosso">${ic("cestino")}<div><strong>${h(testoParte(dove.parte))}</strong> — ${h(t("r_cancella").toLowerCase())}</div></div>`);
      }
      if (resta.length) avvisi.push(`<div class="avviso verde">${ic("scudo")}<div>${h(t("d_resta", { cosa: resta.join(", ") }))}</div></div>`);
      avvisi.push(`<div class="avviso tenue">${ic("chiave")}<div>${h(p.esp ? t("d_efi_usa") : t("d_efi_nuova"))}</div></div>`);
    }
    if ((d.open || []).length) avvisi.push(`<div class="avviso tenue">${ic("attenzione")}<div>${h(t("d_aperte", { cosa: d.open.join(", ") }))}</div></div>`);
    return `<div class="pannello" id="pannello-disco">
      <div class="pannello-testa"><h2>${h(t("d_come"))}</h2>
        <div class="segm" role="radiogroup" aria-label="${h(t("d_come"))}">${segm}</div></div>
      <p class="spiega">${h(t("d_" + dove.modo + "_spiega"))}</p>
      ${barra(d)}
      ${scelte}
      <div class="avvisi">${avvisi.join("")}</div>
    </div>`;
  }

  // ------------------------------------------------------------------ esperti: grafica, rete, avvio e accesso
  function vistaGrafica() {
    const d = D.driver || {}, o = S.opzioni, pi = piano();
    const metalOk = d.name && !["no", "never"].includes(d.metal || "never");
    if (!d.name) return `<div class="lista-inset"><div class="riga-opz spenta"><div class="riga-opz-testo"><div class="riga-opz-titolo">${h(t("o_intel"))}</div><p>${h(t("g_no"))}</p></div></div></div>`;
    const accel = { desktop: t("g_metal_desktop"), shaders: t("g_metal_shaders"), never: t("m_mai") }[d.metal] || t("m_no");
    return `
      <section class="gruppo"><h2>${ic("grafica")}${h(t("o_grafica"))} · ${h(d.name)}</h2><div class="lista-inset">
      <div class="riga-opz"><div class="riga-opz-testo"><div class="riga-opz-titolo">${h(t("o_intel"))}<span class="etichetta e-verde">${h(t("o_consigliato"))}</span></div>
        <p>${h(t("o_intel_spiega", { nome: d.name }))} ${h(d.simulated ? t("g_simulatore") : t("g_mai"))}</p></div>${interruttore("intel", o.intel)}</div>
      <div class="riga-opz ${!o.intel || !metalOk ? "spenta" : ""}"><div class="riga-opz-testo"><div class="riga-opz-titolo">${h(t("o_metal"))}<span class="etichetta e-giallo">${h(t("o_sperimentale"))}</span>${pi.metal_sicuro ? `<span class="etichetta e-verde">${h(t("g_provato_vero"))}</span>` : ""}</div>
        <p>${h(accel)}</p></div>${interruttore("metal", o.intel && metalOk && o.metal, !o.intel || !metalOk)}</div>
      <div class="riga-opz ${!o.intel || !d.opengl ? "spenta" : ""}"><div class="riga-opz-testo"><div class="riga-opz-titolo">${h(t("o_opengl"))}<span class="etichetta e-giallo">${h(t("o_sperimentale"))}</span></div>
        <p>${h(d.opengl ? t("g_opengl_lungo") : t("o_non_disponibile"))}</p></div>${interruttore("opengl", o.intel && d.opengl && o.opengl, !o.intel || !d.opengl)}</div>
      </div></section>
      <div class="avvisi">
        <div class="avviso tenue">${ic("computer")}<div>${h(d.laptop ? t("g_dove_portatile") : t("g_dove_fisso"))}</div></div>
        ${d.needs_mb ? `<div class="avviso">${ic("attenzione")}<div>${h(t("g_memoria", { nome: d.name, mb: d.needs_mb }))}</div></div>` : ""}
        ${servonoLicenze() ? `<div class="avviso tenue">${ic("licenza")}<div>${h(t("a_licenze_dopo"))}</div></div>` : ""}
        <div class="avviso tenue">${ic("aggiorna")}<div>${h(t("g_rifare"))}</div></div>
      </div>`;
  }

  function campiWifi() {
    const o = S.opzioni, pi = piano(), live = (pi.rete || {}).wifi_live || "";
    const corta = o.wifiPass && o.wifiPass.length < 8;
    const stessa = live ? `<div class="riga-opz pad0"><div class="riga-opz-testo"><div class="riga-opz-titolo">${h(t("w_stessa", { rete: live }))}</div>
        <p>${h(t("w_stessa_testo"))}</p></div>${interruttore("wifiStessa", o.wifiStessa)}</div>` : "";
    if (live && o.wifiStessa) return stessa;
    return `${stessa}
      <div class="campi">
        <label class="campo"><span>${h(t("o_wifi_nome"))}</span><input id="wifi-nome" type="text" autocomplete="off" spellcheck="false" value="${h(o.wifiNome)}" maxlength="32"></label>
        <label class="campo"><span>${h(t("o_wifi_password"))}</span>
          <span class="campo-pw"><input id="wifi-pass" type="${o.mostra ? "text" : "password"}" autocomplete="off" spellcheck="false" value="${h(o.wifiPass)}" maxlength="63" ${corta ? 'aria-invalid="true"' : ""}>
          <button class="occhio" data-azione="mostra" aria-pressed="${o.mostra}" aria-label="${h(t("o_wifi_mostra"))}" title="${h(t("o_wifi_mostra"))}">${ic("occhio")}</button></span></label>
      </div>
      <p class="errore-campo" id="wifi-errore">${corta ? h(t("o_wifi_corta")) : ""}</p>`;
  }

  function vistaReteMac() {
    const d = D.driver || {};
    const comps = componenti().filter((c) => ["rete", "wifi", "audio"].includes(c.icona)).map((c) => `
      <li class="comp stato-${c.stato}"><span class="comp-icona">${ic(c.icona)}</span>
        <div class="comp-testo"><div class="comp-riga"><span class="comp-titolo">${h(c.titolo)}</span><span class="comp-nome">${h(c.nome)}</span></div><p>${h(c.testo)}</p></div>
        <span class="distintivo d-${c.stato}">${ic(STATO_ICONA[c.stato])}${h(t(STATO_TESTO[c.stato]))}</span></li>`).join("");
    const ra = interruttori().find((x) => x.id === "reteAudio");
    return `<ul class="elenco-comp">${comps}</ul>
      ${ra ? `<div class="lista-inset spazio-su"><div class="riga-opz ${ra.disattivo ? "spenta" : ""}"><div class="riga-opz-testo"><div class="riga-opz-titolo">${h(ra.titolo)}</div><p>${h(ra.testo)}</p></div>${interruttore("reteAudio", ra.on && !ra.disattivo, ra.disattivo)}</div></div>` : ""}
      ${!d.network_id ? `<div class="avvisi"><div class="avviso tenue">${ic("usb")}<div>${h(t("rm_usb"))}</div></div></div>` : ""}
      ${d.laptop ? `<div class="avvisi"><div class="avviso tenue">${ic("batteria")}<div>${h(t("a_portatile_testo"))}</div></div></div>` : ""}
      <section class="gruppo spazio-su"><h2>${ic("wifi")}${h(t("rm_wifi"))}</h2><div class="lista-inset pad">
        ${d.wifi ? `<p class="gruppo-nota">${h(t("rm_wifi_spiega"))}</p>${campiWifi()}` : `<p class="gruppo-nota">${h(t("o_wifi_no"))}</p>`}
      </div></section>`;
  }

  function erroreUtente(nome) {
    if (!/^[a-z][a-z0-9]{0,30}$/.test(nome)) return t("u_errore_nome");
    return "";
  }
  function errorePassword(pw) {
    if (!/^[\x20-\x7e]*$/.test(pw)) return t("u_errore_segni");
    if (pw !== pw.trim()) return t("u_errore_spazi");
    if (pw.length < 8 || pw.length > 64) return t("u_errore_lunga");
    return "";
  }
  function tastiCheCambiano(pw) {
    const it = S.lingua === "it";
    const set = new Set([...pw].filter((c) => (it ? "\\|<>~`{}".includes(c) : !/[A-Za-z0-9]/.test(c) && !"!$%,.".includes(c))));
    return [...set].sort().join(" ");
  }
  function accessoOk() { return !erroreUtente(S.accesso.utente) && !errorePassword(S.accesso.password); }

  function vistaAccesso() {
    const a = S.accesso, o = S.opzioni, d = D.driver || {}, pi = piano();
    const eu = erroreUtente(a.utente), ep = errorePassword(a.password), cambia = ep ? "" : tastiCheCambiano(a.password);
    const base = a.password === (pi.password_base || BASE_PW);
    const n = (d.cpu || {}).threads || (d.cpu || {}).cores || "?";
    const proc = S.percorso === "esperti" ? `
      <section class="gruppo"><h2>${ic("processore")}${h(t("o_proc"))}</h2><div class="lista-inset pad">
        <div class="segm largo" role="radiogroup" aria-label="${h(t("o_proc"))}">
          ${["tutti", "1"].map((k) => `<button class="segm-voce ${o.proc === k ? "attiva" : ""}" role="radio" aria-checked="${o.proc === k}" data-proc="${k}" tabindex="${o.proc === k ? 0 : -1}">${h(k === "tutti" ? t("o_proc_tutti", { n }) : t("o_proc_uno"))}</button>`).join("")}
        </div>
        <p class="gruppo-nota">${h(o.proc === "tutti" ? t("o_proc_spiega_tutti") : t("o_proc_spiega_uno"))} ${h(t("u_proc_salva"))}</p></div></section>` : "";
    const wifiAuto = S.percorso === "auto" && (pi.rete || {}).tipo === "wifi" && d.wifi ? `
      <section class="gruppo"><h2>${ic("wifi")}${h(t("rm_wifi"))}</h2><div class="lista-inset pad">
        <p class="gruppo-nota">${h(t(d.network_id ? "u_wifi_auto_cavo" : "u_wifi_auto"))}</p>${campiWifi()}</div></section>` : "";
    const assistE = S.percorso === "esperti" ? `<section class="gruppo spazio-su"><h2>${ic("opzioni")}${h(t("u_altre"))}</h2><div class="lista-inset">
      ${interruttori().filter((x) => ["attesa", "italiano", "assistMac"].includes(x.id)).map((x) => `<div class="riga-opz ${x.disattivo ? "spenta" : ""}"><div class="riga-opz-testo">
        <div class="riga-opz-titolo">${h(x.titolo)}</div><p>${h(x.testo)}</p>${piuInfo(x.id, x.info)}</div>${interruttore(x.id, x.on && !x.disattivo, x.disattivo)}</div>`).join("")}</div></section>` : "";
    return `
      <section class="gruppo"><h2>${ic("utente")}${h(t("u_entrare"))}</h2><div class="lista-inset pad">
        <div class="campi">
          <label class="campo"><span>${h(t("u_nome"))}</span><input id="utente" type="text" autocomplete="off" spellcheck="false" autocapitalize="off" value="${h(a.utente)}" maxlength="31" ${eu ? 'aria-invalid="true"' : ""} ${pi.utente_modificabile ? "" : 'readonly aria-describedby="utente-nota"'}>
            ${pi.utente_modificabile ? "" : `<small class="nota-campo" id="utente-nota">${h(t("u_nome_fisso"))}</small>`}</label>
          <label class="campo"><span>${h(t("u_password"))}</span>
            <span class="campo-pw"><input id="password" class="mono" type="${a.mostra ? "text" : "password"}" autocomplete="off" spellcheck="false" value="${h(a.password)}" maxlength="64" ${ep ? 'aria-invalid="true"' : ""}>
            <button class="occhio" data-azione="mostra-pw" aria-pressed="${a.mostra}" aria-label="${h(t("o_wifi_mostra"))}" title="${h(t("o_wifi_mostra"))}">${ic("occhio")}</button></span></label>
        </div>
        <p class="errore-campo" id="accesso-errore">${h(eu || ep)}</p>
        <div id="accesso-note">${noteAccesso(base, cambia)}</div>
      </div></section>
      ${wifiAuto}${proc}${assistE}`;
  }
  function noteAccesso(base, cambia) {
    return `${base ? `<div class="avviso spazio-su-p">${ic("attenzione")}<div>${h(t("u_base"))}</div></div>`
      : `<div class="avviso verde spazio-su-p">${ic("scudo")}<div>${h(t("u_tua"))} <button class="collegamento in-linea" data-azione="pw-base">${h(t("u_usa_base"))}</button></div></div>`}
      ${cambia ? `<div class="avviso tenue spazio-su-p">${ic("attenzione")}<div>${h(t("u_tasti", { segni: cambia }))}</div></div>` : ""}
      <p class="gruppo-nota spazio-su-p">${h(t("u_admin"))}</p>`;
  }

  // ------------------------------------------------------------------ impostazioni installazione (una sola schermata)
  // le funzioni e le correzioni per questo computer, accese di base; GET /api/piano «interruttori» se il servizio li dà
  function interruttori() {
    const pi = piano(), d = D.driver || {}, o = S.opzioni, re = pi.rete || {};
    const dalServizio = (D.imp || {}).impostazioni;
    if (Array.isArray(dalServizio) && dalServizio.length) {
      // GET /api/impostazioni di F36b: lo stato degli interruttori resta nel servizio
      const icone = { driver_intel: "grafica", metal: "grafica", opengl: "grafica", rete: "rete", audio: "audio", processori: "processore",
                      attesa: "tempo", assistenza: "assistenza", disco_intero: "disco", portatile: "batteria", lingua_mac: "lingua" };
      return dalServizio.map((x) => ({ id: x.id, servizio: true, icona: icone[x.id] || "opzioni", titolo: x.titolo, testo: t("in_" + x.id) === "in_" + x.id ? "" : t("in_" + x.id),
                                       info: x.info || "", on: !!x.acceso, disattivo: !x.modificabile || (x.id !== "driver_intel" && ["metal", "opengl"].includes(x.id) && !valoreImp("driver_intel")) }));
    }
    const metalOk = d.name && !["no", "never"].includes(d.metal || "never");
    const n = (d.cpu || {}).threads || (d.cpu || {}).cores || "?";
    const nomiRete = [d.network_id ? d.network_name || d.network_id : "", d.wifi ? d.wifi_name || d.wifi : "", d.audio ? d.audio_codec || "HDA" : ""].filter(Boolean).join(" · ");
    const out = [];
    if (d.name) {
      out.push({ id: "intel", icona: "grafica", titolo: t("o_intel"), testo: t("o_intel_spiega", { nome: d.name }),
                 info: [d.simulated ? t("g_simulatore") : t("g_mai"), d.laptop ? t("g_dove_portatile") : t("g_dove_fisso"), ...(d.note || [])].join(" ") });
      if (metalOk) out.push({ id: "metal", icona: "grafica", titolo: t("o_metal"), testo: t("im_metal"), info: { desktop: t("g_metal_desktop"), shaders: t("g_metal_shaders") }[d.metal] || "", serve: "intel" });
      if (d.opengl) out.push({ id: "opengl", icona: "grafica", titolo: t("o_opengl"), testo: online() ? t("im_opengl") : t("im_opengl_rete"), info: t("g_opengl_lungo"), serve: "intel", disattivo: !online() });
      if (nomiRete) out.push({ id: "reteAudio", icona: d.wifi && !d.network_id ? "wifi" : "rete", titolo: t("im_rete_audio"), testo: nomiRete, info: [re.perche, t("rm_usb")].filter(Boolean).join(" "), serve: "intel" });
      if (d.laptop) out.push({ id: "laptop", icona: "batteria", titolo: t("a_portatile"), testo: t("im_portatile"), info: t("a_portatile_testo"), serve: "intel" });
    }
    out.push({ id: "procTutti", icona: "processore", titolo: t("im_proc", { n }), testo: t("im_proc_testo"), info: [pi.processori_perche, t("u_proc_salva")].filter(Boolean).join(" ") });
    if (d.name) out.push({ id: "attesa", icona: "tempo", titolo: t("im_attesa"), testo: t("im_attesa_testo"), info: t("im_attesa_info"), serve: "intel" });
    out.push({ id: "italiano", icona: "lingua", titolo: t("im_lingua"), testo: t("im_lingua_testo"), info: "" });
    out.push({ id: "assistMac", icona: "assistenza", titolo: t("a_assist_mac"), testo: t("a_assist_mac_testo"), info: "" });
    return out.map((x) => ({ ...x, on: x.id === "procTutti" ? o.proc === "tutti" : !!o[x.id], disattivo: !!x.disattivo || (x.serve && !o[x.serve]) }));
  }
  const piuInfo = (id, testo) => (testo ? `<button class="collegamento in-linea info-b" data-info="${h(id)}" aria-expanded="${!!S.info[id]}">${h(t("im_info"))} ${ic("freccia", S.info[id] ? "giu" : "")}</button>
    ${S.info[id] ? `<p class="info-testo">${h(testo)}</p>` : ""}` : "");

  function bloccoLicenze() {
    if (!servonoLicenze()) return "";
    const lic = piano().licenze || {};
    const voci = (lic.voci || []).map((v) => `${v.nome}${v.dimensione ? ` (${misura(v.dimensione)})` : ""}`);
    if (S.opzioni.opengl && !(lic.voci || []).some((v) => /OpenGL/.test(v.nome))) voci.push(`${t("l_tahoe")} (1,7 GB)`);
    return `<section class="gruppo"><h2>${ic("licenza")}${h(t("l_titolo"))}</h2><div class="lista-inset">
      <div class="riga-opz"><button class="spunta ${S.licenzeOk ? "on" : ""}" role="checkbox" aria-checked="${S.licenzeOk}" data-azione="licenze-ok">${S.licenzeOk ? ICONE.ok : ""}</button>
        <div class="riga-opz-testo"><div class="riga-opz-titolo">${h(t("l_clic"))}</div><p>${h(t("l_clic_testo"))}</p>
        ${piuInfo("licenze", [lic.testo || t("l_testo_base"), voci.length ? t("l_file", { elenco: voci.join(", ") }) : "", t("l_regole")].filter(Boolean).join(" "))}</div></div>
    </div></section>`;
  }

  function vistaImpostazioni() {
    if (!D.dischi || !disco()) return caricamento();
    const r = riepilogo(), a = S.accesso;
    const giusto = S.conferma.trim() === r.d.name;
    const righeI = interruttori().map((x) => `
      <div class="riga-opz ${x.disattivo ? "spenta" : ""}"><span class="comp-icona piccola">${ic(x.icona)}</span>
        <div class="riga-opz-testo"><div class="riga-opz-titolo">${h(x.titolo)}</div><p>${h(x.testo)}</p>${piuInfo(x.id, x.info)}</div>
        ${x.servizio ? `<button class="interruttore" role="switch" aria-checked="${x.on}" data-imp="${h(x.id)}" ${x.disattivo ? "disabled" : ""}><span class="manopola"></span></button>`
                     : interruttore(x.id, x.on && !x.disattivo, x.disattivo)}</div>`).join("");
    const d = D.driver || {};
    const serveWifi = !d.network_id || (D.imp && (D.imp.chiedi || []).includes("wifi")) || !!(piano().rete || {}).wifi_live;
    const wifi = d.wifi && serveWifi && S.opzioni.reteAudio && S.opzioni.intel ? `<div class="riga-opz-sotto"><p class="gruppo-nota">${h(t(d.network_id ? "u_wifi_auto_cavo" : "u_wifi_auto"))}</p>${campiWifi()}</div>` : "";
    return `
      <section class="gruppo"><div class="gruppo-testa"><h2>${ic("disco")}${h(t("im_dove"))}</h2></div><div class="lista-inset">
        <div class="riga-opz"><span class="comp-icona piccola">${ic("disco")}</span><div class="riga-opz-testo">
          <div class="riga-opz-titolo">${h(r.d.model)} <span class="tenue">&nbsp;· ${h(r.doveTesto)}</span></div>
          <p class="${r.via.length ? "rosso-t" : ""}">${h(r.via.length ? t("im_cancella", { cosa: r.via.join(", ") }) : t(r.dove.modo === "intero" ? "im_vuoto" : "im_niente_via"))}</p></div>
          <button class="collegamento" data-vai="disco">${h(t("im_cambia"))}</button></div>
        <div class="riga-opz"><span class="comp-icona piccola">${ic("utente")}</span><div class="riga-opz-testo">
          <div class="riga-opz-titolo"><span class="mono">${h(a.utente)}</span> <span class="tenue">&nbsp;· ${h(a.password === (piano().password_base || BASE_PW) ? t("r_pw_base") : t("r_pw_tua"))}</span></div></div>
          <button class="collegamento" data-vai="accesso">${h(t("im_cambia"))}</button></div>
      </div></section>
      <section class="gruppo"><h2>${ic("opzioni")}${h(t("im_funzioni"))}</h2><div class="lista-inset">${righeI}${wifi}</div>
        <p class="gruppo-nota spazio-su-p">${h(t("im_nota"))}</p></section>
      ${bloccoLicenze()}
      <div class="conferma ${giusto ? "giusta" : ""}">
        <label for="conferma">${h(t(r.via.length ? "im_conferma_via" : "r_conferma", { nome: "" }))}<span class="mono nome-disco">${h(r.d.name)}</span></label>
        <div class="conferma-riga"><input id="conferma" type="text" autocomplete="off" spellcheck="false" autocapitalize="off" value="${h(S.conferma)}" placeholder="${h(r.d.name)}">
          <span class="conferma-ok">${giusto ? ic("ok") + h(t("r_conferma_ok")) : ""}</span></div>
        <p class="tenue piccolo">${h(t("r_conferma_hint"))}</p>
      </div>`;
  }

  // ------------------------------------------------------------------ riepilogo e installazione
  function riepilogo() {
    const d = disco(), dove = sceltaDove(), o = S.opzioni, drv = D.driver || {};
    const p = posti(d) || {};
    let doveTesto, resta = [], via = [];
    if (dove.modo === "intero") {
      doveTesto = `${t("d_intero")} · ${misura(d.size)}`;
      // tutto il disco: si cancella quello che c'è; se l'elenco manca, lo si dice lo stesso (mai «niente» su un disco usato)
      via = d.empty && !(d.open || []).length ? [] : (d.contents || []).length ? d.contents : [t("im_tutto_disco")];
    } else if (dove.modo === "libero") {
      doveTesto = t("d_spazio_n", { gb: misura(dove.spazio.size) });
      resta = p.keep || [];
    } else {
      doveTesto = testoParte(dove.parte);
      via = [testoParte(dove.parte)];
      resta = (p.keep || []).filter((k) => !k.startsWith(dove.parte.dev + " "));
    }
    const metalOn = o.intel && o.metal && !["no", "never"].includes(drv.metal);
    const graf = !drv.name ? t("g_no") : !o.intel ? `${t("o_intel")}: ${t("r_ok_spento")}` :
      [t("o_intel"), `Metal${metalOn ? "" : ": " + t("r_ok_spento")}`, `OpenGL${o.opengl && drv.opengl ? "" : ": " + t("r_ok_spento")}`].join(" · ");
    const n = (drv.cpu || {}).threads || (drv.cpu || {}).cores || "?";
    const live = (piano().rete || {}).wifi_live;
    const wifi = !drv.wifi ? t("r_wifi_no") : live && o.wifiStessa ? t("r_wifi_stessa", { rete: live }) : o.wifiNome ? o.wifiNome : t("r_wifi_no");
    return { d, dove, doveTesto, resta, via, graf, wifi, proc: o.proc === "tutti" ? t("r_tutti", { n }) : t("r_uno") };
  }
  function vistaRiepilogo() {
    const r = riepilogo(), a = S.accesso;
    const giusto = S.conferma.trim() === r.d.name;
    const riga = (icona, etichetta, valore, cls = "") => `<div class="rie-riga ${cls}">${ic(icona)}<dt>${h(etichetta)}</dt><dd>${valore}</dd></div>`;
    const elenco = (xs, vuoto) => (xs.length ? `<ul>${xs.map((x) => `<li>${h(x)}</li>`).join("")}</ul>` : `<span class="tenue">${h(vuoto)}</span>`);
    const base = a.password === (piano().password_base || BASE_PW);
    return `
      <dl class="riepilogo">
        ${riga("disco", t("r_disco"), `<strong>${h(r.d.model)}</strong> <span class="tenue">${h(misura(r.d.size))} · <span class="mono">${h(r.d.dev)}</span></span>`)}
        ${riga("installa", t("r_dove"), h(r.doveTesto))}
        ${riga("cestino", t("r_cancella"), elenco(r.via, t(r.dove.modo === "intero" ? "r_niente_vuoto" : "r_niente")), r.via.length ? "rossa" : "")}
        ${r.dove.modo !== "intero" ? riga("scudo", t("r_resta"), elenco(r.resta, t("r_niente")), "verde") : ""}
        ${riga("grafica", t("r_driver"), h(r.graf))}
        ${riga("wifi", t("r_wifi"), h(r.wifi))}
        ${riga("processore", t("r_proc"), h(r.proc))}
        ${riga("utente", t("r_accesso"), `<span class="mono">${h(a.utente)}</span> · ${h(base ? t("r_pw_base") : t("r_pw_tua"))}`)}
        ${riga("assistenza", t("a_assist_mac"), h(S.opzioni.assistMac ? t("a_assist_mac_val") : t("r_ok_spento")))}
      </dl>
      <div class="spazio-su">${bloccoLicenze()}</div>
      <div class="conferma ${giusto ? "giusta" : ""}">
        <label for="conferma">${h(t("r_conferma", { nome: "" }))}<span class="mono nome-disco">${h(r.d.name)}</span></label>
        <div class="conferma-riga"><input id="conferma" type="text" autocomplete="off" spellcheck="false" autocapitalize="off" value="${h(S.conferma)}" placeholder="${h(r.d.name)}" aria-describedby="conferma-nota">
          <span class="conferma-ok" aria-hidden="${!giusto}">${giusto ? ic("ok") + h(t("r_conferma_ok")) : ""}</span></div>
        <p class="tenue piccolo" id="conferma-nota">${h(t("r_conferma_hint"))}</p>
      </div>`;
  }
  function nomePasso(id) {
    const n = (S.prog && S.prog.etichette && S.prog.etichette[id]) || PASSI[id];
    if (!n) return id;
    return Array.isArray(n) ? n[S.lingua === "en" ? 1 : 0] : n;
  }
  function contiAvanzamento() {
    const pr = S.prog || {};
    const previsti = pr.previsti || [];
    const fatti = new Map((pr.done || []).map(([id, esito, min]) => [id, { esito, min }]));
    const tot = previsti.reduce((a, [, m]) => a + m, 0) || 1;
    let fattiMin = 0;
    previsti.forEach(([id, m]) => { if (fatti.has(id)) fattiMin += m; });
    const corrente = previsti.find(([id]) => id === pr.current);
    const perc = pr.finished ? 100 : Math.min(99, Math.round(((fattiMin + (corrente ? corrente[1] * 0.35 : 0)) / tot) * 100));
    return { previsti, fatti, tot, restano: Math.max(0, tot - fattiMin), perc };
  }
  function vistaInstallazione() {
    const pr = S.prog || {};
    const c = contiAvanzamento();
    const passiI = c.previsti.map(([id, m]) => {
      const f = c.fatti.get(id);
      const stato = pr.failed === id ? "errore" : f ? "fatto" : pr.current === id ? "corrente" : "attesa";
      const segno = stato === "fatto" ? ic("ok") : stato === "errore" ? ic("no") : stato === "corrente" ? '<span class="ruota"></span>' : '<span class="cerchietto"></span>';
      const dx = stato === "fatto" ? t("i_minuti", { n: f.min }) : stato === "corrente" ? t("i_in_corso") : stato === "errore" ? t("i_errore") : `~${t("i_minuti", { n: m })}`;
      return `<li class="passo-i ${stato}"><span class="passo-i-segno">${segno}</span><span class="passo-i-nome">${h(nomePasso(id))}</span><span class="passo-i-min">${h(dx)}</span></li>`;
    }).join("");
    const resta = pr.finished ? "" : pr.fermata ? t("i_fermata") : c.restano <= 0 ? t("i_quasi") : c.restano === 1 ? t("i_resta_uno") : t("i_restano", { min: c.restano });
    const errore = pr.failed ? `<div class="avviso rosso">${ic("no")}<div>${h(t("i_errore_testo", { passo: nomePasso(pr.failed) }))}</div></div>` : "";
    return `
      <div class="avanz">
        <div class="avanz-testa"><span class="avanz-perc">${c.perc}<small>%</small></span><span class="avanz-resta">${ic("tempo")}${h(resta)}</span></div>
        <div class="avanz-barra ${pr.failed ? "ferma" : ""}" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${c.perc}" aria-label="${h(t("i_titolo"))}"><div class="avanz-pieno" data-larghezza="${c.perc}"></div></div>
      </div>
      ${errore}
      <ol class="passi-i">${passiI}</ol>`;
  }
  function vistaFine() {
    const u = D.utente || {};
    const d = disco();
    const voce = d && d.usb ? "UEFI: " + (d.model || d.name) : t("f_voce_interno");
    return `
      <div class="credenziali">
        <div class="cred"><span class="cred-etichetta">${h(t("f_utente"))}</span><span class="cred-valore mono">${h(u.utente || "")}</span></div>
        <div class="cred"><span class="cred-etichetta">${h(t("f_password"))}</span><span class="cred-valore mono">${h(u.password || "")}</span></div>
      </div>
      <p class="nota-cred">${ic("attenzione")}${h(t("f_annota"))}</p>
      <section class="gruppo"><h2>${ic("riavvia")}${h(t("f_come"))}</h2>
        <ol class="numerata">
          <li>${h(t("f_1"))}</li><li>${h(t("f_2"))}</li>
          <li>${h(t("f_3", { voce }))}</li><li>${h(t("f_4"))}</li>
        </ol></section>
      <div class="avvisi"><div class="avviso tenue">${ic("strumenti")}<div>${h(t("f_se_non_parte"))}</div></div></div>
      <p class="tenue piccolo">${h(t("f_rapporto"))}</p>`;
  }

  // ------------------------------------------------------------------ Tahoe e Stambha: chiavetta, HackMate, dopo
  const nomeStrumento = () => (strada() === "stambha" ? "Stambha" : "HackMate");
  const minimoUsb = () => (strada() === "stambha" ? 8e9 : (piano().tahoe || {}).chiavetta_min || 4e9);
  const usbElenco = () => ((D.usb || {}).chiavette || []);
  const usbScelta = () => usbElenco().find((x) => x.name === S.usb) || {};
  function usbUsabile(u) { return u.ok !== false && (u.size || 0) >= minimoUsb(); }
  function vistaChiavetta() {
    if (!D.usb) return caricamento();
    const us = usbElenco();
    if (!us.length) return `<div class="vuoto-stato">${ic("usb")}<p>${h(t("k_nessuna"))}</p></div>`;
    const ord = [...us].sort((a, b) => (usbUsabile(b) - usbUsabile(a)) || (a.boot - b.boot));
    return `<p class="testo-lungo">${h(t("k_testo"))} ${h(D.usb.spiegazione || "")}</p>
      <div class="dischi" role="radiogroup" aria-label="${h(t("p_chiavetta"))}">${ord.map((u) => {
        const ok = usbUsabile(u), sel = S.usb === u.name;
        const why = !ok ? (u.why || t("k_piccola", { gb: misura(minimoUsb()) })) : u.boot ? (u.avviso || t("k_live")) : u.contenuto;
        return `<button class="disco ${sel ? "scelto" : ""} ${ok ? "" : "spento"}" role="radio" aria-checked="${sel}" ${ok ? `data-usb="${h(u.name)}" tabindex="${sel ? 0 : -1}"` : "disabled"}>
          <span class="disco-icona">${ic("usb")}</span>
          <span class="disco-testo"><span class="disco-riga"><span class="disco-nome">${h(u.model)}</span>
            ${u.boot ? `<span class="etichetta e-giallo">${h(t("k_avvio"))}</span>` : ""}${!ok ? `<span class="etichetta e-no">${ic("lucchetto")}${h(t("d_non_disponibile"))}</span>` : ""}</span>
            <span class="disco-meta">${h(misura(u.size))}<span class="punto">·</span><span class="mono">${h(u.dev)}</span></span>
            ${why ? `<span class="disco-sotto ${ok ? "" : "perche"}">${h(why)}</span>` : ""}</span>
          ${ok ? '<span class="radio" aria-hidden="true"></span>' : ""}</button>`;
      }).join("")}</div>
      ${S.usb ? `<div class="avvisi"><div class="avviso rosso">${ic("cestino")}<div><strong>${h(t("k_via"))}</strong></div></div></div>` : ""}
      <p class="tenue piccolo nota-sotto">${h(t("k_sd"))}</p>`;
  }
  function vistaRiepilogoT() {
    const u = usbScelta(), ta = piano().tahoe || {}, rap = rapporto() || {};
    const vers = ((rap.macos || {}).recommended || {}).name || ta.versione || "macOS";
    const riga = (icona, etichetta, valore, cls = "") => `<div class="rie-riga ${cls}">${ic(icona)}<dt>${h(etichetta)}</dt><dd>${valore}</dd></div>`;
    return `<dl class="riepilogo">
      ${riga("usb", t("k_chiavetta"), `<strong>${h(u.model || "")}</strong> <span class="tenue">${h(misura(u.size))} · <span class="mono">${h(u.dev || "")}</span></span>`)}
      ${riga("cestino", t("r_cancella"), `<ul><li>${h(t("k_tutta", { cosa: u.contenuto || "" }))}</li></ul>`, "rossa")}
      ${riga("installa", t("a_sistema"), strada() === "stambha" ? h(t("t_stambha_sistema")) : h(`${vers} · OpenCore · ${t("t_riga", { n: ta.riga || (rap.macos || {}).position || 1 })}`))}
      ${riga("rete", "Internet", h(online() ? t("t_internet_ok") : t("t_internet_no")), online() ? "verde" : "rossa")}
      ${riga("tempo", t("a_tempo"), h(t("a_tahoe_tempo_val", { min: ta.minuti || "20–40" })))}
      ${riga("disco", t("a_tahoe_disco"), h(t("a_tahoe_disco_testo")), "verde")}
    </dl>
    <div class="avvisi"><div class="avviso tenue">${ic("terminale")}<div>${h(t("t_inglese", { nome: nomeStrumento() }))}</div></div></div>`;
  }
  function vistaStrumento() {
    const u = usbScelta(), nome = nomeStrumento();
    const vers = (((rapporto() || {}).macos || {}).recommended || {}).name || (piano().tahoe || {}).versione || "macOS";
    if (D.strumentoAperto) {
      return `<div class="vuoto-stato">${ic("terminale")}<span class="ruota grande"></span><p><strong>${h(t("t_aperto", { nome }))}</strong></p><p>${h(t("t_aperto_testo", { nome }))}</p></div>`;
    }
    const passiS = strada() === "stambha" ? [t("t_s1"), t("t_s2", { dev: u.dev || "" }), t("t_s3")] :
      [t("t_h1"), t("t_h2"), t("t_h3", { versione: vers }), t("t_h4", { dev: u.dev || "", nome: u.model || "" }), t("t_h5"), t("t_h6", { dev: u.dev || "" }), t("t_h7")];
    return `<section class="gruppo"><h2>${ic("strumento")}${h(t("t_schermate"))}</h2>
      <ol class="numerata">${passiS.map((p) => `<li>${h(p)}</li>`).join("")}</ol></section>
      <p class="tenue piccolo">${h(t("t_uscire", { nome }))}</p>`;
  }
  // GET /api/dopo: verify_stick della guida, in sola lettura
  function controlliDopo() {
    const ch = (D.dopo || {}).chiavetta || {};
    const kexts = (ch.kexts || []).map((k) => String(k).replace(/\.kext$/, ""));
    const righe = [
      { livello: ch.found ? "ok" : "block", testo: ch.found ? t("dp_trovata", { part: ch.part || "" }) : t("dp_non_trovata") },
      ...(ch.found ? [
        { livello: ch.opencore ? "ok" : "block", testo: t(ch.opencore ? "dp_opencore" : "dp_opencore_no") },
        { livello: ch.config ? "ok" : "block", testo: t(ch.config ? "dp_config" : "dp_config_no") },
        { livello: ch.recovery ? "ok" : "block", testo: t(ch.recovery ? "dp_recovery" : "dp_recovery_no") },
        ...(kexts.length ? [{ livello: "info", testo: t("dp_driver", { elenco: kexts.join(", ") }) }] : []),
      ] : []),
    ];
    const buono = !!(ch.found && ch.opencore && ch.config && ch.recovery) || ch.ok === true;
    return { righe, buono, part: ch.part || "" };
  }
  function vistaDopo() {
    if (!D.dopo) return caricamento();
    const c = controlliDopo(), u = usbScelta();
    const bios = TESTI_BIOS[S.lingua] || TESTI_BIOS.it;
    const perPc = ((rapporto() || {}).checks || []).filter((x) => ["warn", "block"].includes(x.level) && x.fix);
    const righe = c.righe.map((x) => `<li class="comp stato-${LIVELLO[x.livello] || "info"}"><span class="comp-icona">${ic(STATO_ICONA[LIVELLO[x.livello] || "info"])}</span>
      <div class="comp-testo"><p class="forte">${h(x.testo)}</p></div></li>`).join("");
    return `<div class="verdetto ${c.buono ? "ok" : "no"}">${ic(c.buono ? "ok" : "attenzione")}
        <div><strong>${h(t(c.buono ? "dp_ok" : "dp_no"))}</strong><span>${h(u.model || "")} · <span class="mono">${h(u.dev || c.part)}</span></span></div></div>
      <ul class="elenco-comp">${righe}</ul>
      <div class="due-colonne spazio-su">
        <section class="gruppo"><h2>${ic("strumenti")}${h(t("dp_bios"))}</h2><div class="lista-inset">
          ${perPc.map((b) => `<div class="riga-bios evid"><span>${h(b.title)}</span><strong>${h(b.fix)}</strong></div>`).join("")}
          ${bios.map(([k, v]) => `<div class="riga-bios"><span>${h(k)}</span><strong>${h(v)}</strong></div>`).join("")}</div>
          <p class="tenue piccolo">${h(t("dp_bios_nota"))}</p></section>
        <section class="gruppo"><h2>${ic("riavvia")}${h(t("dp_poi"))}</h2>
          <ol class="numerata"><li>${h(t("dp_1"))}</li><li>${h(t("dp_2"))}</li><li>${h(t("dp_3"))}</li><li>${h(t("dp_4"))}</li></ol></section>
      </div>`;
  }

  // ------------------------------------------------------------------ solo EFI
  function vistaEfi() {
    const e = S.efi;
    const segm = ["controlla", "prepara"].map((k) => `<button class="segm-voce ${e.cosa === k ? "attiva" : ""}" role="radio" aria-checked="${e.cosa === k}" data-efi-cosa="${k}" tabindex="${e.cosa === k ? 0 : -1}">${h(t("e_" + k))}</button>`).join("");
    let sotto = "";
    if (e.cosa === "controlla") {
      const dest = D.soloefi;
      sotto = !dest ? caricamento() : !dest.length ? `<p class="tenue">${h(t("e_nessuna"))}</p>` : `<h2 class="titoletto">${h(t("e_dove"))}</h2>
        <div class="dischi" role="radiogroup">${dest.map((x) => {
          const sel = e.dove === x.part;
          return `<button class="disco ${sel ? "scelto" : ""}" role="radio" aria-checked="${sel}" data-efi-dove="${h(x.part)}" tabindex="${sel ? 0 : -1}">
            <span class="disco-icona">${ic(x.usb ? "usb" : "cartella")}</span><span class="disco-testo"><span class="disco-riga"><span class="disco-nome">${h(x.descrizione || x.model || x.part)}</span>
            ${x.esp ? `<span class="etichetta e-verde">${h(t("e_ha_efi"))}</span>` : ""}${x.label ? `<span class="etichetta e-vuoto">${h(x.label)}</span>` : ""}</span>
            <span class="disco-meta"><span class="mono">${h(x.part)}</span><span class="punto">·</span>${h(x.fstype === "vfat" ? "FAT32" : x.fstype || "")} ${h(misura(x.size))}</span></span>
            <span class="radio"></span></button>`;
        }).join("")}</div>
        <div class="avvisi"><div class="avviso tenue">${ic("scudo")}<div>${h(t("e_sola_lettura"))}</div></div></div>`;
    } else {
      sotto = `<div class="avvisi"><div class="avviso tenue">${ic("terminale")}<div>${h(t("e_prepara_guida"))}</div></div>
        <div class="avviso tenue">${ic("scudo")}<div>${h(t("e_niente_via"))}</div></div></div>`;
    }
    return `<div class="pannello primo">
        <div class="pannello-testa"><h2>${h(t("e_cosa"))}</h2><div class="segm" role="radiogroup">${segm}</div></div>
        <p class="spiega">${h(t("e_" + e.cosa + "_spiega"))}</p></div>${sotto}`;
  }
  // POST /api/soloefi/controlla: check_existing della guida
  function vistaEfiFine() {
    const r = D.efiEsito || {};
    const problemi = [];
    Object.values(r.doctor || {}).forEach((v) => { if (Array.isArray(v)) v.forEach((x) => problemi.push(typeof x === "string" ? x : x.testo || x.title || JSON.stringify(x))); });
    const kexts = (r.kexts || []).map((k) => String(k).replace(/\.kext$/, ""));
    const righe = [
      ...(r.error ? [{ livello: "block", testo: r.error }] : []),
      ...(r.efi !== undefined && !r.error ? [{ livello: r.opencore ? "ok" : "block", testo: r.opencore ? t("e_r_opencore", { efi: r.efi || "\\EFI" }) : t("e_r_no_opencore") }] : []),
      ...(r.model ? [{ livello: "info", testo: t("e_r_modello", { modello: r.model }) }] : []),
      ...(kexts.length ? [{ livello: "ok", testo: t("e_r_kexts", { n: kexts.length, elenco: kexts.join(", ") }) }] : []),
      ...problemi.map((x) => ({ livello: "warn", testo: x })),
    ];
    const buono = r.ok && !problemi.length;
    return `<div class="verdetto ${buono ? "ok" : r.ok ? "info" : "no"}">${ic(buono ? "ok" : r.ok ? "attenzione" : "no")}<div><strong>${h(t(buono ? "e_r_bene" : r.ok ? "e_r_problemi" : "e_r_errore"))}</strong><span class="mono">${h(r.part || "")}</span></div></div>
      <ul class="elenco-comp">${righe.map((x) => `<li class="comp stato-${LIVELLO[x.livello] || "info"}"><span class="comp-icona">${ic(STATO_ICONA[LIVELLO[x.livello] || "info"])}</span><div class="comp-testo"><p class="forte">${h(x.testo)}</p></div></li>`).join("")}</ul>
      <p class="tenue piccolo">${h(t("e_dopo"))}</p>`;
  }

  // ------------------------------------------------------------------ servizi: rete
  function barre(dbm, tacche) {
    const n = tacche || (dbm >= -55 ? 4 : dbm >= -65 ? 3 : dbm >= -75 ? 2 : 1);
    return `<span class="barre" aria-label="${n}/4">${[1, 2, 3, 4].map((i) => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</span>`;
  }
  function vistaRete() {
    const re = rete();
    if (!re) return re === null ? `<div class="vuoto-stato">${ic("attenzione")}<p>${h(t("errore_servizio"))}</p></div>` : caricamento();
    const note = [];
    if (re.online && re.orologio_corretto) note.push(`<div class="avviso tenue">${ic("tempo")}<div>${h(t("n_orologio"))}</div></div>`);
    if (re.online && re.apple === false) note.push(`<div class="avviso">${ic("attenzione")}<div>${h(t("n_apple"))}</div></div>`);
    const stato = re.online
      ? `<div class="verdetto ok">${ic("ok")}<div><strong>${h(t("n_ok"))}</strong><span>${h(re.via === "wifi" ? t("n_via_wifi", { rete: re.ssid }) : t("n_via_cavo"))}</span></div></div>`
      : `<div class="verdetto info">${ic(re.stage === "noip" ? "tempo" : "attenzione")}<div><strong>${h(t("n_no"))}</strong><span>${h(re.messaggio || "")}</span></div></div>`;
    const consigli = re.online ? "" : `<ul class="elenco-comp">
      ${re.cavo && re.cavo.presente ? `<li class="comp"><span class="comp-icona">${ic("rete")}</span><div class="comp-testo"><div class="comp-riga"><span class="comp-titolo">${h(t("n_cavo_t"))}</span></div><p>${h(t("n_cavo"))}</p></div></li>` : ""}
      ${re.wifi && re.wifi.spento ? `<li class="comp stato-sp"><span class="comp-icona">${ic("wifi")}</span><div class="comp-testo"><div class="comp-riga"><span class="comp-titolo">${h(t("n_spento_t"))}</span></div><p>${h(t("n_spento"))}</p></div></li>` : ""}
      ${re.wifi && !re.wifi.presente ? `<li class="comp"><span class="comp-icona">${ic("wifi")}</span><div class="comp-testo"><div class="comp-riga"><span class="comp-titolo">Wi-Fi</span></div><p>${h(t("n_nessun_wifi"))}</p></div></li>` : ""}
      <li class="comp"><span class="comp-icona">${ic("usb")}</span><div class="comp-testo"><div class="comp-riga"><span class="comp-titolo">${h(t("n_telefono_t"))}</span></div><p>${h(t("n_telefono"))}</p></div></li>
    </ul>`;
    let wifi = "";
    if (re.wifi && re.wifi.presente && !re.wifi.spento) {
      const reti = Array.isArray(D.wifi) ? D.wifi : D.wifi && D.wifi.reti;
      const tipi = { open: t("n_aperta"), psk: t("n_password"), sae: t("n_password") + " (WPA3)", wep: t("n_password") + " (WEP)", eap: t("n_aziendale"), owe: t("n_aperta_cifrata") };
      wifi = `<section class="gruppo spazio-su"><div class="gruppo-testa"><h2>${ic("wifi")}${h(t("n_reti"))}</h2>
        <button class="collegamento" data-azione="cerca-reti">${ic("aggiorna")}${h(t("n_cerca"))}</button></div>
        ${!reti ? caricamento() : !reti.length ? `<p class="tenue">${h(t("n_nessuna"))}</p>` : `<div class="lista-inset">${reti.slice(0, 12).map((n, i) => {
          const no = n.security === "eap", qui = re.online && re.via === "wifi" && re.ssid === n.ssid;
          return `<button class="riga-rete ${qui ? "attuale" : ""}" data-rete="${i}" ${no ? "disabled" : ""}>${barre(n.signal, n.tacche)}
            <span class="riga-rete-nome">${h(n.ssid)}</span><span class="riga-rete-sotto">${h(tipi[n.security] || "")} · ${n.freq > 4000 ? "5 GHz" : t("n_24")}</span>
            ${qui ? `<span class="etichetta e-verde">${h(t("n_collegata"))}</span>` : n.security !== "open" && n.security !== "owe" ? ic("lucchetto", "tenue") : ""}</button>`;
        }).join("")}</div>`}</section>`;
    }
    return `${stato}${note.length ? `<div class="avvisi">${note.join("")}</div>` : ""}${consigli}${wifi}
      ${S.avviso ? `<div class="avvisi"><div class="avviso ${S.avviso.livello}">${ic(S.avviso.livello === "verde" ? "ok" : "attenzione")}<div>${h(S.avviso.testo)}</div></div></div>` : ""}
      <p class="tenue piccolo nota-sotto">${h(t("n_ricontrollo"))}</p>`;
  }

  // ------------------------------------------------------------------ servizi: rapporto hardware
  function vistaRapporto(conSalva = true) {
    const rap = rapporto();
    if (rap === undefined || (conSalva && D.hardware === undefined)) return caricamento();
    if (!rap) return `<div class="vuoto-stato">${ic("attenzione")}<p>${h(t("errore_servizio"))}</p></div>`;
    const w = rap.worst_level || "ok";
    const verdetto = `<div class="verdetto ${w === "block" ? "no" : w === "warn" ? "info" : "ok"}">${ic(w === "ok" || w === "info" ? "ok" : w === "block" ? "no" : "attenzione")}
      <div><strong>${h(t("rp_" + w))}</strong><span>${h(t("rp_" + w + "_testo", { n: (rap.checks || []).filter((c) => c.level === "warn").length }))}</span></div></div>`;
    const ordine = { block: 0, warn: 1, info: 2 };
    const sapere = (rap.checks || []).filter((c) => c.level in ordine).sort((a, b) => ordine[a.level] - ordine[b.level]).map((c) => `
      <li class="comp stato-${LIVELLO[c.level]}"><span class="comp-icona">${ic(STATO_ICONA[LIVELLO[c.level]])}</span>
      <div class="comp-testo"><div class="comp-riga"><span class="comp-titolo">${h(c.title)}</span></div>${c.detail ? `<p>${h(c.detail)}</p>` : ""}
      ${c.fix ? `<p class="fare"><strong>${h(t("cosa_fare"))}</strong> ${h(c.fix)}</p>` : ""}</div></li>`).join("");
    const aPosto = (rap.checks || []).filter((c) => c.level === "ok").map((c) => `<span class="pillola-ok">${ic("ok")}${h(c.title)}</span>`).join("");
    const m = rap.macos || {};
    const mac = m.status === "blocked" ? t("rp_mac_bloccato") : (m.recommended || {}).name
      ? t(m.position > 1 ? "rp_mac_riga" : "rp_mac_prima", { nome: m.recommended.name, n: m.position, tot: (m.available || []).length }) : t("rp_mac_niente");
    const sv = (rap.stambha || {}).verdict;
    const pi = piano();
    const righe = (rap.summary || []).map(([k, v]) => `<div class="dett-riga"><dt>${h(k)}</dt><dd>${h(v)}</dd></div>`).join("");
    const strade = `<ul class="elenco-comp">
      <li class="comp stato-${pi.strada === "anathema" ? "ok" : "assente"}"><span class="comp-icona">${ic("installa")}</span><div class="comp-testo"><div class="comp-riga"><span class="comp-titolo">${h(NOME_27)}</span></div><p>${h(pi.strada === "anathema" ? t("rp_ana_si") : t("rp_ana_no"))}</p></div></li>
      <li class="comp stato-${m.status === "ok" ? "ok" : m.status === "compromise" ? "sp" : "no"}"><span class="comp-icona">${ic("usb")}</span><div class="comp-testo"><div class="comp-riga"><span class="comp-titolo">${h(t("rp_tahoe"))}</span></div><p>${h(mac)}</p></div></li>
      <li class="comp stato-${sv === "ok" ? "ok" : sv === "experimental" ? "sp" : "no"}"><span class="comp-icona">${ic("strade")}</span><div class="comp-testo"><div class="comp-riga"><span class="comp-titolo">macOS 27 · Stambha</span></div><p>${h(t("rp_stambha_" + (sv || "unknown")))}</p></div></li></ul>`;
    let salva = "";
    if (conSalva) {
      const ch = D.dest ? (D.dest.chiavette || []).map((c) => ({ ...c, ok: c.ok !== false })) : D.dest;
      const elenco = !ch ? caricamento() : !ch.length ? `<p class="tenue">${h(t("rp_nessuna"))}</p>` : `<div class="dischi" role="radiogroup">${ch.map((c) => {
        const sel = S.salvaSu === c.part && c.ok;
        return `<button class="disco compatto ${sel ? "scelto" : ""} ${c.ok ? "" : "spento"}" role="radio" aria-checked="${sel}" ${c.ok ? `data-salva="${h(c.part)}" tabindex="${sel ? 0 : -1}"` : "disabled"}>
          <span class="disco-icona">${ic("usb")}</span><span class="disco-testo"><span class="disco-riga"><span class="disco-nome">${h(c.model)}</span>
          ${c.label ? `<span class="etichetta e-vuoto">${h(c.label)}</span>` : ""}${c.live ? `<span class="etichetta e-giallo">${h(t("rp_live"))}</span>` : ""}</span>
          <span class="disco-meta">${c.part ? `<span class="mono">${h(c.part)}</span><span class="punto">·</span>` : ""}${h((c.fstype || "").toUpperCase())} ${h(misura(c.size))}</span>
          ${!c.ok ? `<span class="disco-sotto perche">${h(c.why)}. ${h(c.todo)}</span>` : ""}</span>${c.ok ? '<span class="radio"></span>' : ""}</button>`;
      }).join("")}</div>`;
      salva = `<section class="gruppo spazio-su" id="salva-rapporto"><div class="gruppo-testa"><h2>${ic("salva")}${h(t("rp_salva_t"))}</h2>
          <button class="collegamento" data-azione="cerca-chiavette">${ic("aggiorna")}${h(t("rp_cerca"))}</button></div>
        <p class="gruppo-nota">${h(t("rp_salva_testo"))}</p>
        <div class="segm" role="radiogroup">${["hackmate", "anathema"].map((k) => `<button class="segm-voce ${S.tipoRapporto === k ? "attiva" : ""}" role="radio" aria-checked="${S.tipoRapporto === k}" data-tipo-rapporto="${k}" tabindex="${S.tipoRapporto === k ? 0 : -1}">${h(t("rp_tipo_" + k))}</button>`).join("")}</div>
        <div class="spazio-su-p">${elenco}</div>
        ${S.avviso ? `<div class="avvisi"><div class="avviso ${S.avviso.livello}">${ic(S.avviso.livello === "verde" ? "ok" : "attenzione")}<div>${h(S.avviso.testo)}</div></div></div>` : ""}
        <p class="tenue piccolo nota-sotto">${h(t("rp_privato"))}</p></section>`;
    }
    return `${conSalva ? schedaPc() : ""}${verdetto}
      <div class="due-colonne larghe">
        <div>${sapere ? `<h2 class="titoletto">${h(t("rp_sapere"))}</h2><ul class="elenco-comp">${sapere}</ul>` : ""}
          ${aPosto ? `<h2 class="titoletto">${h(t("rp_a_posto"))}</h2><div class="pillole-ok">${aPosto}</div>` : ""}</div>
        <div><h2 class="titoletto">${h(t("rp_strade"))}</h2>${strade}
          ${rap.correzioni ? `<p class="tenue piccolo">${h(t("rp_correzioni", { n: rap.correzioni }))}</p>` : ""}</div>
      </div>
      <div class="legenda"><button class="collegamento" data-azione="dettagli" aria-expanded="${S.dettagli}">${h(t("c_dettagli"))} ${ic("freccia", S.dettagli ? "giu" : "")}</button></div>
      ${S.dettagli ? `<dl class="dettagli">${righe}</dl>` : ""}${salva}`;
  }

  // ------------------------------------------------------------------ servizi: assistenza da remoto
  function vistaAssistenza() {
    const as = D.assist;
    if (as === undefined) return caricamento();
    if (!as) return `<div class="vuoto-stato">${ic("attenzione")}<p>${h(t("errore_servizio"))}</p></div>`;
    if (!as.attiva) {
      return `<div class="verdetto spento">${ic("assistenza")}<div><strong>${h(t("as_spenta"))}</strong><span>${h(t("as_solo_fiducia"))}</span></div></div>
        <ul class="elenco-comp">${["as_1", "as_2", "as_3", "as_4", "as_5", "as_6"].map((k, i) => `<li class="comp"><span class="comp-icona">${ic(["chiave", "rapporto", "strade", "lucchetto", "scudo", "spegni"][i])}</span><div class="comp-testo"><p class="forte">${h(t(k))}</p></div></li>`).join("")}</ul>
        <section class="gruppo spazio-su"><div class="lista-inset pad"><label class="campo"><span>${h(t("as_indirizzo"))}</span>
          <input id="indirizzo" type="url" autocomplete="off" spellcheck="false" placeholder="https://" value="${h(S.indirizzo || as.indirizzo || "")}"></label>
          <p class="gruppo-nota spazio-su-p">${h(t("as_indirizzo_testo"))}</p></div></section>
        ${S.avviso ? `<div class="avvisi"><div class="avviso ${S.avviso.livello}">${ic("attenzione")}<div>${h(S.avviso.testo)}</div></div></div>` : ""}`;
    }
    const coll = as.fase === "collegato";
    return `<div class="verdetto ${as.errore ? "info" : coll ? "ok" : "attesa"}">${coll ? ic("ok") : '<span class="ruota"></span>'}
        <div><strong>${h(as.errore ? t("as_errore") : coll ? t("as_collegato", { chi: as.chi || "" }) : t("as_attesa"))}</strong><span>${h(as.errore || as.indirizzo || "")}</span></div></div>
      ${!coll ? `<div class="codice"><span class="cred-etichetta">${h(t("as_codice"))}</span><span class="codice-valore mono">${h(as.codice || "")}</span>
        <span class="tenue piccolo">${h(t("as_codice_testo"))}</span></div>` : ""}
      ${as.domanda ? `<div class="pannello primo domanda"><p><strong>${h(t("as_domanda", { chi: as.chi || "" }))}</strong></p><p>${h(as.domanda.testo)}</p>
        <div class="bottoni-riga"><button class="bottone" data-rispondi="no">${h(t("as_no"))}</button><button class="bottone primario" data-rispondi="si">${h(t("as_si"))}</button></div></div>` : ""}
      ${(as.messaggi || []).length ? `<h2 class="titoletto">${h(t("as_messaggi"))}</h2><div class="lista-inset pad messaggi">${as.messaggi.slice(-5).map((m) => `<p>${h(m.testo)}</p>`).join("")}</div>` : ""}
      ${(as.fatti || []).length ? `<h2 class="titoletto">${h(t("as_fatti"))}</h2><ul class="elenco-comp">${as.fatti.slice(-12).map((x) => `<li class="comp"><span class="comp-icona">${ic("ok")}</span><div class="comp-testo"><p class="forte">${h(x)}</p></div></li>`).join("")}</ul>` : ""}
      <p class="tenue piccolo nota-sotto">${h(t("as_interrompi_nota"))} ${h(t("as_completo"))}</p>`;
  }

  // ------------------------------------------------------------------ servizi: strumenti (il menu F9)
  function vistaStrumenti() {
    const voci = [
      ["processori", "processore", t("st_processori"), t("st_processori_testo")],
      ["pause", "tempo", t("st_pause"), t("st_pause_testo")],
      ["aggiorna", "aggiorna", t("st_aggiorna"), t("st_aggiorna_testo")],
      ["assistenza-mac", "assistenza", t("st_assist_mac"), t("st_assist_mac_testo")],
      ["terminale", "terminale", t("st_terminale"), t("st_terminale_testo")],
      ["macos-disco", "disco", t("st_macos"), t("st_macos_testo")],
      ["semplice", "installa", t("st_semplice"), t("st_semplice_testo")],
      ["ricomincia", "aggiorna", t("st_ricomincia"), t("st_ricomincia_testo")],
      ["guida", "terminale", t("st_guida"), t("st_guida_testo")],
      ["riavvia", "riavvia", t("st_riavvia"), ""],
      ["spegni", "spegni", t("st_spegni"), ""],
    ];
    return `<div class="lista-inset">${voci.map(([k, icona, titolo, testo]) => `
      <button class="riga-strumento" data-strumento="${k}"><span class="comp-icona">${ic(icona)}</span>
        <span class="riga-opz-testo"><span class="riga-opz-titolo">${h(titolo)}</span>${testo ? `<p>${h(testo)}</p>` : ""}</span>${ic("freccia", "tenue")}</button>`).join("")}</div>
      ${S.avviso ? `<div class="avvisi"><div class="avviso ${S.avviso.livello}">${ic(S.avviso.livello === "verde" ? "ok" : "attenzione")}<div>${h(S.avviso.testo)}</div></div></div>` : ""}`;
  }

  // ------------------------------------------------------------------ cornice: barra laterale, testa, piede
  function vistaLaterale() {
    const lista = passi();
    const i0 = indice();
    const voci = (S.percorso ? ["home", ...lista] : lista).map((id) => {
      const i = lista.indexOf(id);
      const qui = !S.servizio && id === S.pagina;
      const fatto = S.percorso ? (id === "home" || (i >= 0 && i < i0)) : i < i0;
      const stato = qui ? "attivo" : fatto ? "fatto" : "dopo";
      const cliccabile = !qui && fatto && !bloccato() && !(S.occupato);
      const etichetta = id === "home" ? t(!S.percorso ? "p_home" : S.percorso === "auto" ? "p_home_auto" : "p_home_esperti") : t("p_" + id);
      const sotto = S.servizio && id === S.pagina ? "qui-sotto" : "";
      return `<li><button class="voce ${stato} ${sotto}" ${cliccabile || (S.servizio && id === S.pagina) ? `data-vai="${id}"` : "disabled"} ${qui ? 'aria-current="step"' : ""}>
        <span class="voce-icona">${fatto ? ICONE.ok : ICONE[ICONA_PAGINA[id]]}</span><span>${h(etichetta)}</span></button></li>`;
    }).join("");
    const as = D.assist && D.assist.attiva;
    const servizi = SERVIZI.map(([k, icona]) => {
      const punto = k === "assistenza" && as ? '<i class="punto-stato verde"></i>' : k === "rete" && rete() ? `<i class="punto-stato ${online() ? "verde" : "giallo"}"></i>` : "";
      return `<li><button class="voce servizio ${S.servizio === k ? "attivo" : ""}" data-servizio="${k}" ${S.servizio === k ? 'aria-current="page"' : ""}>
        <span class="voce-icona">${ICONE[icona]}</span><span>${h(t("sv_" + k))}</span>${punto}</button></li>`;
    }).join("");
    return `
      <div class="marchio"><span class="marchio-logo">${ICONE.logo}</span>
        <span class="marchio-testo"><strong>${h(t("prodotto"))}</strong><span>${h(t("titolo"))}</span></span></div>
      <nav aria-label="${h(t("passi"))}"><ol class="voci">${voci}</ol></nav>
      <nav class="servizi" aria-label="${h(t("servizi"))}"><div class="servizi-titolo">${h(t("servizi"))}</div><ul class="voci">${servizi}
        <li><button class="voce servizio" data-azione="guida"><span class="voce-icona">${ICONE.terminale}</span><span>${h(t("sv_guida"))}</span></button></li></ul></nav>
      <div class="laterale-piede">
        <div class="mini-segm" role="radiogroup" aria-label="${h(t("lingua"))}">
          ${["it", "en"].map((l) => `<button role="radio" aria-checked="${S.lingua === l}" class="${S.lingua === l ? "attiva" : ""}" data-lingua="${l}" title="${l === "it" ? "Italiano" : "English"}">${l.toUpperCase()}</button>`).join("")}
        </div>
        <div class="mini-segm" role="radiogroup" aria-label="${h(t("tema"))}">
          ${["chiaro", "scuro"].map((k) => `<button role="radio" aria-checked="${S.tema === k}" class="${S.tema === k ? "attiva" : ""}" data-tema="${k}" title="${h(t("tema_" + k))}" aria-label="${h(t("tema_" + k))}">${ICONE[k === "chiaro" ? "sole" : "luna"]}</button>`).join("")}
        </div>
      </div>`;
  }

  const TITOLI = {
    analisi: ["a_titolo", "a_testo"], sistema: ["s_titolo", "s_testo"], computer: ["c_titolo", "c_testo"], disco: ["d_titolo", "d_testo"],
    grafica: ["g_titolo", "g_testo"], "rete-mac": ["rm_titolo", "rm_testo"], accesso: ["u_titolo", "u_testo"], impostazioni: ["im_titolo", "im_testo"],
    riepilogo: ["r_titolo", "r_testo"], installazione: ["i_titolo", "i_testo"], fine: ["f_titolo", "f_testo"],
    internet: ["n_titolo", "n_testo"], chiavetta: ["k_titolo", "k_testo_breve"], "riepilogo-t": ["r_titolo", "t_r_testo"],
    strumento: ["t_titolo", "t_testo"], dopo: ["dp_titolo", "dp_testo"], efi: ["e_titolo", "e_testo"], "efi-fine": ["e_fine_titolo", "e_fine_testo"],
    rete: ["n_titolo_s", "n_testo_s"], rapporto: ["rp_titolo", "rp_testo"], assistenza: ["as_titolo", "as_testo"], strumenti: ["st_titolo", "st_testo"],
  };
  function vistaTesta() {
    const id = S.servizio || S.pagina;
    if (!S.servizio && (id === "lingua" || id === "home")) return "";
    let [a, b] = TITOLI[id];
    if (id === "disco" && S.percorso === "auto" && !S.servizio) b = "d_testo_auto";
    const nome = { nome: nomeStrumento() };
    const segno = ["fine", "dopo"].includes(id) && !S.servizio ? `<span class="testa-segno">${ICONE.ok}</span>` : "";
    const sopra = S.servizio ? t("servizi") : t(S.percorso === "auto" ? "p_home_auto" : "p_home_esperti") + " · " + t("passo_di", { n: indice() + 1, tot: passi().length });
    return `<div class="testa-passo">${h(sopra)}</div>
      <h1 id="titolo" tabindex="-1">${segno}${h(t(a, nome))}</h1><p>${h(t(b, nome))}</p>`;
  }

  function puoContinuare() {
    const id = S.pagina;
    if (S.occupato) return false;
    if (id === "lingua") return true;
    if (id === "home") return !!S.sceltaHome;
    if (id === "analisi") return !!D.hardware && piano().strada !== "nessuna";
    if (id === "sistema") return !!S.strada && !(S.strada === "anathema" && (!(D.stato || {}).pronto || !(D.driver || {}).name) && S.percorso === "auto");
    if (id === "disco") return !!disco();
    if (id === "grafica") return true;
    if (id === "rete-mac") return !(S.opzioni.wifiPass && S.opzioni.wifiPass.length < 8 && !S.opzioni.wifiStessa);
    if (id === "accesso") return accessoOk() && !(S.opzioni.wifiPass && S.opzioni.wifiPass.length < 8 && !S.opzioni.wifiStessa);
    if (id === "riepilogo") return disco() && S.conferma.trim() === disco().name && (!servonoLicenze() || licenzeOk());
    if (id === "impostazioni") return disco() && S.conferma.trim() === disco().name && (!servonoLicenze() || licenzeOk()) && accessoOk() &&
      !(S.opzioni.wifiPass && S.opzioni.wifiPass.length < 8 && !S.opzioni.wifiStessa);
    if (id === "installazione") return !!(S.prog && S.prog.finished && !S.prog.failed);
    if (id === "internet") return online();
    if (id === "chiavetta") return !!S.usb;
    if (id === "riepilogo-t") return online();
    if (id === "strumento") return !D.strumentoAperto;
    if (id === "efi") return S.efi.cosa === "prepara" || !!S.efi.dove;
    return true;
  }

  function vistaPiede() {
    if (S.servizio) {
      const sx = `<button class="bottone" data-azione="chiudi-servizio" data-nav>${ic("indietro")}${h(t("sv_torna"))}</button>`;
      let dx = "";
      if (S.servizio === "rapporto") dx = `<button class="bottone primario" data-azione="salva-rapporto" data-nav ${S.salvaSu && !S.occupato ? "" : "disabled"}>${ic("salva")}${h(t("rp_salva"))}</button>`;
      if (S.servizio === "assistenza" && D.assist) dx = D.assist.attiva
        ? `<button class="bottone primario pericolo" data-azione="assist-ferma" data-nav>${h(t("as_ferma"))}</button>`
        : `<button class="bottone primario" data-azione="assist-avvia" data-nav ${S.occupato ? "disabled" : ""}>${h(t("as_avvia"))}</button>`;
      if (S.servizio === "rete") dx = `<button class="bottone" data-azione="ricontrolla" data-nav>${ic("aggiorna")}${h(t("n_ricontrolla"))}</button>`;
      return `<div class="piede-tasti">${h(t("tasti_servizio"))}</div><div class="piede-bottoni">${sx}<div class="destra">${dx}</div></div>`;
    }
    const id = S.pagina;
    const indietroOk = id !== "lingua" && !bloccato();
    let primario = t("continua"), cls = "";
    if (id === "lingua") primario = S.lingua === "en" ? "Continue" : "Continua";
    if (id === "home") primario = t("inizia");
    if (id === "riepilogo" || id === "impostazioni") { const r = riepilogo(); primario = r.via.length ? t("cancella_installa") : t("installa"); cls = r.via.length ? "pericolo" : ""; }
    if (id === "strumento") primario = t("t_avvia", { nome: nomeStrumento() });
    if (id === "efi") primario = t(S.efi.cosa === "prepara" ? "e_prepara_b" : "e_controlla_b");
    const sinistra = id === "installazione" && S.prog && S.prog.running
      ? `<button class="bottone" data-azione="annulla" data-nav>${h(t("annulla"))}</button>`
      : indietroOk ? `<button class="bottone" data-azione="indietro" data-nav>${ic("indietro")}${h(t("indietro"))}</button>` : "<span></span>";
    let destra;
    if (id === "fine" || id === "dopo" || id === "efi-fine") {
      destra = `<button class="bottone" data-azione="esci" data-nav>${h(t("f_esci"))}</button>
        ${id === "dopo" ? `<button class="bottone" data-azione="spegni" data-nav>${ic("spegni")}${h(t("st_spegni"))}</button>` : ""}
        <button class="bottone primario" data-azione="riavvia" data-nav>${ic("riavvia")}${h(t("f_riavvia"))}</button>`;
    } else if (id === "installazione" && !(S.prog && S.prog.finished)) {
      destra = S.prog && (S.prog.failed || S.prog.fermata) ? `<button class="bottone primario" data-azione="ricomincia" data-nav>${h(t("indietro"))}</button>` : "";
    } else if (id === "internet" && !online()) {
      destra = `<button class="bottone" data-azione="salta" data-nav>${h(t("n_salta"))}</button>
        <button class="bottone primario" data-azione="avanti" data-nav disabled>${h(primario)}</button>`;
    } else if (id === "analisi" && piano().strada === "nessuna") {
      destra = "";
    } else {
      destra = `<button class="bottone primario ${cls}" data-azione="avanti" data-nav ${puoContinuare() ? "" : "disabled"}>${h(primario)}</button>`;
    }
    const tasti = !bloccato() ? t("tasti") : id === "installazione" && S.prog && S.prog.running ? t("tasti_install") : "";
    return `<div class="piede-tasti">${h(tasti)}</div><div class="piede-bottoni">${sinistra}<div class="destra">${destra}</div></div>`;
  }

  const VISTE = {
    lingua: vistaLingua, home: vistaHome, analisi: vistaAnalisi, sistema: vistaSistema, computer: vistaComputer, disco: vistaDisco,
    grafica: vistaGrafica, "rete-mac": vistaReteMac, accesso: vistaAccesso, impostazioni: vistaImpostazioni, riepilogo: vistaRiepilogo,
    installazione: vistaInstallazione, fine: vistaFine, internet: vistaRete, chiavetta: vistaChiavetta, "riepilogo-t": vistaRiepilogoT,
    strumento: vistaStrumento, dopo: vistaDopo, efi: vistaEfi, "efi-fine": vistaEfiFine,
    rete: vistaRete, rapporto: () => vistaRapporto(true), assistenza: vistaAssistenza, strumenti: vistaStrumenti,
  };
  function vistaCorpo() {
    if (S.errore) return `<div class="vuoto-stato">${ic("attenzione")}<p>${h(S.errore)}</p><button class="bottone" data-azione="ricarica">${h(t("riprova"))}</button></div>`;
    return VISTE[S.servizio || S.pagina]();
  }

  // ------------------------------------------------------------------ disegno
  let ultimaVista = "";
  function disegna(opz = {}) {
    const root = document.documentElement;
    root.lang = S.lingua;
    root.dataset.tema = S.tema;
    document.title = `${t("titolo")} — ${t("prodotto")}`;
    const vista = S.servizio || S.pagina;
    const attivo = document.activeElement;
    const chiaveFuoco = attivo && attivo !== document.body ? chiaveDi(attivo) : null;
    const selezione = attivo && attivo.tagName === "INPUT" ? [attivo.selectionStart, attivo.selectionEnd] : null;
    const corpo = $("#corpo");
    const scorri = ultimaVista === vista ? corpo.scrollTop : 0;
    $("#laterale").innerHTML = vistaLaterale();
    const as = D.assist && D.assist.attiva;
    $("#barra-titolo").innerHTML = `${h(t("titolo"))} — ${h(t("prodotto"))}${as ? `<button class="pillola-assist" data-servizio="assistenza">${ic("assistenza")}${h(t(D.assist.fase === "collegato" ? "as_pillola_on" : "as_pillola_attesa", { codice: D.assist.codice || "" }))}</button>` : ""}`;
    $("#testa").innerHTML = vistaTesta();
    $("#testa").hidden = !$("#testa").innerHTML.trim();
    corpo.innerHTML = `<div class="vista ${ultimaVista !== vista ? "entra" : ""}" data-passo="${vista}">${vistaCorpo()}</div>`;
    corpo.className = "corpo corpo-" + vista;
    $("#piede").innerHTML = vistaPiede();
    corpo.querySelectorAll("[data-base]").forEach((el) => { el.style.flexBasis = el.dataset.base + "%"; });
    corpo.querySelectorAll("[data-larghezza]").forEach((el) => { el.style.width = el.dataset.larghezza + "%"; });
    if (ultimaVista !== vista) {
      corpo.scrollTop = 0;
      ultimaVista = vista;
      const tit = $("#titolo");
      if (tit && !opz.senzaFuoco) tit.focus({ preventScroll: true });
      annuncia(tit ? tit.textContent : "");
    } else {
      corpo.scrollTop = scorri;
      if (chiaveFuoco) {
        const el = document.querySelector(chiaveFuoco);
        if (el) {
          el.focus({ preventScroll: true });
          if (selezione && el.setSelectionRange) try { el.setSelectionRange(...selezione); } catch (_) { /* tipo senza selezione */ }
        }
      }
    }
  }
  const CHIAVI = ["data-disco", "data-modo", "data-parte", "data-libero", "data-opzione", "data-proc", "data-lingua", "data-tema", "data-azione",
                  "data-vai", "data-percorso", "data-strada", "data-usb", "data-servizio", "data-salva", "data-tipo-rapporto", "data-rete",
                  "data-strumento", "data-lingua-pag", "data-efi-cosa", "data-efi-dove", "data-tastiera", "data-rispondi", "data-esci"];
  function chiaveDi(el) {
    if (el.id) return "#" + CSS.escape(el.id);
    for (const a of CHIAVI) if (el.hasAttribute(a)) return `[${a}="${CSS.escape(el.getAttribute(a))}"]`;
    return null;
  }

  // ------------------------------------------------------------------ dialogo (sì/no, con un campo o con delle scelte)
  function dialogo({ titolo, testo, si, no, pericolo, campo, scelte }) {
    return new Promise((fine) => {
      const velo = $("#velo");
      velo.hidden = false;
      const campoHtml = campo ? `<label class="campo dlg-campo"><span>${h(campo.etichetta)}</span>
        <input id="dlg-campo" type="${campo.tipo || "text"}" autocomplete="off" spellcheck="false" value="${h(campo.valore || "")}"></label>` : "";
      const scelteHtml = scelte ? `<div class="righe-scelta dlg-scelte">${scelte.map((s, i) => `<button class="riga-scelta" data-r="s${i}"><span class="riga-scelta-testo"><span>${h(s.testo)}</span>${s.sotto ? `<small>${h(s.sotto)}</small>` : ""}</span></button>`).join("")}</div>` : "";
      velo.innerHTML = `<div class="dialogo" role="alertdialog" aria-modal="true" aria-labelledby="dlg-t" aria-describedby="dlg-p">
        <h2 id="dlg-t">${h(titolo)}</h2><p id="dlg-p">${h(testo || "")}</p>${campoHtml}${scelteHtml}
        <div class="dialogo-bottoni">${no ? `<button class="bottone" data-r="no">${h(no)}</button>` : ""}
        ${si ? `<button class="bottone primario ${pericolo ? "pericolo" : ""}" data-r="si">${h(si)}</button>` : ""}</div></div>`;
      const prima = document.activeElement;
      S.dialogo = (r) => {
        const v = campo && r === "si" ? $("#dlg-campo").value : null;
        velo.hidden = true; velo.innerHTML = ""; S.dialogo = null; if (prima && prima.isConnected) prima.focus();
        if (campo) fine(r === "si" ? v : null);
        else if (scelte) fine(typeof r === "string" && r.startsWith("s") ? scelte[Number(r.slice(1))].k : null);
        else fine(r === "si");
      };
      velo.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => S.dialogo(b.dataset.r)));
      (campo ? $("#dlg-campo") : $(scelte ? ".dlg-scelte button" : '[data-r="no"]', velo) || $("button", velo)).focus();
    });
  }
  const ok = (titolo, testo) => dialogo({ titolo, testo, si: t("ho_capito") });

  // ------------------------------------------------------------------ caricamento dei dati per ogni pagina
  const PIANO_DATI = () => [serve("stato", VIE.stato), serve("hardware", VIE.hardware), serve("driver", VIE.driver), serve("piano", VIE.piano),
                            serve("controlli", VIE.controlli), serve("accesso", VIE.accesso), serve("reteRaw", VIE.rete)];
  async function entra() {
    const v = S.servizio || S.pagina;
    const prima = [];
    if (["home", "lingua"].includes(v)) prima.push(serve("inizio", VIE.inizio), serve("stato", VIE.stato), serve("reteRaw", VIE.rete));
    if (["analisi", "sistema", "computer", "grafica", "rete-mac", "accesso", "impostazioni", "riepilogo"].includes(v)) prima.push(...PIANO_DATI());
    if (v === "sistema") prima.push(serve("strade", VIE.strade));
    if (["disco", "riepilogo", "impostazioni", "analisi"].includes(v)) prima.push(serve("dischi", VIE.dischi));
    if (v === "analisi") prima.push(serve("pezzi", VIE.pezzi, true));
    if (v === "impostazioni") prima.push(serve("imp", VIE.imp, true).then(sincronizza));
    if (v === "internet" || v === "rete") prima.push(serve("reteRaw", VIE.rete, true));
    if (v === "chiavetta") prima.push(serve("usb", viaUsb(), true));
    if (v === "riepilogo-t" || v === "strumento" || v === "dopo") prima.push(serve("usb", viaUsb()), serve("controlli", VIE.controlli), serve("reteRaw", VIE.rete));
    if (v === "rapporto") prima.push(serve("controlli", VIE.controlli), serve("dest", VIE.dest, true), serve("hardware", VIE.hardware), serve("driver", VIE.driver), serve("piano", VIE.piano));
    if (v === "assistenza") prima.push(serve("assist", VIE.assist, true));
    if (v === "dopo") prima.push(serve("dopo", VIE.dopo, true));
    if (v === "efi") prima.push(serve("soloefi", VIE.soloefi));
    await Promise.all(prima);
    if (v === "disco") sistemaDisco();
    if ((v === "internet" || v === "rete") && rete() && rete().wifi.presente && D.wifi === undefined) serve("wifi", viaWifi()).then(() => disegna());
    disegna();
    ripeti();
  }
  // controlli che si ripetono da soli mentre la pagina è aperta
  let ripetiT = 0;
  function ripeti() {
    clearTimeout(ripetiT);
    const v = S.servizio || S.pagina;
    const ogni = { internet: 4000, rete: 4000, chiavetta: 2000, assistenza: 1000, strumento: 1000, rapporto: 5000 }[v];
    if (!ogni) return;
    ripetiT = setTimeout(async () => {
      if ((S.servizio || S.pagina) !== v || S.dialogo) return ripeti();
      if (v === "internet" || v === "rete") { await serve("reteRaw", VIE.rete, true); if (online() && v === "internet" && !S.servizio) annunciaUnaVolta(t("n_ok")); }
      if (v === "chiavetta") await serve("usb", viaUsb(), true);
      if (v === "assistenza") await serve("assist", VIE.assist, true);
      if (v === "rapporto") await serve("dest", VIE.dest, true);
      if (v === "strumento" && D.strumentoAperto) {
        // nella live la pagina si chiude mentre HackMate o Stambha lavorano; si riapre con dopo_strumento
        const ini = await api(VIE.inizio).catch(() => null);
        if (ini && ini.dopo_strumento) { D.strumentoAperto = false; S.pagina = "dopo"; return entra(); }
      }
      if (!document.activeElement || document.activeElement.tagName !== "INPUT") disegna();
      ripeti();
    }, ogni);
  }
  let annunciato = "";
  function annunciaUnaVolta(x) { if (annunciato !== x) { annunciato = x; annuncia(x); } }
  // l'assistenza si vede da ogni pagina (pillola in alto, domande di chi assiste): si controlla finché il servizio risponde
  async function assistenzaSempre() {
    if (D.assist !== null) {
      try { D.assist = await api(VIE.assist); } catch (e) { D.assist = null; }
      if (!S.dialogo && (!document.activeElement || document.activeElement.tagName !== "INPUT")) disegna({ senzaFuoco: true });
      const dm = D.assist && D.assist.domanda;
      if (dm && dm.rid !== S.domandaVista && !S.dialogo) { S.domandaVista = dm.rid; rispondiAssistenza(dm); }
    }
    if (D.assist !== null) setTimeout(assistenzaSempre, FINTA ? 1500 : 3000);
  }
  async function rispondiAssistenza(dm, si) {
    if (si === undefined) si = await dialogo({ titolo: t("as_domanda", { chi: dm.chi || (D.assist || {}).chi || "" }), testo: dm.testo, si: t("as_si"), no: t("as_no") });
    S.domandaVista = dm.rid;
    const r = await api("/api/assistenza/rispondi", { rid: dm.rid, si: !!si }).catch(() => ({}));
    await serve("assist", VIE.assist, true);
    const vai = { "vai-internet": () => { S.servizio = "rete"; }, "vai-computer": () => { S.servizio = "rapporto"; },
                  "vai-chiavetta": () => { if (passi().includes("chiavetta")) { S.servizio = null; S.pagina = "chiavetta"; } },
                  "vai-pronti": () => { if (passi().includes("riepilogo")) { S.servizio = null; S.pagina = "riepilogo"; } } }[r && r.vai];
    if (vai && !bloccato()) { vai(); S.avviso = null; disegna(); return entra(); }
    disegna();
  }

  function sistemaDisco() {
    const usabili = (D.dischi || []).filter((d) => d.ok);
    if (usabili.some((d) => d.dev === S.scelta.disco)) return;
    const pd = piano().disco;
    // nell'automatica: il disco proposto dal piano (hmlpiano), con il suo modo; poi le nostre regole
    // nell'automatica si propone il disco del piano (hmlpiano), usato tutto: la persona può scegliere lo spazio libero
    if (S.percorso === "auto" && pd && usabili.some((d) => d.dev === pd.dev)) {
      S.scelta.disco = pd.dev;
      impostaModo("intero");
      return;
    }
    const c = S.percorso === "auto" ? discoConsigliato() : usabili[0];
    S.scelta.disco = c ? c.dev : "";
    impostaModo(S.percorso === "auto" ? "intero" : undefined);
  }
  function impostaModo(modo) {
    const d = disco();
    if (!d) return;
    const m = modiPossibili(d);
    S.scelta.modo = modo === "libero" && !m.libero ? "intero" : modo || (m.libero ? "libero" : "intero");
    if (S.scelta.modo === "partizione") S.scelta.parte = (m.parti[0] || {}).n || 0;
    S.scelta.libero = 0;
    S.conferma = "";
  }
  // le scelte consigliate, uguali per i due percorsi: la persona esperta parte da queste
  function applicaPiano() {
    const pi = piano(), d = D.driver || {};
    // tutte le funzioni e le correzioni che valgono per questo computer, accese di base (si spengono in «Impostazioni»)
    S.opzioni.intel = !!d.name;
    S.opzioni.metal = !!d.name && !["no", "never"].includes(d.metal || "never");
    S.opzioni.opengl = !!d.opengl && online();
    S.opzioni.reteAudio = true;
    S.opzioni.laptop = !!d.laptop;
    S.opzioni.attesa = true;
    S.opzioni.italiano = S.lingua === "it";
    S.opzioni.proc = pi.processori || (((d.cpu || {}).default || "tutti") === "tutti" ? "tutti" : "1");
    S.opzioni.assistMac = pi.assistenza_mac !== false;
    S.opzioni.wifiStessa = !!((pi.rete || {}).wifi_live);
    ((D.piano || {}).interruttori || []).forEach((x) => { if (S.opzioni[x.id] === undefined) S.opzioni[x.id] = !!x.acceso; });
    S.accesso.utente = pi.utente || S.accesso.utente;
    S.accesso.password = pi.password_base || BASE_PW;
    if (!S.strada && pi.strada !== "nessuna") S.strada = pi.strada;
  }
  // gli interruttori del servizio (GET/POST /api/impostazioni) e il loro riflesso nelle scelte della pagina
  const valoreImp = (id) => !!(((D.imp || {}).impostazioni || []).find((x) => x.id === id) || {}).acceso;
  function sincronizza() {
    const lista = (D.imp || {}).impostazioni;
    if (!Array.isArray(lista)) return;
    const v = Object.fromEntries(lista.map((x) => [x.id, !!x.acceso]));
    const o = S.opzioni;
    if ("driver_intel" in v) o.intel = v.driver_intel;
    if ("metal" in v) o.metal = v.metal;
    if ("opengl" in v) o.opengl = v.opengl;
    if ("rete" in v) o.reteAudio = v.rete;
    if ("audio" in v) o.audio = v.audio;
    if ("processori" in v) o.proc = v.processori ? "tutti" : "1";
    if ("attesa" in v) o.attesa = v.attesa;
    if ("assistenza" in v) o.assistMac = v.assistenza;
    if ("portatile" in v) o.laptop = v.portatile;
    if ("lingua_mac" in v) o.italiano = v.lingua_mac;
    if ("disco_intero" in v && disco()) impostaModo(v.disco_intero ? "intero" : "libero");
  }
  async function cambiaImpostazione(id, on) {
    const r = await api(VIE.imp, { valori: { [id]: on } }).catch((e) => ({ ok: false, errore: String(e.message || e) }));
    if (r.ok === false) { await ok(t("im_titolo"), errore(r)); return disegna(); }
    D.imp = r;
    const conferma = S.conferma;
    sincronizza();
    if (id !== "disco_intero") S.conferma = conferma;
    if (["driver_intel", "opengl"].includes(id)) S.licenzeOk = false;
    delete D.pezzi;
    disegna();
  }

  // una risposta {"ok": false, "codice": "conferma", "domanda": …}: si chiede e si rimanda con la conferma
  async function conConferma(via, corpo, campo = "conferma", valore = true, testi = {}) {
    let r = await api(via, corpo).catch((e) => ({ ok: false, errore: String(e.message || e) }));
    if (!r.ok && r.codice === "conferma") {
      const si = await dialogo({ titolo: r.errore || testi.titolo || t("conferma_t"), testo: r.domanda || "", si: testi.si || t("continua"), no: t("annulla"), pericolo: testi.pericolo });
      if (!si) return { ok: false, annullata: true };
      r = await api(via, { ...corpo, [campo]: valore }).catch((e) => ({ ok: false, errore: String(e.message || e) }));
    }
    return r;
  }
  const errore = (r) => r.errore || r.messaggio || "";

  // ------------------------------------------------------------------ navigazione
  async function vai(pagina) { S.pagina = pagina; S.servizio = null; S.avviso = null; disegna(); await entra(); }

  async function avanti() {
    if (!puoContinuare()) return;
    const id = S.pagina;
    if (id === "lingua") return vai("home");
    if (id === "home") {
      S.percorso = S.sceltaHome;
      api("/api/modo", { modo: S.percorso === "auto" ? "automatico" : "esperti" }).catch(() => {});
      S.pagina = S.percorso === "auto" ? "analisi" : "sistema";
      disegna();
      await Promise.all(PIANO_DATI());
      applicaPiano();
      return entra();
    }
    if (id === "sistema") {
      const r = await conConferma("/api/strada", { strada: S.strada === "tahoe" ? "hackmate" : S.strada }, "anche_se_non_adatta", true, { si: t("s_lo_stesso") });
      if (r.annullata) return;
      if (!r.ok && errore(r)) { await ok(t("i_errore"), errore(r)); return; }
      delete D.usb;
    }
    if (id === "accesso") {
      const r = await api("/api/accesso/controlla", { password: S.accesso.password }).catch(() => ({ ok: true }));
      if (r.ok === false) { await ok(t("u_password"), errore(r)); return; }
    }
    if (id === "chiavetta") {
      const u = usbScelta();
      const r = await conConferma("/api/chiavetta", { dev: u.dev }, "conferma", true, { si: t("k_usa"), pericolo: true });
      if (r.annullata) return;
      if (!r.ok) { await ok(t("i_errore"), errore(r)); return; }
      if ((r.altri_usb || []).length) await ok(t("k_altri_t"), t("k_altri", { elenco: r.altri_usb.join(", ") }));
    }
    if (id === "riepilogo" || id === "impostazioni") return installa();
    if (id === "strumento") return avviaStrumento();
    if (id === "efi") return preparaEfi();
    if (id === "installazione") D.utente = await api("/api/utente").catch(() => ({}));
    const lista = passi();
    const dopo = lista[lista.indexOf(id) + 1];
    if (dopo) return vai(dopo);
  }
  function indietro() {
    if (S.servizio) { S.servizio = null; S.avviso = null; disegna(); return entra(); }
    if (bloccato() || S.pagina === "lingua") return;
    if (S.pagina === "home") return vai("lingua");
    const lista = passi(), i = lista.indexOf(S.pagina);
    if (i <= 0) { S.percorso = null; return vai("home"); }
    return vai(lista[i - 1]);
  }
  async function aEsperti() {
    // dal percorso automatico a quello per esperti, con le stesse scelte già fatte
    S.percorso = "esperti"; S.sceltaHome = "esperti";
    api("/api/modo", { modo: "esperti" }).catch(() => {});
    if (!S.strada) S.strada = piano().strada === "nessuna" ? "anathema" : piano().strada;
    return vai("sistema");
  }

  async function installa() {
    const r = riepilogo(), o = S.opzioni, drv = D.driver || {}, live = (piano().rete || {}).wifi_live;
    const base = S.percorso === "auto" && piano().installa ? { ...piano().installa } : {};
    const corpo = Object.assign(base, {
      disco: r.d.dev, nome: S.conferma.trim(), modo: r.dove.modo, identita: r.d.identita || r.d.identity || undefined,
      tabella: (posti(r.d) || {}).table || "",
      driver: { intel: !!(drv.name && o.intel), metal: !!(drv.name && o.intel && o.metal && !["no", "never"].includes(drv.metal)),
                opengl: !!(drv.name && o.intel && o.opengl && drv.opengl) },
      wifi: !drv.wifi ? null : live && o.wifiStessa ? { stessa_della_live: true, nome: live } : o.wifiNome ? { nome: o.wifiNome, password: o.wifiPass } : null,
      processori: o.proc, chiudi_aperte: (r.d.open || []).length > 0,
      password: S.accesso.password, accesso: { utente: S.accesso.utente, password: S.accesso.password },
      licenze: servonoLicenze() && licenzeOk() ? "AGREE" : null, licenze_servono: servonoLicenze(),
      assistenza: !!o.assistMac,
      // richieste di F36a (API.md): rete e audio con i driver, driver del portatile, correzione delle pause, lingua
      rete_audio: !!o.reteAudio, portatile: !!o.laptop, attesa: o.attesa ? "corretta" : "originale", lingua_mac: !!o.italiano,
      interruttori: Object.fromEntries(interruttori().map((x) => [x.id, !!(x.on && !x.disattivo)])),
    });
    corpo.driver.rete_audio = !!o.reteAudio;
    Object.assign(corpo, { rete: !!o.reteAudio, audio: o.audio !== false, attesa: !!o.attesa });
    if (S.percorso === "auto" && D.imp) corpo.usa_impostazioni = true;
    if (r.dove.modo === "libero") Object.assign(corpo, { inizio: r.dove.spazio.start, fine: r.dove.spazio.end });
    else { delete corpo.inizio; delete corpo.fine; }
    if (r.dove.modo === "partizione") corpo.partizione = r.dove.parte.n; else delete corpo.partizione;
    S.occupato = true;
    disegna();
    let risposta;
    if (corpo.licenze === "AGREE") {
      // i driver non sono sulla chiavetta: si preparano prima, con le licenze accettate (API.md, driver.pronti)
      const prep = S.percorso === "auto" && D.imp ? { usa_impostazioni: true, licenze: "AGREE" }
        : { scelta: corpo.driver.metal ? "metal" : "schermo", opengl: corpo.driver.opengl, licenze: "AGREE" };
      try { risposta = await api("/api/driver/prepara", prep); } catch (e) { risposta = { ok: false, errore: String(e.message || e) }; }
      if (risposta.ok) S.dopoDriver = { ...corpo, licenze: null };
    } else {
      try { risposta = await api("/api/installa", corpo); } catch (e) { risposta = { ok: false, errore: String(e.message || e) }; }
    }
    S.occupato = false;
    if (!risposta.ok) {
      await dialogo({ titolo: t("i_errore"), testo: errore(risposta), si: t("chiudi") });
      disegna();
      return;
    }
    S.pagina = "installazione";
    S.prog = { previsti: [], done: [], running: true };
    disegna();
    segui();
  }
  async function segui() {
    clearTimeout(S.timer);
    try { S.prog = await api("/api/avanzamento"); } catch (e) { console.warn(e); }
    if (S.pagina !== "installazione") return;
    if (!S.servizio) disegna({ senzaFuoco: true });
    if (S.prog && S.prog.finished && !S.prog.failed && S.dopoDriver) {
      // finita la preparazione dei driver: parte la scrittura del disco con le stesse scelte
      const corpo = S.dopoDriver;
      S.dopoDriver = null;
      const r = await api("/api/installa", corpo).catch((e) => ({ ok: false, errore: String(e.message || e) }));
      if (!r.ok) { await dialogo({ titolo: t("i_errore"), testo: errore(r), si: t("chiudi") }); S.pagina = "riepilogo"; S.prog = null; return disegna(); }
      S.prog = { previsti: [], done: [], running: true };
      S.timer = setTimeout(segui, 600);
      return;
    }
    if (S.prog && S.prog.finished && !S.prog.failed) {
      S.timer = setTimeout(() => { if (S.pagina === "installazione" && !S.servizio) avanti(); else segui(); }, 1200);
      return;
    }
    if (S.prog && (S.prog.running || !S.prog.previsti || !S.prog.previsti.length)) S.timer = setTimeout(segui, 1000);
  }
  async function annulla() {
    const si = await dialogo({ titolo: t("i_annulla_t"), testo: t("i_annulla"), si: t("i_ferma"), no: t("i_continua"), pericolo: true });
    if (!si) return;
    await api("/api/annulla", {}).catch(() => {});
    segui();
  }
  // HackMate o Stambha: la guida li avvia con la chiavetta scelta (POST /api/esci {"verso": …}); l'installatore si chiude
  async function avviaStrumento() {
    S.occupato = true; disegna();
    const r = await api("/api/esci", { verso: strada() === "stambha" ? "stambha" : "hackmate" }).catch((e) => ({ ok: false, errore: String(e.message || e) }));
    S.occupato = false;
    if (!r.ok) { await ok(t("i_errore"), errore(r)); return disegna(); }
    D.strumentoAperto = true;
    disegna(); ripeti();
  }
  async function preparaEfi() {
    if (S.efi.cosa === "prepara") return esci("soloefi");
    S.occupato = true; disegna();
    const r = await api("/api/soloefi/controlla", { part: S.efi.dove }).catch((e) => ({ ok: false, error: String(e.message || e) }));
    S.occupato = false;
    D.efiEsito = r;
    return vai("efi-fine");
  }
  async function salvaRapporto() {
    S.occupato = true; S.avviso = null; disegna();
    const r = await api("/api/rapporto/salva", { part: S.salvaSu, cosa: S.tipoRapporto }).catch((e) => ({ ok: false, errore: String(e.message || e) }));
    S.occupato = false;
    S.avviso = { livello: r.ok ? "verde" : "rosso", testo: errore(r) };
    disegna();
  }
  async function collegaWifi(n) {
    let pw = "";
    if (!["open", "owe"].includes(n.security)) {
      pw = await dialogo({ titolo: t("n_pw_titolo", { rete: n.ssid }), testo: t("n_pw_testo"), campo: { etichetta: t("o_wifi_password"), tipo: "password" }, si: t("n_collega"), no: t("annulla") });
      if (pw === null) return;
    }
    S.avviso = { livello: "tenue", testo: t("n_mi_collego", { rete: n.ssid }) };
    disegna();
    const r = await api("/api/wifi/collega", { scheda: (D.reteRaw || {}).wifi || "", ssid: n.ssid, password: pw, security: n.security })
      .catch((e) => ({ ok: false, errore: String(e.message || e) }));
    S.avviso = { livello: r.ok ? "verde" : "rosso", testo: errore(r) };
    await serve("reteRaw", VIE.rete, true);
    if (r.ok) delete D.piano;          // il piano può usare la stessa rete per macOS
    disegna();
  }
  async function strumento(k) {
    S.avviso = null;
    if (k === "ricomincia") {
      if (S.prog && S.prog.running) return ok(t("st_ricomincia"), t("st_occupato"));
      if (!await dialogo({ titolo: t("st_ricomincia"), testo: t("st_ricomincia_testo"), si: t("st_ricomincia"), no: t("annulla") })) return;
      Object.assign(S, { percorso: null, strada: "", servizio: null, prog: null, conferma: "", licenzeOk: false, usb: "" });
      D.strumentoAperto = false;
      return vai("home");
    }
    if (k === "guida") return esci("guida");
    if (k === "terminale") return TERM.apri();
    if (k === "macos-disco") return TERM.apri().then(() => TERM.macos());
    if (k === "semplice") return apriSemplice();
    if (k === "aggiorna") return aggiornaMac();
    if (k === "riavvia" || k === "spegni") return energia(k);
    if (k === "assistenza-mac") {
      const dest = await serve("dest", VIE.dest, true) || {};
      const ch = (dest.chiavette || []).filter((c) => c.ok !== false && !c.live);
      if (!ch.length) return ok(t("st_assist_mac"), t("rp_nessuna"));
      const part = await dialogo({ titolo: t("st_assist_mac"), testo: t("st_assist_mac_dove"), scelte: ch.map((c) => ({ k: c.part, testo: c.model, sotto: `${c.part} · ${(c.fstype || "").toUpperCase()} ${misura(c.size)}` })), no: t("annulla") });
      if (!part) return;
      const r = await api("/api/assistenza/copia", { part }).catch((e) => ({ ok: false, errore: String(e.message || e) }));
      S.avviso = { livello: r.ok ? "verde" : "rosso", testo: errore(r) };
      return disegna();
    }
    // processori e pause: si sceglie il disco con macOS 27 (cpu_disks / wait_disks della guida)
    const dischi = await serve(k, k === "processori" ? VIE.processori : VIE.pause, true) || [];
    const elenco = (Array.isArray(dischi) ? dischi : dischi.dischi || []).filter((d) => k !== "pause" || ["corretta", "originale"].includes(d.attesa));
    const titolo = t(k === "processori" ? "st_processori" : "st_pause");
    if (!elenco.length) return ok(titolo, t("st_nessun_macos"));
    const dev = elenco.length === 1 ? elenco[0].dev : await dialogo({ titolo, testo: t("st_quale_disco"), no: t("annulla"),
      scelte: elenco.map((d) => ({ k: d.dev, testo: `${d.model || d.dev} · ${misura(d.size)}`, sotto: d.dev })) });
    if (!dev) return;
    const d = elenco.find((x) => x.dev === dev);
    const nome = `${d.model || ""} (${d.dev})`;
    const testo = k === "processori" ? t("st_processori_conferma", { disco: nome }) : t(d.attesa === "corretta" ? "st_pause_togli" : "st_pause_rimetti", { disco: nome });
    if (!await dialogo({ titolo, testo, si: k === "processori" ? t("st_un_processore") : t(d.attesa === "corretta" ? "st_togli" : "st_rimetti"), no: t("annulla") })) return;
    const r = await api(`/api/${k}`, k === "processori" ? { azione: "indietro", dev, valore: "1" } : { dev, vuoi: d.attesa === "corretta" ? "originale" : "corretta", conferma: true })
      .catch((e) => ({ ok: false, errore: String(e.message || e) }));
    S.avviso = { livello: r.ok ? "verde" : "rosso", testo: errore(r) };
    disegna();
  }
  // «Aggiorna Anathema»: testi e scelte arrivano da hmlaggiorna.menu(), gli stessi della guida. Il lavoro va per conto suo
  // (fino a 20 minuti): qui si chiede a che punto è, con una finestra che non si può chiudere
  async function aggiornaMac() {
    const titolo = t("st_aggiorna");
    const lavora = async (corpo) => {
      const r = await api("/api/aggiorna", corpo).catch((e) => ({ ok: false, errore: String(e.message || e) }));
      if (!r.ok) return { ok: false, testo: errore(r), scelte: [] };
      const velo = $("#velo");
      S.dialogo = () => {}; velo.hidden = false;
      const dice = (testo) => { velo.innerHTML = `<div class="dialogo" role="alertdialog" aria-modal="true" aria-live="polite"><h2>${h(titolo)}</h2>
        <p><span class="ruota"></span> ${h(testo)}</p><p class="tenue piccolo">${h(corpo.azione === "guarda" ? "" : t("st_aggiorna_fermo"))}</p></div>`; };
      let fine = null;
      try {
        for (let persi = 0; !fine && persi < 30;) {
          const s = await api("/api/aggiorna").catch(() => null);
          persi = s ? 0 : persi + 1;
          if (s && !s.corso) { fine = s.fine; break; }
          dice((s && s.testo) || t(corpo.azione === "guarda" ? "st_aggiorna_guardo" : "st_aggiorna_lavoro"));
          await new Promise((f) => setTimeout(f, 1000));
        }
      } finally { S.dialogo = null; velo.hidden = true; velo.innerHTML = ""; }
      return fine || { ok: false, testo: t("st_aggiorna_perso"), scelte: [] };
    };
    const r = await api("/api/aggiorna/dischi").catch((e) => ({ ok: false, errore: String(e.message || e) }));
    if (!Array.isArray(r)) return ok(titolo, errore(r));
    if (!r.length) return ok(titolo, t("st_nessun_macos"));
    const dev = r.length === 1 ? r[0].dev : await dialogo({ titolo, testo: t("st_quale_disco"), no: t("annulla"),
      scelte: r.map((d) => ({ k: d.dev, testo: `${d.model || d.dev} · ${misura(d.size)}`, sotto: [d.dev, d.installato && `HackMate-Live ${d.installato}`].filter(Boolean).join(" · ") })) });
    if (!dev) return;
    const m = await lavora({ dev, azione: "guarda" });
    if (!m.scelte.length) return ok(titolo, m.testo);
    const azione = await dialogo({ titolo, testo: m.testo, no: t("annulla"), scelte: m.scelte });
    if (!azione) return;
    const f = await lavora({ dev, azione, conferma: true });
    return ok(titolo, f.testo);
  }
  // l'installatore semplice di F35a (solo macOS 27, poche pagine): stessa finestra, stesso servizio
  function apriSemplice() {
    if (S.prog && S.prog.running) return ok(t("st_semplice"), t("st_occupato"));
    const q = new URLSearchParams(location.search);
    q.set("lingua", S.lingua);
    location.href = "semplice.html?" + q.toString();
  }
  async function energia(k) {
    if (S.prog && S.prog.running) return ok(t("st_" + k), t("st_occupato"));
    if (!await dialogo({ titolo: t("st_" + k), testo: t("st_" + k + "_testo"), si: t("st_" + k), no: t("annulla"), pericolo: k === "spegni" })) return;
    api("/api/esci", { verso: k }).catch(() => {});
  }
  // chiude la pagina e passa alla guida testuale (o a una sua schermata)
  async function esci(verso = "guida") {
    const testo = t(verso === "soloefi" ? "g_esci_soloefi" : verso === "anathema" ? "g_esci_anathema" : S.prog && S.prog.running ? "g_esci_installa" : "g_esci_testo");
    if (!await dialogo({ titolo: t("sv_guida"), testo, si: t("g_esci_si"), no: t("annulla") })) return;
    api("/api/esci", { verso }).catch(() => {});
  }
  async function assistAvvia() {
    const ind = (S.indirizzo || (D.assist || {}).indirizzo || "").trim();
    if (!/^https:\/\/\S+$/.test(ind)) { S.avviso = { livello: "rosso", testo: t("as_indirizzo_no") }; return disegna(); }
    S.occupato = true; S.avviso = null; disegna();
    const r = await api("/api/assistenza", { azione: "avvia", indirizzo: ind }).catch((e) => ({ ok: false, errore: String(e.message || e) }));
    S.occupato = false;
    if (!r.ok) S.avviso = { livello: "rosso", testo: errore(r) };
    await serve("assist", VIE.assist, true);
    disegna(); ripeti();
  }
  async function assistFerma() {
    if (!await dialogo({ titolo: t("as_ferma"), testo: t("as_ferma_testo"), si: t("as_ferma"), no: t("annulla"), pericolo: true })) return;
    await api("/api/assistenza", { azione: "ferma" }).catch(() => {});
    await serve("assist", VIE.assist, true);
    disegna();
  }
  async function cambiaLingua(l) {
    S.lingua = l; localStorage.setItem("hml-lingua", l);
    TERM.testi();
    api("/api/lingua", { lingua: l }).catch(() => {});
    IN_LINGUA.forEach((k) => { if (D[k] !== undefined && D[k] !== null) delete D[k]; });
    disegna();
    const sc = { ...S.scelta };
    await entra();
    if (S.percorso) await Promise.all(PIANO_DATI());
    S.scelta = sc;
    disegna();
  }

  // ------------------------------------------------------------------ eventi
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button");
    if (!b || b.disabled || S.dialogo) return;
    const ds = b.dataset;
    if (ds.lingua) return cambiaLingua(ds.lingua);
    if (ds.linguaPag) { await cambiaLingua(ds.linguaPag); return; }
    if (ds.tema) { S.tema = ds.tema; localStorage.setItem("hml-tema", S.tema); disegna(); return; }
    if (ds.servizio) { if (S.servizio === ds.servizio) return; S.servizio = ds.servizio; S.avviso = null; S.dettagli = false; disegna(); return entra(); }
    if (ds.vai !== undefined) { if (ds.vai === "home") { if (bloccato()) return; S.percorso = null; return vai("home"); } return vai(ds.vai); }
    if (ds.percorso) { S.sceltaHome = ds.percorso; disegna(); return; }
    if (ds.strada) { S.strada = ds.strada; disegna(); return; }
    if (ds.disco) { if (S.scelta.disco !== ds.disco) { S.scelta.disco = ds.disco; impostaModo(S.percorso === "auto" ? "intero" : undefined); } disegna(); return; }
    if (ds.modo) { impostaModo(ds.modo); disegna(); return; }
    if (ds.libero !== undefined) { S.scelta.libero = Number(ds.libero); S.conferma = ""; disegna(); return; }
    if (ds.parte !== undefined) { S.scelta.parte = Number(ds.parte); S.conferma = ""; disegna(); return; }
    if (ds.opzione) {
      const on = !(b.getAttribute("aria-checked") === "true");
      if (ds.opzione === "procTutti") S.opzioni.proc = on ? "tutti" : "1"; else S.opzioni[ds.opzione] = on;
      if (ds.opzione === "opengl" || ds.opzione === "intel") S.licenzeOk = false;
      disegna(); return;
    }
    if (ds.info) { S.info[ds.info] = !S.info[ds.info]; disegna(); return; }
    if (ds.imp) return cambiaImpostazione(ds.imp, !(b.getAttribute("aria-checked") === "true"));
    if (ds.proc) { S.opzioni.proc = ds.proc; disegna(); return; }
    if (ds.usb) { S.usb = ds.usb; disegna(); return; }
    if (ds.salva) { S.salvaSu = ds.salva; S.avviso = null; disegna(); return; }
    if (ds.tipoRapporto) { S.tipoRapporto = ds.tipoRapporto; disegna(); return; }
    if (ds.rete !== undefined) { const n = (Array.isArray(D.wifi) ? D.wifi : [])[Number(ds.rete)]; if (n) collegaWifi(n); return; }
    if (ds.esci) return esci(ds.esci);
    if (ds.rispondi) { const dm = (D.assist || {}).domanda; if (dm) rispondiAssistenza(dm, ds.rispondi === "si"); return; }
    if (ds.tastiera) { S.tastiera = ds.tastiera; api("/api/tastiera", { codice: ds.tastiera }).catch(() => {}); disegna(); return; }
    if (ds.strumento) return strumento(ds.strumento);
    if (ds.efiCosa) { S.efi.cosa = ds.efiCosa; S.efi.dove = ""; disegna(); return; }
    if (ds.efiDove) { S.efi.dove = ds.efiDove; disegna(); return; }
    switch (ds.azione) {
      case "avanti": return avanti();
      case "indietro": return indietro();
      case "chiudi-servizio": return indietro();
      case "dettagli": S.dettagli = !S.dettagli; return disegna();
      case "mostra": S.opzioni.mostra = !S.opzioni.mostra; return disegna();
      case "mostra-pw": S.accesso.mostra = !S.accesso.mostra; return disegna();
      case "pw-base": S.accesso.password = piano().password_base || BASE_PW; return disegna();
      case "cerca": D.dischi = undefined; disegna(); return entra();
      case "cerca-reti": D.wifi = undefined; disegna(); await serve("wifi", viaWifi(), true); return disegna();
      case "cerca-chiavette": await serve("dest", VIE.dest, true); return disegna();
      case "semplice": return apriSemplice();
      case "ricontrolla": await serve("reteRaw", VIE.rete, true); return disegna();
      case "salta":
        if (await dialogo({ titolo: t("n_salta_t"), testo: t("n_salta_testo", { nome: nomeStrumento() }), si: t("n_salta_si"), no: t("n_resta") })) {
          const lista = passi(); return vai(lista[lista.indexOf("internet") + 1]);
        }
        return;
      case "a-esperti": return aEsperti();
      case "senza-driver":
        if (await dialogo({ titolo: t("l_senza"), testo: t("l_senza_testo"), si: t("l_senza"), no: t("annulla") })) {
          S.opzioni.intel = false; S.opzioni.metal = false; S.opzioni.opengl = false; return vai("riepilogo");
        }
        return;
      case "licenze-ok": S.licenzeOk = !S.licenzeOk; return disegna();
      case "salva-rapporto": return salvaRapporto();
      case "assist-avvia": return assistAvvia();
      case "assist-ferma": return assistFerma();
      case "annulla": return annulla();
      case "ricomincia": S.pagina = "riepilogo"; S.prog = null; S.conferma = ""; return disegna();
      case "ricarica": S.errore = ""; return entra();
      case "riavvia": return energia("riavvia");
      case "spegni": return energia("spegni");
      case "esci": case "guida": return esci();
      default:
    }
  });

  document.addEventListener("input", (ev) => {
    const el = ev.target;
    const campi = { "wifi-nome": () => { S.opzioni.wifiNome = el.value; }, "wifi-pass": () => { S.opzioni.wifiPass = el.value; },
                    conferma: () => { S.conferma = el.value; }, utente: () => { S.accesso.utente = el.value; },
                    password: () => { S.accesso.password = el.value; }, licenze: () => { S.licenze = el.value; }, indirizzo: () => { S.indirizzo = el.value; } };
    if (!campi[el.id]) return;
    campi[el.id]();
    // solo le parti che cambiano: niente ridisegno completo mentre si scrive (il cursore resta dov'è)
    if (el.id === "wifi-pass") {
      const corta = S.opzioni.wifiPass && S.opzioni.wifiPass.length < 8;
      $("#wifi-errore").textContent = corta ? t("o_wifi_corta") : "";
      el.toggleAttribute("aria-invalid", !!corta);
    }
    if (el.id === "conferma") {
      const giusto = S.conferma.trim() === disco().name;
      $(".conferma").classList.toggle("giusta", giusto);
      $(".conferma-ok").innerHTML = giusto ? ic("ok") + h(t("r_conferma_ok")) : "";
    }
    if (el.id === "licenze") {
      $(".conferma").classList.toggle("giusta", licenzeOk());
      $(".conferma-ok").innerHTML = licenzeOk() ? ic("ok") + h(t("l_accettate")) : "";
    }
    if (el.id === "utente" || el.id === "password") {
      const eu = erroreUtente(S.accesso.utente), ep = errorePassword(S.accesso.password);
      $("#accesso-errore").textContent = eu || ep;
      $("#utente").toggleAttribute("aria-invalid", !!eu);
      $("#password").toggleAttribute("aria-invalid", !!ep);
      $("#accesso-note").innerHTML = noteAccesso(S.accesso.password === (piano().password_base || BASE_PW), ep ? "" : tastiCheCambiano(S.accesso.password));
    }
    $("#piede").innerHTML = vistaPiede();
  });

  document.addEventListener("keydown", (ev) => {
    if (ev.isComposing || ev.altKey || ev.ctrlKey || ev.metaKey) return;
    if (S.dialogo) {
      if (ev.key === "Escape") { ev.preventDefault(); S.dialogo("no"); }
      if (ev.key === "Enter" && ev.target.id === "dlg-campo") { ev.preventDefault(); S.dialogo("si"); }
      if (ev.key === "Tab") {         // il fuoco resta nel dialogo
        const bs = [...document.querySelectorAll("#velo button, #velo input")];
        const i = bs.indexOf(document.activeElement);
        ev.preventDefault();
        if (bs.length) bs[(i + (ev.shiftKey ? -1 : 1) + bs.length) % bs.length].focus();
      }
      return;
    }
    const el = ev.target;
    if (el.closest && el.closest(".term-velo")) {          // nella finestra del terminale i tasti sono suoi
      if (ev.key === "Escape" && el.tagName === "BUTTON") { ev.preventDefault(); const s = TERM.attiva(); if (s) s.schermo.fuoco(); }
      return;
    }
    if (ev.key === "Enter") {
      if (el.closest && el.closest("[data-nav]")) return;                    // i bottoni in basso fanno il loro
      if (el.tagName === "BUTTON" && !el.closest("[role=radiogroup]") && el.getAttribute("role") !== "switch") return;
      ev.preventDefault();
      if (el.tagName === "BUTTON" && el.closest("[role=radiogroup]")) el.click();
      if (S.servizio) { if (S.servizio === "assistenza" && el.id === "indirizzo") assistAvvia(); return; }
      if (["installazione", "fine", "dopo", "efi-fine"].includes(S.pagina)) return;
      avanti();
      return;
    }
    if (ev.key === "Escape") {
      ev.preventDefault();
      if (S.pagina === "installazione" && S.prog && S.prog.running && !S.servizio) annulla();
      else indietro();
      return;
    }
    // frecce nei gruppi di scelta, come nei controlli del sistema
    const gruppo = el.closest && el.closest("[role=radiogroup]");
    if (gruppo && ["ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight"].includes(ev.key)) {
      const voci = [...gruppo.querySelectorAll(":scope > button:not([disabled]), :scope > .riga-scelta:not([disabled])")];
      const i = voci.indexOf(el);
      if (i < 0) return;
      ev.preventDefault();
      const j = (i + (ev.key === "ArrowDown" || ev.key === "ArrowRight" ? 1 : -1) + voci.length) % voci.length;
      voci[j].click();
      const chiave = chiaveDi(voci[j]);
      setTimeout(() => { const n = chiave && document.querySelector(chiave); if (n) n.focus(); }, 30);
    }
  });

  // ------------------------------------------------------------------ terminale di root (Strumenti → Terminale)
  // Una finestra sopra la pagina, fuori da #corpo (che si ridisegna spesso): schede con un HMLSchermo ciascuna
  // (terminale.js), collegate ai terminali del servizio (/api/terminale/*, API.md) con letture lunghe.
  const TERM = (() => {
    const schede = [];
    let attivaId = "", n = 0, velo = null, discoAperto = null;
    const da64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
    const attiva = () => schede.find((x) => x.id === attivaId) || null;
    function finestra() {
      if (velo) return velo;
      velo = document.createElement("div");
      velo.className = "term-velo";
      velo.id = "term-velo";
      velo.innerHTML = `<div class="term-finestra" role="dialog" aria-modal="true" aria-labelledby="term-titolo">
        <div class="term-barra"><span class="term-segno">${ICONE.terminale}</span><strong id="term-titolo"></strong>
          <div class="term-schede" role="tablist"></div>
          <button class="term-b" data-term="nuovo"></button>
          <span class="term-spazio"></span>
          <button class="term-b" data-term="copia"></button><button class="term-b" data-term="incolla"></button>
          <button class="term-b chiudi" data-term="chiudi"></button></div>
        <div class="term-avviso" role="note"><span class="icona">${ICONE.attenzione}</span><strong class="term-avviso-t"></strong><span class="term-tasti"></span></div>
        <div class="term-disco"><button class="term-b" data-term="macos"></button><button class="term-b pericolo" data-term="scrittura"></button>
          <button class="term-b" data-term="macos-chiudi"></button><span class="term-disco-stato" role="status"></span></div>
        <div class="term-corpo"></div></div>`;
      document.body.append(velo);
      velo.addEventListener("click", (ev) => {
        const b = ev.target.closest("button");
        if (!b || S.dialogo) return;
        const k = b.dataset.term, sc = b.dataset.scheda;
        if (sc) { if (b.dataset.chiudi) chiudiScheda(sc); else mostra(sc); return; }
        if (k === "nuovo") nuova();
        if (k === "copia" && attiva()) attiva().schermo.copia();
        if (k === "incolla" && attiva()) attiva().schermo.incollaAppunti();
        if (k === "macos") macos();
        if (k === "scrittura") scrittura();
        if (k === "macos-chiudi") macosChiudi();
        if (k === "chiudi") chiudi();
      });
      return velo;
    }
    function testi() {
      if (!velo) return;
      $("#term-titolo", velo).textContent = t("tm_titolo");
      $(".term-avviso-t", velo).textContent = t("tm_avviso");
      $(".term-tasti", velo).textContent = t("tm_tasti");
      for (const [k, chiave] of [["nuovo", "tm_nuovo"], ["copia", "tm_copia"], ["incolla", "tm_incolla"], ["macos", "tm_macos"],
                                 ["scrittura", "tm_scrittura"], ["macos-chiudi", "tm_macos_chiudi"], ["chiudi", "tm_chiudi"]]) {
        const b = $(`[data-term="${k}"]`, velo);
        b.textContent = k === "nuovo" ? "+" : t(chiave);
        if (k === "nuovo") { b.title = t(chiave); b.setAttribute("aria-label", t(chiave)); }
      }
      $('[data-term="nuovo"]', velo).disabled = schede.length >= 4;
      $('[data-term="scrittura"]', velo).hidden = !discoAperto || discoAperto.scrittura;
      $('[data-term="macos-chiudi"]', velo).hidden = !discoAperto;
      $(".term-disco-stato", velo).textContent = discoAperto ? `${discoAperto.cartella} · ${t(discoAperto.scrittura ? "tm_scrittura_on" : "tm_sola_lettura")}` : "";
      $(".term-schede", velo).innerHTML = schede.map((x) => `<span class="term-scheda ${x.id === attivaId ? "attiva" : ""}">
        <button role="tab" aria-selected="${x.id === attivaId}" data-scheda="${x.id}">${h(t("tm_scheda", { n: x.n }))}${x.chiuso ? " ·" : ""}</button>
        <button class="term-x" data-scheda="${x.id}" data-chiudi="1" title="${h(t("tm_chiudi_scheda"))}" aria-label="${h(t("tm_chiudi_scheda"))}">×</button></span>`).join("");
    }
    function mostra(id) {
      attivaId = id;
      for (const x of schede) x.box.hidden = x.id !== id;
      testi();
      const a = attiva();
      if (a) { a.schermo.adatta(); a.schermo.fuoco(); }
    }
    async function nuova() {
      finestra();
      if (schede.length >= 4) return ok(t("tm_titolo"), t("tm_troppi"));
      const box = document.createElement("div");
      box.className = "term-box";
      $(".term-corpo", velo).append(box);
      const x = { id: "", n: ++n, box, da: 0, fuori: "", inViaggio: false, chiuso: false, fermo: false };
      x.schermo = new HMLSchermo(box, { etichetta: t("tm_titolo"), dati: (s) => manda(x, s),
                                        misura: (c, r) => { x.misura = [c, r]; clearTimeout(x.mt); x.mt = setTimeout(() => misura(x), 120); } });
      const [colonne, righe] = [x.schermo.colonne, x.schermo.righe];
      const r = await api("/api/terminale/apri", { colonne, righe }).catch((e) => ({ ok: false, errore: String(e.message || e) }));
      if (!r.ok) { x.schermo.chiudi(); box.remove(); return ok(t("tm_titolo"), errore(r)); }
      x.id = r.id;
      schede.push(x);
      mostra(x.id);
      leggi(x);
      return x;
    }
    async function leggi(x) {
      let sbagli = 0;
      while (!x.fermo) {
        let r;
        try { r = await api(`/api/terminale/leggi?id=${x.id}&da=${x.da}`); sbagli = 0; } catch (e) {
          if (/HTTP 404/.test(e.message) || ++sbagli > 20) { x.chiuso = true; testi(); return; }
          await new Promise((ok_) => setTimeout(ok_, 1000));
          continue;
        }
        if (r.dati) x.schermo.scriviByte(da64(r.dati));
        x.da = r.fino;
        if (r.chiuso) {
          x.chiuso = true;
          x.schermo.scrivi(`\r\n\x1b[2m${t("tm_finito", { codice: r.codice ?? "?" })}\x1b[0m\r\n`);
          testi();
          return;
        }
      }
    }
    async function manda(x, s) {
      if (x.chiuso || !x.id) return;
      x.fuori += s;
      if (x.inViaggio) return;
      x.inViaggio = true;
      while (x.fuori) {
        const pezzo = x.fuori.slice(0, 16000);
        x.fuori = x.fuori.slice(pezzo.length);
        await api("/api/terminale/scrivi", { id: x.id, dati: pezzo }).catch(() => {});
      }
      x.inViaggio = false;
    }
    function misura(x) { if (x.id && x.misura && !x.chiuso) api("/api/terminale/misura", { id: x.id, colonne: x.misura[0], righe: x.misura[1] }).catch(() => {}); }
    async function chiudiScheda(id) {
      const i = schede.findIndex((x) => x.id === id);
      if (i < 0) return;
      const [x] = schede.splice(i, 1);
      x.fermo = true;
      api("/api/terminale/chiudi", { id }).catch(() => {});
      x.schermo.chiudi(); x.box.remove();
      if (!schede.length) return chiudi(true);
      mostra(schede[Math.min(i, schede.length - 1)].id);
    }
    async function apri() {
      finestra();
      velo.hidden = false;
      testi();
      if (!schede.length) await nuova(); else mostra(attivaId || schede[0].id);
    }
    async function macos() {
      if (!attiva()) await apri();
      const x = attiva();
      if (!x) return;
      $(".term-disco-stato", velo).textContent = t("tm_cerco");
      const r = await api("/api/macos/apri", { id: x.id }).catch((e) => ({ ok: false, messaggio: String(e.message || e) }));
      discoAperto = r.ok ? { cartella: r.cartella, scrittura: false } : null;
      testi();
      x.schermo.fuoco();
    }
    async function scrittura() {
      const x = attiva();
      const v = await dialogo({ titolo: t("tm_scrittura_t"), testo: t("tm_scrittura_testo"), campo: { etichetta: t("tm_scrittura_campo") },
                                si: t("tm_scrittura_si"), no: t("annulla"), pericolo: true });
      if (v === null) { if (x) x.schermo.fuoco(); return; }
      if (v.trim() !== "SCRIVI") { await ok(t("tm_scrittura_t"), t("tm_scrittura_campo")); if (x) x.schermo.fuoco(); return; }
      const r = await api("/api/macos/scrittura", { conferma: "SCRIVI", id: x ? x.id : "" }).catch((e) => ({ ok: false, messaggio: String(e.message || e) }));
      if (discoAperto && r.ok) discoAperto.scrittura = true;
      testi();
      if (x) x.schermo.fuoco();
    }
    async function macosChiudi() {
      const x = attiva();
      await api("/api/macos/chiudi", { id: x ? x.id : "" }).catch(() => {});
      discoAperto = null;
      testi();
      if (x) x.schermo.fuoco();
    }
    async function chiudi(senzaDomanda) {
      if (!senzaDomanda && schede.some((x) => !x.chiuso) &&
          !await dialogo({ titolo: t("tm_chiudi_t"), testo: t("tm_chiudi_testo"), si: t("tm_chiudi"), no: t("annulla") })) {
        if (attiva()) attiva().schermo.fuoco();
        return;
      }
      for (const x of schede.splice(0)) { x.fermo = true; api("/api/terminale/chiudi", { id: x.id }).catch(() => {}); x.schermo.chiudi(); x.box.remove(); }
      if (discoAperto) { await api("/api/macos/chiudi", {}).catch(() => {}); discoAperto = null; }
      attivaId = "";
      if (velo) velo.hidden = true;
      const b = document.querySelector('[data-strumento="terminale"]');
      if (b) b.focus();
    }
    return { apri, macos, chiudi, attiva, testi, schede };
  })();

  // per le prove e le immagini dello schermo
  window.HML = { S, D, disegna, avanti, indietro, vai, passi, entra, TERM };

  async function avvio() {
    disegna();
    const ini = await serve("inizio", VIE.inizio);
    if (ini) {
      // la lingua scelta nella guida vale anche qui; se è già scelta non si richiede
      if (!qs.has("lingua") && ini.lingua && TESTI[ini.lingua]) S.lingua = ini.lingua;
      if (ini.lingua_scelta && S.pagina === "lingua") S.pagina = "home";
      S.tastiera = ini.tastiera || "";
      if (ini.dopo_strumento) {
        S.percorso = ini.modo === "automatico" ? "auto" : "esperti";
        S.strada = ini.dopo_strumento === "stambha" ? "stambha" : "tahoe";
        await Promise.all(PIANO_DATI());
        S.pagina = "dopo";
      }
    }
    await entra();
    const st = D.stato || await serve("stato", VIE.stato);
    if (!st) { S.errore = t("errore_servizio"); disegna(); setTimeout(() => { S.errore = ""; delete D.stato; avvio(); }, 4000); return; }
    // una scrittura già in corso (la pagina è stata riaperta): si torna lì
    if (st.fase === "installazione" || st.fase === "finito") {
      await Promise.all([serve("dischi", VIE.dischi), serve("driver", VIE.driver), serve("piano", VIE.piano)]);
      S.percorso = "esperti"; S.strada = "anathema"; S.pagina = "installazione"; disegna(); segui();
    }
    assistenzaSempre();
  }
  avvio();
})();
