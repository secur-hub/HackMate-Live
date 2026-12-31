// HackMate (F41): che cosa risponde il dispositivo Metal (solo testo, per confrontare la UHD 620 vestita da 3E9B con la HD 530).
//   osascript -l JavaScript metal-caps.js
ObjC.import('Foundation');
ObjC.import('Metal');
function run() {
  var out = { push: function (r) { console.log(r); } };   // riga per riga: una texture rifiutata fa abortire il processo
  var tutti;
  try { ObjC.bindFunction('MTLCopyAllDevices', ['id', []]); tutti = $.MTLCopyAllDevices(); } catch (e) { return 'MTLCopyAllDevices: ' + e; }
  var n = tutti ? tutti.count : 0;
  out.push('dispositivi Metal: ' + n);
  var famiglie = [['Apple1', 1001], ['Apple7', 1007], ['Apple9', 1009], ['Mac1', 2001], ['Mac2', 2002], ['Common1', 3001], ['Common2', 3002], ['Common3', 3003], ['Metal3', 5001], ['Metal4', 5002]];
  var domande = ['name', 'familyName', 'featureProfile', 'architecture', 'isLowPower', 'isHeadless', 'isRemovable', 'hasUnifiedMemory',
    'isFramebufferReadSupported', 'supportsExtendedXR10Formats', 'readWriteTextureSupport', 'argumentBuffersSupport', 'areRasterOrderGroupsSupported',
    'supports32BitFloatFiltering', 'supportsBCTextureCompression', 'isDepth24Stencil8PixelFormatSupported', 'supportsRaytracing', 'supportsFunctionPointers',
    'supportsDynamicLibraries', 'supportsShaderBarycentricCoordinates', 'supportsPrimitiveMotionBlur', 'recommendedMaxWorkingSetSize', 'maxBufferLength',
    'maxTransferRate', 'locationNumber', 'peerCount', 'sparseTileSizeInBytes'];
  for (var i = 0; i < n; i++) {
    var d = tutti.objectAtIndex(i);
    for (var k = 0; k < domande.length; k++) {
      var q = domande[k];
      try {
        if (!d.respondsToSelector(q)) { out.push(q + ': (non risponde)'); continue; }
        var v = d[q];
        if (typeof v === 'function') v = d[q]();
        var t = (v && v.js !== undefined) ? v.js : (v && v.description ? ObjC.unwrap(v.description) : v);
        out.push(q + ': ' + t);
      } catch (e) { out.push(q + ': errore ' + e); }
    }
    var s = [];
    for (var f = 0; f < famiglie.length; f++) {
      try { s.push(famiglie[f][0] + '=' + (d.supportsFamily(famiglie[f][1]) ? 'sì' : 'no')); } catch (e) { s.push(famiglie[f][0] + '=?'); }
    }
    out.push('supportsFamily: ' + s.join(' '));
    try { out.push('classe: ' + ObjC.unwrap(d.className)); } catch (e) {}
    var fmt = [['BGR10A2Unorm', 94], ['RGB10A2Unorm', 90], ['RGBA16Float', 115], ['BGRA10_XR', 552], ['BGR10_XR', 554]];   // le XR per ultime: possono far abortire
    for (var f = 0; f < fmt.length; f++) {
      try {
        var desc = $.MTLTextureDescriptor.texture2DDescriptorWithPixelFormatWidthHeightMipmapped(fmt[f][1], 64, 64, false);
        desc.usage = 5; // lettura e destinazione
        var tex = d.newTextureWithDescriptor(desc);
        out.push('texture ' + fmt[f][0] + ': ' + (tex && !tex.isNil() ? 'creata' : 'nil'));
      } catch (e) { out.push('texture ' + fmt[f][0] + ': errore ' + e); }
    }
  }
  return 'fine';
}
