// I componenti gratuiti di Microsoft nell'app: il consenso, la finestra delle licenze, l'installazione con gli script di componenti/
// e la finestra «Componenti di Windows…». Nessun file di Microsoft sta nell'app: gli script li scaricano dai server di Microsoft
// sul Mac dell'utente, e solo dopo che ha premuto «Accetto».
import AppKit

enum Componenti {
    /// Catalogo e script. Nelle prove automatiche si usa solo quello finto (HML_COMPONENTI): mai quello vero.
    static var cartella: URL? {
        if prova != nil { return ProcessInfo.processInfo.environment["HML_COMPONENTI"].map { URL(fileURLWithPath: $0) } }
        let u = risorse.appendingPathComponent("componenti")
        return fm.fileExists(atPath: u.appendingPathComponent("catalogo.json").path) ? u : nil
    }
    static func catalogo() -> [Componente] {
        guard let c = cartella, let d = try? Data(contentsOf: c.appendingPathComponent("catalogo.json")) else { return [] }
        return leggiCatalogo(d) ?? []
    }

    /// Il consenso dell'utente: «installa da solo quando un programma li chiede». Vale per le licenze elencate, e si toglie nelle Impostazioni.
    struct Consenso: Codable { var sempre = false, licenze: [String] = [], quando: Date? = nil }
    static let consenso = Archivio<Consenso>(file: Posti.base.appendingPathComponent("componenti-di-microsoft.json"), vuoto: Consenso())
    static func licenza(_ c: Componente) -> String { c.link.isEmpty ? c.licenza : c.link }
    static func valePer(_ c: [Componente]) -> Bool { let s = consenso.leggi(); return s.sempre && c.allSatisfy { s.licenze.contains(licenza($0)) } }
    static func dai(_ c: [Componente]) {
        var s = consenso.leggi(); s.sempre = true; s.quando = Date()
        for x in c.map(licenza) where !s.licenze.contains(x) { s.licenze.append(x) }
        try? consenso.scrivi(s); diario("consenso componenti dato: \(s.licenze.count) licenze")
    }
    static func togli() { try? consenso.scrivi(Consenso()); diario("consenso componenti tolto") }

    /// La finestra delle licenze. Il bottone predefinito è «Non ora»: niente si accetta premendo Invio per sbaglio.
    /// Nelle prove risponde il file delle risposte («licenza=Accetto», «licenza.casella=1»), come per le altre domande.
    static func chiediLicenze(_ titolo: String, _ testo: String, _ c: [Componente], casella: Bool) -> (accetta: Bool, sempre: Bool) {
        var visti = Set<String>(), righe: [Componente] = []
        for x in c where visti.insert(licenza(x)).inserted { righe.append(x) }
        diario("domanda licenza: \(titolo) | \(testo) | \(c.map(\.id).joined(separator: ","))")
        if let r = risposta("licenza") {
            let si = r.hasPrefix("Accetto"), sempre = si && casella && risposta("licenza.casella") == "1"
            diario("risposta licenza: \(si ? "Accetto" : "Non ora")\(sempre ? " (sempre)" : "")"); return (si, sempre)
        }
        let a = NSAlert(); a.messageText = titolo; a.informativeText = testo; a.addButton(withTitle: "Non ora"); a.addButton(withTitle: "Accetto");
        let t = NSMutableAttributedString(string: "Leggi le licenze di Microsoft prima di accettare:\n", attributes: [.font: NSFont.systemFont(ofSize: 12, weight: .medium), .foregroundColor: NSColor.labelColor])
        for x in righe {
            t.append(NSAttributedString(string: "\n\(righe.count == c.count ? x.nome : "") \(x.licenza)\n", attributes: [.font: NSFont.systemFont(ofSize: 12), .foregroundColor: NSColor.labelColor]))
            if let u = URL(string: x.link), !x.link.isEmpty { t.append(NSAttributedString(string: x.link + "\n", attributes: [.link: u, .font: NSFont.systemFont(ofSize: 11)])) }
        }
        t.append(NSAttributedString(string: "\nSi scarica dai server di Microsoft solo quello che serve. Programmi Windows non è un prodotto di Microsoft.", attributes: [.font: NSFont.systemFont(ofSize: 11), .foregroundColor: NSColor.secondaryLabelColor]))
        let v = NSTextView(frame: NSRect(x: 0, y: 0, width: 400, height: 150)); v.textStorage?.setAttributedString(t); v.isEditable = false; v.drawsBackground = false
        let s = NSScrollView(frame: NSRect(x: 0, y: casella ? 28 : 0, width: 400, height: 150)); s.documentView = v; s.hasVerticalScroller = true; s.borderType = .bezelBorder
        let k = NSButton(checkboxWithTitle: "Installa da solo i componenti di Microsoft quando un programma li chiede", target: nil, action: nil); k.frame = NSRect(x: 0, y: 0, width: 400, height: 22); k.state = .on; k.isHidden = !casella
        let fuori = NSView(frame: NSRect(x: 0, y: 0, width: 400, height: casella ? 178 : 150)); fuori.addSubview(s); fuori.addSubview(k); a.accessoryView = fuori
        NSApp.activate(ignoringOtherApps: true)
        let si = a.runModal() == .alertSecondButtonReturn, sempre = si && casella && k.state == .on
        diario("risposta licenza: \(si ? "Accetto" : "Non ora")\(sempre ? " (sempre)" : "")"); return (si, sempre)
    }

    /// Il permesso per scaricare ciò che manca a un programma: senza domande se l'utente ha già detto «da solo», se no la finestra delle licenze.
    static func permesso(_ c: [Componente], programma: String) -> Bool {
        if valePer(c) { diario("consenso già dato per \(c.map(\.id).joined(separator: ","))"); return true }
        let tutti = catalogo().filter { x in !c.contains { licenza($0) == licenza(x) } }
        let r = chiediLicenze("Serve un componente gratuito di Microsoft", domandaComponenti(programma: programma, c) + "\n\nSe accetti la licenza, lo scarico dai server di Microsoft e lo installo nell'ambiente, poi riapro il programma.", c + tutti, casella: true)
        if r.sempre { dai(c + tutti) }
        return r.accetta
    }
}

extension Motore {
    /// Le scelte e i registri dei componenti stanno nella cartella dell'ambiente.
    var cartellaComponenti: URL { prefisso.appendingPathComponent("hackmate-componenti") }
    var scelteComponenti: Archivio<SceltaComponenti> { Archivio(file: cartellaComponenti.appendingPathComponent("scelte.json"), vuoto: SceltaComponenti()) }

    private func variabiliComponenti(_ segno: String) -> [String: String] {
        var v = variabili(segno); v["WINE"] = Self.wine.path; v["WINESERVER"] = Self.wineserver.path; v["PW_WINE"] = Self.wine.path; v["PW_AMBIENTE"] = ambiente.rawValue
        v["PATH"] = Self.cartella.appendingPathComponent("bin").path + ":" + (v["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin"); return v
    }
    /// Gli id dei componenti già installati in questo ambiente, chiesti a elenco-componenti.sh.
    func componentiInstallati() -> Set<String> {
        guard esiste, let c = Componenti.cartella else { return [] }
        let p = Process(), o = Pipe(); p.executableURL = URL(fileURLWithPath: "/bin/bash"); p.arguments = [c.appendingPathComponent("elenco-componenti.sh").path, prefisso.path]
        p.environment = variabiliComponenti(UUID().uuidString); p.standardOutput = o; p.standardError = FileHandle.nullDevice; p.standardInput = FileHandle.nullDevice
        guard (try? p.run()) != nil else { return [] }
        let d = o.fileHandleForReading.readDataToEndOfFile(); p.waitUntilExit()
        return leggiInstallati(d)
    }
    /// Scarica e installa un componente. Si chiama SOLO dopo che l'utente ha accettato la licenza: per questo passa --accetto-licenza.
    func installaComponente(_ c: Componente, avanzamento: @escaping (String) -> Void, fermati: @escaping () -> Bool) throws {
        guard let cart = Componenti.cartella else { throw Guaio(titolo: "Il catalogo dei componenti non c'è", consiglio: "Questa versione di Programmi Windows non sa installare i componenti di Microsoft.") }
        guard let s = Serratura(ambiente, esclusiva: true, aspetta: 600) else { throw Guaio(titolo: "«\(ambiente.nome)» è occupato", consiglio: "Aspetta che finisca l'altra operazione e riprova.") }
        defer { withExtendedLifetime(s) {} }
        _ = spegniSeLibero()   // lo script aspetta che Wine si spenga (wineserver -w): non deve aspettare anche i minuti di Wine tenuto pronto
        try? fm.createDirectory(at: cartellaComponenti.appendingPathComponent("registri"), withIntermediateDirectories: true)
        let d = DateFormatter(); d.locale = Locale(identifier: "en_US_POSIX"); d.dateFormat = "yyyyMMdd-HHmmss"
        let r = cartellaComponenti.appendingPathComponent("registri/\(d.string(from: Date())) \(nomeDiFile(c.id)).log"), segno = UUID().uuidString
        let f = open(r.path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0o644), h = f >= 0 ? FileHandle(fileDescriptor: f, closeOnDealloc: true) : FileHandle.nullDevice
        let p = Process(); p.executableURL = URL(fileURLWithPath: "/bin/bash"); p.arguments = [cart.appendingPathComponent("installa-componente.sh").path, prefisso.path, c.id, "--accetto-licenza"]
        p.environment = variabiliComponenti(segno); p.standardOutput = h; p.standardError = h; p.standardInput = FileHandle.nullDevice
        diario("componente \(c.id) in \(ambiente.rawValue): comincio"); avanzamento("Scarico \(c.nome) da Microsoft…")
        do { try p.run() } catch { throw Guaio(titolo: "L'installazione di \(c.nome) non parte", consiglio: "Copia di nuovo l'app nella cartella Applicazioni e riprova.", registro: r) }
        var ultima = ""; let fine = Date().addingTimeInterval(5400)
        while p.isRunning {
            if fermati() || Date() > fine {
                p.terminate(); processi(segno: segno).forEach { kill($0, SIGTERM) }; usleep(500_000); processi(segno: segno).forEach { kill($0, SIGKILL) }
                diario("componente \(c.id): interrotto")
                throw Guaio(titolo: fermati() ? "Installazione di \(c.nome) interrotta" : "\(c.nome) ci mette troppo", consiglio: "Puoi riprovare quando vuoi da «Componenti di Windows…».", registro: r)
            }
            // l'ultima riga del registro dice a che punto è
            if let t = try? String(contentsOf: r, encoding: .utf8), let u = t.split(whereSeparator: \.isNewline).last.map(String.init), u != ultima { ultima = u; if let x = rigaAvanzamento(u) { avanzamento("\(c.nome): \(x)") } }
            usleep(300_000)
        }
        let codice = p.terminationStatus; diario("componente \(c.id) in \(ambiente.rawValue): codice \(codice)")
        guard codice == 0 else { throw Guaio(titolo: "\(c.nome) non è stato installato", consiglio: spiegaComponente(codice, c.nome), registro: r) }
        var x = scelteComponenti.leggi(); x.accettate.append(.init(id: c.id, licenza: Componenti.licenza(c), quando: Date())); try? scelteComponenti.scrivi(x)
    }
    /// Che cosa manca a un programma che si è chiuso senza finestra: dalle DLL nei messaggi di Wine ai componenti del catalogo non ancora installati.
    func componentiMancanti(registro: URL) -> [Componente] {
        let dll = dllMancanti(codaDelRegistro(registro)); guard !dll.isEmpty else { return [] }
        let trovati = componentiPer(dll: dll, catalogo: Componenti.catalogo()), gia = componentiInstallati()
        diario("riconosciuto \(dll.joined(separator: ",")) -> \(trovati.map { "\($0.dll)=\($0.componente.id)" }.joined(separator: ","))")
        return trovati.map(\.componente).filter { !gia.contains($0.id) }
    }
}

/// In ogni ambiente: quali componenti l'utente ha scelto nella finestra, e quali licenze ha accettato e quando.
struct SceltaComponenti: Codable {
    struct Accettata: Codable { var id: String, licenza: String, quando: Date }
    var scelti: [String] = [], accettate: [Accettata] = []
}

/// «Componenti di Windows…»: l'elenco, i gruppi, e l'installazione a mano. Una finestra per ambiente.
final class FinestraComponenti: NSWindow, NSWindowDelegate {
    private static var aperte: [Ambiente: FinestraComponenti] = [:]
    /// Solo per le prove: gli stessi gesti di «Scegli gli essenziali» e «Installa i componenti scelti…».
    static func essenziali(_ a: Ambiente) { guard let f = aperte[a] else { return }; f.scegli { $0.essenziale }; f.installaScelti() }
    static func mostra(_ a: Ambiente) { let f = aperte[a] ?? FinestraComponenti(a); aperte[a] = f; f.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true); f.ricarica() }

    private let a: Ambiente, m: Motore, catalogo = Componenti.catalogo(), righe = NSStackView(), stato = NSTextField(wrappingLabelWithString: ""), barra = NSProgressIndicator()
    private var caselle: [String: NSButton] = [:], etichette: [String: NSTextField] = [:], installati = Set<String>(), lavora = false, ferma = false, ultimoRegistro: URL?
    private var installa: Bottone!, annulla: Bottone!, registro: Bottone!

    private init(_ x: Ambiente) {
        a = x; m = Centro.solo.motori[x]!
        super.init(contentRect: NSRect(x: 0, y: 0, width: 620, height: 560), styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false)
        title = "Componenti di Windows – \(x.nome)"; isReleasedWhenClosed = false; delegate = self; minSize = NSSize(width: 520, height: 400)
        let spiega = NSTextField(wrappingLabelWithString: "Pezzi gratuiti di Microsoft che servono a molti programmi. Si scaricano dai server di Microsoft e si installano in «\(x.nome)» solo dopo che hai accettato la licenza di Microsoft. Nell'app non c'è nessun file di Microsoft.")
        spiega.font = .systemFont(ofSize: 12); spiega.textColor = .secondaryLabelColor
        let gruppi = NSStackView(views: [Bottone("Scegli gli essenziali") { [weak self] in self?.scegli { $0.essenziale } }, Bottone("Scegli .NET") { [weak self] in self?.scegli { $0.dotnet } }, Bottone("Nessuno") { [weak self] in self?.scegli { _ in false } }])
        righe.orientation = .vertical; righe.alignment = .leading; righe.spacing = 10; righe.edgeInsets = NSEdgeInsets(top: 8, left: 8, bottom: 8, right: 8); righe.translatesAutoresizingMaskIntoConstraints = false
        let capo = Capovolta(); capo.translatesAutoresizingMaskIntoConstraints = false; capo.addSubview(righe)
        let scorri = NSScrollView(); scorri.documentView = capo; scorri.hasVerticalScroller = true; scorri.borderType = .bezelBorder
        barra.isIndeterminate = false; barra.minValue = 0; barra.maxValue = 1; barra.isHidden = true; stato.font = .systemFont(ofSize: 12)
        installa = Bottone("Installa i componenti scelti…") { [weak self] in self?.installaScelti() }; installa.keyEquivalent = "\r"
        annulla = Bottone("Annulla") { [weak self] in self?.ferma = true; self?.stato.stringValue = "Interrompo…" }; annulla.isEnabled = false
        registro = Bottone("Registro") { [weak self] in if let r = self?.ultimoRegistro { NSWorkspace.shared.open(r) } }; registro.isHidden = true
        let piede = NSStackView(views: [stato, molla(), registro, annulla, installa]); piede.spacing = 8
        let tutto = NSStackView(views: [spiega, gruppi, scorri, barra, piede]); tutto.orientation = .vertical; tutto.alignment = .leading; tutto.spacing = 10
        tutto.edgeInsets = NSEdgeInsets(top: 16, left: 16, bottom: 16, right: 16); tutto.translatesAutoresizingMaskIntoConstraints = false
        let v = NSView(); v.addSubview(tutto); contentView = v
        var l = [tutto.leadingAnchor.constraint(equalTo: v.leadingAnchor), tutto.trailingAnchor.constraint(equalTo: v.trailingAnchor), tutto.topAnchor.constraint(equalTo: v.topAnchor), tutto.bottomAnchor.constraint(equalTo: v.bottomAnchor),
            capo.topAnchor.constraint(equalTo: scorri.contentView.topAnchor), capo.leadingAnchor.constraint(equalTo: scorri.contentView.leadingAnchor), capo.trailingAnchor.constraint(equalTo: scorri.contentView.trailingAnchor),
            righe.topAnchor.constraint(equalTo: capo.topAnchor), righe.leadingAnchor.constraint(equalTo: capo.leadingAnchor), righe.trailingAnchor.constraint(equalTo: capo.trailingAnchor), righe.bottomAnchor.constraint(equalTo: capo.bottomAnchor)]
        for x in [spiega, scorri, barra, piede] as [NSView] { l.append(x.widthAnchor.constraint(equalTo: tutto.widthAnchor, constant: -32)) }
        NSLayoutConstraint.activate(l); scorri.setContentHuggingPriority(.defaultLow, for: .vertical)
        let scelti = Set(m.scelteComponenti.leggi().scelti)
        if catalogo.isEmpty { righe.addArrangedSubview(NSTextField(wrappingLabelWithString: "In questa versione di Programmi Windows non c'è il catalogo dei componenti.")); installa.isEnabled = false }
        for c in catalogo {
            let k = NSButton(checkboxWithTitle: c.nome, target: nil, action: nil); k.font = .systemFont(ofSize: 13, weight: .medium); k.state = scelti.contains(c.id) ? .on : .off; caselle[c.id] = k
            let e = NSTextField(labelWithString: ""); e.font = .systemFont(ofSize: 11); e.textColor = .secondaryLabelColor; etichette[c.id] = e
            let link = Bottone("Licenza") { if let u = URL(string: c.link) { NSWorkspace.shared.open(u) } }; link.controlSize = .small; link.isHidden = c.link.isEmpty
            let su = NSStackView(views: [k, molla(), e, link]); su.spacing = 8
            let d = NSTextField(wrappingLabelWithString: c.descrizione + (c.gruppi.isEmpty ? "" : "  (\(c.gruppi.joined(separator: ", ")))")); d.font = .systemFont(ofSize: 11); d.textColor = .secondaryLabelColor
            let r = NSStackView(views: [su, d]); r.orientation = .vertical; r.alignment = .leading; r.spacing = 2; righe.addArrangedSubview(r)
            r.widthAnchor.constraint(equalTo: righe.widthAnchor, constant: -16).isActive = true; su.widthAnchor.constraint(equalTo: r.widthAnchor).isActive = true; d.widthAnchor.constraint(equalTo: r.widthAnchor, constant: -20).isActive = true
        }
        center()
    }
    func windowShouldClose(_ s: NSWindow) -> Bool {
        if lavora, chiedi("componenti-chiudi", "C'è un'installazione in corso", "Se chiudi la finestra l'installazione continua. Per fermarla premi «Annulla».", ["Lascia aperta", "Chiudi lo stesso"]) == 0 { return false }
        return true
    }
    private func scegli(_ f: (Componente) -> Bool) { for c in catalogo where !installati.contains(c.id) { caselle[c.id]?.state = f(c) ? .on : .off }; salvaScelte() }
    private func salvaScelte() { var s = m.scelteComponenti.leggi(); s.scelti = catalogo.filter { caselle[$0.id]?.state == .on }.map(\.id); try? m.scelteComponenti.scrivi(s) }

    /// Rilegge che cosa è installato (fuori dal filo principale: lo script chiede a Wine).
    func ricarica() {
        guard !lavora else { return }
        if !m.esiste { stato.stringValue = "L'ambiente «\(a.nome)» non c'è ancora: si crea da solo la prima volta che ci installi un programma."; installa.isEnabled = false; return }
        stato.stringValue = "Controllo che cosa c'è già…"
        let m = self.m, a = self.a, catalogo = self.catalogo
        DispatchQueue.global().async {
            let i = m.componentiInstallati()
            DispatchQueue.main.async {
                self.installati = i
                for c in catalogo {
                    let su = i.contains(c.id); self.etichette[c.id]?.stringValue = (su ? "Installato" : "Da installare") + (c.dimensione > 0 && !su ? " · \(dimensioneLeggibile(c.dimensione))" : "")
                    self.etichette[c.id]?.textColor = su ? .systemGreen : .secondaryLabelColor; if su { self.caselle[c.id]?.state = .on }; self.caselle[c.id]?.isEnabled = !su
                }
                self.installa.isEnabled = !catalogo.isEmpty
                self.stato.stringValue = "\(i.count) di \(catalogo.count) installati."
                diario("finestra componenti \(a.rawValue): \(catalogo.count) nel catalogo, \(i.count) installati")
            }
        }
    }

    private func installaScelti() {
        salvaScelte()
        let scelti = catalogo.filter { caselle[$0.id]?.state == .on && !installati.contains($0.id) }.map(\.id), lista = daInstallare(scelti, catalogo: catalogo, installati: installati)
        guard !lista.isEmpty else { stato.stringValue = "Scegli almeno un componente da installare."; return }
        let peso = lista.map(\.dimensione).reduce(0, +)
        let r = Componenti.chiediLicenze("Installo \(lista.count == 1 ? lista[0].nome : "\(lista.count) componenti") di Microsoft?", "Da scaricare: \(elencoNomi(lista))\(peso > 0 ? " (circa \(dimensioneLeggibile(peso)))" : ""). Si scarica dai server di Microsoft e si installa in «\(a.nome)».", lista, casella: false)
        guard r.accetta else { stato.stringValue = "Non hai accettato la licenza: non ho scaricato niente."; diario("componenti a mano: licenza non accettata"); return }
        lavora = true; ferma = false; installa.isEnabled = false; annulla.isEnabled = true; registro.isHidden = true; barra.isHidden = false; barra.doubleValue = 0; stato.textColor = .labelColor
        let m = self.m
        DispatchQueue.global().async {
            var guaio: Guaio?
            for (i, c) in lista.enumerated() {
                DispatchQueue.main.async { self.barra.doubleValue = Double(i) / Double(lista.count) }
                do { try m.installaComponente(c, avanzamento: { s in DispatchQueue.main.async { self.stato.stringValue = "(\(i + 1) di \(lista.count)) \(s)" } }, fermati: { self.ferma }) }
                catch { guaio = error as? Guaio ?? Guaio(titolo: "\(c.nome) non è stato installato", consiglio: error.localizedDescription); break }
            }
            DispatchQueue.main.async {
                self.lavora = false; self.annulla.isEnabled = false; self.barra.doubleValue = 1; self.barra.isHidden = guaio != nil
                if let g = guaio { self.stato.stringValue = "\(g.titolo). \(g.consiglio)"; self.stato.textColor = .systemRed; self.ultimoRegistro = g.registro; self.registro.isHidden = g.registro == nil }
                self.ricarica(); if guaio == nil { self.stato.stringValue = "Fatto: \(elencoNomi(lista)) installati." }
            }
        }
    }
}

/// Impostazioni: l'ambiente e l'uscita dei file .bat e .cmd, e il consenso ai componenti di Microsoft, che qui si dà o si toglie.
final class FinestraImpostazioni: NSWindow {
    static var sola: FinestraImpostazioni?
    static func mostra() { let f = sola ?? FinestraImpostazioni(titolo: "Impostazioni"); sola = f; f.aggiorna(); f.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true) }
    private let casella = NSButton(checkboxWithTitle: "Installa da solo i componenti di Microsoft quando un programma li chiede", target: nil, action: nil)
    private let ambienteScript = NSPopUpButton(), uscitaScript = NSPopUpButton(), serverAcceso = NSPopUpButton()
    private let preavvio = NSButton(checkboxWithTitle: "Prepara Wine quando apri Programmi Windows", target: nil, action: nil)
    private let modello = NSButton(checkboxWithTitle: "Crea gli ambienti nuovi copiando quello già pronto", target: nil, action: nil)
    private init(titolo: String) {
        super.init(contentRect: NSRect(x: 0, y: 0, width: 520, height: 300), styleMask: [.titled, .closable], backing: .buffered, defer: false)
        title = titolo; isReleasedWhenClosed = false
        casella.target = self; casella.action = #selector(cambia)
        // file .bat e .cmd: un ambiente fisso (di base «Programmi») o la domanda ogni volta; l'uscita nella nostra finestra o nella console di Wine
        for a in Ambiente.allCases { ambienteScript.addItem(withTitle: a.nome); ambienteScript.lastItem?.representedObject = a.rawValue }
        ambienteScript.menu?.addItem(.separator()); ambienteScript.addItem(withTitle: "Chiedi ogni volta"); ambienteScript.lastItem?.representedObject = ImpostazioniScript.chiedi
        uscitaScript.addItem(withTitle: "In una finestra di Programmi Windows"); uscitaScript.lastItem?.representedObject = "finestra"
        uscitaScript.addItem(withTitle: "Nella console di Wine"); uscitaScript.lastItem?.representedObject = "console"
        for b in [ambienteScript, uscitaScript] { b.target = self; b.action = #selector(cambiaScript) }
        let titoloScript = NSTextField(labelWithString: "File .bat e .cmd"); titoloScript.font = .systemFont(ofSize: 13, weight: .semibold)
        let celle: [[NSView]] = [[NSTextField(labelWithString: "Ambiente per i file .bat e .cmd:"), ambienteScript], [NSTextField(labelWithString: "Dove vedere quello che scrivono:"), uscitaScript]], griglia = NSGridView(views: celle)
        griglia.column(at: 0).xPlacement = .trailing; griglia.rowSpacing = 8; griglia.columnSpacing = 8
        let spiegaScript = NSTextField(wrappingLabelWithString: "Con un doppio clic su un file .bat o .cmd, Programmi Windows lo esegue con cmd di Windows in questo ambiente, nella cartella del file. Un file che sta già dentro un ambiente si esegue lì. Uno script scaricato da Internet, la prima volta, si esegue solo dopo che hai visto come comincia e hai detto sì.")
        // avvio dei programmi (F40b)
        for s in ImpostazioniAvvio.scelteServer { serverAcceso.addItem(withTitle: s == 0 ? "Spento (Wine si chiude subito)" : s < 120 ? "Per 1 minuto" : "Per \(s / 60) minuti"); serverAcceso.lastItem?.tag = s }
        for b in [serverAcceso, preavvio, modello] as [NSControl] { b.target = self; b.action = #selector(cambiaAvvio) }
        let titoloAvvio = NSTextField(labelWithString: "Avvio dei programmi"); titoloAvvio.font = .systemFont(ofSize: 13, weight: .semibold)
        let grigliaAvvio = NSGridView(views: [[NSTextField(labelWithString: "Tieni pronto Wine dopo l'ultimo programma:"), serverAcceso]]); grigliaAvvio.columnSpacing = 8
        let spiegaAvvio = NSTextField(wrappingLabelWithString: "Un programma riaperto mentre Wine è pronto parte prima. Wine pronto usa un po' di memoria e si chiude da solo allo scadere del tempo, anche se Programmi Windows è chiuso. La copia di un ambiente già pronto è istantanea e non occupa spazio in più sul disco finché i due ambienti non cambiano.")
        let riga0 = NSBox(); riga0.boxType = .separator
        let riga = NSBox(); riga.boxType = .separator
        let titoloComp = NSTextField(labelWithString: "Componenti di Microsoft"); titoloComp.font = .systemFont(ofSize: 13, weight: .semibold)
        let spiega = NSTextField(wrappingLabelWithString: "Se è acceso, quando a un programma manca un componente gratuito di Microsoft (Visual C++, .NET, DirectX…) l'app lo scarica da Microsoft, lo installa e riapre il programma. Hai accettato le licenze di Microsoft la prima volta: togliendo il segno non si scarica più niente senza chiedere.")
        for t in [spiega, spiegaScript, spiegaAvvio] { t.font = .systemFont(ofSize: 11); t.textColor = .secondaryLabelColor }
        let s = NSStackView(views: [titoloScript, griglia, spiegaScript, riga, titoloComp, casella, spiega, riga0, titoloAvvio, grigliaAvvio, preavvio, modello, spiegaAvvio]); s.orientation = .vertical; s.alignment = .leading; s.spacing = 8; s.edgeInsets = NSEdgeInsets(top: 20, left: 20, bottom: 20, right: 20); s.translatesAutoresizingMaskIntoConstraints = false
        s.setCustomSpacing(16, after: spiegaScript); s.setCustomSpacing(16, after: riga); s.setCustomSpacing(16, after: spiega); s.setCustomSpacing(16, after: riga0)
        let v = NSView(); v.addSubview(s); contentView = v
        NSLayoutConstraint.activate([s.leadingAnchor.constraint(equalTo: v.leadingAnchor), s.trailingAnchor.constraint(equalTo: v.trailingAnchor), s.topAnchor.constraint(equalTo: v.topAnchor), s.bottomAnchor.constraint(equalTo: v.bottomAnchor),
            spiega.widthAnchor.constraint(equalToConstant: 480), spiegaScript.widthAnchor.constraint(equalToConstant: 480), riga.widthAnchor.constraint(equalToConstant: 480),
            spiegaAvvio.widthAnchor.constraint(equalToConstant: 480), riga0.widthAnchor.constraint(equalToConstant: 480)])
        center()
    }
    func aggiorna() {
        casella.state = Componenti.consenso.leggi().sempre ? .on : .off; casella.isEnabled = Componenti.cartella != nil
        let i = Script.impostazioni.leggi()
        ambienteScript.selectItem(at: ambienteScript.indexOfItem(withRepresentedObject: i.ambienteScelto?.rawValue ?? ImpostazioniScript.chiedi))
        uscitaScript.selectItem(at: uscitaScript.indexOfItem(withRepresentedObject: i.inConsole ? "console" : "finestra"))
        let a = Motore.avvio
        serverAcceso.selectItem(withTag: ImpostazioniAvvio.scelteServer.min { abs($0 - a.serverAcceso) < abs($1 - a.serverAcceso) } ?? 300)
        preavvio.state = a.preavvio ? .on : .off; modello.state = a.modello ? .on : .off; preavvio.isEnabled = a.serverAcceso > 0
    }
    @objc private func cambiaAvvio() {
        let a = ImpostazioniAvvio(serverAcceso: serverAcceso.selectedTag(), preavvio: preavvio.state == .on, modello: modello.state == .on)
        try? Motore.archivioAvvio.scrivi(a); diario("impostazioni avvio: server \(a.serverAcceso) s, preavvio \(a.preavvio), modello \(a.modello)"); aggiorna()
    }
    @objc private func cambiaScript() {
        let a = ambienteScript.selectedItem?.representedObject as? String ?? Ambiente.programmi.rawValue, u = uscitaScript.selectedItem?.representedObject as? String ?? "finestra"
        Script.cambia { $0.ambiente = a; $0.uscita = u }
    }
    /// Solo nelle prove: la stessa scelta che si fa con il menu a tendina («ambiente-script Giochi», «ambiente-script chiedi», «uscita-script console»).
    func scegli(_ cosa: String, _ valore: String) {
        let b = cosa == "uscita-script" ? uscitaScript : ambienteScript, i = b.indexOfItem(withRepresentedObject: valore)
        guard i >= 0 else { diario("scelta sconosciuta: \(valore)"); return }
        b.selectItem(at: i); cambiaScript()
    }
    @objc private func cambia() {
        if casella.state == .off { Componenti.togli() } else {
            let c = Componenti.catalogo(), r = Componenti.chiediLicenze("Installo da solo i componenti di Microsoft?", "Quando un programma ne chiede uno, lo scarico dai server di Microsoft e lo installo senza chiedere di nuovo. Prima leggi e accetta le licenze di Microsoft.", c, casella: false)
            if r.accetta { Componenti.dai(c) }
        }
        aggiorna()
    }
}
