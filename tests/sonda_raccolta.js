/* Sonda, da togliere: chiamare il sendEvent: di NSApplication da una sottoclasse senza tornare da capo.   osascript -l JavaScript sonda_raccolta.js super|copia */
ObjC.import('Cocoa');
const V = 'void *';
ObjC.bindFunction('sel_registerName', [V, ['char *']]);
ObjC.bindFunction('objc_getClass', [V, ['char *']]);
ObjC.bindFunction('class_getMethodImplementation', [V, [V, V]]);
ObjC.bindFunction('class_addMethod', ['bool', [V, V, V, 'char *']]);
ObjC.bindFunction('object_getClassName', ['char *', ['id']]);
function run(argv) {
  const copia = argv[0] === 'copia', nata = Date.now();
  let passo = () => {}, fondo = 0, massimo = 0, detto = 0, n = 0, eventi = 0, errori = 0, classi = '';
  ObjC.registerSubclass({ name: 'HMLApp', superclass: 'NSApplication', methods: { 'sendEvent:': { types: ['void', ['id']], implementation: function (e) {
    eventi++; fondo++; massimo = Math.max(massimo, fondo);
    try { if (copia) this.comeSempre(e); else ObjC.super(this).sendEvent(e); } catch (x) { if (!errori++) console.log('errore: ' + x); }
    fondo--;
  } } } });
  if (copia) console.log('aggiunto: ' + $.class_addMethod($.objc_getClass('HMLApp'), $.sel_registerName('comeSempre:'), $.class_getMethodImplementation($.objc_getClass('NSApplication'), $.sel_registerName('sendEvent:')), 'v@:@'));
  ObjC.registerSubclass({ name: 'HMLOrologio', superclass: 'NSObject', methods: { 'batti:': { types: ['void', ['id']], implementation: () => passo() } } });
  const app = $.HMLApp.sharedApplication;
  app.setActivationPolicy(0);
  const w = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer($.NSMakeRect(200, 200, 400, 200), 3, 2, false);
  const campo = $.NSTextField.alloc.initWithFrame($.NSMakeRect(20, 20, 200, 24));
  w.contentView.addSubview(campo);
  app.activateIgnoringOtherApps(true);
  w.makeKeyAndOrderFront(null);
  passo = () => {
    n++;
    let c = '?';
    try { c = String($.object_getClassName(app)); } catch (x) { c = 'no: ' + x; }
    if (!classi.includes(c)) { classi += ' ' + c; console.log(`${argv[0]} battito ${n}, classe ${c}`); }
    if (n === 25) w.makeFirstResponder(campo);
    app.postEventAtStart($.NSEvent.otherEventWithTypeLocationModifierFlagsTimestampWindowNumberContextSubtypeData1Data2(15, $.NSMakePoint(0, 0), 0, 0, 0, $(), 0, 0, 0), false);
    if (Date.now() - detto > 2000) { detto = Date.now(); console.log(`${argv[0]} secondo ${Math.round((detto - nata) / 1000)}: battiti ${n}, eventi ${eventi}, uno dentro l'altro ${massimo}, errori ${errori}`); }
  };
  const orologio = $.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(0.2, $.HMLOrologio.alloc.init, 'batti:', $(), true);
  $.NSRunLoop.currentRunLoop.addTimerForMode(orologio, $.NSRunLoopCommonModes);
  app.run;
}
