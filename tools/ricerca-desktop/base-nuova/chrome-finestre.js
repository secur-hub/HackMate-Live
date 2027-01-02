// HackMate (F45h): le finestre di Google Chrome sullo schermo, senza titoli (CGWindowList: proprietario, livello, misura).
//   osascript -l JavaScript chrome-finestre.js
// Scrive «visibili N (...)»: N sono le finestre di livello 0 sullo schermo larghe almeno 200x150 punti.
ObjC.import('Foundation');
ObjC.import('CoreGraphics');
function run() {
  var prendi = function (o) { return ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(o, 0))) || []; };
  var su = prendi($.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements), tutte = prendi(0);
  var n = 0, d = [], t = 0;
  for (var i = 0; i < su.length; i++) {
    var w = su[i], r = w.kCGWindowBounds || {};
    if ((w.kCGWindowOwnerName || '') !== 'Google Chrome') continue;
    var l = w.kCGWindowLayer || 0;
    if (l === 0 && r.Width >= 200 && r.Height >= 150) n++;
    d.push('livello ' + l + ' ' + Math.round(r.Width) + 'x' + Math.round(r.Height) + ' alfa ' + w.kCGWindowAlpha);
  }
  for (var j = 0; j < tutte.length; j++) if ((tutte[j].kCGWindowOwnerName || '') === 'Google Chrome') t++;
  return 'visibili ' + n + ' (sullo schermo: ' + (d.length ? d.join(', ') : 'nessuna') + '; di Chrome in tutto ' + t + ')';
}
