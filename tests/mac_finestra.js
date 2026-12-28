// Solo prove, su un Mac di GitHub: legge e preme la finestra di HackMate Assistenza attraverso l'accessibilità.
//   osascript -l JavaScript mac_finestra.js leggi | premi NOME | scrivi TESTO | scorri | chiudi
function run([cosa, che]) {
  const se = Application('System Events');
  const p = se.processes.whose({ name: { _contains: 'osascript' } });
  for (let i = 0; i < p.length; i++) {
    let w;
    try { w = p[i].windows(); } catch (_) { continue; }
    for (const f of w) {
      if (!String(f.name()).includes('HackMate')) continue;
      if (cosa === 'chiudi') { f.buttons.whose({ subrole: 'AXCloseButton' })[0].actions.byName('AXPress').perform(); return 'ok'; }
      const righe = [`FINESTRA ${f.position()} ${f.size()}`];
      for (const e of f.uiElements()) {
        const r = e.role(), n = r === 'AXButton' || r === 'AXCheckBox' ? e.title() || e.name() : r === 'AXScrollArea' ? '' : e.value();
        if (cosa === 'premi' && n === che && !e.enabled()) return 'spento ' + che;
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
