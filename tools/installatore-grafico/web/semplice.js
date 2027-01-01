/* Installatore grafico di macOS 27 per HackMate-Live.
   Pagina singola senza librerie: parla con il servizio locale (API.md) oppure, con «?finto=1», con i dati finti. */
"use strict";

(() => {
  const qs = new URLSearchParams(location.search);
  const FINTA = qs.has("finto");
  const PASSI_APP = ["benvenuto", "computer", "disco", "opzioni", "riepilogo", "installazione", "fine"];
  const ICONA_PASSO = { benvenuto: "benvenuto", computer: "computer", disco: "disco", opzioni: "opzioni",
                        riepilogo: "riepilogo", installazione: "installa", fine: "fine" };

  const S = {
    lingua: qs.get("lingua") || localStorage.getItem("hml-lingua") || (navigator.language || "it").slice(0, 2),
    tema: qs.get("tema") || localStorage.getItem("hml-tema") ||
          (matchMedia("(prefers-color-scheme: dark)").matches ? "scuro" : "chiaro"),
    passo: 0,
    stato: null, hardware: null, driver: null, dischi: null, utente: null,
    scelta: { disco: "", modo: "intero", libero: 0, parte: 0 },
    opzioni: { intel: true, metal: true, opengl: false, wifiNome: "", wifiPass: "", mostra: false, proc: "tutti" },
    conferma: "",
    prog: null, timer: 0,
    dettagli: false,
    dialogo: null,
    errore: "",
    occupato: false,
  };
  if (!TESTI[S.lingua]) S.lingua = "it";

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
    const r = await fetch(via, corpo === undefined ? { cache: "no-store" } :
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
    if (!r.ok) throw new Error(`${percorso}: HTTP ${r.status}`);
    return r.json();
  }

  // ------------------------------------------------------------------ dati derivati
  const disco = () => (S.dischi || []).find((d) => d.dev === S.scelta.disco) || null;
  const posti = (d) => (d && (d.places || (d.free && !Array.isArray(d.free) ? d.free : null))) || null;
  const minimo = () => (S.stato && S.stato.spazio_minimo) || 36_507_222_016;

  function modiPossibili(d) {
    const p = posti(d);
    const liberi = p && p.gpt ? (p.free || []).filter((x) => x.ok) : [];
    const parti = p && p.gpt ? (p.parts || []).filter((x) => x.ok) : [];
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

  function testoParte(p) { return [p.dev, p.what, p.label ? `«${p.label}»` : "", misura(p.size)].filter(Boolean).join(" "); }

  function componenti() {
    const d = S.driver || {}, hw = S.hardware || {};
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

  const STATO_ICONA = { ok: "ok", sp: "attenzione", no: "no", assente: "niente" };
  const STATO_TESTO = { ok: "s_ok", sp: "s_sperimentale", no: "s_no", assente: "s_assente" };

  // ------------------------------------------------------------------ viste dei passi
  function vistaBenvenuto() {
    const st = S.stato || {};
    const pronto = st.pronto;
    const chip = pronto ? `<span class="pillola verde">${ic("ok")}${h(st.dove === "area" ? t("b_pronto_area") : t("b_pronto"))}` +
      (st.versione ? `<span class="pillola-sec">${h(st.versione)}</span>` : "") + `</span>`
      : `<span class="pillola gialla">${ic("attenzione")}${h(t("b_non_pronto"))}</span>`;
    return `<div class="eroe">
      <div class="eroe-logo">${ICONE.logo}</div>
      <h1 class="eroe-titolo" id="titolo" tabindex="-1">${h(t("b_titolo"))}</h1>
      <p class="eroe-testo">${h(t("b_testo"))}</p>
      <div class="eroe-stato">${chip}</div>
      <div class="tessere">
        <div class="tessera">${ic("tempo", "tinta-blu")}<h3>${h(t("b_tempo_t"))}</h3><p>${h(t("b_tempo"))}</p></div>
        <div class="tessera">${ic("disco", "tinta-verde")}<h3>${h(t("b_disco_t", { gb: misura(minimo()) }))}</h3><p>${h(t("b_disco"))}</p></div>
        <div class="tessera">${ic("scudo", "tinta-arancio")}<h3>${h(t("b_dati_t"))}</h3><p>${h(t("b_dati"))}</p></div>
      </div>
      <p class="nota-legale">${h(t("b_nota"))}</p>
    </div>`;
  }

  function vistaComputer() {
    const hw = S.hardware || {};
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
    return `
      <div class="scheda-pc">
        <span class="scheda-pc-icona">${ic("computer")}</span>
        <div><div class="scheda-pc-nome">${h(hw.modello || "")}</div>
          <div class="scheda-pc-sotto">${[hw.processore, hw.memoria, hw.grafica].filter(Boolean).map(h).join('<span class="punto">·</span>')}</div></div>
      </div>
      <ul class="elenco-comp">${righe}</ul>
      <div class="legenda">
        <span>${ic("ok", "c-verde")}${h(t("c_legenda_ok"))}</span>
        <span>${ic("attenzione", "c-giallo")}${h(t("c_legenda_sp"))}</span>
        <span>${ic("no", "c-rosso")}${h(t("c_legenda_no"))}</span>
        <button class="collegamento" data-azione="dettagli" aria-expanded="${S.dettagli}">${h(t("c_dettagli"))} ${ic("freccia", S.dettagli ? "giu" : "")}</button>
      </div>
      ${S.dettagli ? `<dl class="dettagli">${dettagli}</dl>` : ""}`;
  }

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
    const minimo = 1.4;
    let pesi = seg.map((s) => Math.max(minimo, (s.size / tot) * 100));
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
    const dischi = S.dischi || [];
    if (!dischi.some((d) => d.ok)) {
      return `<div class="vuoto-stato">${ic("disco")}<p>${h(t("d_nessuno", { gb: misura(minimo()) }))}</p>
        <button class="bottone" data-azione="cerca">${h(t("d_cerca"))}</button></div>`;
    }
    const schede = dischi.map((d) => {
      const icona = d.kind === "usb" ? "usb" : d.kind === "nvme" ? "nvme" : "ssd";
      const sel = d.dev === S.scelta.disco;
      const chips = [];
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
    return `<div class="dischi" role="radiogroup" aria-label="${h(t("p_disco"))}">${schede}</div>${pannelloDisco()}`;
  }

  function pannelloDisco() {
    const d = disco();
    if (!d) return "";
    const m = modiPossibili(d);
    const dove = sceltaDove();
    const segm = ["intero", "libero", "partizione"].map((k) => {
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
    } else {
      const resta = (p.keep || []).filter((k) => !(dove.modo === "partizione" && dove.parte && k.startsWith(dove.parte.dev + " ")));
      if (dove.modo === "partizione") {
        avvisi.push(`<div class="avviso rosso">${ic("cestino")}<div><strong>${h(testoParte(dove.parte))}</strong> — ${h(t("r_cancella").toLowerCase())}</div></div>`);
      }
      if (resta.length) avvisi.push(`<div class="avviso verde">${ic("scudo")}<div>${h(t("d_resta", { cosa: resta.join(", ") }))}</div></div>`);
      avvisi.push(`<div class="avviso tenue">${ic("chiave")}<div>${h(p.esp ? t("d_efi_usa") : t("d_efi_nuova"))}</div></div>`);
    }
    if ((d.open || []).length) avvisi.push(`<div class="avviso tenue">${ic("attenzione")}<div>${h(t("d_aperte", { cosa: d.open.join(", ") }))}</div></div>`);
    const nonPuo = [];
    if (!m.libero && p && p.gpt) nonPuo.push(t("d_non_libero", { gb: misura(p.need_free) }));
    return `<div class="pannello" id="pannello-disco">
      <div class="pannello-testa"><h2>${h(t("d_come"))}</h2>
        <div class="segm" role="radiogroup" aria-label="${h(t("d_come"))}">${segm}</div></div>
      <p class="spiega">${h(t("d_" + dove.modo + "_spiega"))}${nonPuo.length && dove.modo === "intero" ? "" : ""}</p>
      ${barra(d)}
      ${scelte}
      <div class="avvisi">${avvisi.join("")}</div>
    </div>`;
  }

  function interruttore(chiave, on, disattivo = false) {
    return `<button class="interruttore" role="switch" aria-checked="${on}" data-opzione="${chiave}" ${disattivo ? "disabled" : ""}>
      <span class="manopola"></span></button>`;
  }

  function vistaOpzioni() {
    const d = S.driver || {}, o = S.opzioni;
    const cpu = d.cpu || {};
    const n = cpu.threads || cpu.cores || "?";
    const metalOk = d.name && !["no", "never"].includes(d.metal || "never");
    const grafica = d.name ? `
      <div class="riga-opz"><div class="riga-opz-testo"><div class="riga-opz-titolo">${h(t("o_intel"))}<span class="etichetta e-verde">${h(t("o_consigliato"))}</span></div>
        <p>${h(t("o_intel_spiega", { nome: d.name }))}</p></div>${interruttore("intel", o.intel)}</div>
      <div class="riga-opz ${!o.intel || !metalOk ? "spenta" : ""}"><div class="riga-opz-testo"><div class="riga-opz-titolo">${h(t("o_metal"))}<span class="etichetta e-giallo">${h(t("o_sperimentale"))}</span></div>
        <p>${h(metalOk ? t("o_metal_spiega") : d.metal === "no" ? t("m_no") : t("m_mai"))}</p></div>${interruttore("metal", o.intel && metalOk && o.metal, !o.intel || !metalOk)}</div>
      <div class="riga-opz ${!o.intel || !d.opengl ? "spenta" : ""}"><div class="riga-opz-testo"><div class="riga-opz-titolo">${h(t("o_opengl"))}<span class="etichetta e-giallo">${h(t("o_sperimentale"))}</span></div>
        <p>${h(d.opengl ? t("o_opengl_spiega") : t("o_non_disponibile"))}</p></div>${interruttore("opengl", o.intel && d.opengl && o.opengl, !o.intel || !d.opengl)}</div>`
      : `<div class="riga-opz spenta"><div class="riga-opz-testo"><div class="riga-opz-titolo">${h(t("o_intel"))}</div><p>${h(t("g_no"))}</p></div></div>`;
    const corta = o.wifiPass && o.wifiPass.length < 8;
    const wifi = d.wifi ? `
      <p class="gruppo-nota">${h(t("o_wifi_spiega"))}</p>
      <div class="campi">
        <label class="campo"><span>${h(t("o_wifi_nome"))}</span><input id="wifi-nome" type="text" autocomplete="off" spellcheck="false" value="${h(o.wifiNome)}" maxlength="32"></label>
        <label class="campo"><span>${h(t("o_wifi_password"))}</span>
          <span class="campo-pw"><input id="wifi-pass" type="${o.mostra ? "text" : "password"}" autocomplete="off" spellcheck="false" value="${h(o.wifiPass)}" maxlength="63" ${corta ? 'aria-invalid="true"' : ""}>
          <button class="occhio" data-azione="mostra" aria-pressed="${o.mostra}" aria-label="${h(t("o_wifi_mostra"))}" title="${h(t("o_wifi_mostra"))}">${ic("occhio")}</button></span></label>
      </div>
      <p class="errore-campo" id="wifi-errore">${corta ? h(t("o_wifi_corta")) : ""}</p>`
      : `<p class="gruppo-nota">${h(t("o_wifi_no"))}</p>`;
    const proc = `
      <div class="segm largo" role="radiogroup" aria-label="${h(t("o_proc"))}">
        ${["tutti", "1"].map((k) => `<button class="segm-voce ${o.proc === k ? "attiva" : ""}" role="radio" aria-checked="${o.proc === k}" data-proc="${k}" tabindex="${o.proc === k ? 0 : -1}">${h(k === "tutti" ? t("o_proc_tutti", { n }) : t("o_proc_uno"))}</button>`).join("")}
      </div>
      <p class="gruppo-nota">${h(o.proc === "tutti" ? t("o_proc_spiega_tutti") : t("o_proc_spiega_uno"))}</p>`;
    return `
      <section class="gruppo"><h2>${ic("grafica")}${h(t("o_grafica"))}</h2><div class="lista-inset">${grafica}</div></section>
      <div class="due-colonne">
        <section class="gruppo"><h2>${ic("wifi")}${h(t("o_wifi"))}</h2><div class="lista-inset pad">${wifi}</div></section>
        <section class="gruppo"><h2>${ic("processore")}${h(t("o_proc"))}</h2><div class="lista-inset pad">${proc}</div></section>
      </div>`;
  }

  function riepilogo() {
    const d = disco(), dove = sceltaDove(), o = S.opzioni, drv = S.driver || {};
    const p = posti(d) || {};
    let doveTesto, resta = [], via = [];
    if (dove.modo === "intero") {
      doveTesto = `${t("d_intero")} · ${misura(d.size)}`;
      via = d.empty ? [] : (d.contents || []).length ? d.contents : [t("im_tutto_disco")];
    } else if (dove.modo === "libero") {
      doveTesto = t("d_spazio_n", { gb: misura(dove.spazio.size) });
      resta = p.keep || [];
    } else {
      doveTesto = testoParte(dove.parte);
      via = [testoParte(dove.parte)];
      resta = (p.keep || []).filter((k) => !k.startsWith(dove.parte.dev + " "));
    }
    const graf = !drv.name ? t("g_no") : !o.intel ? `${t("o_intel")}: ${t("r_ok_spento")}` :
      [t("o_intel"), `Metal${o.metal && !["no", "never"].includes(drv.metal) ? "" : ": " + t("r_ok_spento")}`,
       `OpenGL${o.opengl && drv.opengl ? "" : ": " + t("r_ok_spento")}`].join(" · ");
    const n = (drv.cpu || {}).threads || (drv.cpu || {}).cores || "?";
    return { d, dove, doveTesto, resta, via, graf, wifi: drv.wifi && o.wifiNome ? o.wifiNome : t("r_wifi_no"),
             proc: o.proc === "tutti" ? t("r_tutti", { n }) : t("r_uno") };
  }

  function vistaRiepilogo() {
    const r = riepilogo();
    const giusto = S.conferma.trim() === r.d.name;
    const riga = (icona, etichetta, valore, cls = "") => `<div class="rie-riga ${cls}">${ic(icona)}<dt>${h(etichetta)}</dt><dd>${valore}</dd></div>`;
    const elenco = (xs, vuoto) => (xs.length ? `<ul>${xs.map((x) => `<li>${h(x)}</li>`).join("")}</ul>` : `<span class="tenue">${h(vuoto)}</span>`);
    return `
      <dl class="riepilogo">
        ${riga("disco", t("r_disco"), `<strong>${h(r.d.model)}</strong> <span class="tenue">${h(misura(r.d.size))} · <span class="mono">${h(r.d.dev)}</span></span>`)}
        ${riga("installa", t("r_dove"), h(r.doveTesto))}
        ${riga("cestino", t("r_cancella"), elenco(r.via, t(r.dove.modo === "intero" ? "r_niente_vuoto" : "r_niente")), r.via.length ? "rossa" : "")}
        ${r.dove.modo !== "intero" ? riga("scudo", t("r_resta"), elenco(r.resta, t("r_niente")), "verde") : ""}
        ${riga("grafica", t("r_driver"), h(r.graf))}
        ${riga("wifi", t("r_wifi"), h(r.wifi))}
        ${riga("processore", t("r_proc"), h(r.proc))}
      </dl>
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
    const passi = c.previsti.map(([id, m]) => {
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
      <ol class="passi-i">${passi}</ol>`;
  }

  function vistaFine() {
    const u = S.utente || {};
    const d = disco();
    const voce = d && d.usb ? (S.lingua === "en" ? "UEFI: " : "UEFI: ") + (d.model || d.name) : t("f_voce_interno");
    return `
      <div class="fine-testa"><span class="fine-segno">${ic("ok")}</span></div>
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
      <p class="tenue piccolo">${h(t("f_rapporto"))}</p>`;
  }

  // ------------------------------------------------------------------ cornice: barra laterale, testa, piede
  function vistaLaterale() {
    const voci = PASSI_APP.map((id, i) => {
      const stato = i < S.passo ? "fatto" : i === S.passo ? "attivo" : "dopo";
      const cliccabile = i < S.passo && S.passo <= 4;
      return `<li><button class="voce ${stato}" ${cliccabile ? `data-vai="${i}"` : "disabled"} ${stato === "attivo" ? 'aria-current="step"' : ""}>
        <span class="voce-icona">${i < S.passo ? ICONE.ok : ICONE[ICONA_PASSO[id]]}</span><span>${h(t("p_" + id))}</span></button></li>`;
    }).join("");
    return `
      <div class="marchio"><span class="marchio-logo">${ICONE.logo}</span>
        <span class="marchio-testo"><strong>${h(t("prodotto"))}</strong><span>${h(t("titolo"))}</span></span></div>
      <nav aria-label="${h(t("passo_di", { n: S.passo + 1, tot: PASSI_APP.length }))}"><ol class="voci">${voci}</ol></nav>
      <div class="laterale-piede">
        <div class="mini-segm" role="radiogroup" aria-label="${h(t("lingua"))}">
          ${["it", "en"].map((l) => `<button role="radio" aria-checked="${S.lingua === l}" class="${S.lingua === l ? "attiva" : ""}" data-lingua="${l}" title="${l === "it" ? "Italiano" : "English"}">${l.toUpperCase()}</button>`).join("")}
        </div>
        <div class="mini-segm" role="radiogroup" aria-label="${h(t("tema"))}">
          ${["chiaro", "scuro"].map((k) => `<button role="radio" aria-checked="${S.tema === k}" class="${S.tema === k ? "attiva" : ""}" data-tema="${k}" title="${h(t("tema_" + k))}" aria-label="${h(t("tema_" + k))}">${ICONE[k === "chiaro" ? "sole" : "luna"]}</button>`).join("")}
        </div>
      </div>`;
  }

  const TITOLI = { computer: ["c_titolo", "c_testo"], disco: ["d_titolo", "d_testo"], opzioni: ["o_titolo", "o_testo"],
                   riepilogo: ["r_titolo", "r_testo"], installazione: ["i_titolo", "i_testo"], fine: ["f_titolo", "f_testo"] };

  function vistaTesta() {
    const id = PASSI_APP[S.passo];
    if (id === "benvenuto") return "";
    const [a, b] = TITOLI[id];
    const segno = id === "fine" ? `<span class="testa-segno">${ICONE.ok}</span>` : "";
    return `<div class="testa-passo">${h(t("passo_di", { n: S.passo + 1, tot: PASSI_APP.length }))}</div>
      <h1 id="titolo" tabindex="-1">${segno}${h(t(a))}</h1><p>${h(t(b))}</p>`;
  }

  function puoContinuare() {
    const id = PASSI_APP[S.passo];
    if (S.occupato) return false;
    if (id === "benvenuto") return !!(S.stato && S.stato.pronto);
    if (id === "disco") return !!disco();
    if (id === "opzioni") return !(S.opzioni.wifiPass && S.opzioni.wifiPass.length < 8);
    if (id === "riepilogo") return disco() && S.conferma.trim() === disco().name;
    if (id === "installazione") return !!(S.prog && S.prog.finished && !S.prog.failed);
    return true;
  }

  function vistaPiede() {
    const id = PASSI_APP[S.passo];
    const indietro = S.passo > 0 && S.passo <= 4;
    let primario = t("continua"), cls = "";
    if (id === "benvenuto") primario = t("inizia");
    if (id === "riepilogo") {
      const r = riepilogo();
      primario = r.via.length ? t("cancella_installa") : t("installa");
      cls = r.via.length ? "pericolo" : "";
    }
    const sinistra = id === "installazione" && S.prog && S.prog.running
      ? `<button class="bottone" data-azione="annulla" data-nav>${h(t("annulla"))}</button>`
      : indietro ? `<button class="bottone" data-azione="indietro" data-nav>${ic("indietro")}${h(t("indietro"))}</button>` : "<span></span>";
    let destra;
    if (id === "fine") {
      destra = `<button class="bottone" data-azione="esci" data-nav>${h(t("f_esci"))}</button>
        <button class="bottone primario" data-azione="riavvia" data-nav>${ic("riavvia")}${h(t("f_riavvia"))}</button>`;
    } else if (id === "installazione" && !(S.prog && S.prog.finished)) {
      destra = S.prog && (S.prog.failed || S.prog.fermata) ? `<button class="bottone primario" data-azione="ricomincia" data-nav>${h(t("indietro"))}</button>` : "";
    } else {
      destra = `<button class="bottone primario ${cls}" data-azione="avanti" data-nav ${puoContinuare() ? "" : "disabled"}>${h(primario)}</button>`;
    }
    const tasti = S.passo <= 4 ? t("tasti") : id === "installazione" && S.prog && S.prog.running ? t("tasti_install") : "";
    return `<div class="piede-tasti">${h(tasti)}</div><div class="piede-bottoni">${sinistra}<div class="destra">${destra}</div></div>`;
  }

  function vistaCorpo() {
    if (S.errore) return `<div class="vuoto-stato">${ic("attenzione")}<p>${h(S.errore)}</p><button class="bottone" data-azione="ricarica">${h(t("riprova"))}</button></div>`;
    const id = PASSI_APP[S.passo];
    const serve = { computer: S.driver && S.hardware, disco: S.dischi, benvenuto: S.stato }[id];
    if (serve === null || serve === undefined) {
      if (["computer", "disco", "benvenuto"].includes(id)) return `<div class="vuoto-stato"><span class="ruota grande"></span><p>${h(t("caricamento"))}</p></div>`;
    }
    return { benvenuto: vistaBenvenuto, computer: vistaComputer, disco: vistaDisco, opzioni: vistaOpzioni,
             riepilogo: vistaRiepilogo, installazione: vistaInstallazione, fine: vistaFine }[id]();
  }

  // ------------------------------------------------------------------ disegno
  let ultimoPasso = -1;
  function disegna(opz = {}) {
    const root = document.documentElement;
    root.lang = S.lingua;
    root.dataset.tema = S.tema;
    document.title = `${t("titolo")} — ${t("prodotto")}`;
    const attivo = document.activeElement;
    const chiaveFuoco = attivo && attivo !== document.body ? chiaveDi(attivo) : null;
    const selezione = attivo && attivo.tagName === "INPUT" ? [attivo.selectionStart, attivo.selectionEnd] : null;
    $("#laterale").innerHTML = vistaLaterale();
    $("#barra-titolo").textContent = `${t("titolo")} — ${t("prodotto")}`;
    $("#testa").innerHTML = vistaTesta();
    $("#testa").hidden = PASSI_APP[S.passo] === "benvenuto";
    const corpo = $("#corpo");
    corpo.innerHTML = `<div class="vista ${ultimoPasso !== S.passo ? "entra" : ""}" data-passo="${PASSI_APP[S.passo]}">${vistaCorpo()}</div>`;
    corpo.className = "corpo corpo-" + PASSI_APP[S.passo];
    $("#piede").innerHTML = vistaPiede();
    // misure calcolate: con lo stile in linea vietato dalla CSP si mettono da qui
    corpo.querySelectorAll("[data-base]").forEach((el) => { el.style.flexBasis = el.dataset.base + "%"; });
    corpo.querySelectorAll("[data-larghezza]").forEach((el) => { el.style.width = el.dataset.larghezza + "%"; });
    if (ultimoPasso !== S.passo) {
      corpo.scrollTop = 0;
      ultimoPasso = S.passo;
      const tit = $("#titolo");
      if (tit && !opz.senzaFuoco) tit.focus({ preventScroll: true });
      annuncia(tit ? tit.textContent : "");
    } else if (chiaveFuoco) {
      const el = document.querySelector(chiaveFuoco);
      if (el) {
        el.focus({ preventScroll: true });
        if (selezione && el.setSelectionRange) try { el.setSelectionRange(...selezione); } catch (_) { /* tipo senza selezione */ }
      }
    }
  }

  function chiaveDi(el) {
    if (el.id) return "#" + CSS.escape(el.id);
    for (const a of ["data-disco", "data-modo", "data-parte", "data-libero", "data-opzione", "data-proc", "data-lingua", "data-tema", "data-azione", "data-vai"]) {
      if (el.hasAttribute(a)) return `[${a}="${CSS.escape(el.getAttribute(a))}"]`;
    }
    return null;
  }

  // ------------------------------------------------------------------ dialogo
  function dialogo({ titolo, testo, si, no, pericolo }) {
    return new Promise((fine) => {
      const velo = $("#velo");
      velo.hidden = false;
      velo.innerHTML = `<div class="dialogo" role="alertdialog" aria-modal="true" aria-labelledby="dlg-t" aria-describedby="dlg-p">
        <h2 id="dlg-t">${h(titolo)}</h2><p id="dlg-p">${h(testo)}</p>
        <div class="dialogo-bottoni"><button class="bottone" data-r="no">${h(no)}</button>
        <button class="bottone primario ${pericolo ? "pericolo" : ""}" data-r="si">${h(si)}</button></div></div>`;
      const prima = document.activeElement;
      S.dialogo = (r) => { velo.hidden = true; velo.innerHTML = ""; S.dialogo = null; if (prima) prima.focus(); fine(r); };
      velo.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => S.dialogo(b.dataset.r === "si")));
      $('[data-r="no"]', velo).focus();
    });
  }

  // ------------------------------------------------------------------ azioni
  async function carica() {
    S.errore = "";
    try {
      const [stato, hardware, driver] = await Promise.all([api("/api/stato"), api("/api/hardware"), api("/api/driver")]);
      Object.assign(S, { stato, hardware, driver });
      const cpu = (driver && driver.cpu) || {};
      S.opzioni.proc = (cpu.default || "tutti") === "tutti" ? "tutti" : "1";
      S.opzioni.metal = !!driver.name && !["no", "never"].includes(driver.metal || "never");
      S.opzioni.opengl = false;
      if (stato && stato.fase === "installazione") { S.passo = 5; segui(); }
    } catch (e) {
      console.warn(e);
      S.errore = t("errore_servizio");
      setTimeout(() => { if (S.errore) carica().then(disegna); }, 4000);
    }
  }

  async function caricaDischi() {
    S.dischi = null;
    disegna();
    try {
      S.dischi = await api("/api/dischi");
    } catch (e) {
      console.warn(e);
      S.errore = t("errore_servizio");
    }
    const usabili = (S.dischi || []).filter((d) => d.ok);
    if (!usabili.some((d) => d.dev === S.scelta.disco)) {
      S.scelta.disco = usabili.length ? usabili[0].dev : "";
      impostaModo();
    }
    disegna();
  }

  function impostaModo(modo) {
    const d = disco();
    if (!d) return;
    const m = modiPossibili(d);
    // di base: se c'è uno spazio libero abbastanza grande si propone quello (non si cancella niente)
    S.scelta.modo = modo || (m.libero ? "libero" : "intero");
    if (S.scelta.modo === "partizione") S.scelta.parte = (m.parti[0] || {}).n || 0;
    S.scelta.libero = 0;
    S.conferma = "";
  }

  async function avanti() {
    if (!puoContinuare()) return;
    const id = PASSI_APP[S.passo];
    if (id === "riepilogo") return installa();
    if (id === "installazione") {
      S.utente = await api("/api/utente").catch(() => ({}));
    }
    S.passo += 1;
    if (PASSI_APP[S.passo] === "disco" && !S.dischi) { disegna(); return caricaDischi(); }
    disegna();
  }

  function indietro() {
    if (S.passo > 0 && S.passo <= 4) { S.passo -= 1; disegna(); }
  }

  async function installa() {
    const r = riepilogo(), o = S.opzioni, drv = S.driver || {};
    const corpo = {
      disco: r.d.dev, nome: S.conferma.trim(), modo: r.dove.modo,
      tabella: (posti(r.d) || {}).table || "",
      driver: { intel: !!(drv.name && o.intel), metal: !!(drv.name && o.intel && o.metal && !["no", "never"].includes(drv.metal)),
                opengl: !!(drv.name && o.intel && o.opengl && drv.opengl) },
      wifi: drv.wifi && o.wifiNome ? { nome: o.wifiNome, password: o.wifiPass } : null,
      processori: o.proc, chiudi_aperte: (r.d.open || []).length > 0,
    };
    if (r.dove.modo === "libero") Object.assign(corpo, { inizio: r.dove.spazio.start, fine: r.dove.spazio.end });
    if (r.dove.modo === "partizione") corpo.partizione = r.dove.parte.n;
    S.occupato = true;
    disegna();
    let risposta;
    try { risposta = await api("/api/installa", corpo); } catch (e) { risposta = { ok: false, errore: String(e.message || e) }; }
    S.occupato = false;
    if (!risposta.ok) {
      await dialogo({ titolo: t("i_errore"), testo: risposta.errore || "", si: t("chiudi"), no: t("indietro") });
      disegna();
      return;
    }
    S.passo = 5;
    S.prog = { previsti: [], done: [], running: true };
    disegna();
    segui();
  }

  async function segui() {
    clearTimeout(S.timer);
    try {
      S.prog = await api("/api/avanzamento");
    } catch (e) { console.warn(e); }
    if (PASSI_APP[S.passo] !== "installazione") return;
    disegna();
    if (S.prog && S.prog.finished && !S.prog.failed) {
      S.timer = setTimeout(() => { if (PASSI_APP[S.passo] === "installazione") avanti(); }, 1200);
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

  // ------------------------------------------------------------------ eventi
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button");
    if (!b || b.disabled || S.dialogo) return;
    const ds = b.dataset;
    if (ds.lingua) { S.lingua = ds.lingua; localStorage.setItem("hml-lingua", S.lingua); disegna();
      if (S.dischi) { const dev = S.scelta.disco, sc = { ...S.scelta }; S.dischi = await api("/api/dischi"); S.scelta = sc; S.scelta.disco = dev; }
      const [hw] = await Promise.all([api("/api/hardware")]); S.hardware = hw; disegna(); return; }
    if (ds.tema) { S.tema = ds.tema; localStorage.setItem("hml-tema", S.tema); disegna(); return; }
    if (ds.vai !== undefined) { S.passo = Number(ds.vai); disegna(); return; }
    if (ds.disco) { if (S.scelta.disco !== ds.disco) { S.scelta.disco = ds.disco; impostaModo(); } disegna(); return; }
    if (ds.modo) { impostaModo(ds.modo); disegna(); return; }
    if (ds.libero !== undefined) { S.scelta.libero = Number(ds.libero); S.conferma = ""; disegna(); return; }
    if (ds.parte !== undefined) { S.scelta.parte = Number(ds.parte); S.conferma = ""; disegna(); return; }
    if (ds.opzione) { S.opzioni[ds.opzione] = !(b.getAttribute("aria-checked") === "true"); disegna(); return; }
    if (ds.proc) { S.opzioni.proc = ds.proc; disegna(); return; }
    switch (ds.azione) {
      case "avanti": return avanti();
      case "indietro": return indietro();
      case "dettagli": S.dettagli = !S.dettagli; return disegna();
      case "mostra": S.opzioni.mostra = !S.opzioni.mostra; return disegna();
      case "cerca": return caricaDischi();
      case "annulla": return annulla();
      case "ricomincia": S.passo = 4; S.prog = null; S.conferma = ""; return disegna();
      case "ricarica": await carica(); return disegna();
      case "riavvia": api("/api/riavvia", {}).catch(() => {}); return;
      case "esci": api("/api/esci", {}).catch(() => {}); return;
      default:
    }
  });

  document.addEventListener("input", (ev) => {
    const el = ev.target;
    if (el.id === "wifi-nome") S.opzioni.wifiNome = el.value;
    else if (el.id === "wifi-pass") S.opzioni.wifiPass = el.value;
    else if (el.id === "conferma") S.conferma = el.value;
    else return;
    // solo le parti che cambiano: niente ridisegno completo mentre si scrive (il cursore resta dov'è)
    if (el.id === "wifi-pass") {
      const corta = S.opzioni.wifiPass && S.opzioni.wifiPass.length < 8;
      $("#wifi-errore").textContent = corta ? t("o_wifi_corta") : "";
      el.toggleAttribute("aria-invalid", !!corta);
    }
    if (el.id === "conferma") {
      const giusto = S.conferma.trim() === disco().name;
      const box = $(".conferma");
      box.classList.toggle("giusta", giusto);
      $(".conferma-ok").innerHTML = giusto ? ic("ok") + h(t("r_conferma_ok")) : "";
    }
    $("#piede").innerHTML = vistaPiede();
  });

  document.addEventListener("keydown", (ev) => {
    if (ev.isComposing || ev.altKey || ev.ctrlKey || ev.metaKey) return;
    if (S.dialogo) {
      if (ev.key === "Escape") { ev.preventDefault(); S.dialogo(false); }
      if (ev.key === "Tab") {         // il fuoco resta nel dialogo
        const bs = [...document.querySelectorAll("#velo button")];
        const i = bs.indexOf(document.activeElement);
        ev.preventDefault();
        bs[(i + (ev.shiftKey ? -1 : 1) + bs.length) % bs.length].focus();
      }
      return;
    }
    const el = ev.target;
    if (ev.key === "Enter") {
      if (el.closest && el.closest("[data-nav]")) return;                    // i bottoni in basso fanno il loro
      if (el.tagName === "BUTTON" && !el.closest("[role=radiogroup]") && el.getAttribute("role") !== "switch" && !el.dataset.disco) return;
      ev.preventDefault();
      if (el.dataset && (el.dataset.disco || el.dataset.modo || el.dataset.parte || el.dataset.libero || el.dataset.proc)) el.click();
      const id = PASSI_APP[S.passo];
      if (id === "installazione" || id === "fine") return;
      avanti();
      return;
    }
    if (ev.key === "Escape") {
      ev.preventDefault();
      if (PASSI_APP[S.passo] === "installazione" && S.prog && S.prog.running) annulla();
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
      requestAnimationFrame(() => { const n = chiave && document.querySelector(chiave); if (n) n.focus(); });
    }
  });

  // per le prove e le immagini dello schermo
  window.HML = { S, disegna, avanti, indietro, caricaDischi };

  disegna();
  carica().then(() => disegna());
})();
