/* HackMate Assistenza, la finestra. Il lavoro lo fa motore.pl (lì è scritto anche che cosa è permesso): qui si mostra il suo
 * stato (righe JSON dal suo stdout: un tubo, che un comando non può riscrivere) e gli si mandano le risposte di chi è davanti,
 * una riga JSON per volta. Quando questa finestra si chiude, o cade, il
 * motore vede chiudersi il tubo e ferma tutto da solo.
 *
 * Il giro degli eventi è quello normale di macOS, NSApp.run. Uno scritto a mano con nextEventMatchingMask qui non va bene: con
 * $.NSEventMaskAny, che in JavaScript è una stringa, non arrivava nessun evento; e anche con la maschera giusta, dopo che era
 * stata davanti un'altra app, la finestra si credeva attiva ma non compariva più (prove 52448962023 e 52465793254). Le due classi
 * servono a guardare gli eventi prima di macOS e a battere il tempo; i pulsanti si guardano a ogni evento, senza target né action. */
ObjC.import('Cocoa');
ObjC.import('stdlib');
ObjC.bindFunction('poll', ['int', ['void *', 'unsigned int', 'int']]);
ObjC.bindFunction('sel_registerName', ['void *', ['char *']]);
ObjC.bindFunction('objc_getClass', ['void *', ['char *']]);
ObjC.bindFunction('class_getMethodImplementation', ['void *', ['void *', 'void *']]);
ObjC.bindFunction('class_addMethod', ['bool', ['void *', 'void *', 'void *', 'char *']]);

let IT = true;
const L = (it, en) => (IT ? it : en);
const LARGO = 720, ALTO = 640, M = 20;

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

/* Quando vale un sì («Fai entrare», «Accetta»): solo per un gesto visto cominciare, clic su quel pulsante o Spazio, a finestra già
 * attiva da mezzo secondo, con il pulsante già acceso e la domanda già leggibile; e se fino allo scatto finestra e domanda sono
 * rimaste quelle. Il pulsante che scatta senza un gesto così, o troppo dopo, non vale: è anche il «premi» dell'accessibilità, che
 * non si distingue da un clic di prima arrivato in ritardo. Un gesto vale una volta. «s» è com'è la finestra adesso. */
function consenso(ora) {
  let gesto = null;
  const nuovo = (s, buono, finito) => { gesto = { buono, finito, attivaDal: s.attivaDal, domanda: s.domanda }; };
  const pronto = (s) => s.acceso && ora() >= s.pronta && ora() - s.attivaDal >= 500;
  return {
    premuto: (s, sopra) => nuovo(s, sopra && pronto(s), 0),
    rilasciato: () => { if (gesto && !gesto.finito) gesto.finito = ora(); },
    spazio: (s) => nuovo(s, pronto(s), ora()),
    vale: (s) => {                                          // 'si', 'no', oppure 'niente' se non c'è stato nessun gesto
      const g = gesto;
      gesto = null;
      if (!g || (g.finito && ora() - g.finito >= 1000)) return 'niente';
      return g.buono && s.acceso && g.attivaDal === s.attivaDal && g.domanda === s.domanda ? 'si' : 'no';
    },
  };
}

function run(argv) {
  const dove = argv[0];
  const lingue = ObjC.deepUnwrap($.NSLocale.preferredLanguages) || [];
  IT = /^it/.test(lingue[0] || '');
  let evento = (e, manda) => manda(), passo = () => {};       // quelli veri sono in fondo, quando c'è la finestra
  ObjC.registerSubclass({ name: 'HMLApp', superclass: 'NSApplication', methods: { 'sendEvent:': { types: ['void', ['id']], implementation: function (e) { evento(e, () => this.comeSempre(e)); } } } });
  /* comeSempre: è il sendEvent: di NSApplication con un altro nome. ObjC.super(this) non va: quando macOS osserva l'applicazione (KVO)
   * le cambia classe, «super» diventa HMLApp stessa e ogni evento richiama sé stesso all'infinito (prova 52474187808). */
  if (!$.class_addMethod($.objc_getClass('HMLApp'), $.sel_registerName('comeSempre:'),
    $.class_getMethodImplementation($.objc_getClass('NSApplication'), $.sel_registerName('sendEvent:')), 'v@:@')) throw new Error('sendEvent');
  ObjC.registerSubclass({ name: 'HMLOrologio', superclass: 'NSObject', methods: { 'batti:': { types: ['void', ['id']], implementation: () => passo() } } });
  const app = $.HMLApp.sharedApplication;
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
  const avviso = etichetta(v, $.NSFont.systemFontOfSize(12), $.NSColor.systemRedColor);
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
      metti(avviso, '');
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
    si.accessibilityHelp = $(L('Per dire sì: Tab fino a questo pulsante, poi Spazio.', 'To say yes: press Tab until this button, then Space.'));      // lo legge VoiceOver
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
      testo(avviso, 8);                                     // sotto i pulsanti: comparendo non li sposta
    } else avviso.hidden = true;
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

  /* I pulsanti prendono anche il clic che porta davanti la finestra. «Accetta» e «Fai entrare» no: vedi consenso(). */
  let attivaDal = Infinity;
  const gesti = consenso(() => Date.now());
  const adesso = () => ({ attivaDal, pronta, domanda: chiesta, acceso: !si.isHidden && !!si.enabled });
  const sopra = (e) => {                                    // il clic è su «sì»?
    if (Number(e.windowNumber) !== Number(w.windowNumber)) return false;
    const p = e.locationInWindow, r = si.frame;
    return p.x >= r.origin.x && p.x < r.origin.x + r.size.width && p.y >= r.origin.y && p.y < r.origin.y + r.size.height;
  };
  function guarda() {
    if (Number(si.state) === 1) {
      const come = gesti.vale(adesso());
      if (come !== 'si') si.state = 0;
      if (come === 'niente' && !si.isHidden) {              // solo una riga: la domanda e i suoi tempi restano quelli
        metti(avviso, L('Per dire sì usa il mouse, oppure Tab e Spazio.', 'To say yes use the mouse, or Tab and Space.'));
        disponi();
      }
    }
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
    app.activateIgnoringOtherApps(true);
    w.makeKeyAndOrderFront(null);
  };

  /* Tutto anche senza mouse: Tab sceglie, Spazio preme (di suo macOS con Tab passa solo per i campi). Invio preme i pulsanti
   * scelti, tranne «Accetta» e «Fai entrare»: per quelli serve Spazio, e nessuno dei due è mai scelto in partenza. */
  function tasto(e) {
    const k = Number(e.keyCode), con = Number(e.modifierFlags);
    if (!w.isKeyWindow || (k !== 49 && con & (1 << 18 | 1 << 19 | 1 << 20))) return false;      // Control, Opzione, Comando: solo con Spazio, che macOS darebbe lo stesso al pulsante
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
    if (e.isARepeat || (fila[qui] === si && k !== 49)) return true;
    if (fila[qui] === si) gesti.spazio(adesso());
    fila[qui].state = 1;
    return true;
  }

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
  const guardaEvento = (e, manda) => {
    const tipo = Number(e.type);
    quando();
    if (tipo === 1) gesti.premuto(adesso(), sopra(e));
    if (tipo !== 10 || !tasto(e)) manda();                  // su macOS 15 torna quando il pulsante del mouse è rilasciato, su 26 subito
    if (tipo === 1 && !app.isActive) avanti();
    quando();
    if (d && [1, 2, 10].includes(tipo)) guarda();           // uno per volta: due clic nello stesso giro si annullerebbero
  };
  const ogniTanto = () => {
    quando();
    const ora = Date.now();
    if (!(Number($.NSEvent.pressedMouseButtons) & 1)) gesti.rilasciato();
    if (d) guarda();                                        // prima di leggere: il clic era per la domanda di prima
    if (ora - data >= 300) {
      data = ora;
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
    if (ora - vista >= 1000) {
      vista = ora;
      if (!attiva && ora - nata < 15000) { if (app.isActive) attiva = true; else avanti(); }      // all'apertura viene davanti da sola
      if (d && d.comandi && w.isVisible && !w.isMiniaturized) w.orderFrontRegardless;      // davanti anche alle finestre dello stesso livello
      if (siVede()) dici({ tipo: 'vista' });
    }
    const s = v.bounds.size, m = s.width + 'x' + s.height;
    if (m !== misura) { misura = m; disponi(); }
  };
  let guasto = null, finita = false, attese = 0;            // un errore qui chiude la finestra, e quindi anche il collegamento
  const basta = () => {
    finita = true;
    app.stop($());                                          // vale dal prossimo evento: glielo si dà subito
    app.postEventAtStart($.NSEvent.otherEventWithTypeLocationModifierFlagsTimestampWindowNumberContextSubtypeData1Data2(15, $.NSMakePoint(0, 0), 0, 0, 0, $(), 0, 0, 0), true);
  };
  const prova = (che) => {
    if (finita) return;                                     // da qui in poi nessun evento e nessuna risposta
    try { che(); if (!w.isVisible && !w.isMiniaturized && !app.isHidden) basta(); } catch (e) { guasto = e; console.log('guasto: ' + e); basta(); }
  };
  evento = (e, manda) => prova(() => guardaEvento(e, manda));
  const saluta = () => {                                    // il motore ferma tutto da solo; poi si toglie la sua cartella
    try {
      dici({ tipo: 'fine' });
      tubo.fileHandleForWriting.closeFile;
      for (let i = 0; i < 80 && motore.isRunning; i++) $.NSThread.sleepForTimeInterval(0.1);
    } finally { fm.removeItemAtPathError($(cartella), null); }
  };
  passo = () => {
    if (!finita) prova(ogniTanto);
    else if (++attese <= 10) basta();
    else try { saluta(); } finally { $.exit(1); }           // il giro non si è fermato in due secondi: si esce lo stesso
  };
  const orologio = $.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(0.2, $.HMLOrologio.alloc.init, 'batti:', $(), true);
  $.NSRunLoop.currentRunLoop.addTimerForMode(orologio, $.NSRunLoopCommonModes);
  app.run;
  orologio.invalidate;

  saluta();
  if (guasto) throw guasto;
}
