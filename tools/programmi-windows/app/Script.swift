// I file .bat e .cmd: doppio clic, e si eseguono con cmd.exe di Wine nell'ambiente scelto nelle Impostazioni.
// L'uscita si vede in una nostra finestra (dal vivo, con il codice alla fine e il bottone per fermare) o nella console di Wine.
import AppKit

enum Script {
    static let impostazioni = Archivio<ImpostazioniScript>(file: Posti.base.appendingPathComponent("impostazioni-script.json"), vuoto: ImpostazioniScript())
    /// Gli script scaricati da Internet che l'utente ha già detto di eseguire: impronte del contenuto, così vale anche se il file cambia nome.
    static let fidati = Archivio<[String]>(file: Posti.base.appendingPathComponent("script-fidati.json"), vuoto: [])
    static var pagina: Int { paginaOEM(lingua: Locale.current.language.languageCode?.identifier, regione: Locale.current.region?.identifier) }

    /// Doppio clic, «Apri con», trascinamento su un ambiente (scelto) o «Esegui di nuovo» con gli argomenti.
    static func apri(_ f: URL, in scelto: Ambiente? = nil, argomenti: String = "") {
        diario("script aperto \(f.path)")
        guard fm.isReadableFile(atPath: f.path) else {
            _ = chiedi("guaio", "Non posso leggere «\(f.lastPathComponent)»", "Se macOS ha chiesto il permesso e hai risposto No, apri Impostazioni di Sistema › Privacy e sicurezza › File e cartelle e accendi Programmi Windows. Altrimenti controlla che il disco sia ancora collegato.", ["OK"]); return
        }
        guard let w = percorsoWindows(f.path) else { _ = chiedi("guaio", "«\(f.lastPathComponent)» ha un nome che Windows non accetta", consiglioNome, ["OK"]); return }
        guard permesso(f) else { return }
        let i = impostazioni.leggi()
        // come per i .exe: un file che sta dentro un ambiente resta lì; se no vale la scelta delle Impostazioni
        guard let a = scelto ?? Centro.solo.ambienteDentro(f) ?? i.ambienteScelto ?? domanda(f) else { return }
        Centro.solo.eseguiScript(f, w, in: a, argomenti: argomenti, console: i.inConsole)
    }
    private static func domanda(_ f: URL) -> Ambiente? {
        let n = Ambiente.allCases.map(\.nome)
        let i = chiedi("ambiente-script", "In quale ambiente eseguo «\(f.lastPathComponent)»?", "Programmi: Office e gli altri programmi di Windows.\nGiochi: i giochi, che usano la scheda grafica.\n\nNelle Impostazioni puoi scegliere un ambiente fisso per i file .bat e .cmd.", n + ["Annulla"])
        return i >= 0 && i < n.count ? Ambiente.allCases[i] : nil
    }

    /// Scaricato da Internet (lo dice macOS con la «quarantena»): la prima volta si mostra l'inizio dello script e si chiede.
    static func permesso(_ f: URL) -> Bool {
        guard getxattr(f.path, "com.apple.quarantine", nil, 0, 0, 0) >= 0, let i = improntaDiFile(f) else { return true }
        if fidati.leggi().contains(i) { diario("script già permesso: \(f.lastPathComponent)"); return true }
        let d = (try? FileHandle(forReadingFrom: f)).flatMap { h -> Data? in defer { try? h.close() }; return try? h.read(upToCount: 8192) } ?? Data()
        let righe = primeRighe(d, 8, pagina: pagina)
        let testo = "Uno script può cambiare o cancellare i tuoi file. Eseguilo solo se sai che cosa fa e ti fidi di chi te l'ha dato. Ecco come comincia:\n\n" + (righe.isEmpty ? "(vuoto)" : righe.joined(separator: "\n"))
        guard chiedi("script-internet", "«\(f.lastPathComponent)» viene da Internet: lo eseguo?", testo, ["Annulla", "Esegui"]) == 1 else { diario("script non permesso: \(f.lastPathComponent)"); return false }
        var s = fidati.leggi(); s.append(i); try? fidati.scrivi(s); return true
    }
    static func cambia(_ f: (inout ImpostazioniScript) -> Void) {
        var s = impostazioni.leggi(); f(&s); try? impostazioni.scrivi(s); diario("impostazioni script: ambiente=\(s.ambiente) uscita=\(s.uscita)")
    }
}

extension Centro {
    /// cmd.exe riceve percorso e argomenti attraverso due variabili: così né Wine né le virgolette li cambiano, e gli argomenti
    /// arrivano come scritti in Windows (virgolette comprese). La cartella di lavoro è quella dello script.
    func eseguiScript(_ f: URL, _ w: String, in a: Ambiente, argomenti: String, console: Bool) {
        let m = motori[a]!, nome = f.lastPathComponent, arg = argomenti.trimmingCharacters(in: .whitespacesAndNewlines)
        fai(nome, a, fermabile: true, { t, passo in
            try m.prepara(crea: true, passo: passo, fermati: { t.fermata })
            if t.fermata { throw Guaio(titolo: "Operazione interrotta", consiglio: "Lo script non è stato eseguito.") }
            let r = nuovoRegistro(nome)
            var extra: [String: String] = ["HML_SCRIPT": "\"\(w)\"", "WINEDEBUG": risposta("debug") ?? "-all"]; if !arg.isEmpty { extra["HML_ARGOMENTI"] = arg }
            let inizio: [String] = console ? ["wineconsole", "cmd", "/k"] : ["cmd", "/c"], comando = inizio + ["%HML_SCRIPT%"] + (arg.isEmpty ? [] : ["%HML_ARGOMENTI%"])
            diario("script \(nome) in \(a.rawValue) (\(console ? "console" : "finestra"))\(arg.isEmpty ? "" : " con \(arg)")")
            if console {
                let p = try m.avvia(comando, in: f.deletingLastPathComponent(), segno: t.id, registro: r, extra: extra)
                self.principale { t.stato = .aperto; t.fermabile = false; t.testo = "«\(nome)» è aperto nella console di Wine." }
                DispatchQueue.global().async {
                    var vuoti = 0; while vuoti < 3 { sleep(1); vuoti = p.isRunning || !processi(segno: t.id).isEmpty ? 0 : vuoti + 1 }
                    diario("script finito \(nome) in \(a.rawValue): console chiusa")
                    self.principale { t.stato = .finita; t.testo = "La console di «\(nome)» è chiusa." }
                }
                return
            }
            let o = Pipe(), e = Pipe()
            let p = try m.avvia(comando, in: f.deletingLastPathComponent(), segno: t.id, registro: r, extra: extra, uscite: (o, e))
            DispatchQueue.main.async {
                t.stato = .aperto; t.fermabile = false; t.testo = "«\(nome)» è in esecuzione in «\(a.nome)»."; self.cambiato?()
                FinestraScript(f, a, argomenti: arg, p, o, e, segno: t.id, registro: r) { codice, fermato in
                    if codice == 0 && !fermato { t.stato = .finita; t.testo = "«\(nome)» ha finito." } else {
                        t.stato = .guaio; t.guaio = Guaio(titolo: fermato ? "«\(nome)» è stato fermato" : "«\(nome)» è finito con il codice \(codice)", consiglio: "Nella sua finestra c'è quello che ha scritto.", registro: r); t.testo = t.guaio!.titolo
                    }
                    self.cambiato?()
                }.mostra()
            }
        })
    }
}

/// L'uscita di uno script, dal vivo. Le righe di errore in rosso; alla fine il codice di uscita.
final class FinestraScript: NSWindow, NSWindowDelegate {
    static var aperte: [FinestraScript] = []
    private let f: URL, a: Ambiente, p: Process, segno: String, finito: (Int32, Bool) -> Void
    private let testo = NSTextView(), stato = NSTextField(labelWithString: ""), argomenti = NSTextField(), registro: FileHandle?
    private var ferma: Bottone!, ancora: Bottone!, inCorso = true, fermato = false
    private let pagina = Script.pagina, chiave = NSLock()
    private final class Flusso { var resto: [UInt8] = []; let errore: Bool; init(_ e: Bool) { errore = e } }
    private let flussi = [Flusso(false), Flusso(true)]

    init(_ f: URL, _ a: Ambiente, argomenti arg: String, _ p: Process, _ o: Pipe, _ e: Pipe, segno: String, registro r: URL, finito: @escaping (Int32, Bool) -> Void) {
        self.f = f; self.a = a; self.p = p; self.segno = segno; self.finito = finito
        if !fm.fileExists(atPath: r.path) { fm.createFile(atPath: r.path, contents: nil) }
        registro = try? FileHandle(forWritingTo: r); _ = try? registro?.seekToEnd()
        super.init(contentRect: NSRect(x: 0, y: 0, width: 680, height: 420), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        title = "\(f.lastPathComponent) — \(a.nome)"; isReleasedWhenClosed = false; delegate = self; minSize = NSSize(width: 460, height: 260); representedURL = f
        testo.isEditable = false; testo.isRichText = false; testo.font = .monospacedSystemFont(ofSize: 12, weight: .regular); testo.textContainerInset = NSSize(width: 6, height: 6)
        testo.isVerticallyResizable = true; testo.autoresizingMask = [.width]; testo.textContainer?.widthTracksTextView = true
        let scorri = NSScrollView(); scorri.documentView = testo; scorri.hasVerticalScroller = true; scorri.borderType = .bezelBorder
        stato.font = .systemFont(ofSize: 12); stato.lineBreakMode = .byTruncatingTail; stato.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        stato.stringValue = "In esecuzione in «\(a.nome)», nella cartella «\(f.deletingLastPathComponent().lastPathComponent)»…"
        argomenti.stringValue = arg; argomenti.placeholderString = "Argomenti (come in Windows)"; argomenti.setContentHuggingPriority(.defaultLow, for: .horizontal)
        ferma = Bottone("Ferma") { [weak self] in self?.fermati() }
        ancora = Bottone("Esegui di nuovo") { [weak self] in guard let self else { return }; Script.apri(self.f, in: self.a, argomenti: self.argomenti.stringValue) }; ancora.isEnabled = false
        let riga1 = NSStackView(views: [stato, molla(), ferma]), riga2 = NSStackView(views: [NSTextField(labelWithString: "Argomenti:"), argomenti, ancora]); riga1.spacing = 8; riga2.spacing = 8
        let tutto = NSStackView(views: [scorri, riga1, riga2]); tutto.orientation = .vertical; tutto.alignment = .leading; tutto.spacing = 8
        tutto.edgeInsets = NSEdgeInsets(top: 12, left: 12, bottom: 12, right: 12); tutto.translatesAutoresizingMaskIntoConstraints = false
        let v = NSView(); v.addSubview(tutto); contentView = v
        var l = [tutto.leadingAnchor.constraint(equalTo: v.leadingAnchor), tutto.trailingAnchor.constraint(equalTo: v.trailingAnchor), tutto.topAnchor.constraint(equalTo: v.topAnchor), tutto.bottomAnchor.constraint(equalTo: v.bottomAnchor)]
        for x in [scorri, riga1, riga2] as [NSView] { l.append(x.widthAnchor.constraint(equalTo: tutto.widthAnchor, constant: -24)) }
        NSLayoutConstraint.activate(l); scorri.setContentHuggingPriority(.defaultLow, for: .vertical)
        for (pipe, flusso) in zip([o, e], flussi) {
            pipe.fileHandleForReading.readabilityHandler = { [weak self] h in
                let d = h.availableData
                guard let self else { return }
                if d.isEmpty { h.readabilityHandler = nil; return }
                self.chiave.lock(); flusso.resto += d; let righe = righeComplete(&flusso.resto, pagina: self.pagina); self.chiave.unlock()
                if !righe.isEmpty { DispatchQueue.main.async { self.aggiungi(righe, errore: flusso.errore) } }
            }
        }
        // alla fine di cmd.exe: quello che arriva ancora entro un secondo (un programma lanciato dallo script può tenere aperta l'uscita)
        DispatchQueue.global().async { [self] in
            p.waitUntilExit(); usleep(800_000)
            for pipe in [o, e] { pipe.fileHandleForReading.readabilityHandler = nil }
            chiave.lock(); let resti = flussi.map { x -> (String, Bool)? in defer { x.resto = [] }; return x.resto.isEmpty ? nil : (testoComando(x.resto, pagina: pagina), x.errore) }; chiave.unlock()
            let codice = p.terminationStatus
            DispatchQueue.main.async { for case let (s, e)? in resti { self.aggiungi([s], errore: e) }; self.fine(codice) }
        }
        center(); if let u = FinestraScript.aperte.last, u.isVisible { setFrameTopLeftPoint(NSPoint(x: u.frame.minX + 24, y: u.frame.maxY - 24)) }
    }
    func mostra() { FinestraScript.aperte.append(self); makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true) }

    private func aggiungi(_ righe: [String], errore: Bool) {
        let colore: NSColor = errore ? .systemRed : .labelColor, font = testo.font ?? .monospacedSystemFont(ofSize: 12, weight: .regular)
        let giu = testo.visibleRect.maxY >= testo.bounds.maxY - 4
        for r in righe {
            testo.textStorage?.append(NSAttributedString(string: r + "\n", attributes: [.foregroundColor: colore, .font: font]))
            diario("script \(errore ? "err" : "riga"): \(r)"); registro?.write(Data(((errore ? "! " : "") + r + "\n").utf8))
        }
        if giu { testo.scrollToEndOfDocument(nil) }
    }
    private func fine(_ codice: Int32) {
        inCorso = false; ferma.isEnabled = false; ancora.isEnabled = true
        stato.stringValue = fermato ? "Fermato." : codice == 0 ? "Finito, codice di uscita 0: tutto bene." : "Finito con un errore: codice di uscita \(codice)."
        stato.textColor = codice == 0 && !fermato ? .systemGreen : .systemRed
        registro?.write(Data("-- codice di uscita \(codice)\(fermato ? " (fermato)" : "")\n".utf8)); try? registro?.close()
        diario("script finito \(f.lastPathComponent) in \(a.rawValue): codice \(codice)\(fermato ? " (fermato)" : "")"); finito(codice, fermato)
    }
    /// Ferma cmd.exe e quello che ha aperto: prima con gentilezza, poi di forza.
    func fermati() {
        guard inCorso else { return }
        fermato = true; ferma.isEnabled = false; stato.stringValue = "Fermo lo script…"; diario("script fermato \(f.lastPathComponent)")
        let p = self.p, segno = self.segno
        DispatchQueue.global().async {
            var tutti = processi(segno: segno); if p.isRunning { tutti.insert(p.processIdentifier) }
            tutti.forEach { kill($0, SIGTERM) }; sleep(2)
            (processi(segno: segno).union(p.isRunning ? [p.processIdentifier] : [])).forEach { kill($0, SIGKILL) }
        }
    }
    func windowShouldClose(_ s: NSWindow) -> Bool {
        guard inCorso else { return true }
        guard chiedi("script-chiudi", "«\(f.lastPathComponent)» è ancora in esecuzione", "Se chiudi la finestra lo fermo.", ["Lascia aperta", "Ferma e chiudi"]) == 1 else { return false }
        fermati(); return true
    }
    func windowWillClose(_ n: Notification) { DispatchQueue.main.async { if !self.inCorso || self.fermato { FinestraScript.aperte.removeAll { $0 === self } } } }
}
