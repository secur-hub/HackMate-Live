#!/bin/bash
# Excel che ogni tanto resta su «Avvio in corso…» (giri 53184924132 e 53203240412: 2 volte su una cinquantina). Lo carica vero.sh, PARTE=fermo.
# Centinaia di aperture a turno, sullo stesso Mac, con Wine già acceso come quando lo tiene pronto l'app:
#   vecchia       il motore dell'app VECCHIA, con le sue variabili
#   nuova         il motore nuovo, con le variabili che mette l'app
#   senza-vulkan  lo stesso, ma il caricatore di Vulkan non trova MoltenVK
#   senza-cache   lo stesso, senza le cache dei caratteri e dei certificati
# A ogni blocco: dove stanno i fili (sample e winedbg), finestre e foto; poi si riparte da una copia pulita dell'ambiente.
con() { # variante programma argomenti: nell'ambiente e con il motore di quella variante
  local v=$1; shift
  ( m="$T/nuova.app/Contents/Resources/motore" WINEPREFIX="$T/pfx-nuova"; [ "$v" != vecchia ] || { m="$T/vecchia.app/Contents/Resources/motore"; WINEPREFIX="$T/pfx-vecchia"; }
    export WINEPREFIX WINEMSYNC=1 WINEDLLOVERRIDES='winemenubuilder.exe=d' WINEDEBUG=fixme-all DOTNET_DISABLE_GUI_ERRORS=1 HML_AMBIENTE=Programmi WINEDLLPATH_FIRST="$m/lib/wine-wined3d"
    [ -z "${LIBRERIA:-}" ] || export DYLD_INSERT_LIBRARIES="$LIBRERIA"
    [ "$v" = vecchia ] || export WINE_SERVIZI_DOPO=1
    case $v in nuova|senza-vulkan) export WINE_CACHE_CARATTERI=1 WINE_CACHE_CERTIFICATI=1 ;; esac
    [ "$v" != senza-vulkan ] || export VK_DRIVER_FILES=/dev/null VK_ICD_FILENAMES=/dev/null
    cd "$WINEPREFIX" && exec "$m/bin/$1" "${@:2}" ); }
finestre_con() { entro 40 con "$1" wine "$N/office/ufficio.exe" finestre 2> /dev/null < /dev/null | tr -d '\r' > "$T/finestre.txt"; }
excel_pid() { pgrep -f 'Office16.EXCEL.EXE' | head -1; }
dove_fermo() { # variante numero
  local p w i; p=$(excel_pid); echo "== FERMO $1, apertura $2"; cut -c1-170 "$T/finestre.txt"; fotografa "fermo-$1-$2"
  for i in 1 2; do ps -o pid=,stat=,time=,%cpu= -p "$p"; sample "$p" 3 -file "$T/campione-$i.txt" > /dev/null 2>&1; sleep 3; done
  echo "-- fili: $(grep -cE '^ +[0-9]+ Thread_' "$T/campione-2.txt")"; sed -n '/Sort by top of stack/,/^$/p' "$T/campione-2.txt" | cut -c1-120 | head -14
  echo "-- i fili, le funzioni con un nome"; sed -n '/^Call graph/,/^Total number/p' "$T/campione-2.txt" | grep -E 'Thread_|\(in (win32u|winemac|opengl32|winevulkan|libMoltenVK|libvulkan|Metal|ntdll|ws2_32|CoreText|AppKit|IOSurface|opengl-processore|libsystem_pthread)' | sed -E 's/  \[0x[0-9a-f,x]*\]//g; s/ \+ [0-9]+//g' | cut -c1-170 | head -260
  w=$(con "$1" wine winedbg --command 'info proc' 2> /dev/null < /dev/null | tr -d '\r' | grep -i 'excel' | awk '{print $1}' | tr -d '=>' | head -1); echo "-- winedbg, processo $w"
  [ -z "$w" ] || entro 120 con "$1" wine winedbg --command 'bt all' "0x$w" 2> /dev/null < /dev/null | tr -d '\r' | awk '/^Backtracing/ {n = 0; print; next} /^ *=?>?[0-9]+ / {if (n++ < 9) print}' | cut -c1-150 | head -520
}
pulita() { rm -rf "$T/pfx-$1"; cp -cR "$T/pulita-$1" "$T/pfx-$1"; }
spegni_con() { con "$1" wineserver -k; con "$1" wineserver -w; }
vero_fermo() {
  local v n=0 t0 t i x quale; ditto "$APP" "$T/nuova.app"; hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$VECCHIA" && ditto "$T/dmg/Programmi Windows.app" "$T/vecchia.app" && hdiutil detach -quiet "$T/dmg" || { no "app di prima"; return; }
  installa_vero || return; chiudi_app; apri_vero Word prima; pagine Word 100 || return; chiudi_vero Word prima; apri_vero Excel prima; pagine Excel 30 || return; chiudi_vero Excel prima; spegni; WINEPREFIX="$B/Programmi" "$APP/Contents/Resources/motore/bin/wineserver" -w
  sessione "due ambienti uguali"; cp -cR "$B/Programmi" "$T/pulita-nuova"; cp -cR "$B/Programmi" "$T/pulita-vecchia"; pulita nuova; pulita vecchia; con vecchia wine wineboot -u > /dev/null 2>&1; spegni_con vecchia; rm -rf "$T/pulita-vecchia"; cp -cR "$T/pfx-vecchia" "$T/pulita-vecchia"
  cmp "$T/pfx-vecchia/drive_c/windows/system32/crypt32.dll" "$T/vecchia.app/Contents/Resources/motore/lib/wine/x86_64-windows/crypt32.dll" && echo "ambiente vecchio aggiornato"; : > "$T/conta.txt"; t0=$(date +%s)
  while [ $(($(date +%s) - t0)) -lt "${SECONDI_FERMO:-5400}" ]; do n=$((n + 1)); for v in vecchia nuova senza-vulkan senza-cache; do
    quale=nuova; [ $v != vecchia ] || quale=vecchia; con $v wineserver -p600 2> /dev/null; con $v wine 'C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE' > "$T/excel.log" 2>&1 < /dev/null &
    t=$(ora_ms); x=
    while i=$(passati "$t" | cut -d. -f1); [ "$i" -lt 100 ]; do finestre_con $v; if grep -q '\[NUIDialog\]' "$T/finestre.txt"; then x=pagina; break; fi; if grep -q '\[XLMAIN\]' "$T/finestre.txt" && ! grep -q '\[MsoSplash\]' "$T/finestre.txt"; then x=aperto; break; fi; sleep 1; done
    i=$(passati "$t"); [ -n "$x" ] || { x=fermo; if [ -n "$(excel_pid)" ]; then dove_fermo $v $n; else x=uscito; echo "== $v, apertura $n: Excel è uscito da solo"; tail -5 "$T/excel.log" | cut -c1-160; fi; }
    echo "$v $x $i" >> "$T/conta.txt"; [ $x != pagina ] || { echo "== $v, apertura $n: una pagina, non premo niente"; grep NUIDialog "$T/finestre.txt" | cut -c1-150; fotografa "pagina-$v-$n"; }
    sleep 2; pkill -9 -f 'Office16.EXCEL.EXE'; sleep 1; [ $x = aperto ] || { spegni_con $v; pulita $quale; }
  done; [ $((n % 10)) != 0 ] || echo "  giro $n: $(awk '{k[$1 " " $2]++} END {for (i in k) printf "%s=%d; ", i, k[i]}' "$T/conta.txt")"; done
  for v in vecchia nuova senza-vulkan senza-cache; do nota "$v: $(awk -v v=$v '$1 == v {k[$2]++; n++} END {printf "aperture %d", n; for (i in k) printf ", %s %d", i, k[i]}' "$T/conta.txt"); tempo mediano $(awk -v v=$v '$1 == v && $2 == "aperto" {print $3}' "$T/conta.txt" | sort -n | awk '{a[NR] = $1} END {print a[int((NR + 1) / 2)]}') s"; done
  spegni_con vecchia; spegni_con nuova
}
vero_fermo2() { vero_fermo; }
