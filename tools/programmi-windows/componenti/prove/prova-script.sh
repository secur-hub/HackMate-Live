#!/bin/bash
# Prove di installa-componente.sh ed elenco-componenti.sh con un Wine finto e un catalogo finto: niente di Microsoft,
# niente rete (gli indirizzi sono file://). Vanno su Linux (con node) e su macOS (con osascript).
# Le prove dei pacchetti .cab e .zip vogliono bsdtar e gcab: se mancano si saltano e lo si dice.
#   prova-script.sh
set -u
Q=$(cd "$(dirname "$0")" && pwd); K=$(dirname "$Q")
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
F="$T/file"; A="$T/ambienti/Programmi"; mkdir -p "$F" "$A/drive_c/windows/system32" "$A/drive_c/windows/syswow64" "$T/ambienti/Registri"
export PW_WINE="$Q/finto/wine" PW_CACHE="$T/cache" PW_CATALOGO="$T/catalogo.json"
buoni=0; cattivi=0
ok() { echo "ok   $1"; buoni=$((buoni + 1)); }
no() { echo "NO   $1"; cattivi=$((cattivi + 1)); }
sha() { if command -v shasum > /dev/null; then shasum -a 256 "$1" | cut -d' ' -f1; else sha256sum "$1" | cut -d' ' -f1; fi; }
dim() { wc -c < "$1" | tr -d ' '; }
esegui() { # codice-atteso descrizione argomenti...
  local att=$1 d=$2; shift 2
  "$K/installa-componente.sh" "$@" > "$T/uscita" 2>&1; local c=$?
  if [ $c = "$att" ]; then ok "$d (uscita $c)"; else no "$d: uscita $c invece di $att"; sed 's/^/     /' "$T/uscita"; fi
}
c_e() { grep -q "$1" "$T/uscita" && ok "$2" || { no "$2"; sed 's/^/     /' "$T/uscita"; }; }

# un file di Wine finto, come quelli che Wine mette in system32
printf 'MZ\220\0\3\0\0\0\4\0\0\0\377\377\0\0\270\0\0\0\0\0\0\0@\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\200\0\0\0Wine placeholder DLL\0' > "$A/drive_c/windows/syswow64/prova1.dll"
printf '[Software\\\\Wine]\n"Version"="win11"\n' > "$A/user.reg"
touch "$A/mono-finto"

printf '#FINTO\ncrea windows/syswow64/prova1.dll\ncrea windows/system32/prova1.dll\nesci 194\n' > "$F/inst-ok.exe"
printf '#FINTO\nesci 7\n' > "$F/inst-male.exe"
printf '#FINTO\ncrea windows/base.ok\n' > "$F/base.exe"
printf '#FINTO\ncrea windows/Microsoft.NET/Framework/v4.0.30319/clr.dll\n' > "$F/net.exe"
printf '#FINTO\ncrea windows/altro.dll\n' > "$F/altro.exe"
S_inst_ok=$(sha "$F/inst-ok.exe"); D_inst_ok=$(dim "$F/inst-ok.exe"); S_inst_male=$(sha "$F/inst-male.exe"); D_inst_male=$(dim "$F/inst-male.exe")
S_base=$(sha "$F/base.exe"); D_base=$(dim "$F/base.exe"); S_net=$(sha "$F/net.exe"); D_net=$(dim "$F/net.exe"); S_altro=$(sha "$F/altro.exe"); D_altro=$(dim "$F/altro.exe")
CAB=0
if command -v bsdtar > /dev/null && command -v gcab > /dev/null; then
  CAB=1; mkdir -p "$T/c/i" "$T/c/o" "$T/c/t"
  echo "dll vera di prova" > "$T/c/i/D3DX9_43.dll"; echo "altra" > "$T/c/i/leggimi.txt"
  (cd "$T/c/i" && gcab -c "$T/c/o/Jun2010_d3dx9_43_x86.cab" D3DX9_43.dll leggimi.txt && gcab -c "$T/c/o/Jun2010_d3dx9_43_x64.cab" D3DX9_43.dll)
  (cd "$T/c/o" && gcab -c "$F/pacchetto.cab" Jun2010_d3dx9_43_x86.cab Jun2010_d3dx9_43_x64.cab)
  # un pacchetto che si estrae da solo: un pezzo di programma e poi il .cab, come quelli di Microsoft
  { printf 'MZ'; head -c 4094 /dev/zero; cat "$F/pacchetto.cab"; } > "$F/sfx.exe"
  echo "carattere di prova" > "$T/c/t/ARIAL.TTF"; echo "x" > "$T/c/t/fontinst.exe"
  (cd "$T/c/t" && gcab -c "$F/caratteri.exe" ARIAL.TTF fontinst.exe)
  mkdir -p "$T/c/z/build/x86"; echo "xaudio di prova" > "$T/c/z/build/x86/xa.dll"; (cd "$T/c/z" && bsdtar -a -cf "$F/pacchetto.zip" build)
  S_pacchetto=$(sha "$F/pacchetto.cab"); D_pacchetto=$(dim "$F/pacchetto.cab"); S_sfx=$(sha "$F/sfx.exe"); D_sfx=$(dim "$F/sfx.exe")
  # un .msi finto: intestazione OLE, poi un .cab con i nomi lunghi come in msxml6.msi
  mkdir -p "$T/c/m"; echo "msxml di prova 32" > "$T/c/m/msxml6.dll.86F857F6"; echo "msxml di prova 64" > "$T/c/m/msxml6.dll.1ECC0691"
  (cd "$T/c/m" && gcab -c "$T/c/msi.cab" msxml6.dll.86F857F6 msxml6.dll.1ECC0691)
  mkdir -p "$T/c/m2"; { printf '\320\317\021\340\241\261\032\341'; head -c 1528 /dev/zero; cat "$T/c/msi.cab"; head -c 700 /dev/zero; } > "$T/c/m2/prova.msi"
  (cd "$T/c/m2" && gcab -c "$F/conmsi.cab" prova.msi)
  printf '#FINTO\nesci 0\n' > "$T/c/m2/vero.msi"; (cd "$T/c/m2" && gcab -c "$F/msiexec.cab" vero.msi)
  S_conmsi=$(sha "$F/conmsi.cab"); D_conmsi=$(dim "$F/conmsi.cab"); S_msiexec=$(sha "$F/msiexec.cab"); D_msiexec=$(dim "$F/msiexec.cab")
  S_caratteri=$(sha "$F/caratteri.exe"); D_caratteri=$(dim "$F/caratteri.exe"); S_zip=$(sha "$F/pacchetto.zip"); D_zip=$(dim "$F/pacchetto.zip")
else echo "salto le prove dei pacchetti: mancano bsdtar o gcab"; fi

u() { echo "file://$F/$1"; }
LIC='"licenza":{"url":"https://example.invalid/licenza"}'
{
cat <<EOF
{"formato":1,"gruppi":{"tutti":{"componenti":["ok","dipende"]}},"alias":{"sinonimo":"ok"},"componenti":{
"ok":{"nome":"Prova","file":[{"nome":"inst-ok.exe","url":"$(u inst-ok.exe)","sha256":"$S_inst_ok","dimensione":$D_inst_ok}],$LIC,
  "passi":[{"fai":"togli_finti","dll":["prova1"],"dove":["32","64"]},{"fai":"override","modo":"native,builtin","dll":["prova1"]},
           {"fai":"esegui","file":"inst-ok.exe","argomenti":["/q","/c:install.exe /q"],"codici_ok":[0,3010],"tempo":30,"variabili":{"WINEDLLOVERRIDES":"fusion=b"}}],
  "segni_installato":[{"file":"windows/syswow64/prova1.dll","vero":true},{"file":"windows/system32/prova1.dll","vero":true}]},
"base":{"nome":"Base","file":[{"nome":"base.exe","url":"$(u base.exe)","sha256":"$S_base","dimensione":$D_base}],$LIC,
  "passi":[{"fai":"esegui","file":"base.exe","argomenti":[],"codici_ok":[0]}],"segni_installato":[{"file":"windows/base.ok"}]},
"dipende":{"nome":"Dipende","dipendenze":["base"],"file":[{"nome":"net.exe","url":"$(u net.exe)","sha256":"$S_net","dimensione":$D_net}],$LIC,
  "passi":[{"fai":"togli_mono"},{"fai":"winver","versione":"win7"},{"fai":"esegui","file":"net.exe","argomenti":[],"codici_ok":[0]},
           {"fai":"reg","chiave":"HKLM\\\\Software\\\\Prova","nome":"Install","tipo":"dword","dato":"1"},
           {"fai":"segna","file":"windows/dipende.ok"},{"fai":"winver_ripristina"}],
  "segni_installato":[{"file":"windows/dipende.ok"},{"file":"windows/Microsoft.NET/Framework/v4.0.30319/clr.dll","vero":true}]},
"male":{"nome":"Male","file":[{"nome":"inst-male.exe","url":"$(u inst-male.exe)","sha256":"$S_inst_male","dimensione":$D_inst_male}],$LIC,
  "passi":[{"fai":"winver","versione":"winxp"},{"fai":"esegui","file":"inst-male.exe","argomenti":[],"codici_ok":[0]},{"fai":"winver_ripristina"}],"segni_installato":[{"file":"windows/male.ok"}]},
"impronta":{"nome":"Impronta","file":[{"nome":"altro.exe","url":"$(u altro.exe)","sha256":"$(printf '%064d' 0)","dimensione":$D_altro}],$LIC,
  "passi":[],"segni_installato":[{"file":"windows/impronta.ok"}]},
"manca":{"nome":"Manca","file":[{"nome":"manca.exe","url":"$(u manca.exe)","sha256":"$S_altro","dimensione":10}],$LIC,"passi":[],"segni_installato":[{"file":"windows/manca.ok"}]},
"altrove":{"nome":"Messo da altri","file":[{"nome":"altro.exe","url":"$(u altro.exe)","sha256":"$S_altro","dimensione":$D_altro}],$LIC,
  "passi":[{"fai":"esegui","file":"altro.exe","argomenti":[],"codici_ok":[0]}],"segni_installato":[{"file":"windows/altro.dll","vero":true}]}
EOF
if [ $CAB = 1 ]; then cat <<EOF
,"cab":{"nome":"Cab","file":[{"nome":"pacchetto.cab","url":"$(u pacchetto.cab)","sha256":"$S_pacchetto","dimensione":$D_pacchetto}],$LIC,
  "passi":[{"fai":"estrai_cab","file":"pacchetto.cab","cab":"*d3dx9*x86*.cab","membri":["d3dx9*.dll"],"dove":"32"},
           {"fai":"estrai_cab","file":"pacchetto.cab","cab":"*d3dx9*x64*.cab","membri":["d3dx9*.dll"],"dove":"64"}],
  "segni_installato":[{"file":"windows/syswow64/d3dx9_43.dll","vero":true},{"file":"windows/system32/d3dx9_43.dll","vero":true}]},
"sfx":{"nome":"Sfx","file":[{"nome":"sfx.exe","url":"$(u sfx.exe)","sha256":"$S_sfx","dimensione":$D_sfx}],$LIC,
  "passi":[{"fai":"estrai_tmp","file":"sfx.exe","membri":["jun2010_d3dx9_43_x86.cab"]},
           {"fai":"estrai_file","file":"tmp:jun2010_d3dx9_43_x86.cab","membro":"leggimi.txt","come":"leggimi-sfx.txt","dove":"32"}],
  "segni_installato":[{"file":"windows/syswow64/leggimi-sfx.txt"}]},
"car":{"nome":"Caratteri","file":[{"nome":"caratteri.exe","url":"$(u caratteri.exe)","sha256":"$S_caratteri","dimensione":$D_caratteri}],$LIC,
  "passi":[{"fai":"caratteri","file":"caratteri.exe","registra":{"arial.ttf":"Arial"}}],"segni_installato":[{"file":"windows/Fonts/arial.ttf"}]},
"msi":{"nome":"Msi","file":[{"nome":"conmsi.cab","url":"$(u conmsi.cab)","sha256":"$S_conmsi","dimensione":$D_conmsi}],$LIC,
  "passi":[{"fai":"estrai_tmp","file":"conmsi.cab","membri":["prova.msi"]},
           {"fai":"estrai_file","file":"tmp:prova.msi","membro":"msxml6.dll.86F857F6","come":"msxml6.dll","dove":"32"},
           {"fai":"estrai_file","file":"tmp:prova.msi","membro":"msxml6.dll.1ECC0691","come":"msxml6.dll","dove":"64"}],
  "segni_installato":[{"file":"windows/syswow64/msxml6.dll","vero":true},{"file":"windows/system32/msxml6.dll","vero":true}]},
"msiexec":{"nome":"Msiexec","file":[{"nome":"msiexec.cab","url":"$(u msiexec.cab)","sha256":"$S_msiexec","dimensione":$D_msiexec}],$LIC,
  "passi":[{"fai":"estrai_tmp","file":"msiexec.cab","membri":["vero.msi"]},{"fai":"msi","file":"tmp:vero.msi","argomenti":["/qn"],"codici_ok":[0]},
           {"fai":"segna","file":"windows/msiexec.ok"}],"segni_installato":[{"file":"windows/msiexec.ok"}]},
"zip":{"nome":"Zip","file":[{"nome":"pacchetto.zip","url":"$(u pacchetto.zip)","sha256":"$S_zip","dimensione":$D_zip}],$LIC,
  "passi":[{"fai":"estrai_file","file":"pacchetto.zip","membro":"build/x86/xa.dll","come":"xaudio2_9.dll","dove":"32"}],"segni_installato":[{"file":"windows/syswow64/xaudio2_9.dll","vero":true}]}
EOF
fi
echo '}}'
} > "$PW_CATALOGO"

echo "== senza consenso non si scarica niente"
esegui 2 "senza --accetto-licenza esce con 2" "$A" ok
c_e '^LICENZA ok https://example.invalid/licenza' "stampa la licenza"
[ ! -d "$PW_CACHE" ] && [ ! -f "$A/finto-wine.log" ] && ok "niente scaricato e Wine mai avviato" || no "senza consenso ha scaricato o avviato Wine"

echo "== installazione"
esegui 0 "installa con il consenso" "$A" sinonimo --accetto-licenza
c_e '^FATTO ok' "dice FATTO"
c_e '^REGISTRO ' "dice dove sta il registro"
grep -q '"prova1"="native,builtin"' "$A/finto-registro.txt" && ok "override scritto nel registro di Wine" || no "override mancante"
grep -q 'OV winemenubuilder.exe=d;fusion=b' "$A/finto-wine.log" && ok "variabili del passo passate a Wine" || no "variabili del passo"
grep -q "wine .*inst-ok.exe /q /c:install.exe /q" "$A/finto-wine.log" && ok "argomenti dell'installatore intatti" || no "argomenti dell'installatore"
grep -q "^ok	" "$A/hackmate-componenti.tsv" && ok "segnato fra gli installati" || no "non segnato"
ls "$PW_CACHE"/"$S_inst_ok"/inst-ok.exe > /dev/null 2>&1 && ok "nella cache, sotto la sua impronta" || no "cache"
ls "$T/ambienti/Registri"/*.log > /dev/null 2>&1 && ok "registro nella cartella Registri dell'app" || no "registro"
[ ! -d "$A/.componenti-in-corso" ] && ok "serratura tolta" || no "serratura rimasta"
[ -z "$(find "$A/drive_c/windows" -maxdepth 2 -name 'hackmate-componenti-*')" ] && ok "file temporanei tolti" || no "file temporanei rimasti"

# come la lancia l'app: WINE e WINESERVER nell'ambiente (prima lo script li perdeva e si fermava al primo passo con Wine)
rm -f "$A/drive_c/windows/base.ok"
WINE=/non/esiste WINESERVER=/non/esiste esegui 0 "con WINE e WINESERVER nell'ambiente, come dall'app" "$A" base --accetto-licenza
[ -f "$A/drive_c/windows/base.ok" ] && ok "installato con il Wine di PW_WINE" || no "con WINE nell'ambiente"

echo "== già installato: si salta subito"
: > "$A/finto-wine.log"
esegui 0 "una seconda volta" "$A" ok --accetto-licenza
c_e '^GIA ok' "dice GIA"
[ ! -s "$A/finto-wine.log" ] && ok "Wine non avviato" || no "Wine avviato per niente"
esegui 0 "già installato, anche senza consenso" "$A" ok

echo "== gruppo e dipendenze"
esegui 0 "gruppo tutti" "$A" tutti --accetto-licenza
c_e '^PIANO ok base dipende' "dipendenza prima di chi la vuole"
c_e '^GIA ok' "nel gruppo, quello che c'era si salta"
[ ! -f "$A/mono-finto" ] && ok "Wine Mono tolto" || no "Wine Mono ancora lì"
grep -q '^"Version"="win11"' "$A/user.reg" && ok "versione di Windows rimessa com'era (win11)" || { no "versione di Windows"; cat "$A/user.reg"; }
grep -q 'winecfg -v win7' "$A/finto-wine.log" && ok "durante l'installazione win7" || no "win7 non messa"
grep -q '"Install"=dword:00000001' "$A/finto-registro.txt" && grep -q 'HKEY_LOCAL_MACHINE\\Software\\Prova' "$A/finto-registro.txt" && ok "chiave di registro" || no "chiave di registro"

# senza «Version» nel registro dell'utente: la versione di prima si legge da HKLM e si rimette (non resta win7)
printf '' > "$A/user.reg"; printf '[Software\\\\Microsoft\\\\Windows NT\\\\CurrentVersion] 1\n"CurrentBuildNumber"="19045"\n' > "$A/system.reg"; : > "$A/finto-wine.log"
esegui 0 "dotnet senza Version nel registro dell'utente" "$A" dipende --accetto-licenza --forza
[ "$(grep -o 'winecfg -v [a-z0-9]*' "$A/finto-wine.log" | tail -1)" = "winecfg -v win10" ] && ok "dopo l'installazione di nuovo win10 (letta da CurrentBuildNumber)" || { no "versione rimessa"; grep winecfg "$A/finto-wine.log"; }
printf '[Software\\\\Wine]\n"Version"="win11"\n' > "$A/user.reg"

echo "== errori"
esegui 5 "installatore che non riesce" "$A" male --accetto-licenza
c_e '^ERRORE 5 male' "dice ERRORE 5"
grep -q 'winecfg -v winxp64' "$A/finto-wine.log" && ok "winxp in un ambiente a 64 bit diventa winxp64" || no "winxp64"
grep -q '^"Version"="win11"' "$A/user.reg" && ok "dopo l'errore la versione di Windows è rimessa" || no "versione di Windows dopo l'errore"
esegui 4 "impronta diversa" "$A" impronta --accetto-licenza
[ -z "$(find "$PW_CACHE" -name 'altro.exe*' 2>/dev/null)" ] && ok "file con impronta sbagliata cancellato" || no "file sbagliato rimasto"
esegui 3 "download che non riesce" "$A" manca --accetto-licenza
esegui 1 "componente sconosciuto" "$A" nonesiste --accetto-licenza
esegui 1 "ambiente che non c'è" "$T/nessuno" ok --accetto-licenza
mkdir "$A/.componenti-in-corso"; echo $$ > "$A/.componenti-in-corso/pid"
esegui 1 "ambiente occupato da un'altra installazione" "$A" base --accetto-licenza --forza
rm -rf "$A/.componenti-in-corso"
mkdir "$A/.componenti-in-corso"; echo 999999 > "$A/.componenti-in-corso/pid"
esegui 0 "serratura vecchia (processo finito) si toglie" "$A" base --accetto-licenza --forza
esegui 0 "solo scarica" "$A" altrove --accetto-licenza --solo-scarica
c_e '^SCARICATO altrove' "dice SCARICATO"
[ ! -f "$A/drive_c/windows/altro.dll" ] && ok "solo scarica non tocca l'ambiente" || no "solo scarica ha installato"

if [ $CAB = 1 ]; then
  echo "== pacchetti"
  esegui 0 "estrae dai .cab dentro il .cab" "$A" cab --accetto-licenza
  [ "$(cat "$A/drive_c/windows/syswow64/d3dx9_43.dll" 2>/dev/null)" = "dll vera di prova" ] && [ -f "$A/drive_c/windows/system32/d3dx9_43.dll" ] && ok "d3dx9_43.dll in syswow64 e system32, nome minuscolo" || no "dll estratte"
  [ ! -f "$A/drive_c/windows/syswow64/leggimi.txt" ] && ok "solo i file voluti" || no "estratti file non voluti"
  esegui 0 "pacchetto che si estrae da solo" "$A" sfx --accetto-licenza
  esegui 0 "caratteri" "$A" car --accetto-licenza
  grep -q '"Arial (TrueType)"="arial.ttf"' "$A/finto-registro.txt" && ok "carattere registrato" || no "carattere non registrato"
  [ ! -f "$A/drive_c/windows/Fonts/fontinst.exe" ] && ok "dal pacchetto dei caratteri solo i caratteri" || no "copiato fontinst.exe"
  esegui 0 "zip (NuGet)" "$A" zip --accetto-licenza
  esegui 0 "file dentro i .cab di un .msi (come msxml6)" "$A" msi --accetto-licenza
  [ "$(cat "$A/drive_c/windows/syswow64/msxml6.dll" 2>/dev/null)" = "msxml di prova 32" ] && [ "$(cat "$A/drive_c/windows/system32/msxml6.dll" 2>/dev/null)" = "msxml di prova 64" ] && ok "dal .msi le due msxml6.dll giuste" || no "dal .msi"
  # se bsdtar non sa leggere i .cab tirati fuori (Quantum, LZX grande), li apre strumento.exe con cabinet.dll di Wine
  mkdir -p "$T/finto-bin"; printf '#!/bin/bash\ncase "$*" in *.cab-dentro*) echo "Unsupported CAB compression : Quantum" >&2; exit 1 ;; esac\nexec "%s" "$@"\n' "$(command -v bsdtar)" > "$T/finto-bin/bsdtar"; chmod +x "$T/finto-bin/bsdtar"
  echo strumento > "$T/strumento.exe"; rm -f "$A/drive_c/windows/syswow64/msxml6.dll" "$A/drive_c/windows/system32/msxml6.dll"; : > "$A/finto-wine.log"
  B_VERO=$(command -v bsdtar)
  PATH="$T/finto-bin:$PATH" FINTO_BSDTAR=$B_VERO PW_STRUMENTO="$T/strumento.exe" esegui 0 "un .cab che bsdtar non legge lo apre strumento.exe" "$A" msi --accetto-licenza --forza
  grep -q 'strumento cab msxml6.dll.86F857F6' "$A/finto-wine.log" && [ "$(cat "$A/drive_c/windows/syswow64/msxml6.dll" 2>/dev/null)" = "msxml di prova 32" ] && ok "strumento.exe ha estratto le msxml6.dll" || { no "strumento.exe"; cat "$A/finto-wine.log"; }
  esegui 0 "msiexec con un percorso di Windows" "$A" msiexec --accetto-licenza
  grep -qE 'wine msiexec /i C:\\windows\\temp\\hackmate-componenti-[0-9]+\\vero.msi /qn' "$A/finto-wine.log" && ok "msiexec riceve C:\\..., non un percorso che comincia con /" || { no "percorso di msiexec"; grep msiexec "$A/finto-wine.log"; }
fi

echo "== elenco"
touch "$A/drive_c/windows/altro.dll"; echo vero > "$A/drive_c/windows/altro.dll"
"$K/elenco-componenti.sh" "$A" > "$T/elenco.json"; c=$?
[ $c = 0 ] && ok "elenco esce con 0" || no "elenco esce con $c"
if command -v node > /dev/null; then L="node -e"; else L=""; fi
if [ -n "$L" ]; then
  $L 'const e=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));const m={};e.componenti.forEach(c=>m[c.id]=c);
      const v=(x,s)=>{console.log((x?"ok   ":"NO   ")+s); if(!x) process.exitCode=1};
      v(m.ok.installato&&m.ok.come==="nostro"&&m.ok.segni==="2/2","ok installato da noi");
      v(m.altrove.installato&&m.altrove.come==="trovato"&&m.altrove.quando===null,"altrove trovato (messo da altri)");
      v(!m.male.installato&&m.male.come===null,"male non installato");
      v(e.ambiente.endsWith("/Programmi"),"percorso dell ambiente")' "$T/elenco.json" && buoni=$((buoni + 4)) || { cattivi=$((cattivi + 1)); cat "$T/elenco.json"; }
else
  grep -q '"id":"ok","installato":true,"come":"nostro"' "$T/elenco.json" && grep -q '"id":"altrove","installato":true,"come":"trovato"' "$T/elenco.json" && ok "elenco giusto" || { no "elenco"; cat "$T/elenco.json"; }
  plutil -lint "$T/elenco.json" > /dev/null 2>&1 || osascript -l JavaScript -e "JSON.parse(\$.NSString.stringWithContentsOfFileEncodingError('$T/elenco.json',4,null).js)" > /dev/null && ok "JSON valido" || no "JSON non valido"
fi
printf '#FINTO\n' > "$T/x"; esegui 1 "uso sbagliato" "$A"

echo "== $buoni giuste, $cattivi sbagliate"
[ $cattivi = 0 ]
