#!/usr/bin/env python3
"""Controlla la firma Authenticode di un programma di Windows con asn1crypto e openssl, senza eseguirlo.
     firma.py FILE NOME_ATTESO CERTIFICATI.pem
Quattro cose: l'impronta del file è quella firmata, la firma è giusta, i certificati portano a un'autorità conosciuta, il firmatario è quello atteso."""
import hashlib, struct, subprocess, sys, tempfile, os
from asn1crypto import cms
f, atteso, autorita = sys.argv[1:4]
b = open(f, "rb").read(); pe = struct.unpack_from("<I", b, 60)[0]; assert b[:2] == b"MZ" and b[pe:pe + 4] == b"PE\0\0"
opz = pe + 24; dirs = opz + (112 if struct.unpack_from("<H", b, opz)[0] == 0x20b else 96); voce = dirs + 4 * 8; dove, lungo = struct.unpack_from("<II", b, voce)
if not lungo: sys.exit("nessuna firma")
assert dove + lungo == len(b), "c'è altro dopo la firma"
def impronta(nome):
    h = hashlib.new(nome); h.update(b[:opz + 64]); h.update(b[opz + 68:voce]); h.update(b[voce + 8:dove]); return h.digest()
def ssl(*a): return subprocess.run(["openssl", *a], capture_output=True, text=True)
p, buone, t = dove, 0, tempfile.mkdtemp()
def scrivi(n, d): n = os.path.join(t, n); open(n, "wb").write(d); return n
def pem(c): return ssl("x509", "-inform", "DER", "-in", scrivi("c.der", c.dump())).stdout.encode()
def controlla(sd):
    s = sd["signer_infos"][0]; alg = s["digest_algorithm"]["algorithm"].native; cont = sd["encap_content_info"]["content"]
    dentro = cont.dump()
    while True:                                                                     # si tolgono le buste fino alla prima sequenza, e la sua etichetta: così vuole Authenticode
        e, n = dentro[0], dentro[1]; k = 2 if n < 128 else 2 + (n & 127); dentro = dentro[k:]
        if e == 0x30: break
    ok1 = impronta(alg) in dentro
    attr = {a["type"].native: a["values"] for a in s["signed_attrs"]}; ok2 = attr["message_digest"][0].native == hashlib.new(alg, dentro).digest()
    certi = [c.chosen for c in sd["certificates"]]; sid = s["sid"].chosen
    mio = next(c for c in certi if c.serial_number == sid["serial_number"].native and c.issuer == sid["issuer"])
    foglia = scrivi("foglia.pem", pem(mio)); altri = scrivi("altri.pem", b"".join(pem(c) for c in certi if c is not mio)); chiave = scrivi("chiave.pem", ssl("x509", "-in", foglia, "-pubkey", "-noout").stdout.encode())
    firmati = s["signed_attrs"].untag().dump(force=True)
    ok3 = "Verified OK" in ssl("dgst", "-" + alg, "-verify", chiave, "-signature", scrivi("firma.bin", s["signature"].native), scrivi("attr.der", firmati)).stdout
    quando = str(int(min(mio["tbs_certificate"]["validity"]["not_after"].native.timestamp() - 1, __import__("time").time())))   # firmato quando il certificato valeva
    v = ssl("verify", "-purpose", "any", "-attime", quando, "-CAfile", autorita, "-untrusted", altri, foglia); ok4 = v.returncode == 0; nome = mio.subject.native.get("organization_name", "?")
    print(f"{alg}: file uguale a quello firmato {ok1 and ok2}, firma giusta {ok3}, autorità conosciuta {ok4}, firmatario «{nome}»" + ("" if ok4 else " " + v.stderr.strip().splitlines()[-1][:120]))
    return ok1 and ok2 and ok3 and ok4 and nome == atteso
while p < dove + lungo:
    n, _, tipo = struct.unpack_from("<IHH", b, p)
    if tipo == 2 and controlla(cms.ContentInfo.load(b[p + 8:p + n], strict=False)["content"]): buone += 1
    p += (n + 7) & ~7
print("FIRMA BUONA" if buone else "FIRMA NON BUONA"); sys.exit(not buone)
