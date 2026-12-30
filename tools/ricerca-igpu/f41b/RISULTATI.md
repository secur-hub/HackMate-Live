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
- Il metodo +0x10 di W è `f_1befec` = `mov rax,[rdi+8]; ret`: restituisce obj. **Quindi X = obj.**
- obj è [this+0x60] di `f_12075e`, un metodo virtuale di disegno (chiama [this]+0x1d8 per avere il renderer, poi f_1bc356,
  poi f_bbe50). L'altro chiamante, `f_37878e`, prima fa `or word [obj+0x420], 0x800`.
- In QuartzCore contesto+0x280 si scrive solo all'inizio del disegno (f_1bc356, f_1bc5d6) e non si rimette a zero dopo il
  frame. L'unico azzeramento con costante è in `f_9a374`, alla fine di un ciclo che libera una lista.

## Quale classe ha X

In QuartzCore le vtable trovate dai costruttori sono 452. Sette hanno più di 126 caselle e nessuna ha 0 al posto 126:
- i contesti di disegno (168 o 179 caselle; tra i costruttori c'è `f_27d3c7`, l'inizializzazione del contesto Metal vista da
  F41c): qui il posto 126 è `f_13dcae`, una funzione grossa (5750 byte), non una domanda;
- una famiglia da 296/318 caselle (scritte da `f_10003e` e `f_35d547`): qui il posto 126 è `f_103376` = `xor eax,eax; ret`,
  cioè una domanda «supporta…?» che di base risponde false, e il posto +0x10 legge due double da this+0x6588 (un
  oggetto di più di 26 KB).
X è quasi certamente di questa seconda famiglia, o di una sua sottoclasse. Lo confermano tre cose: le tabelle stanno vicino alle
costanti `_kCADisplayMode...`, il costruttore `f_35d547` legge un dizionario (objectForKeyedSubscript:, unsignedIntegerValue,
doubleValue) e calcola 1/valore (una frequenza), e l'oggetto è grande più di 26 KB. È con ogni probabilità
CA::WindowServer::Display o un suo parente stretto. `f_10003e` è il suo distruttore: rimette prima `vt 0x2ff80348`, poi la
base `vt 0x2ff83ec0`. In tutte e due il posto 126 è f_103376, che risponde false.

Lo 0 al posto 126 non si trova scritto in nessuna vtable:
- in QuartzCore no (452 tabelle trovate dai costruttori);
- in SkyLight, 822 tabelle trovate dai costruttori: 4 sono lunghe più di 126 caselle, con al posto 126 funzioni vere o
  __cxa_pure_virtual. Una chiamata a __cxa_pure_virtual darebbe un abort «pure virtual function called», non un salto a 0;
- in CoreDisplay nessuna tabella è così lunga;
- nel resto della cache gli 0 trovati con l'RTTI sono falsi positivi, dovuti ai limiti sbagliati delle tabelle.

## Conclusione: quasi certamente un oggetto display già liberato (use-after-free)

Il codice di QuartzCore è lo stesso sul NUC, sul PC con HD 530 e nel simulatore. Lo 0 non esiste in nessuna vtable. Il
contesto di disegno conserva W in contesto+0x280 anche dopo il frame, e W conserva il puntatore al display. Se il display
viene distrutto e ricreato (hotplug o riaddestramento del collegamento HDMI, più frequenti con l'LSPCON del NUC) mentre il
contesto resta vivo, al primo filtro colore (tipo 0x7b: vibrancy del pannello Suono, Telegram) disegnato con quel contesto
senza ripassare da f_1bc356, X è memoria liberata. Il «posto 126» letto da memoria riusata vale 0 e si salta a 0. Questo
spiega anche gli uptime diversi dei 4 crash (430-2200 s) e perché il simulatore, con un display stabile, non cade.

Non è un metodo di Metal che manca: HMLMetalAdattatore non c'entra con questa chiamata. La correzione che lascia Metal acceso
va cercata dal lato del display: evitare che il display venga distrutto e ricreato sul NUC (hotplug o riaddestramenti spuri
dell'LSPCON, nel framebuffer o in HMLGraficaIntel). Per verificarla: nel simulatore, hotplug HDMI ripetuti e poi pannello
Suono e Telegram con Metal acceso.

## Altri dettagli utili

- `f_1bc5d6`, oltre a scrivere contesto+0x280, accende il bit 2 di contesto+0x638. È lo stesso bit che prepare_one_filter
  controlla subito dopo la chiamata a NULL (`test byte [ctx+0x638], 2`). Un terzo percorso verso f_1bc2e8 è `f_35b594`
  (obj = [[rdi+8]+0x40]+0x60).
- Il distruttore del display (`f_10003e`, chiamato dai distruttori virtuali f_100460 e f_10046a) chiama prima [this]+0x908 e
  `f_1003d8`, che libera la lista in +0x6508. Nella parte letta non si vede un rilascio di W (obj+0x148) né un azzeramento di
  contesto+0x280. Non l'ho dimostrato fino in fondo: manca la prova che a W non resti un puntatore al display liberato.
- `f_9a374` azzera un campo +0x280 dopo aver liberato una lista di nodi {valore, successivo}. Da come usa +0x210 e +0x568
  sembra un'altra struttura, non il contesto.

## Run (prova-f41b-filtro.yml, ramo prova/f41b)

- 52812801695 annullata (prima versione dello script), 52813791481 annullata (percorso del qcow2 sbagliato).
- 52816912387 riuscita: le due copie hanno la stessa cache, chiamata e condizioni uguali.
- 52820117375 (copia 0.1.5 riuscita, il resto annullato): le vtable lunghe di QuartzCore e il setter f_2236cc.
- 52822627731 riuscita: f_1bc2e8 e W.
- 52826347111 fallita: la @ non era tra i caratteri ammessi negli argomenti.
- 52832005738 riuscita: X = obj, distruttore e costruttore del display, SkyLight e CoreDisplay.
- 52834780134 riuscita: chi svuota contesto+0x280 e obj+0x148, distruttore del display.
