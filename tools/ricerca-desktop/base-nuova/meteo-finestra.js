// HackMate (F45e): dove sta la finestra di Meteo sullo schermo (nel simulatore l'immagine dello schermo di QEMU è nera, quindi i
// clic nella barra laterale si fanno da qui). Scrive «schermo L A finestra X Y L A» in punti, o «nessuna finestra».
//   osascript -l JavaScript meteo-finestra.js
ObjC.import('Foundation');
ObjC.import('AppKit');
ObjC.import('CoreGraphics');
function run() {
  var s = $.NSScreen.mainScreen.frame;
  var out = 'schermo ' + Math.round(s.size.width) + ' ' + Math.round(s.size.height);
  var l = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements, 0))) || [];
  var b = null, area = 0;
  for (var i = 0; i < l.length; i++) {
    var w = l[i], n = w.kCGWindowOwnerName || '', r = w.kCGWindowBounds || {};
    if ((n === 'Meteo' || n === 'Weather') && (w.kCGWindowLayer || 0) === 0 && r.Width * r.Height > area) { area = r.Width * r.Height; b = r; }
  }
  return out + (b ? ' finestra ' + Math.round(b.X) + ' ' + Math.round(b.Y) + ' ' + Math.round(b.Width) + ' ' + Math.round(b.Height) : ' nessuna finestra');
}
