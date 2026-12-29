// Solo prove, su un Mac di GitHub: quali eventi arrivano al giro scritto a mano di finestra.js, e il pulsante cambia stato?
//   osascript -l JavaScript sonda_eventi.js MASCHERA(any|esatta|32) CLASSE(nostra|normale) SECONDI
ObjC.import('Cocoa');
function run([quale, classe, secondi]) {
  const TUTTI = quale === 'any' ? $.NSEventMaskAny : quale === 'esatta' ? Number.MAX_SAFE_INTEGER : 0xffffffff;
  const dici = (t) => $.NSFileHandle.fileHandleWithStandardError.writeData($(`SONDA ${quale}/${classe} ${t}\n`).dataUsingEncoding(4));
  let C = $.NSButton;
  if (classe === 'nostra') {
    try {
      ObjC.registerSubclass({ name: 'HMLPulsante', superclass: 'NSButton', methods: { 'acceptsFirstMouse:': { types: ['bool', ['id']], implementation: () => { dici('chiesto acceptsFirstMouse'); return true; } } } });
      C = $.HMLPulsante;
    } catch (e) { dici('registerSubclass: ' + e); }
  }
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy(0);
  const w = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer($.NSMakeRect(200, 200, 400, 200), 1 | 2 | 4 | 8, 2, false);
  w.releasedWhenClosed = false; w.title = $('HackMate sonda');
  const b = C.alloc.initWithFrame($.NSMakeRect(20, 20, 150, 32));
  b.setButtonType(1); b.bezelStyle = 1; b.title = $('Connect');
  w.contentView.addSubview(b);
  app.finishLaunching; w.makeKeyAndOrderFront(null); app.activateIgnoringOtherApps(true);
  dici(`maschera ${typeof TUTTI} ${String(TUTTI)}; class ${ObjC.unwrap(b.className)}`);
  const fine = Date.now() + 1000 * Number(secondi), conta = {};
  let prima = 0;
  while (Date.now() < fine) {
    for (let e = app.nextEventMatchingMaskUntilDateInModeDequeue(TUTTI, $.NSDate.dateWithTimeIntervalSinceNow(0.2), $.NSDefaultRunLoopMode, true); !e.isNil();
      e = app.nextEventMatchingMaskUntilDateInModeDequeue(TUTTI, $.NSDate.distantPast, $.NSDefaultRunLoopMode, true)) {
      const t = Number(e.type);
      conta[t] = (conta[t] || 0) + 1;
      app.sendEvent(e);
      if (t === 1 || t === 2 || t === 10) dici(`evento ${t}, finestra ${Number(e.windowNumber) === Number(w.windowNumber) ? 'nostra' : e.windowNumber}, attiva ${app.isActive}, key ${w.isKeyWindow}, stato dopo ${b.state}`);
    }
    if (Number(b.state) !== prima) { prima = Number(b.state); dici('STATO ' + prima); }
  }
  dici('eventi ' + JSON.stringify(conta));
}
