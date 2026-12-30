"""Accesso automatico dell'utente nel disco di prova (che si cancella con la macchina): kcpassword e com.apple.loginwindow.

accesso.py CARTELLA_CREDENZIALI PLIST_ATTUALE|- USCITA_KCPASSWORD USCITA_PLIST    non stampa mai la password
"""
import os
import plistlib
import sys
cred, vecchio, kc, nuovo = sys.argv[1:]
leggi = lambda n: open(os.path.join(cred, n), encoding="utf-8").read().rstrip("\r\n")
utente, parola = leggi("user"), leggi("password").encode()
chiave = bytes.fromhex("7D895223D2BCDDEAA3B91F")
parola += b"\0" * (12 - len(parola) % 12)
with open(kc, "wb") as f:
    f.write(bytes(b ^ chiave[i % len(chiave)] for i, b in enumerate(parola)))
p = plistlib.load(open(vecchio, "rb")) if vecchio != "-" and os.path.getsize(vecchio) else {}
p.update(autoLoginUser=utente, autoLoginUserScreenLocked=False)
with open(nuovo, "wb") as f:
    plistlib.dump(p, f, fmt=plistlib.FMT_BINARY)
print("accesso automatico pronto")
