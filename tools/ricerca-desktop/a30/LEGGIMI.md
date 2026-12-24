# PC fisso i7-6700K con RX 580/570: strada HackMate/OpenCore (A30, 24/12)

PC di un amico: i7-6700K (Skylake, 06_5E), scheda madre Z170 o H170 (da confermare), HD 530 (8086:1912),
Radeon RX 580 (1002:67DF). Deve andare anche con una RX 570. Risultati completi in `STATO-DEI-LAVORI.md` § 3.9.

## File

| File | Cosa fa |
| --- | --- |
| `pc_6700k.py` | Finto PC per hwprobe (con `Machine` di `tests/hwprobe_fixtures.py`): Z170 (o H170), HD 530 accesa o spenta, schede `rx580-8gb`, `rx580-4gb`, `rx570-4gb`, `rx570-8gb`, `rx590`, `rx580-2048sp`. Dà anche il profilo che la scansione Linux di HackMate produce su quel PC. |
| `prova_pc.py` | Fa tutto il percorso della live: raccolta → correzione del profilo → controlli → versione consigliata → kext attesi; con `HACKMATE_SRC` anche il `config.plist` di HackMate per la versione offerta e, per confronto, per 15 e 26. `--plist CARTELLA` lo salva. |
| `costruisci_efi.py` | Costruisce in locale la EFI intera con `build_runner.run(device="local")` di HackMate (senza Recovery). Contiene file di terzi (HfsPlus.efi): **solo in locale, non va pubblicata**. |
| `avvia_qemu.sh` | Avvia la EFI in QEMU (OVMF, chiavetta USB, TCG se manca KVM), misura lo schermo e copia il registro `opencore-*.txt`. Adattato da `tools/prova-menu-opencore/avvia.sh` di D. |
| `test_pc_6700k.py` | Test: `Oggi` (live attuale), `Proposta` (saltati senza la patch), `ConHackMate` (con `HACKMATE_SRC`). |
| `proposta-hwprobe.patch` | Proposta per C (non applicata alla live): `checks.py`, `macos.py`, `i18n_en.py`. |

```sh
# dalla radice del repository
python3 -m unittest discover -s tools/ricerca-desktop/a30 -p 'test_*.py'
HACKMATE_SRC=/opt/hackmate/src python3 tools/ricerca-desktop/a30/prova_pc.py rx580-2048sp
git apply tools/ricerca-desktop/a30/proposta-hwprobe.patch   # solo per provarla
```

## Proposta per C (`proposta-hwprobe.patch`)

Con la patch tutti i 479 test di `tests/` passano, con e senza HackMate vero, e anche quelli di questa cartella.

1. **`gpu-amd-6fdf` (avviso):** RX 580 2048SP e RX 590 GME (1002:6FDF). Oggi passano senza avvisi e macOS
   partirebbe senza accelerazione. Il testo indica la strada sicura (una RX 570/580/590 con id 67DF) e
   l'esperimento `device-id` = `DF670000` sul percorso OpenCore della scheda, detto come esperimento: secondo A33
   (§ 3.3b) `AMD9500Controller` rilegge il numero del chip dalla scheda, quindi lo spoof da solo probabilmente non basta.
2. **`gpu-amd-lexa` (avviso):** RX 540/550/550X/640 e WX 2100/3100/3200 «Lexa» (699F, 6987, 6981, 6985,
   6995): serve `device-id` = `FF670000`, che HackMate non mette.
3. **`igpu-senza-schermo` (informazione):** fisso Intel dalla 6ª alla 10ª generazione con una scheda AMD che
   funziona. Spiega che le uscite della scheda madre restano spente e cosa mettere nel BIOS (grafica principale
   PEG; iGPU Multi-Monitor attivo, oppure grafica integrata spenta).
4. **Nota `macos-hackmate-amd`:** fisso Intel dalla 4ª alla 6ª generazione con una scheda AMD che funziona,
   quando HackMate si ferma a Ventura. Dice che il limite di HackMate guarda solo il processore, mentre i driver
   della scheda ci sono fino a Tahoe.

## Proposta per HackMate (testo da passare agli autori, non inviato)

> `recovery.compatible_versions()` hides Sonoma, Sequoia and Tahoe for every Intel CPU below 7th gen
> (`min_gen=7`). Apple's cut-off there is about the *integrated* graphics; a Skylake desktop (e.g. i7-6700K)
> whose display is driven by a supported AMD card (Polaris 67DF, Vega, Navi) runs those releases fine: the
> Polaris kexts (AMD9500Controller, AMDRadeonX4000) are still in macOS 26, and so is the Kaby Lake framebuffer
> used to spoof the HD 530 headless. Suggestion: for `platform == "desktop"` with `dgpu_vendor == "amd"` (or no
> iGPU), allow gen 4-6 up to Tahoe, and pick an SMBIOS that the chosen release supports: iMac18,3 or MacPro7,1
> for Ventura, iMac19,1 or MacPro7,1 for Sonoma/Sequoia, MacPro7,1 for Tahoe (with the iGPU disabled). Today
> Ventura is built with iMac17,1, which Apple dropped in Ventura: it boots only thanks to `-no_compat_check`,
> and OTA updates (and possibly the installer) need `revpatch=sbvmm`, which is added only when no GPU is
> supported. Minor: `efi_check` compares the ig-platform-id with the pre-Ventura value (`00001219`) and warns
> about the correct Ventura spoof `03001259`.

## Cose da chiedere al proprietario del PC

Elenco in `STATO-DEI-LAVORI.md` § 3.9, punto «Da chiedere».
