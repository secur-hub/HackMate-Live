// L'app: menu, finestra principale con le due sezioni, domande e file aperti dal Finder.
import AppKit
import UniformTypeIdentifiers

final class App: NSObject, NSApplicationDelegate, NSMenuItemValidation {
    private var finestra: Finestra?, inAttesa: [URL] = [], pronta = false

    func applicationWillFinishLaunching(_ n: Notification) { NSApp.mainMenu = menu() }
    func applicationDidFinishLaunching(_ n: Notification) {
        let qui = Bundle.main.bundlePath
        if qui.contains("/AppTranslocation/") || (qui.hasPrefix("/Volumes/") && !fm.isWritableFile(atPath: qui)) {
            _ = chiedi("sposta", "Prima metti Programmi Windows in Applicazioni", "Trascina l'icona di Programmi Windows nella cartella Applicazioni, poi aprila da lì. Da qui le icone dei programmi non funzionerebbero.", ["Ho capito"]); NSApp.terminate(nil); return
        }
        togliQuarantena(qui)
        try? fm.createDirectory(at: Posti.base, withIntermediateDirectories: true)
        try? qui.write(to: Posti.base.appendingPathComponent("app.txt"), atomically: true, encoding: .utf8)   // gli avviatori ci trovano da qui, anche se l'app cambia posto
        Raccolta.sposta(); finestra = Finestra(self); finestra!.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true); pronta = true
        diario("app pronta, motore \(Motore.versione)"); Centro.solo.riprendi()
        // Wine si prepara negli ambienti che ci sono già: il primo programma aperto lo trova pronto (Impostazioni › Avvio dei programmi)
        DispatchQueue.global(qos: .utility).async { for a in Ambiente.allCases { Motore(a).preavvia() } }
        let f = inAttesa; inAttesa = []; f.forEach(apri)
        Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { _ in Centro.solo.sorveglia() }
        if let prova { Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] _ in self?.comandoDiProva(prova + "/comando.txt") } }
    }
    /// Solo nelle prove automatiche: gli stessi gesti dei bottoni, chiesti da un file.
    private func comandoDiProva(_ f: String) {
        guard let t = try? String(contentsOfFile: f, encoding: .utf8) else { return }
        try? fm.removeItem(atPath: f); let c = t.trimmingCharacters(in: .whitespacesAndNewlines).split(separator: " ", maxSplits: 1).map(String.init); guard c.count == 2 else { return }
        diario("comando \(c[0]) \(c[1])"); let a = Ambiente(rawValue: c[1]), p = Centro.solo.raccolte.values.flatMap { $0.programmi() }.first { $0.nome == c[1] }
        switch c[0] {
        case "ripara": a.map(Sezione.ripara)
        case "ricomincia": Centro.solo.attivita.last { $0.guaio?.perso == true }.map(Sezione.ricomincia)
        case "chiudi": a.map(Sezione.chiudi)
        case "rimuovi": p.map(Tessera.rimuovi)
        case "avvia": p.map(Centro.solo.avvia)
        case "componenti": a.map(FinestraComponenti.mostra)
        case "essenziali": a.map { FinestraComponenti.mostra($0); FinestraComponenti.essenziali($0) }
        case "impostazioni": FinestraImpostazioni.mostra()
        case "consenso-via": Componenti.togli()
        case "script":   // «script /percorso/file.cmd|argomenti»: come «Esegui di nuovo» con gli argomenti
            let x = c[1].split(separator: "|", maxSplits: 1).map(String.init); Script.apri(URL(fileURLWithPath: x[0]), argomenti: x.count > 1 ? x[1] : "")
        case "ferma-script": FinestraScript.aperte.last?.fermati()
        case "ambiente-script", "uscita-script": FinestraImpostazioni.mostra(); FinestraImpostazioni.sola?.scegli(c[0], c[1])
        case "foto": diario("disposizione \(finestra?.inOrdine == true ? "giusta" : "sbagliata")"); if let v = (NSApp.keyWindow ?? finestra)?.contentView, let b = v.bitmapImageRepForCachingDisplay(in: v.bounds) { v.cacheDisplay(in: v.bounds, to: b); try? b.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: c[1])) }
        default: diario("comando sconosciuto")
        }
    }
    /// L'utente ha già detto a macOS di aprire l'app: i pezzi di Wine che ci stanno dentro non devono fermarsi uno per uno.
    private func togliQuarantena(_ qui: String) {
        guard getxattr(qui, "com.apple.quarantine", nil, 0, 0, XATTR_NOFOLLOW) >= 0 else { return }
        var n = 0; if let e = fm.enumerator(atPath: qui) { while let f = e.nextObject() as? String { if removexattr(qui + "/" + f, "com.apple.quarantine", XATTR_NOFOLLOW) == 0 { n += 1 } } }
        if removexattr(qui, "com.apple.quarantine", XATTR_NOFOLLOW) == 0 { n += 1 }; diario("quarantena tolta da \(n) file")
    }
    func application(_ a: NSApplication, open u: [URL]) { let f = u.filter(\.isFileURL); if pronta { f.forEach(apri) } else { inAttesa += f } }
    func applicationShouldHandleReopen(_ a: NSApplication, hasVisibleWindows v: Bool) -> Bool { finestra?.makeKeyAndOrderFront(nil); return true }
    func applicationShouldTerminateAfterLastWindowClosed(_ a: NSApplication) -> Bool { !Centro.solo.inCorso }
    func applicationShouldTerminate(_ a: NSApplication) -> NSApplication.TerminateReply {
        guard Centro.solo.attivita.contains(where: { $0.stato == .lavora }) else { return .terminateNow }
        return chiedi("esci", "C'è un'operazione in corso", "Se esci adesso resta a metà e dovrai rifarla. Programmi già installati e documenti non corrono rischi.", ["Resta", "Esci lo stesso"]) == 1 ? .terminateNow : .terminateCancel
    }

    // MARK: aprire e installare
    func apri(_ f: URL) { apri(f, in: nil) }
    func apri(_ f: URL, in scelto: Ambiente?) {
        if èScript(f.lastPathComponent) { Script.apri(f, in: scelto); return }
        diario("apri \(f.path)")
        do {
            let msi = try Centro.controlla(f), c = Centro.solo
            var essenziali = false
            guard let a = scelto ?? c.ambienteNoto(f) ?? domandaAmbiente(f, &essenziali) else { return }
            if !msi, let l = spazioLibero(), l < spazioOffice, installaOffice(f, (try? Data(contentsOf: f, options: .mappedIfSafe)) ?? Data()),
               chiedi("spazio", "Per Office c'è poco spazio", "Servono circa \(spazioOffice / 1_000_000_000) GB liberi: una parte serve solo durante l'installazione. Adesso ce ne sono \(l / 1_000_000_000). Svuota il Cestino o sposta qualche file grande, poi riprova.", ["Annulla", "Continua lo stesso"]) != 1 { return }
            var e: [Componente] = []
            if essenziali {   // la casella della domanda: i componenti essenziali di Microsoft, solo con la licenza accettata
                let x = Componenti.catalogo().filter(\.essenziale)
                if !x.isEmpty, Componenti.chiediLicenze("Preparo anche i componenti essenziali di Windows?", "Insieme a «\(a.nome)» scarico dai server di Microsoft e installo: \(elencoNomi(x)).", x, casella: false).accetta { e = x }
            }
            c.ricorda(f, a); c.apri(f, in: a, msi: msi, essenziali: e)
        } catch { let g = error as! Guaio; _ = chiedi("guaio", g.titolo, g.consiglio, ["OK"]) }
    }
    private func domandaAmbiente(_ f: URL, _ essenziali: inout Bool) -> Ambiente? {
        let t = "Dove metto «\(f.lastPathComponent)»?", s = "Programmi: Office e gli altri programmi di Windows.\nGiochi: i giochi, che usano la scheda grafica.\n\nI due ambienti sono separati. Per questo file la scelta resta ricordata.", b = ["Programmi", "Giochi", "Annulla"]
        // finché un ambiente non c'è, si può chiedere di prepararlo con i componenti essenziali di Microsoft (spento di base)
        let i: Int
        if Ambiente.allCases.contains(where: { !Centro.solo.motori[$0]!.esiste }), Componenti.catalogo().contains(where: \.essenziale) {
            let r = chiedi("ambiente", t, s, b, casella: "Prepara anche i componenti essenziali di Windows (scaricati da Microsoft)"); i = r.bottone; essenziali = r.casella && i < 2
        } else { i = chiedi("ambiente", t, s, b) }
        return i == 0 ? .programmi : i == 1 ? .giochi : nil
    }
    @objc func installa(_ s: Any?) {
        let p = NSOpenPanel(); p.message = "Scegli il programma da installare o da aprire (.exe o .msi), o un file di comandi (.bat o .cmd)"; p.prompt = "Apri"; p.allowsMultipleSelection = false
        p.allowedContentTypes = ["exe", "msi", "bat", "cmd"].flatMap { UTType.types(tag: $0, tagClass: .filenameExtension, conformingTo: nil) }; p.directoryURL = fm.urls(for: .downloadsDirectory, in: .userDomainMask).first
        guard let f = finestra else { return }
        f.makeKeyAndOrderFront(nil); p.beginSheetModal(for: f) { r in if r == .OK, let u = p.url { DispatchQueue.main.async { self.apri(u) } } }
    }
    func aggiungi(in a: Ambiente) {
        let p = NSOpenPanel(); p.message = "Scegli il programma (.exe) già installato in «\(a.nome)» a cui dare un'icona"; p.prompt = "Aggiungi"; p.allowedContentTypes = UTType.types(tag: "exe", tagClass: .filenameExtension, conformingTo: nil)
        p.directoryURL = Posti.dischi(a).appendingPathComponent("Program Files"); guard let f = finestra else { return }
        p.beginSheetModal(for: f) { r in if r == .OK, let u = p.url { Centro.solo.aggiungi(u, nome: u.deletingPathExtension().lastPathComponent, in: a) } }
    }
    @objc func dimenticaScelte(_ s: Any?) {
        guard chiedi("dimentica", "Dimentico in quale ambiente va ogni file?", "La prossima volta che apri un .exe o un .msi te lo chiedo di nuovo. I programmi installati non cambiano.", ["Dimentica", "Annulla"]) == 0 else { return }
        try? Centro.solo.scelte.scrivi([:])
    }
    @objc func impostazioni(_ s: Any?) { FinestraImpostazioni.mostra() }
    @objc func licenze(_ s: Any?) { NSWorkspace.shared.open(risorse.appendingPathComponent("Licenze")) }
    @objc func aiuto(_ s: Any?) { NSWorkspace.shared.open(risorse.appendingPathComponent("LEGGIMI.txt")) }
    @objc func registri(_ s: Any?) { try? fm.createDirectory(at: Posti.registri, withIntermediateDirectories: true); NSWorkspace.shared.open(Posti.registri) }
    @objc func informazioni(_ s: Any?) {
        let t = NSAttributedString(string: "Apre i programmi di Windows sul Mac con Wine.\nSoftware libero, GPL-3.0. Non è un prodotto di Microsoft né di Apple.\nMotore: \(Motore.versione)", attributes: [.font: NSFont.systemFont(ofSize: 11), .foregroundColor: NSColor.labelColor])
        NSApp.orderFrontStandardAboutPanel(options: [.credits: t])
    }
    func validateMenuItem(_ m: NSMenuItem) -> Bool { m.action == #selector(dimenticaScelte) ? !Centro.solo.scelte.leggi().isEmpty : true }

    private func menu() -> NSMenu {
        let b = NSMenu()
        func voce(_ t: String, _ a: Selector?, _ k: String = "", _ d: AnyObject? = nil, _ m: NSEvent.ModifierFlags = .command) -> NSMenuItem { let i = NSMenuItem(title: t, action: a, keyEquivalent: k); i.target = d; i.keyEquivalentModifierMask = m; return i }
        func sotto(_ t: String, _ v: [NSMenuItem]) { let i = NSMenuItem(), m = NSMenu(title: t); v.forEach(m.addItem); i.submenu = m; b.addItem(i); if t == "Finestra" { NSApp.windowsMenu = m }; if t == "Aiuto" { NSApp.helpMenu = m } }
        sotto("Programmi Windows", [voce("Informazioni su Programmi Windows", #selector(informazioni), "", self), voce("Licenze", #selector(licenze), "", self), .separator(), voce("Impostazioni…", #selector(impostazioni), ",", self), .separator(), voce("Nascondi Programmi Windows", #selector(NSApplication.hide(_:)), "h"), voce("Nascondi altre", #selector(NSApplication.hideOtherApplications(_:)), "h", nil, [.command, .option]), voce("Mostra tutte", #selector(NSApplication.unhideAllApplications(_:))), .separator(), voce("Esci da Programmi Windows", #selector(NSApplication.terminate(_:)), "q")])
        sotto("Archivio", [voce("Installa un programma…", #selector(installa), "o", self), voce("Dimentica gli ambienti scelti…", #selector(dimenticaScelte), "", self), .separator(), voce("Mostra i registri", #selector(registri), "", self), .separator(), voce("Chiudi finestra", #selector(NSWindow.performClose(_:)), "w")])
        sotto("Composizione", [voce("Copia", #selector(NSText.copy(_:)), "c"), voce("Seleziona tutto", #selector(NSText.selectAll(_:)), "a")])
        sotto("Finestra", [voce("Contrai", #selector(NSWindow.performMiniaturize(_:)), "m"), voce("Ridimensiona", #selector(NSWindow.performZoom(_:)))])
        sotto("Aiuto", [voce("Come si usa", #selector(aiuto), "?", self)])
        return b
    }
}

private func testo(_ s: String, _ f: NSFont, _ c: NSColor = .labelColor, righe: Int = 1) -> NSTextField {
    let t = righe == 1 ? NSTextField(labelWithString: s) : NSTextField(wrappingLabelWithString: s); t.font = f; t.textColor = c; t.maximumNumberOfLines = righe; t.isSelectable = false
    t.lineBreakMode = righe == 1 ? .byTruncatingTail : .byWordWrapping; t.setContentCompressionResistancePriority(.defaultLow, for: .horizontal); return t
}
/// Spazio vuoto che si allarga: spinge a destra quello che viene dopo.
func molla() -> NSView { let v = NSView(); v.setContentHuggingPriority(.init(1), for: .horizontal); v.setContentCompressionResistancePriority(.init(1), for: .horizontal); return v }
/// Un bottone che porta con sé che cosa fare.
final class Bottone: NSButton {
    private var fa: (() -> Void)?
    convenience init(_ t: String, _ f: @escaping () -> Void) { self.init(title: t, target: nil, action: nil); target = self; action = #selector(premi); fa = f; bezelStyle = .rounded; setContentCompressionResistancePriority(.required, for: .horizontal) }
    @objc private func premi() { fa?() }
}
final class VoceMenu: NSMenuItem {
    private var fa: (() -> Void)?
    convenience init(_ t: String, _ f: @escaping () -> Void) { self.init(title: t, action: #selector(premi), keyEquivalent: ""); target = self; fa = f }
    @objc private func premi() { fa?() }
}

final class Finestra: NSWindow, NSWindowDelegate {
    private unowned let app: App; private let attivita = NSStackView(), sezioni: [Sezione], c = Centro.solo; private var orologio: Timer?
    init(_ a: App) {
        app = a; sezioni = Ambiente.allCases.map { Sezione($0, a) }
        super.init(contentRect: NSRect(x: 0, y: 0, width: 780, height: 600), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        title = "Programmi Windows"; isReleasedWhenClosed = false; minSize = NSSize(width: 640, height: 460); delegate = self; setFrameAutosaveName("principale")
        let installa = Bottone("Installa un programma…") { a.installa(nil) }; installa.keyEquivalent = "\r"; installa.controlSize = .large
        let spiega = testo("Fai doppio clic su un file .exe o .msi (o su un .bat o .cmd), trascinalo qui sotto, oppure premi il bottone.", .systemFont(ofSize: 13), .secondaryLabelColor, righe: 2); spiega.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let testa = NSStackView(views: [spiega, molla(), installa]); testa.spacing = 16; testa.edgeInsets = NSEdgeInsets(top: 16, left: 20, bottom: 14, right: 20)
        let corpo = NSStackView(views: sezioni); corpo.orientation = .vertical; corpo.alignment = .leading; corpo.spacing = 16; corpo.edgeInsets = NSEdgeInsets(top: 4, left: 20, bottom: 20, right: 20); corpo.translatesAutoresizingMaskIntoConstraints = false
        let scorri = NSScrollView(), capovolta = Capovolta(); capovolta.translatesAutoresizingMaskIntoConstraints = false; capovolta.addSubview(corpo)
        scorri.documentView = capovolta; scorri.hasVerticalScroller = true; scorri.drawsBackground = false; scorri.borderType = .noBorder
        attivita.orientation = .vertical; attivita.alignment = .leading; attivita.spacing = 8; attivita.edgeInsets = NSEdgeInsets(top: 12, left: 20, bottom: 14, right: 20)
        let riga = NSBox(); riga.boxType = .separator
        let tutto = NSStackView(views: [testa, scorri, riga, attivita]); tutto.orientation = .vertical; tutto.spacing = 0; tutto.alignment = .leading; tutto.translatesAutoresizingMaskIntoConstraints = false
        let v = NSView(); v.addSubview(tutto); contentView = v
        var l = [tutto.leadingAnchor.constraint(equalTo: v.leadingAnchor), tutto.trailingAnchor.constraint(equalTo: v.trailingAnchor), tutto.topAnchor.constraint(equalTo: v.topAnchor), tutto.bottomAnchor.constraint(equalTo: v.bottomAnchor),
            capovolta.topAnchor.constraint(equalTo: scorri.contentView.topAnchor), capovolta.leadingAnchor.constraint(equalTo: scorri.contentView.leadingAnchor), capovolta.trailingAnchor.constraint(equalTo: scorri.contentView.trailingAnchor),
            corpo.topAnchor.constraint(equalTo: capovolta.topAnchor), corpo.leadingAnchor.constraint(equalTo: capovolta.leadingAnchor), corpo.trailingAnchor.constraint(equalTo: capovolta.trailingAnchor), corpo.bottomAnchor.constraint(equalTo: capovolta.bottomAnchor)]
        for x in [testa, scorri, riga, attivita] as [NSView] { l.append(x.widthAnchor.constraint(equalTo: tutto.widthAnchor)) }
        for s in sezioni { l.append(s.widthAnchor.constraint(equalTo: corpo.widthAnchor, constant: -40)) }
        NSLayoutConstraint.activate(l); scorri.setContentHuggingPriority(.defaultLow, for: .vertical); scorri.setContentCompressionResistancePriority(.defaultLow, for: .vertical)
        c.cambiato = { [weak self] in self?.aggiorna() }; aggiorna(); if !setFrameUsingName("principale") { center() }
        orologio = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.tempi() }
    }
    var inOrdine: Bool { sezioni.allSatisfy(\.inOrdine) }
    func windowDidBecomeKey(_ n: Notification) { sezioni.forEach { $0.aggiorna() } }
    private func tempi() { for case let r as RigaAttivita in attivita.arrangedSubviews { r.tempo() } }
    private func aggiorna() {
        sezioni.forEach { $0.aggiorna() }
        // si rifanno solo le righe cambiate, così un bottone non sparisce sotto il dito
        let ora = attivita.arrangedSubviews.compactMap { $0 as? RigaAttivita }, voglio = Array(c.attivita.suffix(4))
        if ora.map(\.t.id) != voglio.map(\.id) || ora.contains(where: \.vecchia) || (voglio.isEmpty && attivita.arrangedSubviews.isEmpty) {
            attivita.arrangedSubviews.forEach { $0.removeFromSuperview() }
            for t in voglio { let r = RigaAttivita(t, app); attivita.addArrangedSubview(r); r.widthAnchor.constraint(equalTo: attivita.widthAnchor, constant: -40).isActive = true }
            if voglio.isEmpty { attivita.addArrangedSubview(testo("Pronto.", .systemFont(ofSize: 12), .secondaryLabelColor)) }
        } else { ora.forEach { $0.tempo() } }
    }
}
final class Capovolta: NSView { override var isFlipped: Bool { true } }

/// Una riga in fondo alla finestra: che cosa succede, da quanto, e che cosa si può fare.
final class RigaAttivita: NSStackView {
    let t: Attivita; private let stato: Attivita.Stato, nuovi: Int, fermabile: Bool, conRiprova: Bool, sopra: NSTextField, sotto = testo("", .systemFont(ofSize: 11), .secondaryLabelColor, righe: 3)
    var vecchia: Bool { t.stato != stato || t.nuovi.count != nuovi || t.fermabile != fermabile || (t.riprova != nil) != conRiprova }
    init(_ x: Attivita, _ app: App) {
        t = x; stato = x.stato; nuovi = x.nuovi.count; fermabile = x.fermabile; conRiprova = x.riprova != nil; sopra = testo(x.testo, .systemFont(ofSize: 13, weight: .medium), .labelColor, righe: 2)
        super.init(frame: .zero); spacing = 10; let c = Centro.solo
        switch stato {
        case .lavora, .aperto: let g = NSProgressIndicator(); g.style = .spinning; g.controlSize = .small; g.startAnimation(nil); addArrangedSubview(g)
        case .finita, .guaio:
            let buono = stato == .finita, i = NSImageView(image: NSImage(systemSymbolName: buono ? "checkmark.circle.fill" : "exclamationmark.triangle.fill", accessibilityDescription: buono ? "Fatto" : "Attenzione")!); i.contentTintColor = buono ? .systemGreen : .systemOrange; addArrangedSubview(i)
        }
        let colonna = NSStackView(views: [sopra, sotto]); colonna.orientation = .vertical; colonna.alignment = .leading; colonna.spacing = 2; addArrangedSubview(colonna); addArrangedSubview(molla())
        if fermabile { addArrangedSubview(Bottone("Interrompi") { x.interrompi() }) }
        if let p = x.nuovi.first, x.nuovi.count == 1 { addArrangedSubview(Bottone("Apri") { c.avvia(p) }) }
        if stato == .guaio {
            if let r = x.guaio?.registro { addArrangedSubview(Bottone("Dettagli") { NSWorkspace.shared.open(r) }) }
            if x.guaio?.riparabile == true { addArrangedSubview(Bottone("Ripara…") { c.togli(x); Sezione.ripara(x.ambiente) }) }
            if x.guaio?.perso == true { addArrangedSubview(Bottone("Ricomincia da capo…") { Sezione.ricomincia(x) }) }
            if let r = x.riprova { addArrangedSubview(Bottone("Riprova", r)) }
        }
        if stato == .finita || stato == .guaio { addArrangedSubview(Bottone("OK") { c.togli(x) }) }
        tempo()
    }
    required init?(coder: NSCoder) { nil }
    func tempo() {
        let s = Int(Date().timeIntervalSince(t.inizio)); if sopra.stringValue != t.testo { sopra.stringValue = t.testo }
        sotto.stringValue = t.stato == .guaio ? t.guaio?.consiglio ?? "" : t.stato == .finita ? "\(t.ambiente.nome)" : "\(t.ambiente.nome) · da \(s < 60 ? "\(s) secondi" : "\(s / 60) min \(s % 60) s")"
    }
}

/// Il riquadro dei programmi. Disegnato qui: in macOS 27 NSBox non segue più il suo contenuto, e le icone finivano sopra il titolo.
final class Riquadro: NSView {
    var acceso = false { didSet { needsDisplay = true } }
    override func draw(_ r: NSRect) {
        let s: CGFloat = acceso ? 2 : 1, p = NSBezierPath(roundedRect: bounds.insetBy(dx: s / 2, dy: s / 2), xRadius: 10, yRadius: 10); p.lineWidth = s
        NSColor.controlBackgroundColor.setFill(); p.fill(); (acceso ? NSColor.controlAccentColor : .separatorColor).setStroke(); p.stroke()
    }
}

/// Un ambiente: titolo, comandi e programmi.
final class Sezione: NSView {
    private let a: Ambiente; private unowned let app: App; private let stato = testo("", .systemFont(ofSize: 12), .secondaryLabelColor), griglia = Griglia(), vuoto: NSTextField, scatola = Riquadro(); private var bottoni: [Bottone] = [], mostrati: [Programma]?
    init(_ x: Ambiente, _ ap: App) {
        a = x; app = ap; vuoto = testo("Qui non c'è ancora niente. Trascina qui un file .exe o .msi per installarlo in «\(x.nome)».", .systemFont(ofSize: 13), .secondaryLabelColor, righe: 2)
        super.init(frame: .zero); registerForDraggedTypes([.fileURL])
        let titolo = testo(x.nome, .systemFont(ofSize: 20, weight: .semibold)), sotto = testo(x.spiega, .systemFont(ofSize: 12), .secondaryLabelColor)
        let nomi = NSStackView(views: [titolo, NSStackView(views: [sotto, stato])]); nomi.orientation = .vertical; nomi.alignment = .leading; nomi.spacing = 1; nomi.setHuggingPriority(.defaultLow, for: .horizontal)
        bottoni = [Bottone("Apri la cartella") { NSWorkspace.shared.open(Posti.dischi(x)) }, Bottone("Chiudi tutto") { Sezione.chiudi(x) }, Bottone("Ripara") { Sezione.ripara(x) }, Bottone("Componenti di Windows…") { FinestraComponenti.mostra(x) }]
        let testa = NSStackView(views: [nomi, molla()] + bottoni); testa.spacing = 8; testa.alignment = .centerY
        let dentro = NSStackView(views: [vuoto, griglia]); dentro.orientation = .vertical; dentro.alignment = .leading; dentro.translatesAutoresizingMaskIntoConstraints = false; scatola.addSubview(dentro)
        let tutto = NSStackView(views: [testa, scatola]); tutto.orientation = .vertical; tutto.alignment = .leading; tutto.spacing = 10; tutto.translatesAutoresizingMaskIntoConstraints = false; addSubview(tutto); let k = scatola
        NSLayoutConstraint.activate([tutto.leadingAnchor.constraint(equalTo: leadingAnchor), tutto.trailingAnchor.constraint(equalTo: trailingAnchor), tutto.topAnchor.constraint(equalTo: topAnchor), tutto.bottomAnchor.constraint(equalTo: bottomAnchor),
            testa.widthAnchor.constraint(equalTo: tutto.widthAnchor), scatola.widthAnchor.constraint(equalTo: tutto.widthAnchor), griglia.widthAnchor.constraint(equalTo: dentro.widthAnchor), vuoto.widthAnchor.constraint(equalTo: dentro.widthAnchor),
            dentro.leadingAnchor.constraint(equalTo: k.leadingAnchor, constant: 13), dentro.trailingAnchor.constraint(equalTo: k.trailingAnchor, constant: -13), dentro.topAnchor.constraint(equalTo: k.topAnchor, constant: 13), dentro.bottomAnchor.constraint(equalTo: k.bottomAnchor, constant: -13)])
        aggiorna()
    }
    required init?(coder: NSCoder) { nil }
    func aggiorna() {
        let c = Centro.solo, m = c.motori[a]!, p = c.raccolte[a]!.programmi(), lavora = c.occupato(a)
        stato.stringValue = "· " + (lavora ? "Al lavoro…" : !m.esiste ? "Si prepara da solo la prima volta" : m.sano ? (p.isEmpty ? "Pronto" : p.count == 1 ? "1 programma" : "\(p.count) programmi") : "Da riparare: premi «Ripara»")
        bottoni.forEach { $0.isEnabled = m.esiste && !lavora }; bottoni[0].isEnabled = m.esiste; bottoni[3].isEnabled = m.esiste
        vuoto.isHidden = !p.isEmpty; griglia.isHidden = p.isEmpty
        if mostrati != p { mostrati = p; griglia.metti(p.map { Tessera($0, app) }) }
    }

    /// Per le prove: quello che si vede sta dentro il riquadro, e il riquadro sotto il titolo?
    var inOrdine: Bool {
        layoutSubtreeIfNeeded(); let r = scatola.convert(scatola.bounds, to: nil), b = bottoni[0].convert(bottoni[0].bounds, to: nil)
        return r.height > 30 && r.maxY <= b.minY && [vuoto, griglia].filter { !$0.isHidden }.allSatisfy { r.insetBy(dx: -1, dy: -1).contains($0.convert($0.bounds, to: nil)) }
    }

    static func chiudi(_ a: Ambiente) {
        let c = Centro.solo
        guard chiedi("chiudi", "Chiudo tutti i programmi di «\(a.nome)»?", "I programmi con documenti non salvati ti chiederanno che cosa fare.", ["Chiudi tutto", "Annulla"]) == 0 else { return }
        c.chiudi(a, forza: false) { bene in
            if !bene, chiedi("forza", "Qualche programma di «\(a.nome)» non si è chiuso", "Forse aspetta una tua risposta: guarda le sue finestre. Se lo chiudi di forza, quello che non hai salvato va perso.", ["Aspetta", "Chiudi di forza"]) == 1 { c.chiudi(a, forza: true) { _ in } }
        }
    }
    static func ripara(_ a: Ambiente) {
        let c = Centro.solo
        guard chiedi("ripara", "Riparo «\(a.nome)»?", "Rimetto a posto i file di Windows, le impostazioni e le icone. Programmi e documenti restano. I programmi aperti in «\(a.nome)» vengono chiusi: prima salva quello che stai facendo.", ["Ripara", "Annulla"]) == 0 else { return }
        c.chiudi(a, forza: false) { bene in
            if !bene, chiedi("forza", "Qualche programma di «\(a.nome)» non si è chiuso", "Per riparare deve essere chiuso. Se lo chiudi di forza, quello che non hai salvato va perso.", ["Aspetta", "Chiudi di forza"]) != 1 { return }
            c.ripara(a)
        }
    }

    static func ricomincia(_ x: Attivita) {
        let a = x.ambiente
        guard chiedi("ricomincia", "Ricomincio «\(a.nome)» da capo?", "Preparo un ambiente nuovo e vuoto: i programmi di «\(a.nome)» andranno installati di nuovo. Quello di adesso non si cancella: resta nella cartella «Messi da parte». L'altro ambiente e i tuoi documenti non cambiano.", ["Annulla", "Ricomincia da capo"]) == 1 else { return }
        Centro.solo.togli(x); Centro.solo.ricomincia(a)
    }

    // MARK: trascinare un file sulla sezione ne sceglie l'ambiente
    private func file(_ i: NSDraggingInfo) -> [URL] { ((i.draggingPasteboard.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL]) ?? []).filter { ["exe", "msi", "bat", "cmd"].contains($0.pathExtension.lowercased()) } }
    override func draggingEntered(_ i: NSDraggingInfo) -> NSDragOperation { guard !file(i).isEmpty else { return [] }; scatola.acceso = true; return .copy }
    override func draggingExited(_ i: NSDraggingInfo?) { scatola.acceso = false }
    override func draggingEnded(_ i: NSDraggingInfo) { draggingExited(nil) }
    override func performDragOperation(_ i: NSDraggingInfo) -> Bool { let f = file(i); DispatchQueue.main.async { f.forEach { self.app.apri($0, in: self.a) } }; return !f.isEmpty }
    override func menu(for e: NSEvent) -> NSMenu? {
        guard Centro.solo.motori[a]!.esiste else { return nil }
        let m = NSMenu(), a = self.a, app = self.app; m.addItem(VoceMenu("Aggiungi l'icona di un programma già installato…") { app.aggiungi(in: a) }); return m
    }
}

/// Le icone, in righe che seguono la larghezza della finestra.
final class Griglia: NSView {
    private let lato = NSSize(width: 124, height: 132); private var altezza: CGFloat = 132
    override var isFlipped: Bool { true }
    func metti(_ t: [Tessera]) { subviews.forEach { $0.removeFromSuperview() }; t.forEach(addSubview); needsLayout = true; ricalcola() }
    private func ricalcola() { let h = CGFloat(max(1, (subviews.count + colonne - 1) / colonne)) * lato.height; if h != altezza { altezza = h; invalidateIntrinsicContentSize() } }
    private var colonne: Int { max(1, Int(max(bounds.width, lato.width) / lato.width)) }
    override var intrinsicContentSize: NSSize { NSSize(width: NSView.noIntrinsicMetric, height: altezza) }
    override func layout() { super.layout(); ricalcola(); for (i, v) in subviews.enumerated() { v.frame = NSRect(x: CGFloat(i % colonne) * lato.width, y: CGFloat(i / colonne) * lato.height, width: lato.width, height: lato.height) } }
}

/// Un programma: un clic lo apre, i tre puntini danno le altre scelte.
final class Tessera: NSView {
    private let p: Programma; private unowned let app: App
    init(_ x: Programma, _ ap: App) {
        p = x; app = ap; super.init(frame: .zero)
        let i = Bottone("") { Centro.solo.avvia(x) }; i.isBordered = false; i.imagePosition = .imageOnly; i.imageScaling = .scaleProportionallyUpOrDown; i.toolTip = "Apri \(x.nome)"; i.setAccessibilityLabel("Apri \(x.nome)")
        let f = Raccolta.presenti()[x.id]?.appendingPathComponent("Contents/Resources/icona.icns"); i.image = f.flatMap { NSImage(contentsOf: $0) } ?? NSImage(contentsOf: risorse.appendingPathComponent("generica.icns"))
        let n = testo(x.nome, .systemFont(ofSize: 12), .labelColor, righe: 2); n.alignment = .center; n.toolTip = x.nome
        let altro = NSPopUpButton(frame: .zero, pullsDown: true); altro.isBordered = false; altro.setAccessibilityLabel("Altre scelte per \(x.nome)"); altro.menu = scelte(); (altro.cell as? NSPopUpButtonCell)?.arrowPosition = .noArrow
        for v in [i, n, altro] as [NSView] { v.translatesAutoresizingMaskIntoConstraints = false; addSubview(v) }
        NSLayoutConstraint.activate([i.topAnchor.constraint(equalTo: topAnchor, constant: 8), i.centerXAnchor.constraint(equalTo: centerXAnchor), i.widthAnchor.constraint(equalToConstant: 72), i.heightAnchor.constraint(equalToConstant: 72),
            n.topAnchor.constraint(equalTo: i.bottomAnchor, constant: 6), n.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 6), n.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -6),
            altro.topAnchor.constraint(equalTo: topAnchor, constant: 4), altro.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -2), altro.widthAnchor.constraint(equalToConstant: 26)])
    }
    required init?(coder: NSCoder) { nil }
    override func menu(for e: NSEvent) -> NSMenu? { let m = scelte(); m.removeItem(at: 0); return m }
    private func scelte() -> NSMenu {
        let m = NSMenu(), p = self.p, t = NSMenuItem(title: "", action: nil, keyEquivalent: ""); t.image = NSImage(systemSymbolName: "ellipsis.circle", accessibilityDescription: "Altre scelte"); m.addItem(t)   // nei menu a tendina la prima voce è il bottone
        m.addItem(VoceMenu("Apri") { Centro.solo.avvia(p) })
        m.addItem(VoceMenu("Mostra l'icona nel Finder") { if let a = Raccolta.presenti()[p.id] { NSWorkspace.shared.activateFileViewerSelecting([a]) } })
        m.addItem(.separator()); m.addItem(VoceMenu("Rimuovi…") { Tessera.rimuovi(p) }); return m
    }
    static func rimuovi(_ p: Programma) {
        if p.disinstalla.isEmpty {
            if chiedi("togli", "Tolgo l'icona di «\(p.nome)»?", "Questo programma non ha un disinstallatore: sparisce l'icona, i suoi file restano nella cartella di «\(p.ambiente.nome)».", ["Togli l'icona", "Annulla"]) == 0 { Centro.solo.togliIcona(p) }
            return
        }
        // Office e altri gruppi di programmi hanno un disinstallatore solo: va detto prima
        let insieme = p.chiave.isEmpty ? [] : (Centro.solo.raccolte[p.ambiente]?.programmi() ?? []).filter { $0.chiave == p.chiave && $0.id != p.id }.map(\.nome)
        let anche = insieme.isEmpty ? "" : "Insieme se ne vanno anche \(insieme.joined(separator: ", ")): hanno lo stesso disinstallatore. "
        if chiedi("rimuovi", "Rimuovo «\(p.nome)»?", anche + "Si apre il disinstallatore. I tuoi documenti restano dove sono.", ["Rimuovi", "Annulla"]) == 0 { Centro.solo.rimuovi(p) }
    }
}
