[English](how-to-build.md) · **Italiano**

# Come costruire la ISO

## In breve

```sh
git clone <questo repository> HackMate-Live
cd HackMate-Live
sudo ./build.sh
```

(Se ti serve solo la ISO non devi costruire nulla: il workflow
`.github/workflows/build-iso.yml` la costruisce su GitHub a ogni push e la
allega alla pagina *Releases* a ogni tag `v*`.)

Dopo qualche minuto trovi in `iso/`:

- `hackmate-live-1.6-x86_64.iso` – la ISO avviabile (UEFI + Legacy BIOS,
  va bene sia su chiavetta USB sia su CD/macchina virtuale);
- `hackmate-live-1.6-x86_64.iso.sha256` – la sua impronta.

Prova rapida in macchina virtuale: `tests/qemu-boot.sh` (vedi sotto).

## Requisiti del computer di build

- Linux **x86_64** (provato su Ubuntu 24.04; va bene qualsiasi
  distribuzione, anche dentro un container con privilegi);
- permessi di **root** (servono `chroot` e `mount`);
- strumenti di base: `sh`, `tar`, `openssl`, `chroot`, `mount` e `curl`
  oppure `wget`;
- Internet (mirror Alpine e GitHub);
- circa 3 GB liberi su disco, 2 GB di RAM.

Non serve altro: xorriso, squashfs-tools, GRUB, mtools e git **non** devono
essere installati sul tuo sistema. La build crea in `work/builder` un
piccolo ambiente Alpine con dentro tutti gli strumenti, e lavora lì. Così
il risultato è lo stesso su Debian, Ubuntu, Fedora, Arch o Alpine.

## Cosa fa `build.sh`

1. **Scarica `apk.static`** (il gestore pacchetti di Alpine, in versione
   statica) dal mirror e ne **verifica la firma** con le chiavi pubbliche
   Alpine conservate in `config/alpine-keys/`. Se la firma non torna, si
   ferma.
2. **Crea l'ambiente di build** in `work/builder` (Alpine minimale +
   xorriso, squashfs-tools, GRUB per BIOS e UEFI, mtools, git, gcc).
3. Esegue, dentro quell'ambiente, gli script in `scripts/`:

   | Script | Cosa fa |
   |---|---|
   | `01-install-packages.sh` | crea il rootfs del sistema live e installa i pacchetti di `config/packages.txt` |
   | `02-install-hackmate.sh` | clona HackMate in `/opt/hackmate`, controlla le dipendenze Python, prepara SSDTTime |
   | `03-configure-autostart.sh` | copia `rootfs-overlay/` e `config/`, compila la libreria di compatibilità per Stambha (`config/glibc-shim.c`), abilita i servizi OpenRC e l'avvio automatico |
   | `04-cleanup.sh` | toglie documentazione, firmware e moduli non necessari; precalcola le dipendenze di OpenRC |
   | `05-make-iso.sh` | genera initramfs, squashfs, menu GRUB e la ISO ibrida |

Una build completa richiede 2-4 minuti con una buona connessione (quasi
tutto il tempo è la compressione dello squashfs).

## Opzioni

```
sudo ./build.sh [opzioni]

  --alpine-branch RAMO   ramo Alpine: latest-stable (default), v3.25, edge...
  --mirror URL           mirror Alpine
  --hackmate-repo URL    repository git di HackMate
  --hackmate-ref REF     ramo o tag di HackMate da includere (default: main)
  --comp zstd|xz         compressione dello squashfs (default: zstd)
  --keymap LAYOUT        tastiera predefinita (default: it)
  --work DIR             cartella di lavoro (default: ./work)
  --output FILE          percorso della ISO
  --resume               riesegue solo gli script 03-05 sul rootfs già pronto
  --clean                elimina la cartella di lavoro ed esce
```

I valori predefiniti stanno in `config/build.conf`; ogni variabile può
essere impostata anche dall'ambiente (`HML_VERSION=1.5 sudo -E ./build.sh`).

- **`--comp xz`** produce una ISO appena più piccola (misurato: 411 MB
  contro 422, circa il 3%) ma più lenta da decomprimere all'avvio: per
  questo zstd è il valore predefinito.
- **`--resume`** è pensato per chi modifica `rootfs-overlay/` o `config/`:
  salta download e installazione dei pacchetti e rifà la ISO in circa un
  minuto. Se cambi `config/packages.txt` serve una build completa.
- **Dietro un proxy**: `https_proxy`/`http_proxy` vengono rispettati. Se il
  proxy intercetta TLS, indica il certificato con `SSL_CERT_FILE=/percorso`:
  viene usato solo durante la build e non finisce nella ISO.

## Provare la ISO

```sh
tests/qemu-boot.sh                 # BIOS, ISO come CD
tests/qemu-boot.sh --uefi          # UEFI (serve il pacchetto ovmf)
tests/qemu-boot.sh --usb           # ISO come chiavetta USB
tests/qemu-boot.sh --mem 2048      # prova con poca memoria
```

Lo script collega anche un disco USB virtuale da 8 GB
(`work/qemu-target.img`) che fa da "chiavetta di destinazione": si può
percorrere tutta la procedura senza rischiare dischi veri.

Con KVM l'avvio richiede 20-30 secondi. Senza KVM (per esempio in un
container) QEMU emula tutto via software ed è 10-20 volte più lento.

Test automatici di guida, rete/chiavette e sonda hardware (non richiedono
root né la ISO; per quelli della guida serve `pip install textual`):

```sh
python3 -m unittest discover -s tests
# con i sorgenti di HackMate a disposizione si attivano anche i test di
# compatibilità con il suo formato di profilo:
HACKMATE_SRC=/percorso/hackmate/src python3 -m unittest discover -s tests
```

## Personalizzare

| Voglio... | Dove |
|---|---|
| aggiungere o togliere pacchetti | `config/packages.txt` |
| aggiungere file al sistema live | `rootfs-overlay/` (stessa struttura di `/`) |
| cambiare il menu di avvio | `config/grub.cfg`, `config/grub-theme/` |
| cambiare i testi della guida | `rootfs-overlay/usr/local/lib/hackmate-live/guide.py`: ogni frase è una coppia `L("italiano", "english")` |
| cambiare cosa viene rilevato o corretto dell'hardware | `rootfs-overlay/usr/local/lib/hackmate-live/hwprobe/` |
| aggiornare i requisiti di Stambha (schede video, Wi-Fi, soglie) | `rootfs-overlay/usr/local/lib/hackmate-live/hwprobe/stambha.py` |
| cambiare come Stambha viene scaricato e avviato | `rootfs-overlay/usr/local/bin/hml-run-stambha` |
| fissare una versione precisa di HackMate | `--hackmate-ref <tag>` e, all'avvio, `hml.noupdate` |
| aggiungere driver all'initramfs | `config/mkinitfs-features/hml.modules` |

## Struttura della ISO

```
/boot/vmlinuz            kernel (linux-lts di Alpine)
/boot/initramfs          initramfs con l'init di config/initramfs-init
/boot/grub/              menu, tema, caratteri, moduli GRUB (BIOS e UEFI)
/live/rootfs.squashfs    il sistema, compresso
/LEGGIMI.txt, /README.txt   due righe (it/en) per chi apre la chiavetta da Windows
```

L'etichetta del volume è `HACKMATE_LIVE`: è così che l'initramfs ritrova il
supporto di avvio, qualunque nome gli dia il kernel (`sdb`, `sr0`,
`nvme0n1`...).

## Problemi frequenti

- **«build.sh va eseguito come root»** → usa `sudo ./build.sh`.
- **Firma di apk.static non valida** → il mirror ha ruotato le chiavi o il
  download è corrotto. Riprova con `--mirror` diverso; se Alpine ha
  pubblicato chiavi nuove, aggiungile in `config/alpine-keys/` prendendole
  da una fonte fidata (pacchetto `alpine-keys`).
- **`mount: permission denied` in un container** → il container deve poter
  usare `mount` e `chroot` (Docker: `--privileged`).
- **Build interrotta** → rilanciala: i mount rimasti vengono smontati
  all'inizio. `sudo ./build.sh --clean` azzera tutto.
