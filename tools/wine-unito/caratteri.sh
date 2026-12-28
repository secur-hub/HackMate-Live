#!/bin/bash
# Prende i caratteri liberi dai pacchetti ufficiali di Debian e dal deposito di Selawik (impronte fissate) e li mette nel motore, con licenze e origine.
#   caratteri.sh USCITA      USCITA/motore/share/wine/fonts, USCITA/licenze, USCITA/CARATTERI.txt
set -euo pipefail
u=$(cd "$1" && pwd); T=$(mktemp -d); cd "$T"; F="$u/motore/share/wine/fonts"; mkdir -p "$F" "$u/licenze"
prendi() { # impronta nome file: dal deposito di Debian o, quando la versione non c'è più, dal suo archivio storico
    local x; for x in https://deb.debian.org/debian https://snapshot.debian.org/archive/debian/20261201T000000Z; do
        curl -fsSL --retry 3 -o "$2" "$x/pool/main/f/$2/$3" && echo "$1  $2" | shasum -a 256 -c - && break; rm -f "$2"
    done; [ -f "$2" ] || { echo "::error::$3 non si scarica"; exit 1; }
    mkdir "d-$2"; tar -xOf "$2" data.tar.xz | tar xJf - -C "d-$2"; cp "d-$2/usr/share/doc/$2/copyright" "$u/licenze/$2.txt"
}
prendi 1f86d76afaef81e19ce3b425dff6d9523ffb186f1f0fd9e40292e39d81c28147 fonts-crosextra-carlito fonts-crosextra-carlito_20230309-2_all.deb
prendi c1c31715dca1804a7c5f9916bdb721cadb621aa87a084041d5ea210fc259b46a fonts-crosextra-caladea fonts-crosextra-caladea_20200211-2_all.deb
prendi ed8c4258af6c23e5105fa18940544f060f3c9664fbe881f25130fe0c65bc1485 fonts-open-sans fonts-open-sans_1.11-2_all.deb
prendi 7ae10c4d43e968eb6974c22283dd4e912824a34472f813108b5a8308dcce149e fonts-inconsolata fonts-inconsolata_3.001+ds-1_all.deb
curl -fsSL --retry 3 -o selawik.zip https://github.com/microsoft/Selawik/releases/download/1.01/Selawik_Release.zip
curl -fsSL --retry 3 -o "$u/licenze/OFL-1.1-selawik.txt" https://raw.githubusercontent.com/microsoft/Selawik/89362e84731d1f5777fa078fd4d5ebbd339e4378/LICENSE.txt
printf '%s\n' "3f62c51e05e3b5a1e6241cf92a371f0be2ea1183aa87b30718bbd40832a8d423  selawik.zip" "77b7c2506d4efb22e09c8ccf10159f4956eab3ef7c007fef95de136bcf45300c  $u/licenze/OFL-1.1-selawik.txt" | shasum -a 256 -c -
unzip -q -j selawik.zip '*.ttf' -d "$F"
curl -fsSL --retry 3 -o "$u/licenze/Apache-2.0.txt" https://www.apache.org/licenses/LICENSE-2.0.txt
echo "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30  $u/licenze/Apache-2.0.txt" | shasum -a 256 -c -
cp d-fonts-crosextra-*/usr/share/fonts/truetype/crosextra/*.ttf "$F/"
cp d-fonts-open-sans/usr/share/fonts/truetype/open-sans/OpenSans-{Regular,Bold,Italic,BoldItalic}.ttf "$F/"
cp d-fonts-inconsolata/usr/share/fonts/opentype/inconsolata/Inconsolata-{Regular,Bold}.otf "$F/"
python3 - "$F" > "$u/CARATTERI.txt" <<'P'
# La licenza si legge dentro ogni file di carattere, non dalle notizie in giro.
import pathlib, struct, sys
print("Caratteri liberi nel motore (motore/share/wine/fonts), presi dai pacchetti Debian fonts-crosextra-carlito 20230309-2,\n"
      "fonts-crosextra-caladea 20200211-2, fonts-open-sans 1.11-2 e fonts-inconsolata 3.001+ds-1 e da https://github.com/microsoft/Selawik (versione 1.01), senza modifiche\n(file | famiglia | versione | licenza scritta nel file)\n")
giusta = {"Selawik": "SIL Open Font License, Version 1.1", "Carlito": "SIL Open Font License, Version 1.1", "Caladea": "SIL Open Font License, Version 1.1", "Open Sans": "Apache License, Version 2.0",
          "Inconsolata": "SIL Open Font License, Version 1.1"}
n = 0
for p in sorted(pathlib.Path(sys.argv[1]).glob("*.[to]tf")):
    b = p.read_bytes(); t = {b[12+16*i:16+16*i]: struct.unpack(">II", b[20+16*i:28+16*i])[0] for i in range(struct.unpack(">H", b[4:6])[0])}
    o = t[b"name"]; c, s = struct.unpack(">HH", b[o+2:o+6]); d = {}
    for i in range(c):
        pi, _, li, ni, l, x = struct.unpack(">6H", b[o+6+12*i:o+18+12*i])
        if (pi, li) == (3, 0x409): d[ni] = b[o+s+x:o+s+x+l].decode("utf-16-be")
    g = giusta[{"Selawik Light": "Selawik", "Selawik Semilight": "Selawik", "Selawik Semibold": "Selawik"}.get(d[1], d[1])]
    if g not in d.get(13, ""): sys.exit(f"{p.name}: licenza inattesa: {d.get(13)}")
    print(f"{p.name} | {d[1]} | {d[5]} | {g}"); n += 1
if n != 19: sys.exit(f"caratteri: {n} invece di 19")
print("""
Al posto di (chiave Replacements, in office.reg):
  Calibri -> Carlito, Cambria -> Caladea: stesse misure, l'impaginazione resta quella.
  Segoe UI, Light, Semilight, Semibold -> Selawik negli stessi pesi: carattere libero pubblicato da Microsoft per sostituire Segoe UI, con le
  stesse larghezze; mancano la crenatura e il corsivo, che Wine ricava inclinando le lettere.
  Calibri Light, Aptos Narrow -> Carlito; Aptos, Aptos Display -> Open Sans: solo simili, perché non risultano caratteri liberi con le
  stesse misure; righe e pagine possono cambiare.
  Consolas -> Inconsolata: a larghezza fissa e simile, ma più stretta di un decimo; le righe allineate con gli spazi restano allineate.
Se c'è l'originale, installato o caricato da Office per sé, vince l'originale. Dei caratteri chiusi di Microsoft (Calibri, Cambria, Aptos, Segoe UI, Consolas) qui non c'è niente.
Cambria Math e i simboli (Segoe UI Symbol, Segoe MDL2 Assets, Wingdings) non hanno un sostituto in questo elenco.""")
P
cat "$u/CARATTERI.txt"
