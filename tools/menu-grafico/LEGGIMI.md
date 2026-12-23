# Menu di avvio grafico

Un programma UEFI a sé che mostra le voci di avvio come OpenCanopy di OpenCore: icone in fila, la scelta incorniciata,
sfondo e carattere del tema. Il disegno è quello di UnixWrap NextGen (vedi `LICENZE.md`); lettura delle voci, tastiera e
avvio dei programmi sono scritti qui.

**Non è ancora nella ISO** e non sostituisce il menu di OpenCore: è pronto per quando servirà, per esempio per scegliere
da una sola chiavetta fra macOS, Windows e HackMate-Live. Provato solo in QEMU, mai su un PC vero.

## Uso

Sulla partizione EFI:

- `EFI\BOOT\BOOTX64.EFI`: il menu (`hml-menu.efi`);
- `EFI\hml-menu\menu.cfg`: le voci;
- `EFI\hml-menu\Resources\Image\<tema>` e `Resources\Font`: un tema di OpenCore, da OcBinaryData.

```text
root=\EFI\hml-menu\Resources
theme=Acidanthera\GoldenGate
attesa=0
voce=macOS|apple|\EFI\OC\OpenCore.efi
voce=Windows|windows|\EFI\Microsoft\Boot\bootmgfw.efi
```

Il tipo è `apple`, `windows` o `altro`. Il file si cerca prima sul disco del menu, poi sugli altri. `attesa` sono i secondi
prima di avviare la prima voce da soli (0: aspetta sempre). Tasti: frecce e Invio, oppure il numero. Senza tema, o se lo
schermo grafico manca, le voci compaiono come testo. Il menu non scrive niente sui dischi.

Senza Secure Boot: il file non è firmato.

## Costruire e provare

```sh
rustup target add x86_64-unknown-uefi
cargo build --release --locked
```

`prova.py` lo avvia in QEMU con e senza tema e fotografa lo schermo; lo lancia il workflow `prova-menu-grafico`.
