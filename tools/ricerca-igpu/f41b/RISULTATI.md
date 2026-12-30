# F41b: che cosa chiama QuartzCore in prepare_one_filter+2040 (WindowServer che cade sul NUC8 BE con Metal)

Solo testo: nomi, offset e poche istruzioni. Le copie di macOS si aprono solo dentro le run (`prova-f41b-filtro.yml`,
`filtro-origine.py`). QuartzCore non ha i simboli locali (nella cache manca il file .symbols) ed è compilato senza RTTI.
Per questo le funzioni sono indicate come `f_OFFSET`, cioè offset nell'immagine come nei rapporti d'arresto, e le
tabelle virtuali (vtable) come `vt OFFSET`.

## Le due copie hanno la stessa cache

- Copia 0.1.5 (run 52402174656) e copia d7a1104 (run 51586887077): tutte e due sono macOS 27.3 (26C62), con la cache di dyld
  x86_64 che ha UUID `2faf0e8b21093e8da587e0885e369d8f`.
- QuartzCore è la 1223.20.11, UUID `37ce94f3c0d93b709b4fa3b4f9ea2ef3`, lo stesso dei rapporti del NUC. Inizia a 0x7ff8110e1000.
- I rapporti delle due copie sono uguali riga per riga. Il codice e le condizioni non cambiano tra le due copie, quindi la
  differenza tra il NUC (cade) e il PC con HD 530 (va) nasce mentre il sistema gira.

## La chiamata a NULL

prepare_one_filter è `f_1d0b16` (3170 byte). Al ritorno +2040 (0x1d130e) le istruzioni sono:

    +2000  mov rax, [rsi]          ; Renderer& -> contesto
    +2003  mov rdi, [rax+0x280]    ; W, un involucro appeso al contesto
    +2012  test rdi,rdi / je       ; senza W il ramo si salta
    +2017  mov rax,[rdi]; call [rax+0x10]   ; X = W->metodo+0x10
    +2023  test rax,rax / je
    +2034  call [rcx+0x3f0]        ; X->posto 126: sul NUC vale 0 (rip=0)
    +2040  test al,al              ; restituisce un bool

Il blocco prima confronta il tipo di filtro con 0x7b e prepara una matrice di colore: è un filtro colore.
`f_1d09e2` (prepare_filters) chiama f_1d0b16 in un ciclo, ed è chiamata da `f_a1d47` (prepare_layer_image).

## Che cosa c'è in contesto+0x280

- `f_1bc2e8(obj)` crea W solo la prima volta e lo tiene in obj+0x148. W occupa 16 byte (malloc_type) e contiene
  una vtable corta (`vt 0x2ff848d8`, 13 caselle, a partire da f_1befa6) e un puntatore a obj.
- `f_1bc356` e `f_1bc5d6` scrivono renderer->contesto->+0x280 = f_1bc2e8(obj). f_1bc5d6 salva e cambia anche contesto+0x3c0.
  Le chiamano `f_12075e`/`f_37878e` e `f_120676`/`f_3786fa`, con obj = [r15+0x60] del chiamante.
- `f_2236cc` è un setter da 16 byte (`mov rax,[rdi]; mov [rax+0x280], rsi`). Nessuno lo chiama direttamente.

## Quale classe ha X

In QuartzCore le vtable trovate dai costruttori sono 452. Sette hanno più di 126 caselle e nessuna ha 0 al posto 126:
- i contesti di disegno (168 o 179 caselle; tra i costruttori c'è `f_27d3c7`, l'inizializzazione del contesto Metal vista da
  F41c): qui il posto 126 è `f_13dcae`, una funzione grossa (5750 byte), non una domanda;
- una famiglia da 296/318 caselle (costruttori `f_10003e` e `f_35d547`): qui il posto 126 è `f_103376` = `xor eax,eax; ret`,
  cioè una domanda «supporta…?» che di base risponde false, e il posto +0x10 legge due double da this+0x6588 (un
  oggetto di più di 26 KB).
X è quasi certamente di questa seconda famiglia, o di una sua sottoclasse.

Lo 0 al posto 126 non si trova scritto in nessuna vtable di QuartzCore. Nel resto della cache (CoreDisplay, SkyLight, Metal,
CoreImage e tutta la cache) gli 0 trovati con l'RTTI sono falsi positivi, dovuti ai limiti sbagliati delle tabelle.
