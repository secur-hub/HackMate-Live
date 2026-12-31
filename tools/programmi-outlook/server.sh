#!/bin/bash
# server.sh CARTELLA: un server di posta finto, solo su 127.0.0.1, con TLS diretto (IMAPS 3993, SMTPS 3465) e un certificato fatto adesso.
# GreenMail (licenza Apache 2.0) tiene i messaggi in memoria e li consegna solo alle sue caselle: non sa spedire fuori.
set -euo pipefail
V=2.1.8 SHA=332bfed79603101308927a951c4b56e89798edf614ed354a927ac9099e8ab4e4; mkdir -p "$1"; cd "$1"; umask 077
curl -fsSL --retry 5 -o greenmail.jar "https://repo1.maven.org/maven2/com/icegreen/greenmail-standalone/$V/greenmail-standalone-$V.jar"; echo "$SHA  greenmail.jar" | shasum -a 256 -c -
openssl rand -hex 12 | tr -d '\n' > password.txt; P=$(cat password.txt); echo "::add-mask::$P"; K=$(openssl rand -hex 12); echo "::add-mask::$K"
printf '[req]\ndistinguished_name=d\nprompt=no\n[d]\nCN=Prova HackMate, certificato usa e getta\n[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n' > ca.cnf
printf 'basicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n' > server.ext
openssl req -x509 -newkey rsa:2048 -nodes -days 5 -sha256 -config ca.cnf -extensions ca -keyout ca.key -out ca.pem 2>/dev/null; openssl x509 -in ca.pem -outform DER -out ca.der
openssl req -newkey rsa:2048 -nodes -subj /CN=localhost -keyout server.key -out server.csr 2>/dev/null; openssl x509 -req -in server.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 5 -sha256 -extfile server.ext -out server.pem 2>/dev/null
openssl pkcs12 -export -in server.pem -inkey server.key -certfile ca.pem -name server -passout "pass:$K" -out server.p12
nohup java -Dgreenmail.verbose -Dgreenmail.smtps.hostname=127.0.0.1 -Dgreenmail.smtps.port=3465 -Dgreenmail.imaps.hostname=127.0.0.1 -Dgreenmail.imaps.port=3993 "-Dgreenmail.users=prova:$P@hackmate.test" \
  "-Dgreenmail.tls.keystore.file=$PWD/server.p12" "-Dgreenmail.tls.keystore.password=$K" -jar greenmail.jar > server.log 2>&1 &
for _ in $(seq 60); do nc -z 127.0.0.1 3993 && nc -z 127.0.0.1 3465 && break; sleep 1; done
printf 'user = "prova:%s"\ncacert = "%s/ca.pem"\n' "$P" "$PWD" > curl.txt
echo "in ascolto:"; lsof -nP -iTCP -sTCP:LISTEN | grep -E '3465|3993' | awk '{print $1, $9}'
# Il server da solo, prima di Outlook: un messaggio entra con SMTPS e si rilegge con IMAPS
printf 'From: Banco di prova <banco@hackmate.test>\r\nTo: Prova HackMate <prova@hackmate.test>\r\nSubject: Primo messaggio\r\nDate: %s\r\nMessage-ID: <uno@hackmate.test>\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nQuesto messaggio era gia in casella.\r\n' "$(LC_ALL=C date '+%a, %d %b %Y %H:%M:%S %z')" > primo.eml
curl -sS -K curl.txt --url smtps://localhost:3465 --mail-from banco@hackmate.test --mail-rcpt prova@hackmate.test --upload-file primo.eml
sleep 1; curl -sS -K curl.txt 'imaps://localhost:3993/INBOX;MAILINDEX=1' | grep -q 'Subject: Primo messaggio'
! curl -sS -u prova:sbagliata --cacert ca.pem imaps://localhost:3993/INBOX > /dev/null 2>&1; echo "server a posto: riceve, consegna, rilegge, rifiuta la password sbagliata"
