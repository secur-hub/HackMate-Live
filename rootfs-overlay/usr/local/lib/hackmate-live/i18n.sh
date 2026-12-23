# HackMate-Live — lingua per gli script di shell (da includere con ".").
#
#   L 'testo italiano' 'english text'    stampa il testo nella lingua scelta
#
# La lingua è quella scelta nella prima schermata della guida (o con il
# parametro di avvio hml.lang=it|en) e sta in /run/hml/lang. Finché non è
# stata scelta vale l'italiano; hml_lang_chosen dice se la scelta c'è già.

hml_lang() {
	case "$(cat /run/hml/lang 2>/dev/null)" in
		en) echo en ;;
		*) echo it ;;
	esac
}

hml_lang_chosen() {
	case "$(cat /run/hml/lang 2>/dev/null)" in
		it | en) return 0 ;;
	esac
	return 1
}

L() {
	if [ "$(hml_lang)" = en ]; then
		printf '%s' "$2"
	else
		printf '%s' "$1"
	fi
}
