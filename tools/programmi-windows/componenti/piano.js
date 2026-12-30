// Legge catalogo.json per gli script della shell, che il JSON non lo sanno leggere.
// Sul Mac si avvia con  osascript -l JavaScript piano.js ...  (c'è in ogni macOS, senza installare niente);
// nelle prove su Linux con  node piano.js ...  Lo stesso file va bene per tutti e due.
//   piano.js CATALOGO piano ID_O_GRUPPO...   i componenti da mettere, dipendenze prima, con file, passi e segni
//   piano.js CATALOGO tutti                  tutti i componenti, con i segni (per elenco-componenti.sh)
// Righe con i campi separati dal carattere 0x1f; i valori di un elenco sono separati da 0x1e:
//   C id nome url_licenza            un componente, nell'ordine in cui si installa
//   F id nome url sha256 dimensione  un file da scaricare
//   S id percorso vero               un segno che il componente c'è (vero=1: il file non deve essere di Wine)
//   P id verbo chiave=valore ...     un passo dell'installazione
var US = String.fromCharCode(31), RS = String.fromCharCode(30);

function leggi(p) {
  if (typeof require !== 'undefined') return require('fs').readFileSync(p, 'utf8');
  ObjC.import('Foundation');
  var s = $.NSString.stringWithContentsOfFileEncodingError($(p).stringByStandardizingPath, $.NSUTF8StringEncoding, null);
  if (s.isNil()) throw new Error('non riesco a leggere ' + p);
  return s.js;
}

function pulito(v) { return String(v).split(US).join(' ').split(RS).join(' ').split('\n').join(' '); }

function valore(v) {
  if (v === null || v === undefined) return '';
  if (Array.isArray(v)) return v.map(pulito).join(RS);
  if (typeof v === 'object') return Object.keys(v).map(function (k) { return pulito(k) + '=' + pulito(v[k]); }).join(RS);
  return pulito(v);
}

function righe(cat, id) {
  var c = cat.componenti[id], r = [];
  r.push(['C', id, c.nome, c.licenza.url].map(pulito).join(US));
  c.file.forEach(function (f) { r.push(['F', id, f.nome, f.url, f.sha256, f.dimensione].map(pulito).join(US)); });
  (c.segni_installato || []).forEach(function (s) { r.push(['S', id, s.file, s.vero ? '1' : '0'].map(pulito).join(US)); });
  c.passi.forEach(function (p) {
    var campi = ['P', id, p.fai];
    Object.keys(p).forEach(function (k) { if (k !== 'fai') campi.push(pulito(k) + '=' + valore(p[k])); });
    r.push(campi.join(US));
  });
  return r;
}

function run(argv) {
  var cat = JSON.parse(leggi(argv[0])), modo = argv[1], fuori = [];
  if (modo === 'tutti') {
    Object.keys(cat.componenti).forEach(function (id) { fuori = fuori.concat(righe(cat, id)); });
    return fuori.join('\n');
  }
  if (modo !== 'piano') throw new Error('modo sconosciuto: ' + modo);
  var ordine = [], visti = {};
  function metti(id, catena) {
    if (cat.alias && cat.alias[id]) id = cat.alias[id];
    if (!cat.componenti[id]) throw new Error('componente sconosciuto: ' + id);
    if (visti[id] === 2) return;
    if (visti[id] === 1) throw new Error('dipendenze in cerchio: ' + catena.concat(id).join(' > '));
    visti[id] = 1;
    (cat.componenti[id].dipendenze || []).forEach(function (d) { metti(d, catena.concat(id)); });
    visti[id] = 2; ordine.push(id);
  }
  argv.slice(2).forEach(function (x) {
    if (cat.gruppi[x]) cat.gruppi[x].componenti.forEach(function (id) { metti(id, []); });
    else metti(x, []);
  });
  ordine.forEach(function (id) { fuori = fuori.concat(righe(cat, id)); });
  return fuori.join('\n');
}

if (typeof process !== 'undefined' && typeof require !== 'undefined' && typeof module !== 'undefined' && require.main === module) {
  try { process.stdout.write(run(process.argv.slice(2)) + '\n'); } catch (e) { process.stderr.write(e.message + '\n'); process.exit(1); }
}
