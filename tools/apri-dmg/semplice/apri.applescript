on open elenco
	repeat with f in elenco
		apri(POSIX path of f, "")
	end repeat
end open
on run
	set r to button returned of (display dialog "Apre i file .dmg su questo macOS 27." buttons {"Torna all'app di Apple", "Chiudi", "Scegli un .dmg…"} default button 3 with title "Apri DMG")
	if r starts with "Scegli" then
		apri(POSIX path of (choose file with prompt "Quale .dmg vuoi aprire?" of type {"dmg"}), "")
	else if r starts with "Torna" then
		do shell script "/usr/bin/osascript -l JavaScript " & quoted form of (risorse() & "predefinita.js") & " com.apple.DiskImageMounter"
		display dialog "Fatto: i .dmg si aprono di nuovo con l'app di Apple." buttons {"OK"} default button 1 with title "Apri DMG"
	end if
end run
on risorse()
	return POSIX path of (path to me) & "Contents/Resources/"
end risorse
on apri(p, accetto)
	try
		set v to do shell script "/usr/bin/perl " & quoted form of (risorse() & "apri.pl") & " " & quoted form of p & accetto
		do shell script "/usr/bin/open " & quoted form of v
	on error m number n
		if n = 11 then
			activate
			if button returned of (display dialog "Questo .dmg ha una licenza del produttore, che qui non si può mostrare: leggila sul suo sito." & return & return & "La accetti?" buttons {"Non accetto", "Accetto"} default button 1 with title "Apri DMG") is "Accetto" then apri(p, " accetto")
		else
			if n = 10 then set m to "È protetto da password: per ora questi file non si aprono."
			activate
			display dialog "Il .dmg non si apre." & return & return & m buttons {"OK"} default button 1 with title "Apri DMG"
		end if
	end try
end apri
