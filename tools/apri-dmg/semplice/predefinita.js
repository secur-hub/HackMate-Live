// predefinita.js [IDENTIFICATIVO]: quale app apre i .dmg; senza argomenti lo dice soltanto
ObjC.import('AppKit'); ObjC.import('CoreServices');
function run(a) {
  var t = 'com.apple.disk-image-udif', r = 0;
  if (a.length) r = $.LSSetDefaultRoleHandlerForContentType($(t), 0xFFFFFFFF, $(a[0]));
  var u = $.NSWorkspace.sharedWorkspace.URLForApplicationToOpenURL($.NSURL.fileURLWithPath($(ObjC.unwrap($.NSHomeDirectory()) + '/Downloads/dwagent.dmg')));
  return 'esito ' + r + ', apre: ' + (u.isNil() ? 'nessuna' : ObjC.unwrap(u.path));
}
