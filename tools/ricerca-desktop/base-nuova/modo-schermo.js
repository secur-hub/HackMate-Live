// HackMate (F41e): cambia il modo dello schermo principale avanti e indietro (CGDisplaySetDisplayMode), N volte.
//   osascript -l JavaScript modo-schermo.js N
// Scrive solo testo: i modi trovati e ogni cambio. Si lancia come l'utente della scrivania.
ObjC.import('Foundation');
ObjC.import('CoreGraphics');
function run(argv) {
  var giri = parseInt(argv[0] || '10', 10);
  ObjC.bindFunction('CGMainDisplayID', ['unsigned int', []]);
  ObjC.bindFunction('CGDisplayCopyAllDisplayModes', ['id', ['unsigned int', 'id']]);
  ObjC.bindFunction('CGDisplayCopyDisplayMode', ['id', ['unsigned int']]);
  ObjC.bindFunction('CGDisplaySetDisplayMode', ['int', ['unsigned int', 'id', 'id']]);
  ObjC.bindFunction('CGDisplayModeGetWidth', ['unsigned long', ['id']]);
  ObjC.bindFunction('CGDisplayModeGetHeight', ['unsigned long', ['id']]);
  ObjC.bindFunction('CGDisplayModeGetRefreshRate', ['double', ['id']]);
  var d = $.CGMainDisplayID();
  var ora = $.CGDisplayCopyDisplayMode(d);
  var tutti = $.CGDisplayCopyAllDisplayModes(d, $());
  var n = tutti ? tutti.count : 0;
  var w0 = $.CGDisplayModeGetWidth(ora), h0 = $.CGDisplayModeGetHeight(ora);
  console.log('modo attuale ' + w0 + 'x' + h0 + ', modi ' + n);
  var altro = null;
  for (var i = 0; i < n; i++) {
    var m = tutti.objectAtIndex(i);
    var w = $.CGDisplayModeGetWidth(m), h = $.CGDisplayModeGetHeight(m);
    if (i < 12) console.log('  modo ' + w + 'x' + h + ' a ' + $.CGDisplayModeGetRefreshRate(m));
    if (!altro && (w !== w0 || h !== h0) && w >= 1024) altro = m;
  }
  if (!altro) return 'nessun altro modo';
  for (var g = 0; g < giri; g++) {
    var r1 = $.CGDisplaySetDisplayMode(d, altro, $());
    delay(6);
    var r2 = $.CGDisplaySetDisplayMode(d, ora, $());
    delay(6);
    console.log('giro ' + (g + 1) + ': cambio ' + r1 + ', ritorno ' + r2);
  }
  return 'fine';
}
