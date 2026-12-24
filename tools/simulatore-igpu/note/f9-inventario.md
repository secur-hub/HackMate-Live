# F9: che cosa arriva ai motori quando WindowServer compone la scrivania con Metal

Prove `prova-igpu-macos` dal ramo `prova/f9`, copia di Anathema 0.1.0 (`copia_da=51178794578`), `metal=si-iop`, 30 minuti,
macchina AMD. Il simulatore ha `inventario=on` (righe «inv», codice in `hml-igd-inv.h`). Solo numeri e testo: niente
immagini, niente byte dei kernel di Apple (dei kernel ci sono solo indirizzi, lunghezze e impronte FNV-1a).

| run | modello | opzioni del simulatore | schermo alla fine |
|---|---|---|---|
| `51640447938` | cfl | `inventario=on` | 0%, cambiato 2 volte |
| `51640465010` | cfl | `inventario=on,blitter=on` | 0%, cambiato 2 volte |
| `51651893938` | cfl | `inventario=on,blitter=on,disegno-3d=on` (disegno 3D di F10) | **97-98% su un'immagine (3-13 colori), 14-15% sull'altra (23-27 colori)**, cambiato 26 volte |
| `51661817706` | skl (HD 530) | come sopra | **98-99% su un'immagine (3-4 colori), 2-3% sull'altra (24 colori)**, cambiato 21 volte |

In tutte: `CompositorMetal`, nessun panic, nessun crash di WindowServer, 12.000-18.000 command buffer senza errori.

## In breve

- **La scrivania passa tutta dal 3D.** Nessun blit scrive sullo schermo. Le immagini dello schermo (4 a rotazione, X-tiled,
  1920x1080, passo 7680, formato 4 = 8:8:8:8) sono il render target `BT[0]` dei `3DPRIMITIVE` del motore `rcs`.
- **Il blitter (`bcs`) carica le texture.** Fa solo `XY_FAST_COPY_BLT` (2.713 in 30 minuti; un solo `XY_SRC_COPY_BLT`):
  copie da superfici lineari (le IOSurface disegnate dal processore) verso texture Y-tiled, che poi i disegni leggono
  come `BT[1]`. Esempi: 1024x1024 e 896x1024 (più 1024x56 e 896x56) da una superficie con passo 7680, cioè un'immagine
  1920x1080 spezzata in quattro texture; righe 512x1 (passo 2048); atlanti 4096x2560 a 8 e 16 bit; piccole 128x16 a 8 bit.
  Qualche copia va al contrario, da Y a lineare (384x326, 384x398, 384x474).
- **Il blitter da solo non accende niente:** con `blitter=on` i blit sono eseguiti (circa 25 milioni di punti) ma lo
  schermo resta allo 0%, perché lo scrive solo il 3D. Solo il 5% dei punti copiati ha un colore non nero (1,3 milioni su
  24,8 milioni, run `51651893938`): molte IOSurface sono ancora vuote o nere quando vengono caricate.
- **Con il blitter e il disegno 3D di F10 insieme lo schermo si accende**: 97-98% dei punti su un'immagine con cfl,
  98-99% con skl (HD 530). I colori sono pochi (3-27): è un riempimento grosso più qualche dettaglio, non ancora la
  scrivania vera. Le due immagini che si alternano restano molto diverse (98% e 2-15%), perché WindowServer ridisegna
  solo le zone cambiate e alcuni disegni il simulatore li salta.
- Con skl (`51661817706`): 509.925 `3DPRIMITIVE` in 30 minuti, 323.993 disegnati da `disegno-3d`, 136.735 sullo
  schermo; 934 blit eseguiti; nessun panic.

## Comandi ricevuti (run `51640465010`, cfl, dall'inizio fino a 1.739 s)

`rcs`, i più usati: `MI_NOOP` 9.634.675; `3DSTATE_VF_INSTANCING` (7849) 1.999.194; `PIPE_CONTROL` 1.039.834;
`3DPRIMITIVE` 768.378; `3DSTATE_VF_TOPOLOGY` (784b) 768.029; `3DSTATE_VERTEX_BUFFERS` 763.600; `3DSTATE_CONSTANT_VS`
763.335; `3DSTATE_BLEND_STATE_POINTERS` 708.785; `3DSTATE_PS_BLEND` (784d) 708.783; `3DSTATE_RASTER` (7850) 703.922;
7855 (sconosciuto) 703.465; `3DSTATE_BINDING_TABLE_POINTERS_PS` 700.738; `3DSTATE_CONSTANT_PS` 691.005; `3DSTATE_WM`,
`3DSTATE_SBE`, `3DSTATE_SBE_SWIZ`, `3DSTATE_PS`, `3DSTATE_PS_EXTRA` circa 683.000 ciascuno; `3DSTATE_VS` 637.659;
`3DSTATE_VERTEX_ELEMENTS` 629.174; `3DSTATE_SCISSOR_STATE_POINTERS` 585.536; `MI_LOAD_REGISTER_IMM` 281.688;
`3DSTATE_INDEX_BUFFER` 204.646; `MI_STORE_REGISTER_MEM` 188.168; `MI_BATCH_BUFFER_START` 22.539;
`STATE_BASE_ADDRESS` 15.477; `PIPELINE_SELECT` 15.476. **Nessun `GPGPU_WALKER`/`MEDIA_OBJECT` per la composizione** (3 lavori
di calcolo in tutta la prova); `3DSTATE_WM_HZ_OP` (7852) non è fra i 60 comandi più usati.

`bcs`: `MI_FLUSH_DW` 10.929, `MI_STORE_REGISTER_MEM` 10.856, `MI_REPORT_HEAD` 5.432, `MI_BATCH_BUFFER_START`/`END` 2.714,
**`XY_FAST_COPY_BLT` 2.713**, `XY_SRC_COPY_BLT` 1, `MI_LOAD_REGISTER_IMM` 1 (`BCS_SWCTRL` = 2: sorgente Y per
`XY_SRC_COPY_BLT`). Gli altri motori (vcs, vecs) non ricevono niente durante la composizione.

## Le superfici

- **Piano dello schermo** (pipe A, piano 1): prima l'immagine del firmware a GGTT 0 (lineare), poi 4 immagini X-tiled a
  rotazione: GGTT 0x403a8000, 0x40b91000, 0x4137a000 e una quarta che cambia fra le prove (0x45d7b000, 0x45bad000), 2.085
  pagine ciascuna. I cambi sono circa 27.000-28.000 in 30 minuti, tutti con `PLANE_SURF` (nessun `MI_DISPLAY_FLIP`).
- **Chi le scrive:** solo i `3DPRIMITIVE` di `rcs`, con l'immagine come `BT[0]` (render target). In 30 minuti le due immagini
  più usate sono `BT[0]` di circa 95.000 disegni ciascuna (run `51640465010`). I disegni che scrivono altrove usano render
  target piccoli Y-tiled, per esempio 64x64 e 128x128 B8G8R8A8 (0xc0), cioè ombre e riquadri preparati prima.
- **Texture lette:** `BT[1]` (e oltre). Quelle caricate dal blitter sono Y-tiled, 32 bit (B8G8R8A8), 8 o 16 bit per le maschere
  e gli atlanti.
- Le voci della binding table oltre a quelle usate dal kernel contengono valori senza senso (per esempio `f6125001`), da non
  leggere: conta solo il numero di voci del kernel.

## Stato e disegni (per F10)

- `STATE_BASE_ADDRESS`: generale = dinamico = istruzioni nello stesso buffer (per esempio 0x40bd1000), superfici in un altro
  (0x40d51000), tutto in PPGTT. **I kernel cambiano indirizzo a ogni disegno**: sono copiati nell'heap delle istruzioni del
  command buffer. Riconoscerli per impronta, non per indirizzo. Per hash i kernel sono pochi: **VS 17, PS 55** (analisi di
  `disegno-3d` nel run `51651893938`); i più usati: PS `38e6161a6b2b98dc` (16 byte, solo la scrittura del render target),
  PS `99e404dd2f884877` (64 byte), VS `9c499d2fea0b3a07` (280 byte), VS `55525085978838ea` (264 byte).
- I kernel finiscono con `SENDS` (0x33) con EOT, non solo con `SEND`: chi cerca la fine del kernel deve contare anche
  0x33/0x34.
- Vertici dei quadrati della composizione: vertex buffer 1 con passo 48 byte (0x30); elemento 0 = `R32G32B32A32_FLOAT` a +0,
  la posizione; spesso già in punti dello schermo (per esempio (0, 1050, 0, 1) e (1920, 1050, 0, 1)), altre volte con la
  matrice di Core Animation nelle costanti del VS (0,001042 = 2/1920 e 0,001852 = 2/1080); elemento a +16 o +24
  `R32G32_FLOAT` (0x85) per le coordinate della texture; elemento a +0x20 `R8G8B8A8_UNORM` (0xc7), il colore. Disegni da 6
  vertici (due triangoli, `TRILIST`), a volte 48-54.
- Drawing rectangle sempre 0,0-3fff,3fff; il taglio vero è nello scissor.

## Che cosa resta

- Il blitter (`blitter=on`) è pronto e fa la sua parte: serve a chi disegna il 3D, perché riempie le texture. Yf e Ys non
  servono (mai visti).
- Il resto lo fa il disegno 3D (F10, `disegno-3d=on`): i colori sono ancora pochi, quindi il blend, le maschere a 8 bit e le
  texture vanno guardati lì. Il 5% di punti non neri nelle sorgenti dei blit fa pensare che una parte delle IOSurface non
  sia ancora disegnata quando viene caricata, oppure che le finestre arrivino per un'altra strada (texture lette
  direttamente dalla memoria lineare, senza blit).
