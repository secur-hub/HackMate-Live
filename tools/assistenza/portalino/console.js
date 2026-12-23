'use strict';
/*
 * La console di chi assiste. Il codice di sessione non lascia questa pagina: da lì si ricavano le chiavi, e i messaggi si
 * aprono e si chiudono qui. Il formato è descritto in hmlassist_rete.py: vanno cambiati insieme.
 *
 * Tutto quello che arriva dal computer assistito è testo di altri: si scrive solo con textContent.
 */

const ALFABETO = '23456789ABCDEFGHJKMNPQRSTVWXYZ';
const SALE = 'hackmate-live/assistenza/1';
const GIRI = 200000;
const MAX_CHIARO = 4000000;
const utf8 = new TextEncoder();

function normalizzaCodice(testo) {
  const pulito = String(testo).toUpperCase().replace(/[\s-]/g, '');
  return pulito.length === 16 && [...pulito].every((c) => ALFABETO.includes(c)) ? pulito : '';
}

function unisci(...pezzi) {
  const tutto = new Uint8Array(pezzi.reduce((n, p) => n + p.length, 0));
  let da = 0;
  for (const p of pezzi) { tutto.set(p, da); da += p.length; }
  return tutto;
}

function inBase64(byte) {
  let testo = '';
  for (let i = 0; i < byte.length; i += 32768) testo += String.fromCharCode(...byte.subarray(i, i + 32768));
  return btoa(testo);
}

const daBase64 = (testo) => Uint8Array.from(atob(testo), (c) => c.charCodeAt(0));

async function attraverso(byte, trasformazione, massimo) {
  const lettore = new Blob([byte]).stream().pipeThrough(trasformazione).getReader();
  const pezzi = [];
  let totale = 0;
  for (;;) {
    const { done, value } = await lettore.read();
    if (done) return unisci(...pezzi);
    totale += value.length;
    if (totale > massimo) { await lettore.cancel(); throw new Error('messaggio troppo grande'); }
    pezzi.push(value);
  }
}

class Cifra {
  static async da(codice) {
    const c = new Cifra();
    const sub = globalThis.crypto.subtle;
    const base = await sub.importKey('raw', utf8.encode(normalizzaCodice(codice)), 'PBKDF2', false, ['deriveBits']);
    const radice = await sub.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: utf8.encode(SALE), iterations: GIRI }, base, 256);
    const madre = await sub.importKey('raw', radice, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
    const chiave = async (nome) => new Uint8Array(await sub.sign('HMAC', madre, utf8.encode(nome)));
    c.sessione = [...await chiave('casella')].map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 32);
    c.cifra = {}; c.firma = {};
    for (const v of ['a', 'c']) {
      c.cifra[v] = await sub.importKey('raw', await chiave('cifra-' + v), { name: 'HMAC', hash: 'SHA-512' }, false, ['sign']);
      c.firma[v] = await sub.importKey('raw', await chiave('firma-' + v), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify']);
    }
    return c;
  }

  async flusso(verso, nonce, dati) {
    const uscita = new Uint8Array(dati.length);
    const blocchi = [];
    for (let i = 0; i * 64 < dati.length; i++) {
      const contatore = new Uint8Array(4);
      new DataView(contatore.buffer).setUint32(0, i);
      blocchi.push(crypto.subtle.sign('HMAC', this.cifra[verso], unisci(nonce, contatore)));
    }
    (await Promise.all(blocchi)).forEach((blocco, i) => {
      const b = new Uint8Array(blocco);
      for (let j = 0; j < 64 && i * 64 + j < dati.length; j++) uscita[i * 64 + j] = dati[i * 64 + j] ^ b[j];
    });
    return uscita;
  }

  async chiudi(verso, numero, oggetto) {
    const chiaro = await attraverso(utf8.encode(JSON.stringify(oggetto)), new CompressionStream('deflate'), MAX_CHIARO);
    const testa = new Uint8Array(9);
    testa[0] = 1;
    new DataView(testa.buffer).setBigUint64(1, BigInt(numero));
    const nonce = crypto.getRandomValues(new Uint8Array(16));
    const corpo = unisci(testa, nonce, await this.flusso(verso, nonce, chiaro));
    return inBase64(unisci(corpo, new Uint8Array(await crypto.subtle.sign('HMAC', this.firma[verso], corpo))));
  }

  /* {numero, oggetto}, o null se il messaggio non è autentico */
  async apri(verso, testo) {
    try {
      const tutto = daBase64(testo);
      if (tutto.length < 57) return null;
      const corpo = tutto.subarray(0, -32);
      if (!await crypto.subtle.verify('HMAC', this.firma[verso], tutto.subarray(-32), corpo)) return null;
      if (corpo[0] !== 1) return null;
      const numero = Number(new DataView(corpo.buffer, corpo.byteOffset, 9).getBigUint64(1));
      const chiaro = await this.flusso(verso, corpo.subarray(9, 25), corpo.subarray(25));
      const aperto = await attraverso(chiaro, new DecompressionStream('deflate'), MAX_CHIARO);
      const oggetto = JSON.parse(new TextDecoder().decode(aperto));
      return oggetto && typeof oggetto === 'object' && !Array.isArray(oggetto) ? { numero, oggetto } : null;
    } catch (_) {
      return null;
    }
  }
}

if (typeof module !== 'undefined') module.exports = { Cifra, normalizzaCodice };
if (typeof document !== 'undefined') avviaPagina();

function avviaPagina() {
  const $ = (id) => document.getElementById(id);
  const LIVELLI = ['ok', 'avviso', 'errore', 'info', 'corso', 'attesa'];
  const SEGNI = { corso: 'in corso', attesa: 'aspetta il sì', errore: 'errore', avviso: 'da guardare', ok: 'fatto' };
  const MALE = /error|errore|fail|traceback|panic|fatal|denied|non riesc|timed? ?out/i;
  const ERRORI = {
    'sessione-sconosciuta': 'Nessuna sessione con questo codice: controllalo, oppure l\'altra persona l\'ha chiusa.',
    'troppe-sessioni': 'Il portalino ha troppe sessioni aperte.',
    'casella-piena': 'La sessione è piena: fatene partire una nuova.',
  };
  let cifra = null, io = null, punto = 0, letto = 0, numero = 0, accettato = false, finita = false, orologio = 0, giro = 0;
  let diario = [], schede = new Map(), arrivi = new Map(), comandi = false, ultimo = '';

  const testo = (v) => (typeof v === 'string' ? v : v == null ? '' : String(v));

  function nuovo(tipo, classe, contenuto) {
    const e = document.createElement(tipo);
    if (classe) e.className = classe;
    if (contenuto !== undefined) e.textContent = contenuto;
    return e;
  }

  function stato(scritta, classe) {
    $('stato').textContent = scritta;
    $('stato').className = 'stato ' + (classe || '');
  }

  function attivi() {
    for (const b of document.querySelectorAll('nav button, #comandi button')) b.disabled = !accettato || finita;
    $('comandi').hidden = !comandi || !accettato || finita;
  }

  async function chiedi(azione, campi) {
    let doc;
    try {
      const r = await fetch('api.php', {
        method: 'POST', cache: 'no-store', credentials: 'same-origin',
        body: new URLSearchParams({ a: azione, s: cifra.sessione, ...campi }),
      });
      doc = await r.json();
    } catch (_) {
      throw new Error('Il portalino non risponde.');
    }
    if (!doc || !doc.ok) {
      const e = new Error(ERRORI[doc && doc.errore] || 'Il portalino rifiuta: ' + testo(doc && doc.errore));
      e.codice = doc && doc.errore;
      throw e;
    }
    return doc;
  }

  async function manda(oggetto) {
    numero = Math.max(Date.now(), numero + 1);
    await chiedi('scrivi', { b: 'c', m: await cifra.chiudi('c', numero, { ...oggetto, cid: io.cid }) });
  }

  function evento(m) {
    const livello = LIVELLI.includes(m.livello) ? m.livello : 'info';
    const titolo = m.t === 'esito' ? testo(m.nome) : '';
    if (livello !== 'corso' || !m.dettagli) diario.push(`${testo(m.ora)}  [${livello}]  ${titolo ? titolo + ': ' : ''}${testo(m.testo)}`
      + (m.dettagli ? '\n' + testo(m.dettagli) : ''));
    let scheda = m.t === 'esito' ? schede.get(testo(m.id)) : null;
    if (!scheda) {
      scheda = nuovo('div');
      $('eventi').prepend(scheda);
      if (m.t === 'esito') schede.set(testo(m.id), scheda);
    }
    scheda.className = 'evento ' + livello;
    scheda.replaceChildren(nuovo('time', '', testo(m.ora)), nuovo('strong', '', titolo || testo(m.testo)));
    if (m.t === 'esito') scheda.append(nuovo('span', 'segno', SEGNI[livello] || ''), nuovo('div', '', testo(m.testo)));
    if (m.dettagli) {
      const d = nuovo('details');
      d.open = livello === 'errore' || m.passo === 'comando';
      d.append(nuovo('summary', '', 'Dettagli'), nuovo('pre', '', testo(m.dettagli)));
      scheda.append(d);
    }
  }

  function ora() { return new Date().toLocaleTimeString('it'); }

  function salva(nome, blob) {
    const a = nuovo('a');
    a.href = URL.createObjectURL(blob);
    a.download = nome;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }

  /* Un file arriva a pezzi: si offre solo intero e con l'impronta giusta. */
  async function pezzo(m) {
    const id = testo(m.id), parti = Number(m.parti), parte = Number(m.parte);
    if (!(parti >= 1 && parti <= 200 && parte >= 0 && parte < parti)) return;
    if (!arrivi.has(id)) arrivi.set(id, []);
    const pezzi = arrivi.get(id);
    pezzi[parte] = daBase64(testo(m.b64));
    if (pezzi.filter(Boolean).length < parti) return;
    arrivi.delete(id);
    const tutto = unisci(...pezzi);
    const impronta = [...new Uint8Array(await crypto.subtle.digest('SHA-256', tutto))].map((b) => b.toString(16).padStart(2, '0')).join('');
    const nome = testo(m.nome).replace(/[^\w.+-]+/g, '_').replace(/^\.+/, '_').slice(-120) || 'file';
    const buono = impronta === m.sha256;
    evento({ t: 'evento', livello: buono ? 'ok' : 'errore', ora: m.ora,
      testo: buono ? `Ricevuto ${nome}, ${tutto.length} byte` : `${nome} è arrivato rovinato: chiedilo di nuovo.`,
      dettagli: buono ? 'sha256 ' + impronta : '' });
    if (!buono) return;
    const b = nuovo('button', '', 'Salva ' + nome);
    b.type = 'button';
    b.addEventListener('click', () => salva(nome, new Blob([tutto], { type: 'application/octet-stream' })));
    $('eventi').firstElementChild.append(b);
  }

  function registro(m) {
    const righe = Array.isArray(m.righe) ? m.righe.map(testo) : [];
    diario.push(`${testo(m.ora)}  --- ${testo(m.nome)}\n` + righe.join('\n'));
    const box = $('registri');
    const infondo = box.scrollTop + box.clientHeight >= box.scrollHeight - 30;
    for (const riga of righe) box.append(nuovo('span', MALE.test(riga) ? 'male' : '', `${testo(m.nome)}: ${riga}\n`));
    while (box.childElementCount > 3000) box.firstElementChild.remove();
    if (infondo) box.scrollTop = box.scrollHeight;
  }

  function pulsanti(dove, elenco, cartella) {
    $(dove).replaceChildren(...(Array.isArray(elenco) ? elenco : []).map((voce) => {
      const [passo, nome] = Array.isArray(voce) ? voce.map(testo) : ['', ''];
      const b = nuovo('button', cartella, nome);
      b.type = 'button';
      b.addEventListener('click', () => prova(() => manda({ t: 'esegui', id: crypto.randomUUID(), passo })));
      return b;
    }));
  }

  async function ricevi(m) {
    if (m.t === 'evento' || m.t === 'esito') evento(m);
    else if (m.t === 'file') await pezzo(m);
    else if (m.t === 'registro') registro(m);
    else if (m.t === 'schermo') {
      $('schermo').textContent = testo(m.testo);
      diario.push(`${testo(m.ora)}  --- schermo\n${testo(m.testo)}`);
    } else if (m.t === 'stato') {
      if (m.stato === 'fine') {
        finita = true;
        accettato = false;
        stato('chiusa dal computer', 'errore');
        evento({ t: 'evento', livello: 'avviso', ora: m.ora, testo: 'Il collegamento è stato chiuso dal computer.' });
      } else if (m.cid === io.cid && m.stato === 'collegato') {
        accettato = true;
        comandi = false;                                     // se è acceso, il computer lo dice subito dopo
        pulsanti('controlli', m.controlli);
        pulsanti('passi', m.passi);
        stato('collegato' + (m.versione ? ', live ' + testo(m.versione) : ''), 'ok');
      } else if (m.cid === io.cid && m.stato === 'comandi') {
        comandi = m.attivo === true;
        if (!comandi) evento({ t: 'evento', livello: 'avviso', ora: m.ora, testo: 'Controllo completo spento', dettagli: testo(m.motivo) });
      } else if (m.cid === io.cid && m.stato === 'rifiutato') {
        accettato = false;
        stato('rifiutato', 'errore');
        sessionStorage.removeItem('hml');                    // per riprovare si rientra col codice
        evento({ t: 'evento', livello: 'errore', ora: m.ora, testo: 'L\'altra persona ha rifiutato il collegamento.' });
      } else if (m.cid === io.cid && m.stato === 'chiede' && !accettato) {
        stato('aspetto il sì sul computer', 'avviso');
      }
      attivi();
    }
  }

  async function leggi() {
    for (;;) {
      const doc = await chiedi('leggi', { b: 'a', da: String(punto) });
      for (const riga of doc.m) {
        const aperto = await cifra.apri('a', riga);
        if (aperto && aperto.numero > letto) {
          letto = aperto.numero;
          await ricevi(aperto.oggetto);
        }
      }
      punto = doc.fine;
      if (!doc.altro || !doc.m.length) return;
    }
  }

  async function battito(mio) {
    let pausa = 2500;
    try {
      await leggi();
      if (mio === giro && !accettato && !finita && $('stato').textContent === 'il portalino non risponde') stato('collegamento...');
    } catch (e) {
      pausa = 6000;
      if (mio !== giro) return;
      if (e.codice === 'sessione-sconosciuta') {
        finita = true;
        accettato = false;
        attivi();
        stato('sessione chiusa', 'errore');
        return;
      }
      if (!accettato) stato('il portalino non risponde', 'avviso');
    }
    if (mio === giro && !finita) orologio = setTimeout(() => battito(mio), document.hidden ? pausa * 3 : pausa);
  }

  async function prova(cosa) {
    try {
      await cosa();
      return true;
    } catch (e) {
      evento({ t: 'evento', livello: 'errore', ora: new Date().toLocaleTimeString('it'), testo: e.message });
      return false;
    }
  }

  async function entra(codice, nome, cid) {
    cifra = await Cifra.da(codice);
    io = { codice: normalizzaCodice(codice), nome, cid: cid || crypto.randomUUID() };
    punto = letto = 0;
    accettato = finita = false;
    comandi = false;
    diario = [];
    schede = new Map();
    arrivi = new Map();
    for (const id of ['eventi', 'registri', 'controlli', 'passi']) $(id).replaceChildren();
    await manda({ t: 'ciao', nome });
    sessionStorage.setItem('hml', JSON.stringify(io));      // ricaricando la pagina non serve un altro sì
    $('ingresso').hidden = true;
    $('lavoro').hidden = $('salva').hidden = $('esci').hidden = false;
    stato('collegamento...');
    attivi();
    battito(++giro);
  }

  function chiudi() {
    giro++;
    clearTimeout(orologio);
    sessionStorage.removeItem('hml');
    cifra = io = null;
    $('ingresso').hidden = false;
    $('lavoro').hidden = $('salva').hidden = $('esci').hidden = true;
    stato('non collegato');
  }

  $('modulo').addEventListener('submit', async (e) => {
    e.preventDefault();
    $('avviso').textContent = '';
    if (!normalizzaCodice($('codice').value)) {
      $('avviso').textContent = 'Il codice ha 16 caratteri, senza 0, 1, I, L, O e U.';
      return;
    }
    $('entra').disabled = true;
    try {
      await entra($('codice').value, $('nome').value.trim() || '?');
      $('codice').value = '';
    } catch (err) {
      $('avviso').textContent = err.message;
    }
    $('entra').disabled = false;
  });

  $('scrivi').addEventListener('submit', async (e) => {
    e.preventDefault();
    const t = $('testo').value.trim();
    if (!t || !accettato) return;
    if (await prova(() => manda({ t: 'scrivi', testo: t }))) {
      evento({ t: 'evento', livello: 'info', ora: new Date().toLocaleTimeString('it'), testo: 'Hai scritto: ' + t });
      $('testo').value = '';
    }
  });

  async function comanda() {
    const t = $('comando').value.trim();
    if (!t || !accettato || !comandi) return;
    if (await prova(() => manda({ t: 'comando', id: crypto.randomUUID(), testo: t }))) {
      diario.push(`${ora()}  Comando mandato:\n${t}`);
      ultimo = t;
      $('comando').value = '';
    }
  }
  const prendi = (percorso) => prova(() => manda({ t: 'prendi', id: crypto.randomUUID(), percorso }));

  $('esegui').addEventListener('submit', (e) => { e.preventDefault(); comanda(); });
  $('comando').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      comanda();
    } else if (e.key === 'ArrowUp' && !$('comando').value) {
      e.preventDefault();
      $('comando').value = ultimo;
    }
  });
  $('ferma').addEventListener('click', () => prova(() => manda({ t: 'ferma-comando' })));
  $('lascia').addEventListener('click', () => prova(() => manda({ t: 'fine-comandi' })));
  $('rapporto').addEventListener('click', () => prendi('rapporto'));
  $('prendi').addEventListener('submit', async (e) => {
    e.preventDefault();
    const p = $('percorso').value.trim();
    if (p && comandi && await prendi(p)) $('percorso').value = '';
  });

  $('soloerrori').addEventListener('change', (e) => $('registri').classList.toggle('solo', e.target.checked));

  $('salva').addEventListener('click', () => {
    salva('assistenza-' + new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-') + '.txt',
      new Blob([diario.join('\n\n') + '\n'], { type: 'text/plain;charset=utf-8' }));
  });

  $('esci').addEventListener('click', async () => {
    if (!confirm('Hai salvato la sessione? Uscendo, i dati di questa pagina si perdono.')) return;
    try {
      if (finita) await chiedi('chiudi', {});               // il computer se n'è già andato: si cancella tutto
      else await manda({ t: 'fine' });
    } catch (_) { /* si esce lo stesso; il portalino cancella da solo le sessioni ferme */ }
    chiudi();
  });

  try {
    const prima = JSON.parse(sessionStorage.getItem('hml') || 'null');
    if (prima) entra(prima.codice, prima.nome, prima.cid).catch(chiudi);
  } catch (_) { sessionStorage.removeItem('hml'); }
}
