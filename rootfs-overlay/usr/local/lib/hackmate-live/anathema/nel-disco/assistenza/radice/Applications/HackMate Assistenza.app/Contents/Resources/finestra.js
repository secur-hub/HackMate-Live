/* HackMate Assistenza, la finestra. Il lavoro lo fa motore.pl (lì è scritto anche che cosa è permesso): qui si mostra il suo
 * stato e gli si mandano le risposte di chi è davanti, una riga JSON per volta. Quando questa finestra si chiude, o cade, il
 * motore vede chiudersi il tubo e ferma tutto da solo.
 *
 * Il giro degli eventi è scritto a mano e i pulsanti si guardano a ogni giro: così non serve creare classi Objective-C. */
ObjC.import('Cocoa');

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

function premuto(b) {
  if (b.isHidden || Number(b.state) !== 1) return false;
  b.state = 0;
  return true;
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
  sotto('HackMate Assistenza', [[L('Esci', 'Quit'), 'terminate:', 'q']]);
  sotto(L('Modifica', 'Edit'), [[L('Copia', 'Copy'), 'copy:', 'c'], [L('Incolla', 'Paste'), 'paste:', 'v'], [L('Seleziona tutto', 'Select All'), 'selectAll:', 'a'],
    [L('Chiudi', 'Close'), 'performClose:', 'w']]);
  app.mainMenu = barra;
}

function leggi(file) {
  const t = $.NSString.stringWithContentsOfFileEncodingError($(file), 4, null);
  if (t.isNil()) return null;
  try { return JSON.parse(t.js); } catch (_) { return null; }
}

function run(argv) {
  const dove = argv[0];
  const lingue = ObjC.deepUnwrap($.NSLocale.preferredLanguages) || [];
  IT = /^it/.test(lingue[0] || '');
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy(0);
  menu(app);

  // --- il motore
  const fm = $.NSFileManager.defaultManager;
  const cartella = ObjC.unwrap($.NSTemporaryDirectory()).replace(/\/+$/, '') + '/hml-assistenza-' + ObjC.unwrap($.NSUUID.UUID.UUIDString);
  fm.createDirectoryAtPathWithIntermediateDirectoriesAttributesError($(cartella), false, $({ NSFilePosixPermissions: 0o700 }), null);
  const motore = $.NSTask.alloc.init, tubo = $.NSPipe.pipe;
  motore.launchPath = $('/usr/bin/perl');
  motore.arguments = $([dove + '/motore.pl', '--stato', cartella]);
  motore.standardInput = tubo;
  motore.standardOutput = $.NSFileHandle.fileHandleWithNullDevice;
  motore.standardError = $.NSFileHandle.fileHandleWithNullDevice;
  motore.launch;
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
  const nome = (b, t) => { if (ObjC.unwrap(b.title) !== t) b.title = $(t); b.hidden = !t; };

  let d = null, prima = '', misura = '', chiesta = '', fuoco = '';

  function testi() {
    const q = d.richiesta, f = d.fase;
    const chiede = f === 'chiede', serve = f === 'spento' && d.manca_indirizzo;
    metti(titolo, chiede ? L('Qualcuno chiede di entrare', 'Someone asks to enter')
      : f === 'spento' ? L('Assistenza spenta', 'Assistance is off')
        : f === 'attesa' ? L('Aspetto chi ti aiuta', 'Waiting for your helper')
          : L('Collegato: ', 'Connected: ') + d.chi);
    metti(spiega, f === 'spento' ? L(
      'Nessuno può vedere questo Mac. «Collega» dà un codice da dire solo alla persona che ti aiuta: potrà fare controlli in lettura, e per tutto il resto chiede qui. Senza rete puoi salvare un rapporto e copiarlo su una chiavetta.',
      'Nobody can see this Mac. "Connect" gives a code to tell only to the person who helps you: they can run read-only checks, and ask here for anything else. Without a network you can save a report and copy it to a USB stick.')
      : f === 'collegato' ? (d.comandi
        ? L('CONTROLLO COMPLETO ACCESO: può eseguire comandi come te. Li vedi qui sotto. Si spegne se chiudi, copri o riduci questa finestra.',
          'FULL CONTROL IS ON: they can run commands as you. You see them below. It turns off if you close, cover or minimize this window.')
        : L('Può fare i controlli dell\'elenco, che leggono e basta. Chiudendo questa finestra finisce tutto.',
          'They can run the listed checks, which only read. Closing this window ends everything.'))
        : L('Di\' questo codice alla persona che ti aiuta, che lo scrive in ', 'Tell this code to the person who helps you, who types it at ') + d.portalino
          + L('  Vale solo per questa volta.', '  It works only this time.'));
    spiega.textColor = d.comandi ? $.NSColor.systemRedColor : $.NSColor.secondaryLabelColor;
    metti(codice, f === 'attesa' || chiede ? d.codice : '');
    metti(errore, d.errore || '');
    metti(domanda, chiede ? L(`«${d.ospite}» vuole collegarsi a questo Mac. Lo conosci e lo aspettavi?`, `"${d.ospite}" wants to connect to this Mac. Do you know them, and were you expecting them?`)
      : serve ? L('Indirizzo della console (te lo dà chi ti aiuta):', 'Console address (your helper has it):')
        : !q ? '' : q.parola ? L(`${d.chi} chiede il controllo completo: potrà eseguire qualsiasi comando come te, vedere e cambiare i tuoi file. Per accettare scrivi ${q.parola}:`,
          `${d.chi} asks for full control: they can run any command as you, see and change your files. To accept, type ${q.parola}:`)
          : q.passo === 'comando' ? L(`${d.chi} vuole eseguire questo comando, che può cambiare qualcosa o toccare dati:`, `${d.chi} wants to run this command, which may change something or touch data:`)
            : q.passo === 'file' ? L(`${d.chi} vuole una copia di questo file:`, `${d.chi} wants a copy of this file:`)
              : L(`${d.chi} chiede: `, `${d.chi} asks: `) + q.nome);
    const id = chiede ? 'c' + d.ospite_cid : serve ? 'indirizzo' : q ? q.id : '';
    if (id !== chiesta) {                                   // una domanda nuova: campo vuoto, e la finestra viene avanti
      chiesta = id;
      campo.stringValue = $('');
      chiesto.t.string = $(!chiede && q && q.testo ? q.testo : '');
      if (id && id !== 'indirizzo') { app.activateIgnoringOtherApps(true); w.makeKeyAndOrderFront(null); }
    }
    chiesto.s.hidden = chiede || !q || !q.testo;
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
    scrivi(d.righe);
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
    if (!chiesto.s.isHidden) giu(chiesto.s, 84, 8);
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

  function guarda() {
    if (premuto(principale)) dici(d.fase === 'spento' ? { tipo: 'collega', indirizzo: campo.isHidden ? '' : ObjC.unwrap(campo.stringValue) } : { tipo: 'stacca' });
    if (premuto(rapporto)) dici({ tipo: 'rapporto' });
    if (premuto(ferma)) dici({ tipo: 'ferma-comando' });
    if (premuto(togli)) dici({ tipo: 'comandi-fine' });
    if (premuto(mostra)) $.NSWorkspace.sharedWorkspace.activateFileViewerSelectingURLs($([$.NSURL.fileURLWithPath($(d.file))]));
    const ok = premuto(si) ? 1 : premuto(no) ? 0 : -1;
    if (ok < 0) return;
    if (d.fase === 'chiede') dici({ tipo: 'accesso', cid: d.ospite_cid, ok });
    else if (d.richiesta) dici({ tipo: 'passo', id: d.richiesta.id, ok, parola: campo.isHidden ? '' : ObjC.unwrap(campo.stringValue) });
  }

  app.finishLaunching;
  metti(titolo, L('Un momento...', 'One moment...'));
  for (const p of [si, no, principale, ferma, togli, rapporto, mostra]) nome(p, '');
  campo.hidden = chiesto.s.hidden = true;
  disponi();
  w.makeKeyAndOrderFront(null);
  app.activateIgnoringOtherApps(true);

  const file = cartella + '/stato.json';
  let vista = 0, data = 0;
  const giro = () => {
    for (let e = app.nextEventMatchingMaskUntilDateInModeDequeue($.NSEventMaskAny, $.NSDate.dateWithTimeIntervalSinceNow(0.2), $.NSDefaultRunLoopMode, true); !e.isNil();
      e = app.nextEventMatchingMaskUntilDateInModeDequeue($.NSEventMaskAny, $.NSDate.distantPast, $.NSDefaultRunLoopMode, true)) {
      app.sendEvent(e);
    }
    const adesso = Date.now();
    if (adesso - data >= 300) {
      data = adesso;
      const nuovo = leggi(file);
      if (nuovo) {
        const segno = JSON.stringify(nuovo);
        if (segno !== prima) { prima = segno; d = nuovo; IT = !!nuovo.italiano; testi(); disponi(); }
      }
      if (!motore.isRunning) {
        metti(errore, L('Il programma si è fermato: chiudi questa finestra e riaprila.', 'The program stopped: close this window and open it again.'));
        for (const p of [si, no, principale, ferma, togli, rapporto]) nome(p, '');
        disponi();
      }
    }
    if (d) guarda();
    if (adesso - vista >= 1000 && w.isVisible && !w.isMiniaturized && (Number(w.occlusionState) & 2)) { vista = adesso; dici({ tipo: 'vista' }); }
    const s = v.bounds.size, m = s.width + 'x' + s.height;
    if (m !== misura) { misura = m; disponi(); }
  };
  let guasto = null;                                        // un errore qui chiude la finestra, e quindi anche il collegamento
  try { while (w.isVisible || w.isMiniaturized || app.isHidden) giro(); } catch (e) { guasto = e; }

  dici({ tipo: 'fine' });
  tubo.fileHandleForWriting.closeFile;
  for (let i = 0; i < 80 && motore.isRunning; i++) $.NSThread.sleepForTimeInterval(0.1);       // il tempo di salutare
  fm.removeItemAtPathError($(cartella), null);
  if (guasto) throw guasto;
}
