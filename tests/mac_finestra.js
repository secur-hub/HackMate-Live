// Solo prove, su un Mac di GitHub: legge e preme la finestra di HackMate Assistenza attraverso l'accessibilità, oppure con il
// mouse e la tastiera come farebbe una persona (clicca, doppio, tasti, batti).
//   osascript -l JavaScript mac_finestra.js leggi | premi NOME | scrivi TESTO | scorri | chiudi | clicca NOME | doppio NOME |
//     tasti CODICI | batti TESTO | davanti | attiva PROGRAMMA
ObjC.import('Cocoa');

function mouse(x, y, volte, tieni) {
  const manda = (tipo, n) => { const e = $.CGEventCreateMouseEvent($(), tipo, { x, y }, 0); if (n) $.CGEventSetIntegerValueField(e, 1, n); $.CGEventPost(0, e); delay(0.06); };
  manda(5, 0); delay(0.4);
  for (let n = 1; n <= volte; n++) { manda(1, n); if (tieni) delay(tieni); manda(2, n); }
}

function run([cosa, che, y]) {
  if (cosa === 'punto') { mouse(Number(che), Number(y), 1); return `punto ${che},${y}`; }
  if (cosa === 'elenco') {
    return ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(0, 0))).filter((f) => f.kCGWindowLayer < 25).map((f) => `${f.kCGWindowOwnerName} ${f.kCGWindowOwnerPID} strato ${f.kCGWindowLayer} sullo schermo ${f.kCGWindowIsOnscreen || 0} ${JSON.stringify(f.kCGWindowBounds)}`).join('\n');
  }
  if (cosa === 'sotto') {                                   // di chi è la finestra in quel punto, per il WindowServer
    $.NSApplication.sharedApplication;
    const alto = $.NSScreen.screens.objectAtIndex(0).frame.size.height;
    const n = Number($.NSWindow.windowNumberAtPointBelowWindowWithWindowNumber($.NSMakePoint(Number(che), alto - Number(y)), 0));
    const f = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(0, 0))).find((x) => x.kCGWindowNumber === n);
    return f ? `${f.kCGWindowOwnerName} strato ${f.kCGWindowLayer} ${JSON.stringify(f.kCGWindowBounds)}` : 'nessuna ' + n;
  }
  const se = Application('System Events');
  if (cosa === 'davanti') return se.processes.whose({ frontmost: true })[0].name();
  if (cosa === 'attiva') { Application(che).activate(); return 'ok'; }
  if (cosa === 'batti') { se.keystroke(che); return 'ok'; }
  if (cosa === 'tasti') { for (const k of che.split(' ')) { if (k[0] === '+') se.keyCode(Number(k), { using: 'shift down' }); else se.keyCode(Number(k)); delay(0.4); } return 'ok'; }
  if (cosa === 'comando-q') { se.keystroke('q', { using: 'command down' }); return 'ok'; }
  if (cosa === 'avvisi') {
    return ['UserNotificationCenter', 'CoreServicesUIAgent', 'SecurityAgent', 'universalAccessAuthWarn'].map((n) => {
      try { return n + ': ' + se.processes.byName(n).windows().map((f) => f.staticTexts().map((t) => t.value()).join(' / ') + ' [' + f.buttons().map((b) => b.name()).join('|') + ']').join(' || '); } catch (e) { return n + ': -'; }
    }).join('\n');
  }
  if (cosa === 'processi') return se.processes.whose({ backgroundOnly: false })().map((x) => { let n; try { n = x.windows().map((f) => f.name()).join('|'); } catch (e) { n = String(e); } return `${x.name()} ${x.unixId()} visibile ${x.visible()}: ${n}`; }).join('\n');
  const p = se.processes.whose({ name: { _contains: 'osascript' } });
  for (let i = 0; i < p.length; i++) {
    let w;
    try { w = p[i].windows(); } catch (_) { continue; }
    for (const f of w) {
      if (!String(f.name()).includes('HackMate')) continue;
      if (cosa === 'chiudi') { f.buttons.whose({ subrole: 'AXCloseButton' })[0].actions.byName('AXPress').perform(); return 'ok'; }
      if (cosa === 'fuoco') { for (const e of f.uiElements()) { try { if (e.focused()) return String(e.title() || e.role()); } catch (_) { /* avanti */ } } return 'niente'; }
      if (cosa === 'barra') { const [x, y] = f.position(), [l] = f.size(); mouse(x + l - 60, y + 10, 1); return 'ok'; }
      if (cosa === 'barra-e-spazio') { const [x, y] = f.position(), [l] = f.size(); mouse(x + l / 2, y + 10, 1); se.keyCode(49); return 'ok'; }
      if (cosa === 'rosso') { const b = f.buttons.whose({ subrole: 'AXCloseButton' })[0], [x, y] = b.position(), [l, a] = b.size(); mouse(x + l / 2, y + a / 2, 1); return `clic sul rosso a ${x + l / 2},${y + a / 2}`; }
      const righe = [`FINESTRA ${f.position()} ${f.size()}`];
      for (const e of f.uiElements()) {
        const r = e.role(), n = r === 'AXButton' || r === 'AXCheckBox' ? e.title() || e.name() : r === 'AXScrollArea' ? '' : e.value();
        if (cosa === 'premi' && n === che && !e.enabled()) return 'spento ' + che;
        if (['clicca', 'doppio', 'lungo'].includes(cosa) && n === che && (r === 'AXButton' || r === 'AXCheckBox')) {
          if (!e.enabled()) return 'spento ' + che;
          const [x, y] = e.position(), [l, a] = e.size();
          mouse(x + l / 2, y + a / 2, cosa === 'doppio' ? 2 : 1, cosa === 'lungo' ? 2.5 : 0);
          return `${cosa} ${che} a ${x + l / 2},${y + a / 2}`;
        }
        if (cosa === 'premi' && n === che) { e.actions.byName('AXPress').perform(); return 'premuto ' + che; }
        if (cosa === 'scrivi' && r === 'AXTextField') { e.value = che; return 'scritto'; }
        if (cosa === 'scorri' && r === 'AXScrollArea') { e.scrollBars[0].value = 1; return 'in fondo'; }     // la prima: il testo da approvare
        if (r === 'AXScrollArea') { try { righe.push('AXTextArea ' + e.position() + ' ' + e.size() + ' ' + String(e.textAreas[0].value()).slice(-1500)); } catch (_) { righe.push(r); } } else righe.push(`${r} ${e.position()} ${e.size()} ${n}`);
      }
      return righe.join('\n');
    }
  }
  return 'NIENTE FINESTRA';
}
