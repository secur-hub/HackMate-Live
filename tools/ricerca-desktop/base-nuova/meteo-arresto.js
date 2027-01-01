// HackMate (F45e): un rapporto d'arresto di Meteo o di WeatherIntents (.ips) in testo, per confrontarlo con quello del NUC8 BE.
//   osascript -l JavaScript meteo-arresto.js FILE.ips
// Come arresto.js, ma ogni cornice ha sempre il modulo e l'offset dentro il modulo (imageOffset), anche quando c'è il
// simbolo; le cornici senza modulo (codice tradotto da m27aot che dyld non conosce) hanno «senza immagine» e l'indirizzo.
// Poi la coda, la regione di memoria dell'indirizzo sbagliato e le ultime cornici degli altri fili con lo stesso nome di
// coda. Niente percorsi degli utenti (solo il nome dei moduli), niente UUID, niente numeri di serie.
ObjC.import('Foundation');
function run(argv) {
  var t = $.NSString.stringWithContentsOfFileEncodingError(argv[0], 4, null);
  if (!t || t.isNil()) return 'non letto: ' + argv[0];
  t = t.js;
  var i = t.indexOf('\n'), h = {}, b = {};
  try { h = JSON.parse(t.slice(0, i)); b = JSON.parse(t.slice(i + 1)); } catch (e) { return 'non è JSON: ' + e; }
  var out = [], imm = b.usedImages || [];
  var nome = function (k) { var u = imm[k]; if (!u) return 'senza immagine'; var s = u.name || (u.path || '').split('/').pop(); return s || ((u.size || 0) === 0 ? 'senza immagine' : '?'); };
  var cornice = function (f, n) {
    var m = nome(f.imageIndex), o = '+0x' + (f.imageOffset || 0).toString(16);
    var s = f.symbol ? f.symbol + (f.symbolLocation !== undefined ? ' + ' + f.symbolLocation : '') : '';
    return ('  ' + n).slice(-3) + '  ' + m + ' ' + o + (s ? '  ' + s : '');
  };
  out.push('processo ' + (b.procName || h.app_name) + ', versione ' + (h.app_version || '') + ' ' + (h.build_version || '') + ', sistema ' + (h.os_version || '') + ', architettura ' + (b.cpuType || ''));
  var x = b.exception || {};
  out.push('eccezione ' + (x.type || '') + ' ' + (x.signal || '') + ' ' + (x.subtype || '') + ' ' + (x.codes || ''));
  if (b.termination) out.push('chiusura ' + (b.termination.namespace || '') + ' ' + (b.termination.indicator || '') + ' ' + (b.termination.byProc || ''));
  if (b.vmRegionInfo) out.push('memoria ' + String(b.vmRegionInfo).split('\n').slice(0, 4).join(' | '));
  var a = b.asi || {};
  for (var k in a) out.push('asi ' + k + ': ' + [].concat(a[k]).join(' | ').slice(0, 600));
  var th = b.threads || [], ft = b.faultingThread || 0;
  out.push('fili ' + th.length + ', caduto ' + ft);
  if (th[ft]) {
    var T = th[ft];
    out.push('filo ' + ft + ' (caduto) ' + (T.name || '') + ' ' + (T.queue ? 'coda ' + T.queue : ''));
    var fr = T.frames || [];
    for (var j = 0; j < fr.length && j < 50; j++) out.push(cornice(fr[j], j));
    var r = T.threadState || {};
    var reg = [];
    ['rip', 'rax', 'rbx', 'rcx', 'rdx', 'rdi', 'rsi', 'r12', 'r13', 'r14', 'r15'].forEach(function (n) { if (r[n] && r[n].value !== undefined) reg.push(n + '=0x' + r[n].value.toString(16)); });
    if (reg.length) out.push('registri (i numeri oltre 2^53 sono arrotondati) ' + reg.join(' '));
  }
  if (b.lastExceptionBacktrace) {
    out.push('eccezione precedente (lastExceptionBacktrace)');
    var le = b.lastExceptionBacktrace;
    for (var j = 0; j < le.length && j < 30; j++) out.push(cornice(le[j], j));
  }
  // i moduli che compaiono nelle cornici del filo caduto, con la loro grandezza (per capire chi è «senza immagine»)
  var visti = {};
  ((th[ft] || {}).frames || []).forEach(function (f) { visti[f.imageIndex] = 1; });
  for (var q in visti) { var u = imm[q]; if (u) out.push('modulo ' + nome(q) + ' grandezza 0x' + (u.size || 0).toString(16) + ' ' + (u.arch || '') + ' ' + (u.source || '')); }
  return out.join('\n');
}
