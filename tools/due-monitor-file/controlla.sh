#!/bin/bash
# Prepara i due xkc-try.bin: la collezione installata sul PC, byte per byte, con dentro solo i driver che devono cambiare.
# Poi i controlli. Si ferma al primo che non va. Serve /work/inst (xkc.bin corretta e xkernel) e /work/fatte.
set -euo pipefail
Q=$(cd "$(dirname "$0")" && pwd); C="python3 -I $Q/collezione.py"
HML=org.hackmate-live.grafica-intel; FB=com.apple.driver.AppleIntelKBLGraphicsFramebuffer
I=/work/inst/xkc.bin; F=/work/fatte; U=/work/uscita
no() { echo "::error::$*"; exit 1; }
for v in normale ytile ytile-due; do
	cmp -s "/work/inst/xkernel" "$F/$v/xkernel" || no "$v: il kernel rifatto non è quello del PC"
done
echo "kernel: identico a quello del PC nelle tre costruzioni"
echo "== rifatta senza modifiche e installata (xkc-prima.bin)"
sha256sum $F/normale/xkc.bin
if cmp -s /work/inst/xkc-prima.bin $F/normale/xkc.bin; then echo si > /work/identica; else echo no > /work/identica; fi
$C confronta /work/inst/xkc-prima.bin $F/normale/xkc.bin --dettagli || no "la collezione rifatta non ha i driver negli stessi posti di quella del PC"
python3 -I - $F/normale/xkc.bin <<'PY'
import sys
sys.path.insert(0, "/work/hml")
import attesa_grafica as g
d = open(sys.argv[1], "rb").read()
assert g.stato(d) == "originale"
open(sys.argv[1], "wb").write(g.corretta(d))
PY
echo "== la stessa con la correzione dell'attesa (xkc.bin di adesso)"; sha256sum $F/normale/xkc.bin
[ "$(cat /work/identica)" = no ] || cmp $I $F/normale/xkc.bin || no "con la correzione dell'attesa non è quella del PC"
echo "== normale e con AAPL,GfxYTile"; $C confronta $F/normale/xkc.bin $F/ytile/xkc.bin --solo $HML || no "differenze non volute"
echo "== con AAPL,GfxYTile e con in più due-monitor.py"; $C confronta $F/ytile/xkc.bin $F/ytile-due/xkc.bin --solo $FB || no "differenze non volute"
mkdir -p "$U/1-ytile" "$U/2-ytile-e-due-monitor"
$C trapianta $I $F/ytile/xkc.bin "$U/1-ytile/xkc-try.bin" $HML
$C trapianta $I $F/ytile-due/xkc.bin "$U/2-ytile-e-due-monitor/xkc-try.bin" $HML $FB
echo "== quella del PC e i due file"
$C confronta $I "$U/1-ytile/xkc-try.bin" --solo $HML || no "file 1: differenze non volute"
$C confronta $I "$U/2-ytile-e-due-monitor/xkc-try.bin" --solo $HML,$FB || no "file 2: differenze non volute"
python3 -I - "$Q" $I "$U/1-ytile/xkc-try.bin" "$U/2-ytile-e-due-monitor/xkc-try.bin" $HML $FB <<'PY' || no "contenuto non atteso"
import sys
sys.path.insert(0, sys.argv[1])
import collezione as c
inst, uno, due = (c.leggi(p) for p in sys.argv[2:5])
hml, fb = sys.argv[5:]
P, SEMPRE = b"AAPL,GfxYTile\0", bytes.fromhex("b801000000c3")
assert P not in inst.driver(hml), "la proprietà c'è già in quella installata"
assert uno.driver(hml).count(P) == 1 and due.driver(hml) == uno.driver(hml)
assert uno.driver(fb) == inst.driver(fb)
a, b = inst.driver(fb), due.driver(fb)
posti = [i for i in range(len(a)) if a[i] != b[i]]
assert posti and posti[-1] - posti[0] < 6, posti[:9]
assert any(b[i:i + 6] == SEMPRE for i in range(max(0, posti[-1] - 5), posti[0] + 1))
print(f"proprietà AAPL,GfxYTile: presente nei due file; driver dello schermo: uguale nel primo, {len(posti)} byte nel secondo")
PY
for f in "$U"/*/xkc-try.bin; do
	[ "$(python3 -I /work/hml/attesa_grafica.py stato "$f")" = corretta ] || no "$f: manca la correzione dell'attesa di 10 s"
done
echo "attesa di 10 s: corretta nei due file"
# la EFI del PC è di 200 MiB: ci devono stare la collezione di prima, la prova e la copia che ne fa il caricatore, anche se
# resta una xkc-tried.bin vecchia (il caricatore la riscrive)
# (sul PC ci sono circa 118 MB liberi)
cp /work/inst/stick.img /work/efi.img; export MTOOLS_SKIP_CHECK=1
mcopy -o -i /work/efi.img $I ::/anathema/xkc-prima.bin
mcopy -o -i /work/efi.img "$U/1-ytile/xkc-try.bin" ::/anathema/xkc-try.bin
mcopy -o -i /work/efi.img "$U/1-ytile/xkc-try.bin" ::/anathema/xkc-tried.bin || no "la prova non sta due volte nella EFI"
echo "EFI: la prova ci sta due volte; $(mdir -i /work/efi.img ::/ | tail -1 | tr -s ' ')"
rm -f /work/efi.img
(cd "$U" && sha256sum */xkc-try.bin | tee IMPRONTE.txt)
