/* Icone dell'installatore: disegnate per HackMate-Live, linee semplici su una griglia 24x24.
   Tutte con stroke="currentColor", così prendono il colore del testo (chiaro e scuro). */
"use strict";

const ICONE = (() => {
  const linea = (corpo, extra = "") =>
    `<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.8" ` +
    `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" ${extra}>${corpo}</svg>`;
  return {
    // il marchio di HackMate-Live: una «H» fatta di due colonne e un ponte, con un punto luminoso
    logo: `<svg viewBox="0 0 64 64" aria-hidden="true">
      <defs>
        <linearGradient id="hml-g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#5b6cf6"/><stop offset="0.55" stop-color="#3f8ee8"/><stop offset="1" stop-color="#19b6a6"/>
        </linearGradient>
        <linearGradient id="hml-l" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#fff" stop-opacity=".38"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/>
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="60" height="60" rx="16" fill="url(#hml-g)"/>
      <rect x="2" y="2" width="60" height="60" rx="16" fill="url(#hml-l)"/>
      <path d="M21 18v28M43 18v28M21 32h22" stroke="#fff" stroke-width="6" stroke-linecap="round" fill="none"/>
      <circle cx="47.5" cy="14.5" r="3.2" fill="#fff" opacity=".9"/>
    </svg>`,
    // passi
    benvenuto: linea('<path d="M12 3.5l1.9 4.6 4.6 1.9-4.6 1.9L12 16.5l-1.9-4.6L5.5 10l4.6-1.9z"/><path d="M18.5 15.5l.8 1.9 1.9.8-1.9.8-.8 1.9-.8-1.9-1.9-.8 1.9-.8z"/>'),
    computer: linea('<rect x="3" y="4" width="18" height="12" rx="2.5"/><path d="M9 20h6M12 16v4"/>'),
    disco: linea('<rect x="3" y="6" width="18" height="12" rx="3"/><path d="M7 14h4"/><circle cx="16.5" cy="12" r="1.3"/>'),
    opzioni: linea('<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>'),
    riepilogo: linea('<rect x="4.5" y="3.5" width="15" height="17" rx="2.5"/><path d="M8.5 9l1.5 1.5L13 7.5M8.5 15h7"/>'),
    installa: linea('<path d="M12 4v10M8 10l4 4 4-4"/><path d="M4.5 15v2.5a2 2 0 002 2h11a2 2 0 002-2V15"/>'),
    fine: linea('<circle cx="12" cy="12" r="8.5"/><path d="M8.2 12.3l2.6 2.6 5-5.4"/>'),
    // componenti
    grafica: linea('<rect x="3" y="7" width="18" height="10" rx="2"/><rect x="6.5" y="9.5" width="6" height="5" rx="1"/><path d="M15.5 10h2.5M15.5 12h2.5M15.5 14h2.5M7 17v2M11 17v2"/>'),
    rete: linea('<rect x="7" y="4" width="10" height="9" rx="1.5"/><path d="M9.5 13v3h5v-3M12 16v4M9.5 7v2M12 7v2M14.5 7v2"/>'),
    wifi: linea('<path d="M3.5 9.5a12 12 0 0117 0M6.5 12.6a7.6 7.6 0 0111 0M9.4 15.6a3.4 3.4 0 015.2 0"/><circle cx="12" cy="18.6" r=".9" fill="currentColor"/>'),
    audio: linea('<path d="M4 9.5h3l4.5-4v13L7 14.5H4z"/><path d="M15 9a4.2 4.2 0 010 6M17.8 6.5a8 8 0 010 11"/>'),
    processore: linea('<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx=".8"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>'),
    memoria: linea('<rect x="3" y="7" width="18" height="9" rx="1.5"/><path d="M7 10v3M11 10v3M15 10v3M5 16v2M19 16v2"/>'),
    // dischi
    ssd: linea('<rect x="4" y="3.5" width="16" height="17" rx="2.5"/><path d="M8 8h8M8 11.5h8"/><circle cx="12" cy="16.5" r="1"/>'),
    nvme: linea('<rect x="2.5" y="8" width="19" height="8" rx="1.5"/><path d="M6 10.5h3v3H6zM11 10.5h3v3h-3zM17.5 11v2"/>'),
    usb: linea('<rect x="7" y="8" width="10" height="13" rx="2"/><path d="M9 8V3.5h6V8M10.8 5.5h.01M13.2 5.5h.01"/>'),
    // stati
    ok: linea('<circle cx="12" cy="12" r="9"/><path d="M8 12.4l2.7 2.7L16.2 9.4"/>'),
    attenzione: linea('<path d="M12 4l9 15.5H3z"/><path d="M12 10v4.2M12 17h.01"/>'),
    no: linea('<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>'),
    niente: linea('<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>'),
    lucchetto: linea('<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 018 0v2.5"/>'),
    // varie
    sole: linea('<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>'),
    luna: linea('<path d="M19.5 14.5A8 8 0 019.5 4.5a8 8 0 1010 10z"/>'),
    lingua: linea('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 010 18M12 3a14 14 0 000 18"/>'),
    occhio: linea('<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>'),
    tempo: linea('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>'),
    cestino: linea('<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>'),
    scudo: linea('<path d="M12 3l7.5 3v5.5c0 4.6-3.2 8.2-7.5 9.5-4.3-1.3-7.5-4.9-7.5-9.5V6z"/><path d="M9 12l2.2 2.2L15.5 10"/>'),
    chiave: linea('<circle cx="8" cy="15" r="4"/><path d="M11 12l8.5-8.5M16.5 6.5l2 2M14.5 8.5l1.5 1.5"/>'),
    riavvia: linea('<path d="M4.5 12a7.5 7.5 0 1 0 2.3-5.4"/><path d="M4.5 4.5v4h4"/>'),
    freccia: linea('<path d="M9 5l7 7-7 7"/>'),
    indietro: linea('<path d="M15 5l-7 7 7 7"/>'),
  };
})();
