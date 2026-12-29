/* Sonda, da togliere: i metodi dati a ObjC.registerSubclass restano vivi quando JavaScript libera la memoria?   osascript -l JavaScript sonda_raccolta.js libera|tenuta */
ObjC.import('Cocoa');
const TENUTI = [];
function run(argv) {
  const nata = Date.now();
  let passo = () => {}, evento = (e, manda) => manda();
  const tieni = (o) => { if (argv[0] === 'tenuta') TENUTI.push(o, ...Object.values(o.methods), ...Object.values(o.methods).map((m) => m.implementation)); return o; };
  ObjC.registerSubclass(tieni({ name: 'HMLApp', superclass: 'NSApplication', methods: { 'sendEvent:': { types: ['void', ['id']], implementation: function (e) { evento(e, () => ObjC.super(this).sendEvent(e)); } } } }));
  ObjC.registerSubclass(tieni({ name: 'HMLOrologio', superclass: 'NSObject', methods: { 'batti:': { types: ['void', ['id']], implementation: () => passo() } } }));
  const app = $.HMLApp.sharedApplication;
  let n = 0, eventi = 0, detto = 0;
  evento = (e, manda) => { eventi++; manda(); };
  passo = () => {
    n++;
    const mucchio = [];
    for (let i = 0; i < 20000; i++) mucchio.push({ i, s: 'x' + i });
    for (let i = 0; i < 50; i++) $.NSString.stringWithString($('y' + i)).js;
    app.postEventAtStart($.NSEvent.otherEventWithTypeLocationModifierFlagsTimestampWindowNumberContextSubtypeData1Data2(15, $.NSMakePoint(0, 0), 0, 0, 0, $(), 0, 0, 0), false);
    if (Date.now() - detto > 2000) { detto = Date.now(); console.log(`${argv[0]} secondo ${Math.round((detto - nata) / 1000)}: battiti ${n}, eventi ${eventi}`); }
  };
  const orologio = $.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(0.02, $.HMLOrologio.alloc.init, 'batti:', $(), true);
  $.NSRunLoop.currentRunLoop.addTimerForMode(orologio, $.NSRunLoopCommonModes);
  app.run;
}
