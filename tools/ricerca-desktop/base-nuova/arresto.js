// HackMate (F41): un rapporto d'arresto di macOS (.ips) riassunto in testo, per la console della prova.
//   osascript -l JavaScript arresto.js FILE.ips
// Scrive solo: processo, eccezione, il filo che è caduto con i nomi delle funzioni e dei moduli (niente indirizzi
// assoluti, niente percorsi degli utenti, niente numeri di serie), il testo che il processo ha lasciato (asi) e le
// ultime righe dell'eccezione precedente se c'è. Nessun file di Apple viene copiato.
ObjC.import('Foundation');
function run(argv) {
  var t = $.NSString.stringWithContentsOfFileEncodingError(argv[0], 4, null);
  if (!t || t.isNil()) return 'non letto: ' + argv[0];
  t = t.js;
  var i = t.indexOf('\n'), h = {}, b = {};
  try { h = JSON.parse(t.slice(0, i)); b = JSON.parse(t.slice(i + 1)); } catch (e) { return 'non è JSON: ' + e; }
  var out = [];
  var nome = function (k) { var u = (b.usedImages || [])[k]; return u ? (u.name || (u.path || '?').split('/').pop()) : '?'; };
  var cornice = function (f, n) {
    var s = f.symbol ? f.symbol + (f.symbolLocation !== undefined ? ' + ' + f.symbolLocation : '') : '??? (+0x' + (f.imageOffset || 0).toString(16) + ')';
    return ('  ' + n).slice(-3) + '  ' + nome(f.imageIndex) + '  ' + s + (f.sourceFile ? ' (' + f.sourceFile + ':' + f.sourceLine + ')' : '');
  };
  out.push('processo ' + (b.procName || h.app_name) + ', versione ' + (h.app_version || '') + ' ' + (h.build_version || '') + ', sistema ' + (h.os_version || ''));
  var x = b.exception || {};
  out.push('eccezione ' + (x.type || '') + ' ' + (x.signal || '') + ' ' + (x.subtype || '') + ' ' + (x.codes || ''));
  if (b.termination) out.push('chiusura ' + (b.termination.namespace || '') + ' ' + (b.termination.indicator || '') + ' ' + (b.termination.byProc || ''));
  if (b.vmRegionInfo) out.push('memoria ' + String(b.vmRegionInfo).split('\n').slice(0, 4).join(' | '));
  var a = b.asi || {};
  for (var k in a) out.push('asi ' + k + ': ' + [].concat(a[k]).join(' | ').slice(0, 600));
  var th = b.threads || [], ft = b.faultingThread || 0;
  for (var n = 0; n < th.length; n++) {
    if (n !== ft && !(n === 0 && ft !== 0)) continue;
    var T = th[n];
    out.push('filo ' + n + (n === ft ? ' (caduto)' : '') + ' ' + (T.name || '') + ' ' + (T.queue ? 'coda ' + T.queue : ''));
    var fr = T.frames || [];
    for (var j = 0; j < fr.length && j < 60; j++) out.push(cornice(fr[j], j));
  }
  if (b.lastExceptionBacktrace) {
    out.push('eccezione precedente (lastExceptionBacktrace)');
    var le = b.lastExceptionBacktrace;
    for (var j = 0; j < le.length && j < 40; j++) out.push(cornice(le[j], j));
  }
  return out.join('\n');
}
