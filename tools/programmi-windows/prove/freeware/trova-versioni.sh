#!/bin/bash
# Su Linux (computer di GitHub): per ogni programma di elenco.tsv senza impronta trova l'ultima versione sul sito ufficiale,
# la scarica in una cartella temporanea, ne calcola la sha256 (confrontata con quella pubblicata dal progetto, se c'è)
# e la cancella subito. Scrive l'elenco con versione, indirizzo e impronta fissati: lo si copia a mano nel repository.
#   trova-versioni.sh elenco.tsv USCITA.tsv
# I file scaricati non restano da nessuna parte: solo il testo dell'elenco.
set -uo pipefail
IN=$1 OUT=$2; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
pagina() { curl -fsSL --retry 3 -A "$UA" "$1"; }
ultimo() { sort -V | tail -1; }

# gh:progetto:regex  ->  versione url digest
gh_rel() {
  local r=$1 re=$2 j
  j=$(gh api "repos/$r/releases/latest") || return 1
  jq -r --arg re "$re" '.tag_name as $t | [.assets[] | select(.name|test($re))][0] | select(.) | [$t, .browser_download_url, (.digest // "-" | sub("^sha256:"; ""))] | @tsv' <<< "$j" | grep . && return 0
  echo "  $r $(jq -r .tag_name <<< "$j"): $(jq -r '[.assets[].name] | join(" ")' <<< "$j" | cut -c1-600)" >&2; return 1
}
# sf:progetto:cartella:regex -> versione url -
sf_rel() {
  local p=$1 d=$2 re=$3 n l
  l=$(pagina "https://sourceforge.net/projects/$p/rss?path=$d&limit=200" | grep -oE "https://sourceforge\.net/projects/$p/files/[^<\"]*/download" | grep -E "/$re/download" | sed 's|/download$||' | sort -u)
  n=$(echo "$l" | sed 's|.*/||' | ultimo); [ -n "$n" ] || return 1
  l=$(echo "$l" | grep "/$n\$" | head -1)
  printf '%s\t%s\t-\n' "$(echo "$n" | grep -oE '[0-9]+(\.[0-9]+)+' | head -1)" "https://downloads.sourceforge.net/project/$p/${l#https://sourceforge.net/projects/$p/files/}"
}
risolvi() { # fonte -> versione<TAB>url<TAB>impronta-pubblicata
  local f=$1 v n s
  case $f in
    gh:*) IFS=: read -r _ r re <<< "$f"; gh_rel "$r" "$re" ;;
    sf:*) IFS=: read -r _ p d re <<< "$f"; sf_rel "$p" "$d" "$re" ;;
    vlc) n=$(pagina https://download.videolan.org/pub/videolan/vlc/last/win64/ | grep -oE 'vlc-[0-9.]+-win64\.exe' | head -1); v=$(echo "$n" | grep -oE '[0-9]+(\.[0-9]+)+')
         s=$(pagina "https://download.videolan.org/pub/videolan/vlc/$v/win64/$n.sha256" | grep -oE '^[0-9a-f]{64}'); printf '%s\t%s\t%s\n' "$v" "https://download.videolan.org/pub/videolan/vlc/$v/win64/$n" "${s:--}" ;;
    sumatra) n=$(pagina https://www.sumatrapdfreader.org/download-free-pdf-viewer | grep -oE '/dl/rel/[0-9.]+/SumatraPDF-[0-9.]+-64-install\.exe' | head -1)
         v=$(echo "$n" | cut -d/ -f4); printf '%s\t%s\t-\n' "$v" "https://www.sumatrapdfreader.org$n" ;;
    gimp) d=$(pagina https://download.gimp.org/gimp/ | grep -oE 'href="v[0-9]+\.[0-9]+/"' | grep -oE '[0-9]+\.[0-9]+' | ultimo)
         n=$(pagina "https://download.gimp.org/gimp/v$d/windows/" | grep -oE 'gimp-[0-9.]+-setup(-[0-9]+)?\.exe' | sort -u | ultimo); v=$(echo "$n" | sed -E 's/gimp-([0-9.]+)-setup(-([0-9]+))?\.exe/\1\2/')
         s=$(pagina "https://download.gimp.org/gimp/v$d/windows/SHA256SUMS" 2>/dev/null | awk -v n="$n" '$2==n || $2=="*"n {print $1}'); printf '%s\t%s\t%s\n' "$v" "https://download.gimp.org/gimp/v$d/windows/$n" "${s:--}" ;;
    libreoffice) v=$(pagina https://download.documentfoundation.org/libreoffice/stable/ | grep -oE 'href="[0-9]+(\.[0-9]+)+/"' | grep -oE '[0-9]+(\.[0-9]+)+' | ultimo)
         n="https://download.documentfoundation.org/libreoffice/stable/$v/win/x86_64/LibreOffice_${v}_Win_x86-64.msi"; s=$(pagina "$n.sha256" | grep -oE '^[0-9a-f]{64}' | head -1); printf '%s\t%s\t%s\n' "$v" "$n" "${s:--}" ;;
    putty-msi|putty-32) v=$(pagina https://the.earth.li/~sgtatham/putty/latest/w64/ | grep -oE 'putty-64bit-[0-9.]+-installer\.msi' | head -1 | grep -oE '[0-9]+\.[0-9]+')
         [ "$f" = putty-msi ] && n="w64/putty-64bit-$v-installer.msi" || n=w32/putty.exe
         s=$(pagina "https://the.earth.li/~sgtatham/putty/$v/sha256sums" | awk -v n="$n" '$2==n || $2=="*"n {print $1}'); printf '%s\t%s\t%s\n' "$v" "https://the.earth.li/~sgtatham/putty/$v/$n" "${s:--}" ;;
    cpuz) n=$(pagina https://www.cpuid.com/softwares/cpu-z.html | grep -oE 'cpu-z_[0-9.]+-en\.zip' | sort -uV | tail -1); [ -n "$n" ] || return 1
         printf '%s\t%s\t-\n' "$(echo "$n" | grep -oE '[0-9]+(\.[0-9]+)+')" "https://download.cpuid.com/cpu-z/$n" ;;
    keepass) v=$(pagina https://keepass.info/download.html | grep -oE 'KeePass-2\.[0-9]+-Setup\.exe' | sort -uV | tail -1 | grep -oE '2\.[0-9]+'); [ -n "$v" ] || return 1
         printf '%s\t%s\t-\n' "$v" "https://downloads.sourceforge.net/project/keepass/KeePass%202.x/$v/KeePass-$v-Setup.exe" ;;
    qbittorrent) v=$(pagina https://www.qbittorrent.org/download | grep -oE 'qbittorrent_[0-9.]+_x64_setup\.exe' | sort -uV | tail -1 | grep -oE '[0-9]+(\.[0-9]+)+'); [ -n "$v" ] || return 1
         printf '%s\t%s\t-\n' "$v" "https://downloads.sourceforge.net/project/qbittorrent/qbittorrent-win32/qbittorrent-$v/qbittorrent_${v}_x64_setup.exe" ;;
    everything) n=$(pagina https://www.voidtools.com/downloads/ | grep -oE 'Everything-[0-9.]+\.x86-Setup\.exe' | head -1); printf '%s\t%s\t-\n' "$(echo "$n" | grep -oE '[0-9]+(\.[0-9]+)+')" "https://www.voidtools.com/$n" ;;
    irfanview) n=$(pagina https://www.irfanview.com/main_download_engl.htm | grep -oE 'iview[0-9]+_setup\.exe' | head -1); v=$(echo "$n" | grep -oE '[0-9]+' | head -1)
         printf '%s\t%s\t-\n' "${v:0:1}.${v:1}" "https://www.irfanview.info/files/$n" ;;
    firefox) v=$(pagina https://product-details.mozilla.org/1.0/firefox_versions.json | jq -r .LATEST_FIREFOX_VERSION); n="win64/it/Firefox Setup $v.exe"
         s=$(pagina "https://download-installer.cdn.mozilla.net/pub/firefox/releases/$v/SHA256SUMS" | awk -v n="$n" '{h=$1; $1=""; sub(/^ +/, ""); if ($0==n) print h}')
         printf '%s\t%s\t%s\n' "$v" "https://download-installer.cdn.mozilla.net/pub/firefox/releases/$v/win64/it/Firefox%20Setup%20$v.exe" "${s:--}" ;;
    *) return 1 ;;
  esac
}

ok=0 no=0
while IFS= read -r riga; do
  case $riga in '#'*|'') echo "$riga" >> "$OUT"; continue ;; esac
  IFS=$'\t' read -r id nome bit tipo fonte versione url sha resto <<< "$riga"
  if [ "$sha" != - ]; then echo "$riga" >> "$OUT"; continue; fi
  if ! r=$(risolvi "$fonte") || [ -z "$r" ]; then echo "NO   $id: versione non trovata ($fonte)"; no=$((no + 1)); echo "$riga" >> "$OUT"; continue; fi
  IFS=$'\t' read -r v u pubblicata <<< "$r"
  if ! curl -fsSL --retry 4 -A "$UA" -o "$T/file" "$u"; then echo "NO   $id: $u non si scarica"; no=$((no + 1)); echo "$riga" >> "$OUT"; continue; fi
  s=$(sha256sum "$T/file" | cut -c1-64); m=$(( $(stat -c %s "$T/file") / 1048576 )); tf=$(file -b "$T/file" | cut -c1-60); rm -f "$T/file"
  if [ "$pubblicata" != - ] && [ -n "$pubblicata" ] && [ "$pubblicata" != "$s" ]; then echo "NO   $id: impronta diversa da quella pubblicata ($pubblicata)"; no=$((no + 1)); echo "$riga" >> "$OUT"; continue; fi
  echo "ok   $id $v $u, $m MB, $tf, sha256 $s$([ "$pubblicata" = - ] || echo ", uguale a quella pubblicata dal progetto")"; ok=$((ok + 1))
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$id" "$nome" "$bit" "$tipo" "$fonte" "${v#v}" "$u" "$s" "$resto" >> "$OUT"
done < "$IN"
echo "== trovati $ok, non trovati $no"
