/* HackMate Assistenza, la finestra. Il lavoro lo fa motore.pl (lì è scritto anche che cosa è permesso): qui si mostra il suo
 * stato (righe JSON dal suo stdout: un tubo, che un comando non può riscrivere) e gli si mandano le risposte di chi è davanti,
 * una riga JSON per volta. Quando questa finestra si chiude, o cade, il
 * motore vede chiudersi il tubo e ferma tutto da solo.
 *
 * Il giro degli eventi è scritto a mano e i pulsanti si guardano a ogni giro: così non serve creare classi Objective-C. */
ObjC.import('Cocoa');
ObjC.bindFunction('poll', ['int', ['void *', 'unsigned int', 'int']]);

let IT = true;
const L = (it, en) => (IT ? it : en);
const SONDA = ObjC.unwrap($.NSProcessInfo.processInfo.environment.objectForKey('HML_SONDA')) || '';      // da togliere
const NATA = Date.now();
const LARGO = 720, ALTO = 640, M = 20;
// Non $.NSEventMaskAny: in JavaScript è una stringa ("9223372036854775807") e con quella non arriva nessun evento, né mouse né
// tastiera; i pulsanti funzionavano solo con l'accessibilità (sonda 52448962023). Questi sono 53 bit a uno, e ci stanno tutti i tipi.
const TUTTI = Number.MAX_SAFE_INTEGER;

function etichetta(vista, font, colore) {
  const e = $.NSTextField.alloc.initWithFrame($.NSMakeRect(0, 0, 10, 10));
  e.editable = false; e.bezeled = false; e.drawsBackground = false; e.selectable = true;
  e.font = font;
  if (colore) e.textColor = colore;
  e.cell.wraps = true;
  vista.addSubview(e);
  return e;
}

function pulsante(vista) {
  const b = $.NSButton.alloc.initWithFrame($.NSMakeRect(0, 0, 100, 32));
  b.setButtonType(1);                                       // resta premuto finché non lo guardiamo: vedi premuto()
  b.bezelStyle = 1;
  vista.addSubview(b);
  return b;
}

const ultimo = new Map();
function premuto(b) {                                       // un doppio clic vale uno: «Collega» diventa subito «Interrompi tutto»
  if (b.isHidden || Number(b.state) !== 1) return false;
  b.state = 0;
  const ora = Date.now(), prima = ultimo.get(b) || 0;
  ultimo.set(b, ora);
  return ora - prima > 700;
}

function riquadro(vista) {                                  // testo che scorre
  const s = $.NSScrollView.alloc.initWithFrame($.NSMakeRect(0, 0, 100, 100));
  s.hasVerticalScroller = true; s.borderType = 2;
  const t = $.NSTextView.alloc.initWithFrame($.NSMakeRect(0, 0, 100, 100));
  t.editable = false; t.selectable = true; t.richText = false;
  t.minSize = $.NSMakeSize(0, 0); t.maxSize = $.NSMakeSize(1e7, 1e7);
  t.verticallyResizable = true; t.horizontallyResizable = false; t.autoresizingMask = 2;
  t.textContainer.widthTracksTextView = true;
  t.textContainerInset = $.NSMakeSize(6, 6);
  s.documentView = t;
  vista.addSubview(s);
  return { s, t };
}

function menu(app) {                                        // Comando-C, Comando-V, Comando-W e Comando-Q
  const barra = $.NSMenu.alloc.init;
  const sotto = (titolo, voci) => {
    const v = $.NSMenuItem.alloc.init, m = $.NSMenu.alloc.initWithTitle($(titolo));
    for (const [nome, azione, tasto] of voci) m.addItem($.NSMenuItem.alloc.initWithTitleActionKeyEquivalent($(nome), azione, $(tasto)));
    v.submenu = m;
    barra.addItem(v);
  };
  sotto('HackMate Assistenza', [[L('Esci', 'Quit'), 'performClose:', 'q']]);
  sotto(L('Modifica', 'Edit'), [[L('Copia', 'Copy'), 'copy:', 'c'], [L('Incolla', 'Paste'), 'paste:', 'v'], [L('Seleziona tutto', 'Select All'), 'selectAll:', 'a'],
    [L('Chiudi', 'Close'), 'performClose:', 'w']]);
  app.mainMenu = barra;
}

function lettore(manico) {                                  // le righe intere arrivate fin qui, senza mai aspettare
  const n = Number(manico.fileDescriptor), A = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  const chiedi = [n & 255, n >> 8, 0, 0, 1, 0, 0, 0];       // struct pollfd: il numero del tubo, POLLIN
  let b64 = '';
  for (let i = 0; i < 9; i += 3) {
    const t = (chiedi[i] << 16) | ((chiedi[i + 1] || 0) << 8) | (chiedi[i + 2] || 0);
    b64 += A[t >> 18 & 63] + A[t >> 12 & 63] + A[t >> 6 & 63] + (i === 6 ? '=' : A[t & 63]);
  }
  const pollfd = $.NSMutableData.alloc.initWithBase64EncodedStringOptions($(b64), 0);
  if (Number(pollfd.length) !== 8) throw new Error('pollfd');
  let resto = '';
  return () => {
    for (let giri = 0; giri < 60 && Number($.poll(pollfd.mutableBytes, 1, 0)) > 0; giri++) {
      const dati = manico.availableData;
      if (!Number(dati.length)) break;
      resto += $.NSString.alloc.initWithDataEncoding(dati, 1).js;     // il motore scrive solo ASCII
    }
    const righe = resto.split('\n');
    resto = righe.pop();
    return righe.map((r) => JSON.parse(r));
  };
}

function run(argv) {
  const dove = argv[0];
  const lingue = ObjC.deepUnwrap($.NSLocale.preferredLanguages) || [];
  IT = /^it/.test(lingue[0] || '');
  // il giro degli eventi è quello normale di macOS (NSApp.run): qui si guarda ogni evento prima, e il resto a tempo
  let evento = (e, avanti) => avanti(), passo = () => {};
  const VERO = SONDA[0] === 'R';
  if (VERO) {
    ObjC.registerSubclass({ name: 'HMLApp', superclass: 'NSApplication', methods: { 'sendEvent:': { types: ['void', ['id']], implementation: function (e) { evento(e, () => ObjC.super(this).sendEvent(e)); } } } });
    ObjC.registerSubclass({ name: 'HMLOrologio', superclass: 'NSObject', methods: { 'batti:': { types: ['void', ['id']], implementation: () => passo() } } });
  }
  const app = VERO ? $.HMLApp.sharedApplication : $.NSApplication.sharedApplication;
  app.setActivationPolicy(0);
  menu(app);

  // --- il motore
  const fm = $.NSFileManager.defaultManager;
  const cartella = ObjC.unwrap($.NSTemporaryDirectory()).replace(/\/+$/, '') + '/hml-assistenza-' + ObjC.unwrap($.NSUUID.UUID.UUIDString);
  fm.createDirectoryAtPathWithIntermediateDirectoriesAttributesError($(cartella), false, $({ NSFilePosixPermissions: 0o700 }), null);
  const motore = $.NSTask.alloc.init, tubo = $.NSPipe.pipe, indietro = $.NSPipe.pipe;
  motore.launchPath = $('/usr/bin/perl');
  motore.arguments = $([dove + '/motore.pl', '--stato', cartella]);
  motore.standardInput = tubo;
  motore.standardOutput = indietro;
  motore.standardError = $.NSFileHandle.fileHandleWithNullDevice;
  motore.launch;
  const arrivate = lettore(indietro.fileHandleForReading);
  const dici = (o) => {
    if (motore.isRunning) tubo.fileHandleForWriting.writeData($(JSON.stringify(o) + '\n').dataUsingEncoding(4));
  };

  // --- la finestra
  const w = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer($.NSMakeRect(0, 0, LARGO, ALTO), 1 | 2 | 4 | 8, 2, false);
  w.releasedWhenClosed = false;
  w.title = $('HackMate Assistenza');
  w.minSize = $.NSMakeSize(620, 560);
  w.center;
  const v = w.contentView;
  const mono = (n, peso) => $.NSFont.monospacedSystemFontOfSizeWeight(n, peso);
  const titolo = etichetta(v, $.NSFont.boldSystemFontOfSize(18));
  const spiega = etichetta(v, $.NSFont.systemFontOfSize(13), $.NSColor.secondaryLabelColor);
  const codice = etichetta(v, mono(28, 0.4));
  const errore = etichetta(v, $.NSFont.systemFontOfSize(13), $.NSColor.systemRedColor);
  const domanda = etichetta(v, $.NSFont.boldSystemFontOfSize(13));
  const chiesto = riquadro(v);
  chiesto.t.font = mono(12, 0);
  const nota = etichetta(v, $.NSFont.systemFontOfSize(12), $.NSColor.systemRedColor);
  const campo = $.NSTextField.alloc.initWithFrame($.NSMakeRect(0, 0, 200, 24));
  v.addSubview(campo);
  const si = pulsante(v), no = pulsante(v);
  const nomeElenco = etichetta(v, $.NSFont.boldSystemFontOfSize(12), $.NSColor.secondaryLabelColor);
  const elenco = riquadro(v);
  const principale = pulsante(v), ferma = pulsante(v), togli = pulsante(v), rapporto = pulsante(v), mostra = pulsante(v);

  const TIPI = {
    comando: [mono(12, 0.4), $.NSColor.labelColor], uscita: [mono(11, 0), $.NSColor.secondaryLabelColor],
    messaggio: [$.NSFont.boldSystemFontOfSize(13), $.NSColor.systemBlueColor], male: [$.NSFont.boldSystemFontOfSize(13), $.NSColor.systemRedColor],
    '': [$.NSFont.systemFontOfSize(12), $.NSColor.labelColor],
  };
  let ultima = 0;
  function scrivi(righe) {
    let nuove = false;
    for (const r of righe || []) {
      if (r.n <= ultima) continue;
      ultima = r.n;
      nuove = true;
      const [font, colore] = TIPI[r.tipo] || TIPI[''];
      const pezzo = (r.tipo === 'uscita' ? '' : r.ora + '  ') + r.testo.replace(/\s+$/, '') + '\n';
      const tutto = elenco.t.textStorage, da = Number(tutto.length);
      tutto.mutableString.appendString($(pezzo));           // initWithString:attributes: da JavaScript non c'è
      const dove = $.NSMakeRange(da, Number(tutto.length) - da);
      try { tutto.addAttributeValueRange($('NSFont'), font, dove); tutto.addAttributeValueRange($('NSColor'), colore, dove); } catch (_) { /* resta senza colori */ }
    }
    if (nuove) elenco.t.scrollRangeToVisible($.NSMakeRange(Number(elenco.t.textStorage.length), 0));
  }

  const metti = (e, t) => { if (ObjC.unwrap(e.stringValue) !== t) e.stringValue = $(t); };
  const acceso = (b, t) => { if (!!b.enabled !== t) b.enabled = t; };
  const scelto = (p) => (p === campo ? !campo.currentEditor.isNil() : !!w.firstResponder.isEqual(p));      // è lì la tastiera
  const nome = (b, t) => {
    if (ObjC.unwrap(b.title) !== t) b.title = $(t);
    if (!t && !b.isHidden && scelto(b)) w.makeFirstResponder($());      // se no macOS sceglie lui il pulsante dopo
    b.hidden = !t;
  };

  let d = null, misura = '', chiesta = '', fuoco = '', pronta = 0, letto = true;

  function testi() {
    const q = d.richiesta, f = d.fase;
    const testo = !(f === 'chiede') && q && q.testo ? q.testo : '', quante = testo.split('\n').length;
    const quanto = quante > 1 ? L(` (${quante} righe, ${testo.length} caratteri)`, ` (${quante} lines, ${testo.length} characters)`) : '';
    const chiede = f === 'chiede', serve = f === 'spento' && d.manca_indirizzo;
    metti(titolo, chiede ? L('Qualcuno chiede di entrare', 'Someone asks to enter')
      : f === 'spento' ? L('Assistenza spenta', 'Assistance is off')
        : f === 'attesa' ? L('Aspetto chi ti aiuta', 'Waiting for your helper')
          : L('Collegato: ', 'Connected: ') + d.chi);
    metti(spiega, f === 'spento' ? L(
      'Nessuno può vedere questo Mac. «Collega» dà un codice da dire solo alla persona che ti aiuta: potrà fare controlli in lettura, e per tutto il resto chiede qui. Senza rete puoi salvare un rapporto e copiarlo su una chiavetta. Senza mouse: Tab per spostarsi, Spazio per premere.',
      'Nobody can see this Mac. "Connect" gives a code to tell only to the person who helps you: they can run read-only checks, and ask here for anything else. Without a network you can save a report and copy it to a USB stick. Without a mouse: Tab to move, Space to press.')
      : f === 'collegato' ? (d.comandi
        ? L('CONTROLLO COMPLETO ACCESO: può eseguire comandi come te. Si spegne se chiudi, copri o riduci questa finestra. Non scrivere mai la password in una finestra che compare da sola.',
          'FULL CONTROL IS ON: they can run commands as you. It turns off if you close, cover or minimize this window. Never type your password in a window that appears by itself.')
        : d.blocco === 2 ? L(
          'I controlli e il rapporto funzionano normalmente. Solo il controllo completo resta spento: su questo Mac è rimasta la password della copia, perché quella scelta nella guida non è stata scritta. Per avere anche quello, e solo per quello, macOS va installato di nuovo.',
          'Checks and report work normally. Only full control stays off: this Mac still has the password of the copy, because the one chosen in the guide was not written. To have that too, and only for that, macOS must be installed again.')
        : d.blocco ? L(
          'Il controllo completo resta spento: la password proposta dalla guida di HackMate, che è pubblica, apre ancora questo Mac o un suo amministratore, o non si riesce a escluderlo. Cambiala in Impostazioni di Sistema, Utenti e gruppi, e fallo chiedere di nuovo. I controlli e il rapporto funzionano lo stesso.',
          'Full control stays off: the password suggested by the HackMate guide, which is public, still opens this Mac or one of its administrators, or this cannot be ruled out. Change it in System Settings, Users & Groups, then have them ask again. Checks and report work anyway.')
        : L('Può fare i controlli dell\'elenco, che leggono e basta. Chiudendo questa finestra finisce tutto.',
          'They can run the listed checks, which only read. Closing this window ends everything.'))
        : L('Di\' questo codice alla persona che ti aiuta, che lo scrive in ', 'Tell this code to the person who helps you, who types it at ') + d.portalino
          + L('  Vale solo per questa volta.', '  It works only this time.'));
    spiega.textColor = d.comandi || (d.blocco && f === 'collegato') ? $.NSColor.systemRedColor : $.NSColor.secondaryLabelColor;
    metti(codice, f === 'attesa' || chiede ? d.codice : '');
    metti(errore, d.errore || '');
    metti(domanda, chiede ? L(`«${d.ospite}» vuole collegarsi a questo Mac. Lo conosci e lo aspettavi?`, `"${d.ospite}" wants to connect to this Mac. Do you know them, and were you expecting them?`)
      : serve ? L('Indirizzo della console (te lo dà chi ti aiuta):', 'Console address (your helper has it):')
        : !q ? '' : q.parola ? L(`${d.chi} chiede il controllo completo. È come dargli le chiavi del Mac: potrà vedere, cambiare e cancellare i tuoi file, e gli avvisi non bastano a fermare chi vuole fare danni. Accetta solo se ti fidi davvero. Per accettare scrivi ${q.parola}:`,
          `${d.chi} asks for full control. It is like handing over the keys to this Mac: they can see, change and delete your files, and the warnings cannot stop someone who means harm. Accept only if you really trust them. To accept, type ${q.parola}:`)
          : q.passo === 'comando' ? L(`${d.chi} vuole eseguire questo comando, che può cambiare qualcosa o toccare dati${quanto}:`, `${d.chi} wants to run this command, which may change something or touch data${quanto}:`)
            : q.passo === 'file' ? L(`${d.chi} vuole una copia di questo file:`, `${d.chi} wants a copy of this file:`)
              : L(`${d.chi} chiede: `, `${d.chi} asks: `) + q.nome);
    const id = chiede ? 'c' + d.ospite_cid : serve ? 'indirizzo' : q ? q.id : '';
    if (id !== chiesta) {                                   // una domanda nuova: campo vuoto, e la finestra viene avanti
      chiesta = id;
      campo.stringValue = $('');
      pronta = Date.now() + 1200;                           // un clic già partito non deve rispondere alla domanda nuova
      letto = false;
      if (scelto(si)) w.makeFirstResponder($());           // il sì di prima non deve valere per la domanda nuova
      for (const b of [si, no]) { b.state = 0; acceso(b, false); }
      if (id && id !== 'indirizzo') avanti();
    }
    if (ObjC.unwrap(chiesto.t.string) !== testo) {          // sempre quello della domanda di adesso
      chiesto.t.string = $(testo);
      chiesto.t.layoutManager.ensureLayoutForTextContainer(chiesto.t.textContainer);
      chiesto.t.scrollRangeToVisible($.NSMakeRange(0, 0));
    }
    chiesto.s.hidden = !testo;
    campo.hidden = !(serve || (!chiede && q && q.parola));
    if (!campo.isHidden && id !== fuoco) w.makeFirstResponder(campo);
    fuoco = id;
    nome(si, chiede ? L('Fai entrare', 'Let them in') : q ? L('Accetta', 'Accept') : '');
    nome(no, chiede || q ? L('Rifiuta', 'Refuse') : '');
    metti(nomeElenco, L('Che cosa succede', 'What is happening') + (d.rapporto ? L('   (rapporto: ', '   (report: ') + d.rapporto + ')' : ''));
    nome(principale, f === 'spento' ? L('Collega', 'Connect') : L('Interrompi tutto', 'Stop everything'));
    nome(ferma, d.in_corso ? L('Ferma il comando', 'Stop the command') : '');
    nome(togli, d.comandi ? L('Togli il controllo', 'Withdraw control') : '');
    nome(rapporto, L('Salva un rapporto', 'Save a report'));
    rapporto.enabled = !d.rapporto;
    nome(mostra, d.file ? L('Mostra il rapporto', 'Show the report') : '');
    w.level = d.comandi ? 3 : 0;                            // a controllo acceso i comandi restano in vista
  }

  function disponi() {
    const b = v.bounds.size, largo = b.width - 2 * M;
    let y = b.height - M;
    const giu = (e, alto, spazio) => { y -= alto; e.setFrame($.NSMakeRect(M, y, largo, alto)); y -= spazio; };
    const testo = (e, spazio) => {
      const c_e = ObjC.unwrap(e.stringValue) !== '';
      e.hidden = !c_e;
      if (c_e) giu(e, Math.ceil(e.cell.cellSizeForBounds($.NSMakeRect(0, 0, largo, 1000)).height), spazio);
    };
    testo(titolo, 6); testo(spiega, 10); testo(codice, 10); testo(errore, 10); testo(domanda, 8);
    if (!chiesto.s.isHidden) {
      const serve = Number(chiesto.t.layoutManager.usedRectForTextContainer(chiesto.t.textContainer).size.height) + 18;
      giu(chiesto.s, Math.min(Math.max(serve, 44), Math.max(110, b.height - 420)), 6);
      testo(nota, 8);
    } else nota.hidden = true;
    if (!campo.isHidden) giu(campo, 24, 8);
    if (!si.isHidden) {
      for (const p of [si, no]) p.sizeToFit;
      const a = si.frame.size.width + 24;
      y -= 32;
      si.setFrame($.NSMakeRect(M, y, a, 32));
      no.setFrame($.NSMakeRect(M + a + 8, y, no.frame.size.width + 24, 32));
      y -= 10;
    }
    let sotto = M - 6;
    for (const fila of [[principale, rapporto, mostra], [ferma, togli]]) {      // tutti insieme non ci starebbero in larghezza
      let x = M;
      for (const p of fila) {
        if (p.isHidden) continue;
        p.sizeToFit;
        const a = p.frame.size.width + 12;
        p.setFrame($.NSMakeRect(x, sotto, a, 32));
        x += a + 4;
      }
      if (x > M) sotto += 36;
    }
    sotto += 6;
    testo(nomeElenco, 4);
    elenco.s.setFrame($.NSMakeRect(M, sotto, largo, Math.max(60, y - sotto)));
  }

  const inFondo = () => {                                   // il testo si è potuto leggere tutto
    if (chiesto.s.isHidden) return true;
    const r = chiesto.s.contentView.bounds;
    return Number(r.origin.y) + Number(r.size.height) >= Number(chiesto.t.frame.size.height) - 6;
  };

  function abilita() {                                      // si risponde solo a una domanda che si è avuto il tempo di leggere
    if (si.isHidden) return;
    const pronto = Date.now() >= pronta;
    if (pronto && !letto && inFondo()) letto = true;
    acceso(no, pronto);
    acceso(si, pronto && letto);
    const t = chiesto.s.isHidden || letto || !pronto ? '' : L('Continua: scorri il testo fino in fondo per poter accettare.', 'There is more: scroll the text to the end to be able to accept.');
    if (ObjC.unwrap(nota.stringValue) !== t) { metti(nota, t); disponi(); }
  }

  const siVede = () => {                                    // intera sullo schermo, non coperta, non ridotta
    if (!w.isVisible || w.isMiniaturized || !(Number(w.occlusionState) & 2) || Number(w.alphaValue) < 1) return false;
    const f = w.frame, lato = (a, la, b, lb) => Math.max(0, Math.min(a + la, b + lb) - Math.max(a, b));
    let area = 0;
    for (const s of ObjC.unwrap($.NSScreen.screens)) {
      const g = s.frame;
      area += lato(f.origin.x, f.size.width, g.origin.x, g.size.width) * lato(f.origin.y, f.size.height, g.origin.y, g.size.height);
    }
    return area >= 0.9 * f.size.width * f.size.height;
  };

  /* I pulsanti prendono anche il clic che porta davanti la finestra. «Accetta» e «Fai entrare» no, era per un'altra finestra:
   * il sì vale solo se quando si è premuto il mouse la finestra era attiva da almeno mezzo secondo, e se lo è rimasta fino al
   * rilascio. Non conta il momento in cui scatta il pulsante, che cambia con la versione di macOS. */
  let attivaDal = Infinity, clic = null;
  function guarda() {
    if (clic && (!clic.finito || Date.now() < clic.finito + 1000) && !(clic.buono && clic.attivaDal === attivaDal)) si.state = 0;
    if (premuto(principale)) dici(d.fase === 'spento' ? { tipo: 'collega', indirizzo: campo.isHidden ? '' : ObjC.unwrap(campo.stringValue) } : { tipo: 'stacca' });
    if (premuto(rapporto)) dici({ tipo: 'rapporto' });
    if (premuto(ferma)) dici({ tipo: 'ferma-comando' });
    if (premuto(togli)) dici({ tipo: 'comandi-fine' });
    if (premuto(mostra)) $.NSWorkspace.sharedWorkspace.activateFileViewerSelectingURLs($([$.NSURL.fileURLWithPath($(d.file))]));
    const ok = premuto(si) ? 1 : premuto(no) ? 0 : -1;
    if (ok < 0) return;
    if (d.fase === 'chiede') dici({ tipo: 'accesso', cid: d.ospite_cid, ok });
    else if (d.richiesta) dici({ tipo: 'passo', id: d.richiesta.id, passo: d.richiesta.passo, testo: chiesto.s.isHidden ? '' : ObjC.unwrap(chiesto.t.string), ok, parola: campo.isHidden ? '' : ObjC.unwrap(campo.stringValue) });
  }

  const avanti = () => {
    if (SONDA[1] === '1') { w.makeKeyAndOrderFront($()); return; }
    if (SONDA[1] === '2') { w.makeKeyAndOrderFront($()); w.orderFrontRegardless; if (Date.now() - NATA > 1500 && !app.isActive) app.activateIgnoringOtherApps(true); return; }
    if (SONDA[1] === '3') { app.activateIgnoringOtherApps(true); w.makeKeyAndOrderFront($()); return; }
    app.activateIgnoringOtherApps(true);
    $.NSRunningApplication.currentApplication.activateWithOptions(3);
    w.makeKeyAndOrderFront(null);
    w.orderFrontRegardless;
  };

  /* Tutto anche senza mouse: Tab sceglie, Spazio preme (di suo macOS con Tab passa solo per i campi). Invio preme i pulsanti
   * scelti, tranne «Accetta» e «Fai entrare»: per quelli serve Spazio, e nessuno dei due è mai scelto in partenza. */
  function tasto(e) {
    const k = Number(e.keyCode), con = Number(e.modifierFlags);
    if (!w.isKeyWindow || con & (1 << 18 | 1 << 19 | 1 << 20)) return false;                // Control, Opzione, Comando
    if (!chiesto.s.isHidden && [116, 121, 125, 126].includes(k)) {                          // il testo da leggere fino in fondo
      if (k === 116) chiesto.t.scrollPageUp(null); else if (k === 121) chiesto.t.scrollPageDown(null);
      else if (k === 126) chiesto.t.scrollLineUp(null); else chiesto.t.scrollLineDown(null);
      return true;
    }
    if (![48, 49, 36, 76].includes(k)) return false;
    const fila = [campo, no, si, principale, rapporto, mostra, ferma, togli].filter((p) => !p.isHidden && p.enabled), qui = fila.findIndex(scelto);
    if (k === 48) {
      if (fila.length) w.makeFirstResponder(fila[con & 1 << 17 ? (qui < 0 ? fila.length : qui) - 1 : qui + 1] || fila[con & 1 << 17 ? fila.length - 1 : 0]);
      return true;
    }
    if (qui < 0 || fila[qui] === campo) return false;
    if (e.isARepeat || (fila[qui] === si && (k !== 49 || Date.now() - attivaDal < 500))) return true;
    clic = null;
    fila[qui].state = 1;
    return true;
  }

  if (!VERO) app.finishLaunching;                         // con NSApp.run lo fa macOS
  metti(titolo, L('Un momento...', 'One moment...'));
  for (const p of [si, no, principale, ferma, togli, rapporto, mostra]) nome(p, '');
  campo.hidden = chiesto.s.hidden = true;
  disponi();
  avanti();

  let vista = 0, data = 0, attiva = false;
  const quando = () => {
    const ora = app.isActive && w.isKeyWindow;
    if (ora && attivaDal === Infinity) { attivaDal = Date.now(); if (scelto(si)) w.makeFirstResponder($()); }      // il sì si sceglie di nuovo
    else if (!ora) attivaDal = Infinity;
  };
  const nata = Date.now();
  evento = (e, manda) => {
    const tipo = Number(e.type);
    quando();
    if (tipo === 1) clic = { attivaDal, buono: Date.now() - attivaDal >= 500, finito: 0 };
    if (tipo !== 10 || !tasto(e)) manda();                  // su macOS 15 torna quando il pulsante del mouse è rilasciato, su 26 subito
    if (tipo === 1 && !app.isActive) avanti();
    quando();
    if (d && [1, 2, 10].includes(tipo)) guarda();           // uno per volta: due clic nello stesso giro si annullerebbero
    if (clic && !clic.finito && (tipo === 2 || (tipo === 1 && !(Number($.NSEvent.pressedMouseButtons) & 1)))) clic.finito = Date.now();
  };
  const giro = () => {
    for (let e = app.nextEventMatchingMaskUntilDateInModeDequeue(TUTTI, $.NSDate.dateWithTimeIntervalSinceNow(0.2), $.NSDefaultRunLoopMode, true); !e.isNil();
      e = app.nextEventMatchingMaskUntilDateInModeDequeue(TUTTI, $.NSDate.distantPast, $.NSDefaultRunLoopMode, true)) evento(e, () => app.sendEvent(e));
    ogniTanto();
  };
  const ogniTanto = () => {
    quando();
    const adesso = Date.now();
    if (d) guarda();                                        // prima di leggere: il clic era per la domanda di prima
    if (adesso - data >= 300) {
      data = adesso;
      const nuovi = arrivate();
      for (const n of nuovi) { d = n; IT = !!n.italiano; scrivi(n.righe); }
      if (nuovi.length) { testi(); disponi(); }
      if (!motore.isRunning) {
        metti(errore, L('Il programma si è fermato: chiudi questa finestra e riaprila.', 'The program stopped: close this window and open it again.'));
        for (const p of [si, no, principale, ferma, togli, rapporto]) nome(p, '');
        disponi();
      }
    }
    if (d) abilita();
    if (adesso - vista >= 1000) {
      vista = adesso;
      if (!attiva && adesso - nata < 15000) { if (app.isActive) attiva = true; else avanti(); }      // all'apertura viene davanti da sola
      if (d && d.comandi && w.isVisible && !w.isMiniaturized) w.orderFrontRegardless;      // davanti anche alle finestre dello stesso livello
      if (siVede()) dici({ tipo: 'vista' });
      if (SONDA) $.NSFileHandle.fileHandleWithStandardError.writeData($(`SONDA ${(adesso - nata) / 1000} visibile ${w.isVisible} ridotta ${w.isMiniaturized} nascosta ${app.isHidden} attiva ${app.isActive} key ${w.isKeyWindow} occlusione ${w.occlusionState} spazio ${w.isOnActiveSpace} livello ${w.level}\n`).dataUsingEncoding(4));
    }
    const s = v.bounds.size, m = s.width + 'x' + s.height;
    if (m !== misura) { misura = m; disponi(); }
  };
  let guasto = null;                                        // un errore qui chiude la finestra, e quindi anche il collegamento
  const aperta = () => w.isVisible || w.isMiniaturized || app.isHidden;
  if (VERO) {
    let finita = false;
    const basta = () => {                                   // NSApp.run torna dopo l'evento che arriva dopo stop
      if (finita) return;
      finita = true;
      app.stop($());
      app.postEventAtStart($.NSEvent.otherEventWithTypeLocationModifierFlagsTimestampWindowNumberContextSubtypeData1Data2(15, $.NSMakePoint(0, 0), 0, 0, 0, $(), 0, 0, 0), true);
    };
    const prova = (che) => { if (!finita) try { che(); if (!aperta()) basta(); } catch (e) { guasto = e; basta(); } };
    const mio = evento;
    evento = (e, manda) => prova(() => mio(e, manda));
    passo = () => prova(ogniTanto);
    const orologio = $.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(0.2, $.HMLOrologio.alloc.init, 'batti:', $(), true);
    $.NSRunLoop.currentRunLoop.addTimerForMode(orologio, $.NSRunLoopCommonModes);
    if (SONDA) $.NSFileHandle.fileHandleWithStandardError.writeData($(`SONDA NSApp ${ObjC.unwrap(app.className)}\n`).dataUsingEncoding(4));
    app.run;
    orologio.invalidate;
  } else try { while (aperta()) giro(); } catch (e) { guasto = e; }

  dici({ tipo: 'fine' });
  tubo.fileHandleForWriting.closeFile;
  for (let i = 0; i < 80 && motore.isRunning; i++) $.NSThread.sleepForTimeInterval(0.1);       // il tempo di salutare
  fm.removeItemAtPathError($(cartella), null);
  if (guasto) throw guasto;
}
