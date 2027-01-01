// HackMate (F45a): il colore dello schermo principale, un passo per volta, per vedere se WindowServer cade nel filtro colore.
//   osascript -l JavaScript colore.js PASSO [ARGOMENTO]
// Passi: stato, modi, smart 1|0 e classico 1|0 (Accessibilità -> Inverti colori), trenta (un modo a 30 bit della stessa risoluzione, se c'è), profilo FILE.icc, profilo-via,
// gamma, gamma-via, grigio 1|0, inverti 1|0, nightshift 1|0, filtro N|0 (filtri colore di Accessibilità), contrasto 1|0,
// vibranza SECONDI (una finestra con vibrancy e filtri colore di Core Animation sui livelli).
// Scrive solo testo. Si lancia come l'utente della scrivania.
ObjC.import('Foundation');
ObjC.import('CoreGraphics');
ObjC.import('ApplicationServices');

function prova(nome, f) {
  try { return f(); } catch (e) { console.log(nome + ': errore ' + e); return undefined; }
}
function lega(nome, tipi) {
  try { ObjC.bindFunction(nome, tipi); return typeof $[nome] === 'function'; } catch (e) { console.log(nome + ': non legata (' + e + ')'); return false; }
}
function carica(percorso) {
  var b = $.NSBundle.bundleWithPath(percorso);
  var ok = b && !b.isNil() && b.load;
  if (!ok) console.log('non caricato: ' + percorso);
  return ok;
}

lega('CGMainDisplayID', ['unsigned int', []]);
lega('CGDisplayCopyColorSpace', ['id', ['unsigned int']]);
lega('CGColorSpaceCopyName', ['id', ['id']]);
lega('CGColorSpaceCopyICCData', ['id', ['id']]);
lega('CGDisplayCreateUUIDFromDisplayID', ['id', ['unsigned int']]);
lega('CGDisplayCopyAllDisplayModes', ['id', ['unsigned int', 'id']]);
lega('CGDisplayCopyDisplayMode', ['id', ['unsigned int']]);
lega('CGDisplaySetDisplayMode', ['int', ['unsigned int', 'id', 'id']]);
lega('CGDisplayModeGetWidth', ['unsigned long', ['id']]);
lega('CGDisplayModeGetHeight', ['unsigned long', ['id']]);
lega('CGDisplayModeGetPixelWidth', ['unsigned long', ['id']]);
lega('CGDisplayModeGetRefreshRate', ['double', ['id']]);
lega('CGDisplayModeGetIOFlags', ['unsigned int', ['id']]);
lega('CGDisplayModeCopyPixelEncoding', ['id', ['id']]);
lega('CGDisplayModeGetIODisplayModeID', ['int', ['id']]);
lega('CGSetDisplayTransferByFormula', ['int', ['unsigned int', 'float', 'float', 'float', 'float', 'float', 'float', 'float', 'float', 'float']]);
lega('CGDisplayRestoreColorSyncSettings', ['void', []]);
lega('CGDisplayGammaTableCapacity', ['unsigned int', ['unsigned int']]);
lega('ColorSyncDeviceSetCustomProfiles', ['bool', ['id', 'id', 'id']]);
lega('ColorSyncDeviceCopyDeviceInfo', ['id', ['id', 'id']]);

var d = $.CGMainDisplayID();

function nomeSpazio() {
  return prova('spazio colore', function () {
    var cs = $.CGDisplayCopyColorSpace(d);
    var n = $.CGColorSpaceCopyName(cs);
    var icc = $.CGColorSpaceCopyICCData(cs);
    return (n && !n.isNil() ? ObjC.unwrap(n) : '(senza nome)') + ', ICC ' + (icc && !icc.isNil() ? icc.length + ' byte' : 'nessuno');
  });
}

function profiloAttuale() {
  return prova('profili del dispositivo', function () {
    var u = $.CGDisplayCreateUUIDFromDisplayID(d);
    var info = $.ColorSyncDeviceCopyDeviceInfo($('mntr'), u);
    if (!info || info.isNil()) return 'nessuna informazione';
    var c = info.objectForKey($('CustomProfiles'));
    var f = info.objectForKey($('FactoryProfiles'));
    var id = idPredefinito();
    function url(x) {
      if (!x || x.isNil()) return '-';
      var v = x.objectForKey($(id));
      if (!v || v.isNil()) return '(vuoto)';
      var s = ObjC.unwrap(v.isKindOfClass($.NSURL) ? v.path : v.description);
      return s.replace(/.*\//, '');
    }
    var ff = f && !f.isNil() ? f.objectForKey($(id)) : null;
    var fab = ff && !ff.isNil() ? ff.objectForKey($('DeviceProfileURL')) : null;
    return 'personalizzato ' + url(c) + ', di fabbrica ' + (fab && !fab.isNil() ? ObjC.unwrap(fab.path).replace(/.*\//, '') : '-');
  });
}

function idPredefinito() {
  var r = prova('id predefinito', function () {
    var info = $.ColorSyncDeviceCopyDeviceInfo($('mntr'), $.CGDisplayCreateUUIDFromDisplayID(d));
    var f = info.objectForKey($('FactoryProfiles'));
    var i = f.objectForKey($('DeviceDefaultProfileID'));
    return i && !i.isNil() ? ObjC.unwrap(i.description) : undefined;
  });
  return r || '1';
}

function modi(stampa) {
  var opz = $.NSDictionary.dictionaryWithObjectForKey($.NSNumber.numberWithBool(true), $('kCGDisplayShowDuplicateLowResolutionModes'));
  var tutti = $.CGDisplayCopyAllDisplayModes(d, opz);
  var ora = $.CGDisplayCopyDisplayMode(d);
  var out = [];
  var n = tutti ? tutti.count : 0;
  for (var i = 0; i < n; i++) {
    var m = tutti.objectAtIndex(i);
    var enc = prova('codifica', function () { var e = $.CGDisplayModeCopyPixelEncoding(m); return e && !e.isNil() ? ObjC.unwrap(e) : '?'; });
    out.push({ m: m, w: $.CGDisplayModeGetWidth(m), h: $.CGDisplayModeGetHeight(m), pw: $.CGDisplayModeGetPixelWidth(m),
      hz: $.CGDisplayModeGetRefreshRate(m), fl: $.CGDisplayModeGetIOFlags(m), id: $.CGDisplayModeGetIODisplayModeID(m), enc: enc });
  }
  var o = { w: $.CGDisplayModeGetWidth(ora), h: $.CGDisplayModeGetHeight(ora), id: $.CGDisplayModeGetIODisplayModeID(ora),
    enc: prova('codifica', function () { return ObjC.unwrap($.CGDisplayModeCopyPixelEncoding(ora)); }) };
  if (stampa) {
    console.log('modo attuale ' + o.w + 'x' + o.h + ' id ' + o.id + ' codifica ' + o.enc + '; modi ' + n);
    var viste = {};
    out.forEach(function (x) {
      var k = x.w + 'x' + x.h + ' ' + x.enc;
      viste[k] = (viste[k] || 0) + 1;
      if (viste[k] === 1) console.log('  modo ' + x.w + 'x' + x.h + ' (pixel ' + x.pw + ') a ' + x.hz.toFixed(2) + ' id ' + x.id + ' flag 0x' + x.fl.toString(16) + ' ' + x.enc);
    });
    var conta = {};
    out.forEach(function (x) { conta[x.enc] = (conta[x.enc] || 0) + 1; });
    console.log('codifiche: ' + JSON.stringify(conta));
  }
  return { tutti: out, ora: o, oraModo: ora };
}

function stato() {
  console.log('schermo ' + d + ': spazio colore ' + nomeSpazio());
  console.log('profili: ' + profiloAttuale());
  console.log('tabella gamma: ' + prova('gamma', function () { return $.CGDisplayGammaTableCapacity(d) + ' voci'; }));
  if (lega('CGDisplayUsesForceToGray', ['bool', []])) console.log('scala di grigi (CG): ' + $.CGDisplayUsesForceToGray());
  if (lega('CGDisplayUsesInvertedPolarity', ['bool', []])) console.log('colori invertiti (CG): ' + $.CGDisplayUsesInvertedPolarity());
}

function nightshift(acceso) {
  if (!carica('/System/Library/PrivateFrameworks/CoreBrightness.framework')) return;
  var K = $.NSClassFromString($('CBBlueLightClient'));
  if (!K || K.isNil()) { console.log('CBBlueLightClient non trovato'); return; }
  var c = K.alloc.init;
  if (!c || c.isNil()) { console.log('CBBlueLightClient non creato'); return; }
  console.log('Night Shift supportato: ' + prova('supportato', function () { return K.supportsBlueLightReduction; }));
  prova('forza', function () { return c.setStrengthCommit(1.0, true); });
  var r = prova('acceso', function () { return c.setEnabled(acceso); });
  console.log('Night Shift ' + (acceso ? 'acceso' : 'spento') + ': ' + r);
}

function filtro(tipo) {
  carica('/System/Library/Frameworks/MediaAccessibility.framework');
  var a = lega('MADisplayFilterPrefSetCategoryEnabled', ['void', ['int', 'bool']]);
  var b = lega('MADisplayFilterPrefSetType', ['void', ['int', 'int']]);
  var g = lega('MADisplayFilterPrefGetType', ['int', ['int']]);
  var e = lega('MADisplayFilterPrefGetCategoryEnabled', ['bool', ['int']]);
  if (a && b) {
    // categoria 1 = colore (i filtri dei colori di Accessibilità); tipo 1 scala di grigi, 2/4/8 daltonismi, 16 tinta
    if (tipo) { $.MADisplayFilterPrefSetType(1, tipo); $.MADisplayFilterPrefSetCategoryEnabled(1, true); }
    else $.MADisplayFilterPrefSetCategoryEnabled(1, false);
    console.log('filtro colore di Accessibilità: tipo ' + (g ? $.MADisplayFilterPrefGetType(1) : '?') + ', acceso ' + (e ? $.MADisplayFilterPrefGetCategoryEnabled(1) : '?'));
  } else console.log('filtro colore di Accessibilità: funzioni non trovate');
}

function contrasto(acceso) {
  var fatto = false;
  if (carica('/System/Library/PrivateFrameworks/UniversalAccess.framework')) {
    if (lega('UAIncreaseContrastSetEnabled', ['void', ['bool']])) { $.UAIncreaseContrastSetEnabled(acceso); fatto = true; }
    if (lega('UAIncreaseContrastIsEnabled', ['bool', []])) console.log('aumenta contrasto: ' + $.UAIncreaseContrastIsEnabled());
  }
  if (!fatto) {
    carica('/System/Library/PrivateFrameworks/AccessibilitySupport.framework') || carica('/System/Library/PrivateFrameworks/libAccessibility.framework');
    if (lega('_AXSSetIncreaseContrastEnabled', ['void', ['bool']])) { $._AXSSetIncreaseContrastEnabled(acceso); fatto = true; }
  }
  console.log('aumenta contrasto ' + (acceso ? 'acceso' : 'spento') + ': ' + (fatto ? 'chiesto' : 'nessuna funzione trovata'));
}

function inverti_ua(acceso, classico) {
  // Accessibilità -> Inverti colori: «classico» (tutto invertito) o «smart» (immagini e video esclusi, cioè con il filtro
  // colorInvertDisplayAware sui loro livelli). La preferenza classicInvert sceglie tra i due.
  var d1 = $.NSUserDefaults.alloc.initWithSuiteName($('com.apple.universalaccess'));
  prova('classicInvert', function () { d1.setBoolForKey(classico, $('classicInvert')); d1.synchronize; });
  var fatto = false;
  if (carica('/System/Library/PrivateFrameworks/UniversalAccess.framework')) {
    if (lega('UAWhiteOnBlackSetEnabled', ['void', ['bool']])) { $.UAWhiteOnBlackSetEnabled(acceso); fatto = true; }
    delay(3);
    if (lega('UAWhiteOnBlackIsEnabled', ['bool', []])) console.log('Inverti colori (Accessibilità): ' + $.UAWhiteOnBlackIsEnabled());
  }
  console.log('inverti colori ' + (classico ? 'classico' : 'smart') + ' ' + (acceso ? 'acceso' : 'spento') + ': ' + (fatto ? 'chiesto' : 'funzione non trovata') +
    ', classicInvert letto ' + prova('lettura', function () { return d1.boolForKey($('classicInvert')); }));
  stato();
}

function vibranza(secondi) {
  ObjC.import('Cocoa');
  ObjC.import('QuartzCore');
  var app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyRegular);
  var w = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer($.NSMakeRect(80, 80, 720, 480), 15, $.NSBackingStoreBuffered, false);
  w.title = 'HMLBN vibranza';
  var v = $.NSVisualEffectView.alloc.initWithFrame($.NSMakeRect(0, 0, 720, 480));
  v.material = 7; v.blendingMode = 0; v.state = 1;  // HUD, dietro la finestra, sempre attiva
  w.contentView = v;
  var tipi = ['colorInvertDisplayAware', 'colorMatrix', 'vibrantColorMatrix', 'colorSaturate', 'colorMonochrome', 'colorInvert', 'colorHueRotate', 'gaussianBlur', 'vibrantDark', 'vibrantLight'];
  var fatti = [];
  tipi.forEach(function (t, i) {
    var s = $.NSView.alloc.initWithFrame($.NSMakeRect(20 + (i % 3) * 230, 20 + Math.floor(i / 3) * 150, 210, 130));
    s.wantsLayer = true;
    prova('colore ' + t, function () { s.layer.backgroundColor = $.NSColor.colorWithSRGBRedGreenBlueAlpha(0.9, 0.3 + 0.05 * i, 0.2, 0.8).CGColor; });
    var f = prova('filtro ' + t, function () { return $.CAFilter.filterWithType($(t)); });
    if (f && !f.isNil()) {
      prova('livello ' + t, function () { s.layer.filters = $.NSArray.arrayWithObject(f); });
      prova('sfondo ' + t, function () { s.layer.backgroundFilters = $.NSArray.arrayWithObject(f); });
      fatti.push(t);
    }
    v.addSubview(s);
  });
  w.makeKeyAndOrderFront($());
  app.activateIgnoringOtherApps(true);
  console.log('finestra con vibrancy aperta, filtri sui livelli: ' + fatti.join(' '));
  var fine = Date.now() + secondi * 1000, campionato = false;
  while (Date.now() < fine) {
    $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.5));
    if (!campionato && Date.now() > fine - secondi * 1000 + 4000) { campionato = true; campiona(w); }
    w.setFrameDisplay($.NSMakeRect(80 + Math.random() * 40, 80, 720, 480), true);
  }
  w.close;
}

// F45d: la finestra come la compone WindowServer (screencapture della sola finestra, in /tmp, cancellata subito): tre punti
// in numeri, solo testo. Il riquadro con colorInvertDisplayAware (in basso a sinistra) deve avere il colore del suo livello
// come il vicino con colorMatrix, non quello dello sfondo: vuol dire che il livello con il filtro si disegna.
function campiona(w) {
  prova('campione', function () {
    var f = '/tmp/hml-campione-' + $.NSProcessInfo.processInfo.processIdentifier + '.png';
    var sa = Application.currentApplication(); sa.includeStandardAdditions = true;
    sa.doShellScript('/usr/sbin/screencapture -x -o -l' + w.windowNumber + ' ' + f + ' 2>&1 || true');
    var r = $.NSBitmapImageRep.imageRepWithContentsOfFile($(f));
    $.NSFileManager.defaultManager.removeItemAtPathError($(f), $());
    if (!r || r.isNil()) { console.log('campione: nessuna immagine della finestra (permesso di registrare lo schermo?)'); return; }
    var W = r.pixelsWide, H = r.pixelsHigh, k = W / 720;
    function punto(nome, x, y) {
      var c = r.colorAtXY(Math.round(x * k), Math.round(H - y * k));
      if (!c || c.isNil()) return nome + ' ?';
      c = c.colorUsingColorSpace($.NSColorSpace.sRGBColorSpace);
      return nome + ' ' + [c.redComponent, c.greenComponent, c.blueComponent].map(function (v) { return Math.round(v * 255); }).join(',');
    }
    console.log('campione ' + W + 'x' + H + ': ' + punto('colorInvertDisplayAware', 125, 85) + '; ' + punto('colorMatrix', 355, 85) + '; ' + punto('sfondo', 240, 85) + '; ' + punto('sfondo-alto', 360, 470));
  });
}

function run(argv) {
  var passo = argv[0] || 'stato', arg = argv[1];
  switch (passo) {
  case 'stato': stato(); break;
  case 'modi': modi(true); break;
  case 'trenta': {
    var x = modi(false);
    var trenta = x.tutti.filter(function (m) { return m.w === x.ora.w && m.h === x.ora.h && /R{10}G{10}B{10}/.test(m.enc); });
    console.log('modi a 30 bit della stessa risoluzione: ' + trenta.length + ' (modo attuale ' + x.ora.enc + ')');
    var altri = x.tutti.filter(function (m) { return /R{10}G{10}B{10}/.test(m.enc); });
    console.log('modi a 30 bit in tutto: ' + altri.length);
    var scelto = trenta[0] || altri[0];
    if (scelto) {
      var r = $.CGDisplaySetDisplayMode(d, scelto.m, $());
      delay(5);
      var y = modi(false);
      console.log('scelto ' + scelto.w + 'x' + scelto.h + ' ' + scelto.enc + ': risultato ' + r + ', ora ' + y.ora.w + 'x' + y.ora.h + ' ' + y.ora.enc);
    }
    break;
  }
  case 'profilo': case 'profilo-via': {
    var u = $.CGDisplayCreateUUIDFromDisplayID(d);
    var val = passo === 'profilo' ? $.NSURL.fileURLWithPath($(arg)) : $.NSNull.null;
    var dic = $.NSMutableDictionary.dictionary;
    dic.setObjectForKey(val, $(idPredefinito()));                      // la voce del profilo predefinito (di solito «1»)
    dic.setObjectForKey($('kCFPreferencesCurrentUser'), $('ProfileUserScope'));
    var ok = $.ColorSyncDeviceSetCustomProfiles($('mntr'), u, dic);
    delay(4);
    console.log('profilo ' + (passo === 'profilo' ? arg.replace(/.*\//, '') : 'tolto') + ': ' + ok + '; ora ' + nomeSpazio() + '; ' + profiloAttuale());
    break;
  }
  case 'gamma': {
    var r = $.CGSetDisplayTransferByFormula(d, 0.0, 1.0, 1.8, 0.0, 0.92, 2.4, 0.04, 1.0, 2.0);
    console.log('gamma per canale (1.8 / 2.4 / 2.0, minimo del blu 0.04): ' + r);
    break;
  }
  case 'gamma-via': $.CGDisplayRestoreColorSyncSettings(); console.log('gamma di ColorSync rimessa'); break;
  case 'grigio':
    if (lega('CGDisplayForceToGray', ['void', ['bool']])) { $.CGDisplayForceToGray(arg === '1'); delay(2); stato(); }
    break;
  case 'inverti':
    if (lega('CGDisplaySetInvertedPolarity', ['void', ['bool']])) { $.CGDisplaySetInvertedPolarity(arg === '1'); delay(2); stato(); }
    break;
  case 'nightshift': nightshift(arg === '1'); break;
  case 'smart': inverti_ua(arg === '1', false); break;
  case 'classico': inverti_ua(arg === '1', true); break;
  case 'filtro': filtro(parseInt(arg || '0', 10)); break;
  case 'contrasto': contrasto(arg === '1'); break;
  case 'vibranza': vibranza(parseInt(arg || '20', 10)); break;
  default: return 'passo sconosciuto ' + passo;
  }
  return 'fine ' + passo;
}
