/* Emulatore di terminale di HackMate-Live: piccolo, nostro, senza librerie né Internet.
   Capisce quello che serve a una shell di Linux e ai programmi più comuni (ls a colori, nano, htop, less, top):
   - caratteri UTF-8, a capo automatico, tabulazioni ogni 8 colonne;
   - sequenze ECMA-48/VT100/xterm: movimento del cursore, cancellazioni, inserimenti, zona di scorrimento, schermo
     alternativo (1049), cursore nascosto, tasti del cursore «applicazione», incolla tra parentesi (2004), titolo (ignorato),
     caratteri di disegno delle linee (ESC ( 0), risposte a DSR 6 (posizione) e DA (chi sei);
   - colori SGR: 16 colori, 256 colori, colori veri (38;2), grassetto, tenue, corsivo, sottolineato, inverso.
   Disegno: una riga = un <div>, i pezzi con gli stessi attributi = uno <span> (fatti con createElement e con le classi
   di stile.css, senza HTML in linea: la CSP della pagina non permette stili scritti nell'HTML). Le righe uscite in alto
   restano sopra (1000 righe), si scorrono con la rotellina e si selezionano col mouse come testo normale.
   Uso: const s = new HMLSchermo(cartella, { dati: (testo) => …, misura: (colonne, righe) => … });
        s.scrivi(testo); s.adatta(); s.fuoco(); s.copia(); s.incolla(testo); s.chiudi(); */
"use strict";

(() => {
  const SCORRIMENTO = 1000;
  const LINEE = { j: "┘", k: "┐", l: "┌", m: "└", n: "┼", q: "─", t: "├", u: "┤", v: "┴", w: "┬", x: "│",
                  a: "▒", f: "°", g: "±", "~": "·", o: "⎺", s: "⎽", "`": "◆", y: "≤", z: "≥", "{": "π", "|": "≠", "}": "£" };
  const BASE = Object.freeze({ fg: -1, bg: -1, b: false, d: false, i: false, u: false, inv: false });

  function coloreXterm(n) {           // 16-255 della tavolozza di xterm, come stringa CSS
    if (n < 232) {
      n -= 16;
      const v = (x) => (x ? 55 + x * 40 : 0);
      return `rgb(${v(Math.floor(n / 36))},${v(Math.floor(n / 6) % 6)},${v(n % 6)})`;
    }
    const g = 8 + (n - 232) * 10;
    return `rgb(${g},${g},${g})`;
  }
  const cella = (a) => ({ c: " ", a });
  const rigaVuota = (n, a) => Array.from({ length: n }, () => cella(a));

  class HMLSchermo {
    constructor(dove, chiamate = {}) {
      this.dove = dove;
      this.chiamate = chiamate;
      this.colonne = 80; this.righe = 24;
      this.el = document.createElement("div");
      this.el.className = "term";
      this.el.tabIndex = -1;
      this.sopra = document.createElement("div"); this.sopra.className = "term-sopra";
      this.schermo = document.createElement("div"); this.schermo.className = "term-schermo";
      this.tastiera = document.createElement("textarea");
      this.tastiera.className = "term-tastiera";
      this.tastiera.setAttribute("autocapitalize", "off"); this.tastiera.setAttribute("autocomplete", "off");
      this.tastiera.setAttribute("autocorrect", "off"); this.tastiera.spellcheck = false;
      this.tastiera.setAttribute("aria-label", chiamate.etichetta || "Terminale");
      this.prova = document.createElement("span"); this.prova.className = "term-prova"; this.prova.textContent = "MMMMMMMMMM";
      this.el.append(this.sopra, this.schermo, this.tastiera, this.prova);
      dove.append(this.el);
      this.decoder = new TextDecoder("utf-8");
      this.reimposta();
      this._eventi();
      this._sporco = new Set(); this._tutto = true; this._rAF = 0;
      this.adatta();
    }

    // ---------------------------------------------------------------- stato
    reimposta() {
      this.a = BASE;
      this.x = 0; this.y = 0; this.aCapo = false;
      this.alto = 0; this.basso = this.righe - 1;
      this.modi = { cursoreApp: false, aCapoAuto: true, cursore: true, incolla: false, inserisci: false, origine: false };
      this.g0 = "B"; this.g1 = "B"; this.gl = 0;
      this.salvato = null;
      this.alt = null;               // lo schermo alternativo (nano, less, htop): {righe, salvato}
      this.righeS = Array.from({ length: this.righe }, () => rigaVuota(this.colonne, BASE));
      this.stato = "testo"; this.param = ""; this.osc = ""; this.ultimo = " ";
      this.sopra.textContent = "";
    }

    // ---------------------------------------------------------------- misure
    adatta() {
      const r = this.prova.getBoundingClientRect();
      // la sonda è alta come una riga (1.25em, come .term-riga): con l'altezza del solo carattere le righe sarebbero troppe
      const lw = r.width / 10 || 8, lh = Math.max(r.height, 1) || 17;
      this.cw = lw; this.ch = lh;
      const box = this.el.getBoundingClientRect();
      const colonne = Math.max(20, Math.floor((box.width - 16) / lw));
      const righe = Math.max(5, Math.floor((box.height - 14) / lh));
      if (colonne !== this.colonne || righe !== this.righe) this.ridimensiona(colonne, righe);
    }
    ridimensiona(colonne, righe) {
      const sistema = (lista) => {
        for (const r of lista) {
          if (r.length > colonne) r.length = colonne;
          while (r.length < colonne) r.push(cella(BASE));
        }
      };
      // meno righe: quelle in alto vanno nello scorrimento (solo sullo schermo normale), come fanno i terminali veri
      if (!this.alt) {
        while (this.righeS.length > righe) {
          if (this.y > 0) { this._suScorrimento(this.righeS.shift()); this.y--; } else this.righeS.pop();
        }
      } else {
        while (this.righeS.length > righe) this.righeS.pop();
        while (this.alt.righe.length > righe) this.alt.righe.pop();
        while (this.alt.righe.length < righe) this.alt.righe.push(rigaVuota(colonne, BASE));
        sistema(this.alt.righe);
      }
      while (this.righeS.length < righe) this.righeS.push(rigaVuota(colonne, BASE));
      sistema(this.righeS);
      this.colonne = colonne; this.righe = righe;
      this.alto = 0; this.basso = righe - 1;
      this.x = Math.min(this.x, colonne - 1); this.y = Math.min(this.y, righe - 1); this.aCapo = false;
      this._tutto = true; this._disegna();
      if (this.chiamate.misura) this.chiamate.misura(colonne, righe);
    }

    // ---------------------------------------------------------------- uscita del programma
    scriviByte(byte) { this.scrivi(this.decoder.decode(byte, { stream: true })); }
    scrivi(testo) {
      for (const ch of testo) this._car(ch);
      this._disegna();
    }
    _car(ch) {
      const c = ch.codePointAt(0);
      switch (this.stato) {
        case "testo":
          if (c === 0x1b) { this.stato = "esc"; return; }
          if (c < 0x20 || c === 0x7f) return this._controllo(c);
          return this._metti(ch);
        case "esc": return this._esc(ch);
        case "csi":
          if (c >= 0x30 && c <= 0x3f) { this.param += ch; return; }
          if (c >= 0x20 && c <= 0x2f) { this.param += ch; return; }
          if (c === 0x1b) { this.stato = "esc"; return; }
          if (c < 0x20) return this._controllo(c);
          this.stato = "testo";
          return this._csi(ch, this.param);
        case "osc":
          if (c === 7) { this.stato = "testo"; return this._oscFine(); }
          if (c === 0x1b) { this.stato = "osc-esc"; return; }
          if (this.osc.length < 4096) this.osc += ch;
          return;
        case "osc-esc": this.stato = "testo"; if (ch === "\\") this._oscFine(); return;
        case "dcs": if (c === 0x1b) this.stato = "dcs-esc"; return;
        case "dcs-esc": this.stato = ch === "\\" ? "testo" : "dcs"; return;
        case "g0": this.g0 = ch; this.stato = "testo"; return;
        case "g1": this.g1 = ch; this.stato = "testo"; return;
        case "salta": this.stato = "testo"; return;
        default: this.stato = "testo";
      }
    }
    _controllo(c) {
      switch (c) {
        case 7: return;                                      // campanello: niente suono
        case 8: if (this.x > 0) this.x--; this.aCapo = false; return this._segna(this.y);
        case 9: { const n = Math.min(this.colonne - 1, (Math.floor(this.x / 8) + 1) * 8); this.x = n; this.aCapo = false; return this._segna(this.y); }
        case 10: case 11: case 12: return this._giu();
        case 13: this.x = 0; this.aCapo = false; return this._segna(this.y);
        case 14: this.gl = 1; return;
        case 15: this.gl = 0; return;
        default:
      }
    }
    _metti(ch) {
      if ((this.gl ? this.g1 : this.g0) === "0" && LINEE[ch]) ch = LINEE[ch];
      if (this.aCapo) {
        this.x = 0; this.aCapo = false; this._giu();
      }
      const r = this.righeS[this.y];
      if (this.modi.inserisci) { r.splice(this.x, 0, cella(this.a)); r.length = this.colonne; }
      r[this.x] = { c: ch, a: this.a };
      this.ultimo = ch;
      this._segna(this.y);
      if (this.x >= this.colonne - 1) { if (this.modi.aCapoAuto) this.aCapo = true; } else this.x++;
    }
    _giu() {
      this.aCapo = false;
      if (this.y === this.basso) this._scorriSu(1);
      else if (this.y < this.righe - 1) { this._segna(this.y); this.y++; this._segna(this.y); }
    }
    _suScorrimento(riga) {
      if (this.alt) return;
      this.sopra.append(this._rigaEl(riga, -1));
      while (this.sopra.childElementCount > SCORRIMENTO) this.sopra.firstChild.remove();
    }
    _scorriSu(n) {
      for (let i = 0; i < n; i++) {
        const via = this.righeS.splice(this.alto, 1)[0];
        if (this.alto === 0) this._suScorrimento(via);
        this.righeS.splice(this.basso, 0, rigaVuota(this.colonne, this._sfondo()));
      }
      this._segnaDa(this.alto, this.basso);
    }
    _scorriGiu(n) {
      for (let i = 0; i < n; i++) {
        this.righeS.splice(this.basso, 1);
        this.righeS.splice(this.alto, 0, rigaVuota(this.colonne, this._sfondo()));
      }
      this._segnaDa(this.alto, this.basso);
    }
    _sfondo() { return this.a.bg === -1 && !this.a.inv ? BASE : Object.freeze({ ...BASE, bg: this.a.bg, inv: this.a.inv }); }
    _esc(ch) {
      this.stato = "testo";
      switch (ch) {
        case "[": this.stato = "csi"; this.param = ""; return;
        case "]": this.stato = "osc"; this.osc = ""; return;
        case "P": case "X": case "^": case "_": this.stato = "dcs"; return;
        case "(": this.stato = "g0"; return;
        case ")": this.stato = "g1"; return;
        case "*": case "+": case "#": case "%": case " ": this.stato = "salta"; return;
        case "7": this._salva(); return;
        case "8": this._riprendi(); return;
        case "D": this._giu(); return;
        case "E": this.x = 0; this._giu(); return;
        case "M": this.aCapo = false; if (this.y === this.alto) this._scorriGiu(1); else if (this.y > 0) { this._segna(this.y); this.y--; this._segna(this.y); } return;
        case "c": this.reimposta(); this._tutto = true; return;
        case "=": this.modi.tastierinoApp = true; return;
        case ">": this.modi.tastierinoApp = false; return;
        default:
      }
    }
    _oscFine() {
      const [n, ...resto] = this.osc.split(";");
      if ((n === "0" || n === "2") && this.chiamate.titolo) this.chiamate.titolo(resto.join(";"));
    }
    _salva() { this.salvato = { x: this.x, y: this.y, a: this.a, aCapo: this.aCapo, g0: this.g0, g1: this.g1, gl: this.gl }; }
    _riprendi() {
      const s = this.salvato || { x: 0, y: 0, a: BASE, aCapo: false, g0: "B", g1: "B", gl: 0 };
      this._segna(this.y);
      Object.assign(this, { x: Math.min(s.x, this.colonne - 1), y: Math.min(s.y, this.righe - 1), a: s.a, aCapo: s.aCapo, g0: s.g0, g1: s.g1, gl: s.gl });
      this._segna(this.y);
    }
    _vai(x, y) {
      this._segna(this.y);
      const top = this.modi.origine ? this.alto : 0, bot = this.modi.origine ? this.basso : this.righe - 1;
      this.x = Math.max(0, Math.min(this.colonne - 1, x));
      this.y = Math.max(top, Math.min(bot, y + top));
      this.aCapo = false;
      this._segna(this.y);
    }
    _cancella(r, da, a) { const riga = this.righeS[r]; for (let i = da; i < a && i < this.colonne; i++) riga[i] = cella(this._sfondo()); this._segna(r); }
    _csi(fine, param) {
      const priv = /^[?>=!<]/.test(param) ? param[0] : "";
      const corpo = priv ? param.slice(1) : param;
      const inter = corpo.replace(/[0-9;:]/g, "");
      const p = corpo.replace(/[^0-9;:]/g, "").split(";").map((v) => (v === "" ? NaN : parseInt(v, 10)));
      const n = (i, d = 1) => (Number.isNaN(p[i]) || p[i] === undefined || p[i] === 0 ? d : p[i]);
      const z = (i) => (Number.isNaN(p[i]) || p[i] === undefined ? 0 : p[i]);
      if (inter) { if (fine === "q" || fine === "p") return; }     // DECSCUSR, DECSTR...: ignorati
      switch (fine) {
        case "A": return this._vai(this.x, this.y - (this.modi.origine ? this.alto : 0) - n(0));
        case "B": case "e": return this._vai(this.x, this.y - (this.modi.origine ? this.alto : 0) + n(0));
        case "C": case "a": return this._vai(this.x + n(0), this.y - (this.modi.origine ? this.alto : 0));
        case "D": return this._vai(this.x - n(0), this.y - (this.modi.origine ? this.alto : 0));
        case "E": return this._vai(0, this.y - (this.modi.origine ? this.alto : 0) + n(0));
        case "F": return this._vai(0, this.y - (this.modi.origine ? this.alto : 0) - n(0));
        case "G": case "`": return this._vai(n(0) - 1, this.y - (this.modi.origine ? this.alto : 0));
        case "d": return this._vai(this.x, n(0) - 1);
        case "H": case "f": return this._vai(n(1) - 1, n(0) - 1);
        case "J": {
          const m = z(0);
          if (m === 0) { this._cancella(this.y, this.x, this.colonne); for (let r = this.y + 1; r < this.righe; r++) this._cancella(r, 0, this.colonne); }
          if (m === 1) { for (let r = 0; r < this.y; r++) this._cancella(r, 0, this.colonne); this._cancella(this.y, 0, this.x + 1); }
          if (m === 2 || m === 3) for (let r = 0; r < this.righe; r++) this._cancella(r, 0, this.colonne);
          if (m === 3) this.sopra.textContent = "";
          return;
        }
        case "K": {
          const m = z(0);
          if (m === 0) this._cancella(this.y, this.x, this.colonne);
          if (m === 1) this._cancella(this.y, 0, this.x + 1);
          if (m === 2) this._cancella(this.y, 0, this.colonne);
          return;
        }
        case "@": { const r = this.righeS[this.y]; for (let i = 0; i < n(0); i++) r.splice(this.x, 0, cella(this._sfondo())); r.length = this.colonne; return this._segna(this.y); }
        case "P": { const r = this.righeS[this.y]; r.splice(this.x, Math.min(n(0), this.colonne - this.x)); while (r.length < this.colonne) r.push(cella(this._sfondo())); return this._segna(this.y); }
        case "X": return this._cancella(this.y, this.x, this.x + n(0));
        case "L": case "M": {
          if (this.y < this.alto || this.y > this.basso) return;
          const salvaAlto = this.alto; this.alto = this.y;
          if (fine === "L") this._scorriGiu(Math.min(n(0), this.basso - this.y + 1)); else {
            for (let i = 0; i < Math.min(n(0), this.basso - this.y + 1); i++) { this.righeS.splice(this.y, 1); this.righeS.splice(this.basso, 0, rigaVuota(this.colonne, this._sfondo())); }
            this._segnaDa(this.y, this.basso);
          }
          this.alto = salvaAlto; this.x = 0; return;
        }
        case "S": if (!priv) this._scorriSu(n(0)); return;
        case "T": if (!priv) this._scorriGiu(n(0)); return;
        case "b": for (let i = 0; i < Math.min(n(0), 1000); i++) this._metti(this.ultimo); return;
        case "r": {
          if (priv) return;
          const a = n(0) - 1, b = (Number.isNaN(p[1]) || p[1] === undefined || p[1] === 0 ? this.righe : p[1]) - 1;
          if (a < b && b < this.righe) { this.alto = a; this.basso = b; }
          return this._vai(0, 0);
        }
        case "s": if (!priv) this._salva(); return;
        case "u": if (!priv) this._riprendi(); return;
        case "m": if (!priv) this._sgr(corpo); return;
        case "h": case "l": return this._modo(priv, p, fine === "h");
        case "n":
          if (z(0) === 5) this._rispondi("\x1b[0n");
          if (z(0) === 6) this._rispondi(`\x1b[${(this.y - (this.modi.origine ? this.alto : 0)) + 1};${this.x + 1}R`);
          return;
        case "c":
          if (priv === ">") this._rispondi("\x1b[>0;10;0c"); else if (!priv) this._rispondi("\x1b[?62;22c");
          return;
        case "t": return;
        case "g": return;
        default:
      }
    }
    _modo(priv, p, on) {
      for (const v of p) {
        if (!priv) { if (v === 4) this.modi.inserisci = on; continue; }
        switch (v) {
          case 1: this.modi.cursoreApp = on; break;
          case 6: this.modi.origine = on; this._vai(0, 0); break;
          case 7: this.modi.aCapoAuto = on; break;
          case 25: this.modi.cursore = on; this._segna(this.y); break;
          case 2004: this.modi.incolla = on; break;
          case 47: case 1047: case 1049:
            if (on && !this.alt) {
              if (v === 1049) this._salva();
              this.alt = { righe: this.righeS };
              this.righeS = Array.from({ length: this.righe }, () => rigaVuota(this.colonne, BASE));
              this.el.classList.add("alternativo");
              this._tutto = true;
            } else if (!on && this.alt) {
              this.righeS = this.alt.righe; this.alt = null;
              this.el.classList.remove("alternativo");
              if (v === 1049) this._riprendi();
              this._tutto = true;
            }
            break;
          default:
        }
      }
    }
    _sgr(corpo) {
      const p = corpo === "" ? [0] : corpo.split(/[;:]/).map((v) => (v === "" ? 0 : parseInt(v, 10)));
      let a = { ...this.a };
      for (let i = 0; i < p.length; i++) {
        const v = p[i];
        if (v === 0) a = { ...BASE };
        else if (v === 1) a.b = true;
        else if (v === 2) a.d = true;
        else if (v === 3) a.i = true;
        else if (v === 4) a.u = true;
        else if (v === 7) a.inv = true;
        else if (v === 22) { a.b = false; a.d = false; }
        else if (v === 23) a.i = false;
        else if (v === 24) a.u = false;
        else if (v === 27) a.inv = false;
        else if (v >= 30 && v <= 37) a.fg = v - 30;
        else if (v === 39) a.fg = -1;
        else if (v >= 40 && v <= 47) a.bg = v - 40;
        else if (v === 49) a.bg = -1;
        else if (v >= 90 && v <= 97) a.fg = v - 90 + 8;
        else if (v >= 100 && v <= 107) a.bg = v - 100 + 8;
        else if (v === 38 || v === 48) {
          let col = -1;
          if (p[i + 1] === 5) { col = p[i + 2] & 255; i += 2; }
          else if (p[i + 1] === 2) { col = `rgb(${p[i + 2] & 255},${p[i + 3] & 255},${p[i + 4] & 255})`; i += 4; }
          if (v === 38) a.fg = col; else a.bg = col;
        }
      }
      this.a = Object.freeze(a);
    }
    _rispondi(s) { if (this.chiamate.dati) this.chiamate.dati(s); }

    // ---------------------------------------------------------------- disegno
    _segna(r) { this._sporco.add(r); }
    _segnaDa(a, b) { for (let r = a; r <= b; r++) this._sporco.add(r); }
    _disegna() {
      if (this._rAF) return;
      this._rAF = requestAnimationFrame(() => { this._rAF = 0; this._disegnaOra(); });
    }
    _disegnaOra() {
      if (this._tutto || this.schermo.childElementCount !== this.righe) {
        this.schermo.textContent = "";
        for (let r = 0; r < this.righe; r++) this.schermo.append(this._rigaEl(this.righeS[r], r));
        this._tutto = false;
      } else {
        for (const r of this._sporco) if (r >= 0 && r < this.righe) this.schermo.children[r].replaceWith(this._rigaEl(this.righeS[r], r));
      }
      this._sporco.clear();
      this._cursoreVisto = this.y;
      // si resta in fondo se la persona non è salita a rileggere (le righe uscite in alto allungano la pagina già
      // durante la lettura dei dati, prima di questo disegno: per questo conta «segui», aggiornato dallo scorrimento)
      if (this.segui) { this.el.scrollTop = this.el.scrollHeight; this._mioScroll = this.el.scrollTop; }
    }
    _classi(a, span) {
      let fg = a.fg, bg = a.bg;
      if (a.b && typeof fg === "number" && fg >= 0 && fg < 8) fg += 8;         // grassetto = colore chiaro, come xterm
      if (a.inv) { [fg, bg] = [bg, fg]; if (fg === -1) span.classList.add("f-inv"); if (bg === -1) span.classList.add("b-inv"); }
      if (typeof fg === "number" && fg >= 0) { if (fg < 16) span.classList.add("f" + fg); else span.style.color = coloreXterm(fg); }
      else if (typeof fg === "string") span.style.color = fg;
      if (typeof bg === "number" && bg >= 0) { if (bg < 16) span.classList.add("b" + bg); else span.style.backgroundColor = coloreXterm(bg); }
      else if (typeof bg === "string") span.style.backgroundColor = bg;
      if (a.b) span.classList.add("tb");
      if (a.d) span.classList.add("td");
      if (a.i) span.classList.add("ti");
      if (a.u) span.classList.add("tu");
    }
    _rigaEl(riga, r) {
      const div = document.createElement("div");
      div.className = "term-riga";
      const cur = r === this.y && r >= 0 && this.modi.cursore ? Math.min(this.x, this.colonne - 1) : -1;
      // l'ultima parte vuota senza colori non serve: la selezione col mouse non si porta dietro tanti spazi
      let fine = riga.length;
      while (fine > 0 && fine - 1 !== cur && riga[fine - 1].c === " " && riga[fine - 1].a === BASE) fine--;
      let i = 0;
      while (i < fine) {
        const a = riga[i].a;
        let j = i, testo = "";
        while (j < fine && riga[j].a === a && j !== cur) { testo += riga[j].c; j++; }
        if (j === i) {                       // la cella del cursore, da sola
          const s = document.createElement("span");
          this._classi(a, s);
          s.classList.add("term-cursore");
          s.textContent = riga[i].c;
          div.append(s);
          i++; continue;
        }
        if (a === BASE) div.append(testo); else {
          const s = document.createElement("span");
          this._classi(a, s);
          s.textContent = testo;
          div.append(s);
        }
        i = j;
      }
      if (cur >= fine) {
        const s = document.createElement("span"); s.className = "term-cursore"; s.textContent = " "; div.append(s);
      }
      if (!div.firstChild) div.append("\u200b");      // una riga vuota resta alta come le altre
      return div;
    }

    // ---------------------------------------------------------------- tastiera, mouse, appunti
    _eventi() {
      this.el.addEventListener("mouseup", () => {
        const sel = window.getSelection();
        if (!sel || sel.isCollapsed) this.fuoco();
      });
      this.el.addEventListener("focus", () => this.fuoco());
      this.segui = true;
      this.el.addEventListener("scroll", () => {
        // lo scorrimento fatto da noi arriva come evento dopo: intanto possono essere uscite altre righe, e sembrerebbe
        // che la persona sia salita. Conta solo uno scorrimento diverso dal nostro.
        if (Math.abs(this.el.scrollTop - (this._mioScroll ?? -99)) < 2) return;
        this.segui = this.el.scrollHeight - this.el.clientHeight - this.el.scrollTop < (this.ch || 17) * 1.5;
      }, { passive: true });
      this.tastiera.addEventListener("focus", () => this.el.classList.add("attivo"));
      this.tastiera.addEventListener("blur", () => this.el.classList.remove("attivo"));
      this.tastiera.addEventListener("keydown", (ev) => this._tasto(ev));
      this.tastiera.addEventListener("input", (ev) => {
        if (ev.isComposing) return;
        const v = this.tastiera.value;
        this.tastiera.value = "";
        if (v) this._manda(v);
      });
      this.tastiera.addEventListener("compositionend", () => {
        const v = this.tastiera.value; this.tastiera.value = ""; if (v) this._manda(v);
      });
      this.tastiera.addEventListener("paste", (ev) => {
        ev.preventDefault();
        const v = (ev.clipboardData || window.clipboardData).getData("text");
        if (v) this.incolla(v);
      });
      if (window.ResizeObserver) {
        this._ro = new ResizeObserver(() => { clearTimeout(this._rt); this._rt = setTimeout(() => this.adatta(), 60); });
        this._ro.observe(this.el);
      }
    }
    _manda(s) { this.segui = true; this.el.scrollTop = this.el.scrollHeight; this._mioScroll = this.el.scrollTop; if (this.chiamate.dati) this.chiamate.dati(s); }
    _tasto(ev) {
      ev.stopPropagation();
      if (ev.isComposing || ev.key === "Dead" || ev.key === "Process") return;
      const k = ev.key, shift = ev.shiftKey;
      // AltGr (la @, la # e le parentesi quadre sulla tastiera italiana) non è Ctrl+Alt: il carattere passa così com'è
      const altGr = ev.getModifierState && ev.getModifierState("AltGraph");
      const ctrl = ev.ctrlKey && !altGr, alt = ev.altKey && !altGr;
      if (ctrl && shift && (k === "C" || k === "c")) { ev.preventDefault(); this.copia(); return; }
      if (ctrl && shift && (k === "V" || k === "v")) { ev.preventDefault(); this.incollaAppunti(); return; }
      if (shift && k === "Insert") { ev.preventDefault(); this.incollaAppunti(); return; }
      if (shift && (k === "PageUp" || k === "PageDown")) { ev.preventDefault(); this.el.scrollTop += (k === "PageUp" ? -1 : 1) * this.el.clientHeight * 0.9; return; }
      const mod = 1 + (shift ? 1 : 0) + (alt ? 2 : 0) + (ctrl ? 4 : 0);
      const csi = (fine, num = "") => (mod > 1 ? `\x1b[${num || 1};${mod}${fine}` : (num ? `\x1b[${num}${fine}` : null));
      const frecce = { ArrowUp: "A", ArrowDown: "B", ArrowRight: "C", ArrowLeft: "D", Home: "H", End: "F" };
      const tilde = { Insert: 2, Delete: 3, PageUp: 5, PageDown: 6, F5: 15, F6: 17, F7: 18, F8: 19, F9: 20, F10: 21, F11: 23, F12: 24 };
      const fn = { F1: "P", F2: "Q", F3: "R", F4: "S" };
      let s = null;
      if (frecce[k]) s = mod > 1 ? csi(frecce[k]) : (this.modi.cursoreApp ? "\x1bO" : "\x1b[") + frecce[k];
      else if (tilde[k]) s = mod > 1 ? `\x1b[${tilde[k]};${mod}~` : `\x1b[${tilde[k]}~`;
      else if (fn[k]) s = mod > 1 ? `\x1b[1;${mod}${fn[k]}` : `\x1bO${fn[k]}`;
      else if (k === "Enter") s = alt ? "\x1b\r" : "\r";
      else if (k === "Backspace") s = ctrl ? "\x08" : alt ? "\x1b\x7f" : "\x7f";
      else if (k === "Tab") s = shift ? "\x1b[Z" : "\t";
      else if (k === "Escape") s = "\x1b";
      else if (ctrl && !ev.metaKey && k.length === 1) {
        const c = k.toUpperCase().charCodeAt(0);
        if (c >= 64 && c <= 95) s = String.fromCharCode(c - 64);
        else if (k === " " || k === "2") s = "\x00";
        else if (k === "/" || k === "7") s = "\x1f";
        else if (k === "?" || k === "8") s = "\x7f";
        else if (k === "3") s = "\x1b"; else if (k === "4") s = "\x1c"; else if (k === "5") s = "\x1d"; else if (k === "6") s = "\x1e";
        if (s && alt) s = "\x1b" + s;
      } else if (alt && !ctrl && k.length === 1) s = "\x1b" + k;
      else if (k.length === 1 && !ev.metaKey && !(ctrl && alt)) s = k;      // AltGr (ctrl+alt) lascia fare a «input»
      if (s !== null) { ev.preventDefault(); this._manda(s); }
    }
    testoScelto() {
      const sel = window.getSelection();
      if (!sel || sel.isCollapsed || !this.el.contains(sel.anchorNode)) return "";
      return sel.toString().replace(/\u200b/g, "").replace(/[ \t]+$/gm, "");
    }
    async copia() {
      const t = this.testoScelto();
      if (!t) return false;
      HMLSchermo.appunti = t;          // anche dentro la pagina, se gli appunti del sistema non rispondono
      try { await navigator.clipboard.writeText(t); } catch (_) {
        try { document.execCommand("copy"); } catch (__) { /* restano gli appunti nostri */ }
      }
      this.fuoco();
      return true;
    }
    async incollaAppunti() {
      let t = "";
      try { t = await navigator.clipboard.readText(); } catch (_) { t = ""; }
      t = t || HMLSchermo.appunti || "";
      if (t) this.incolla(t);
      this.fuoco();
    }
    incolla(t) {
      t = t.replace(/\r?\n/g, "\r");
      if (this.modi.incolla) t = "\x1b[200~" + t.replace(/\x1b\[20[01]~/g, "") + "\x1b[201~";
      this._manda(t);
    }
    fuoco() { this.tastiera.focus({ preventScroll: true }); }
    chiudi() { if (this._ro) this._ro.disconnect(); cancelAnimationFrame(this._rAF); this.el.remove(); }
  }
  HMLSchermo.appunti = "";
  window.HMLSchermo = HMLSchermo;
})();
