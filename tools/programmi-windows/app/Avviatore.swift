// Quello che fa un avviatore (Word.app e simili) dopo che la sua piccola app ha trovato Programmi Windows.
// Resta acceso, senza icona nel Dock, finché il programma è aperto: così un secondo clic porta avanti la finestra che c'è già.
import AppKit

final class Avviatore: NSObject, NSApplicationDelegate {
    private let p: Programma, m: Motore, coda = DispatchQueue(label: "avvio")
    private var aperti: [String: Process] = [:], inizi: [String: Date] = [:], visti = Set<String>(), documenti: [URL] = [], partito = false, pannello: Pannello?, registri: [String: URL] = [:]
    init(_ p: Programma) { self.p = p; m = Motore(p.ambiente) }

    func application(_ a: NSApplication, open u: [URL]) { let f = u.filter(\.isFileURL); if partito { f.forEach { avvia($0) } } else { documenti += f } }
    func applicationDidFinishLaunching(_ n: Notification) {
        partito = true; if documenti.isEmpty { avvia(nil) } else { documenti.forEach { avvia($0) } }
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.guarda() }
    }
    func applicationShouldHandleReopen(_ a: NSApplication, hasVisibleWindows: Bool) -> Bool {
        if pannello != nil { return false }
        let f = finestre(di: processiMiei())
        if let q = f.first { diario("riporto avanti \(p.nome)"); porta(q.pid) } else { avvia(nil) }   // c'è ma non si vede: se ne apre un altro, come farebbe Windows
        return false
    }
    private func processiMiei() -> Set<pid_t> { let s = Set(aperti.keys); return processi { v in v["HML_ATTIVITA"].map(s.contains) ?? false } }
    private func porta(_ pid: pid_t) {
        guard let a = NSRunningApplication(processIdentifier: pid) else { return }
        NSApp.yieldActivation(to: a); if !a.activate(from: .current, options: []) { a.activate(options: []) }
    }

    private func avvia(_ documento: URL?) {
        let segno = UUID().uuidString, t = Pannello.mostra(p.nome, icona: NSApp.applicationIconImage) { [weak self] in self?.annulla(segno) }
        pannello?.close(); pannello = t; let adesso = Date()
        coda.async { [self] in
            do {
                guard fm.fileExists(atPath: m.prefisso.appendingPathComponent(p.file).path) || !m.esiste else {
                    throw Guaio(titolo: "«\(p.nome)» non c'è più", consiglio: "Il programma è stato tolto dall'ambiente «\(p.ambiente.nome)». Installalo di nuovo da Programmi Windows.")
                }
                try m.prepara(crea: false, passo: { s in DispatchQueue.main.async { t.testo(s) } })
                if p.ambiente == .programmi, p.file.contains("/Microsoft Office/") { m.sistemaOffice() }
                let r = nuovoRegistro(p.nome); var a = [p.programma] + argomenti(p.argomenti), strumento = false
                if let documento { if let w = percorsoWindows(documento.path) { a.append(w) } else { a = [Motore.strumento.path, "apri"] + a + [documento.path]; strumento = true } }
                let c = p.cartella.isEmpty ? m.prefisso.appendingPathComponent(p.file).deletingLastPathComponent() : cartellaMac(p.cartella)
                let q = try m.avvia(a, in: c, segno: segno, registro: r); diario("avviato \(p.nome) \(q.processIdentifier)\(strumento ? " con strumento" : "")")
                DispatchQueue.main.async { self.aperti[segno] = q; self.inizi[segno] = adesso; self.registri[segno] = r }
            } catch { DispatchQueue.main.async { t.close(); if self.pannello === t { self.pannello = nil }; self.mostra(error as? Guaio ?? Guaio(titolo: "«\(self.p.nome)» non parte", consiglio: error.localizedDescription)) } }
        }
    }
    private func cartellaMac(_ w: String) -> URL {
        let q = w.replacingOccurrences(of: "\\", with: "/")
        return q.lowercased().hasPrefix("c:/") ? Posti.dischi(p.ambiente).appendingPathComponent(String(q.dropFirst(3))) : m.prefisso.appendingPathComponent(p.file).deletingLastPathComponent()
    }
    private func annulla(_ segno: String) {
        let q = processi(segno: segno); diario("annullato \(p.nome)"); q.forEach { kill($0, SIGTERM) }
        DispatchQueue.global().asyncAfter(deadline: .now() + 3) { processi(segno: segno).forEach { kill($0, SIGKILL) } }
        pannello?.close(); pannello = nil; aperti[segno] = nil; seFinito()
    }

    /// Una volta al secondo: è comparsa la finestra? Il programma si è chiuso? E come?
    private func guarda() {
        for (segno, q) in aperti {
            let da = Date().timeIntervalSince(inizi[segno] ?? Date())
            if !visti.contains(segno) {
                let f = finestre(di: processi(segno: segno))
                if let w = f.first { visti.insert(segno); pannello?.close(); pannello = nil; porta(w.pid); diario("finestra di \(p.nome) dopo \(Int(da)) s") }
                else if da > 12, !visti.isEmpty { pannello?.close(); pannello = nil }   // il documento l'ha preso il programma già aperto
                else if da > 30 { pannello?.testo("«\(p.nome)» ci mette più del solito. La prima volta può volerci qualche minuto.") }
            }
            if let r = registri[segno], let n = (try? fm.attributesOfItem(atPath: r.path)[.size]) as? Int, n > 20_000_000 { truncate(r.path, 0) }
            guard !q.isRunning, processi(segno: segno).isEmpty else { continue }
            aperti[segno] = nil; pannello?.close(); pannello = nil; diario("chiuso \(p.nome) codice \(q.terminationStatus)")
            let fermato = q.terminationReason == .uncaughtSignal && [SIGKILL, SIGTERM].contains(q.terminationStatus)   // «Chiudi tutto» o la chiusura di Wine: non è un guasto
            if !visti.contains(segno), q.terminationStatus != 0, !fermato {
                mostra(Guaio(titolo: "«\(p.nome)» non si è aperto", consiglio: "Riprova. Se succede ancora, usa «Ripara»: programmi e documenti restano. (codice \(q.terminationStatus))", registro: registri[segno], riparabile: true))
            }
        }
        seFinito()
    }
    private func seFinito() { if partito, aperti.isEmpty, pannello == nil { diario("esce \(p.nome)"); NSApp.terminate(nil) } }

    private func mostra(_ g: Guaio) {
        let b = ["Chiudi", "Apri Programmi Windows"]
        if chiedi("avviatore", g.titolo, g.consiglio, b) == 1 {
            NSWorkspace.shared.openApplication(at: contenuti.deletingLastPathComponent(), configuration: NSWorkspace.OpenConfiguration()) { _, _ in DispatchQueue.main.async { self.seFinito() } }
        } else { seFinito() }
    }
}

/// La finestrella «Apro Word…», che dice sempre che cosa sta succedendo.
final class Pannello: NSPanel {
    private let riga = NSTextField(wrappingLabelWithString: ""); private var alla: (() -> Void)?
    static func mostra(_ nome: String, icona: NSImage?, annulla: @escaping () -> Void) -> Pannello {
        let p = Pannello(contentRect: NSRect(x: 0, y: 0, width: 380, height: 96), styleMask: [.titled, .fullSizeContentView], backing: .buffered, defer: false)
        p.titleVisibility = .hidden; p.titlebarAppearsTransparent = true; p.isMovableByWindowBackground = true; p.level = .floating; p.isReleasedWhenClosed = false; p.alla = annulla
        let i = NSImageView(image: icona ?? NSImage()); i.imageScaling = .scaleProportionallyUpOrDown
        let g = NSProgressIndicator(); g.style = .spinning; g.controlSize = .small; g.startAnimation(nil)
        let b = NSButton(title: "Annulla", target: p, action: #selector(premuto)); b.keyEquivalent = "\u{1b}"
        p.riga.stringValue = "Apro «\(nome)»…"; p.riga.font = .systemFont(ofSize: 13); p.riga.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let s = NSStackView(views: [i, g, p.riga, b]); s.spacing = 12; s.edgeInsets = NSEdgeInsets(top: 16, left: 16, bottom: 16, right: 16); s.translatesAutoresizingMaskIntoConstraints = false
        let v = NSView(); v.addSubview(s); p.contentView = v
        NSLayoutConstraint.activate([i.widthAnchor.constraint(equalToConstant: 48), i.heightAnchor.constraint(equalToConstant: 48), v.widthAnchor.constraint(equalToConstant: 400),
            s.leadingAnchor.constraint(equalTo: v.leadingAnchor), s.trailingAnchor.constraint(equalTo: v.trailingAnchor), s.topAnchor.constraint(equalTo: v.topAnchor), s.bottomAnchor.constraint(equalTo: v.bottomAnchor)])
        p.center(); p.orderFrontRegardless(); return p
    }
    func testo(_ s: String) { riga.stringValue = s }
    @objc private func premuto() { alla?() }
}

/// Una domanda con dei bottoni; torna il numero di quello premuto. Il primo è quello predefinito.
func chiedi(_ chiave: String, _ titolo: String, _ testo: String, _ bottoni: [String]) -> Int {
    diario("domanda \(chiave): \(titolo) | \(testo)")
    if let r = risposta(chiave), let i = bottoni.firstIndex(where: { $0.hasPrefix(r) }) { diario("risposta \(chiave): \(bottoni[i])"); return i }
    let a = NSAlert(); a.messageText = titolo; a.informativeText = testo; bottoni.forEach { a.addButton(withTitle: $0) }
    if bottoni.count > 1, let u = a.buttons.last, bottoni.last == "Annulla" { u.keyEquivalent = "\u{1b}" }
    NSApp.activate(ignoringOtherApps: true); let i = a.runModal().rawValue - NSApplication.ModalResponse.alertFirstButtonReturn.rawValue
    diario("risposta \(chiave): \(bottoni[max(0, min(i, bottoni.count - 1))])"); return i
}

private var delegato: NSApplicationDelegate?
@_cdecl("pw_avviatore") public func pwAvviatore() -> Int32 {
    let a = NSApplication.shared
    guard let d = Bundle.main.object(forInfoDictionaryKey: "HMLDati") as? Data, let p = try? JSONDecoder().decode(Programma.self, from: d) else {
        _ = chiedi("avviatore", "Questa icona è rovinata", "Buttala nel Cestino, poi in Programmi Windows premi «Ripara»: la rifà nuova.", ["Chiudi"]); return 1
    }
    let x = Avviatore(p); delegato = x; a.delegate = x; a.setActivationPolicy(.accessory); a.run(); return 0
}
@_cdecl("pw_app") public func pwApp() -> Int32 {
    let a = NSApplication.shared, x = App(); delegato = x; a.delegate = x; a.setActivationPolicy(.regular); a.run(); return 0
}
