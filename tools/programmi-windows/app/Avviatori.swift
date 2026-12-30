// Le piccole app in Applicazioni › Programmi Windows (vedi Posti.avviatori): una per programma, con la sua icona. Dentro c'è solo un avviatore di poche righe
// che cerca Programmi Windows e gli passa la mano: così un aggiornamento dell'app non le rompe e non vanno rifatte.
import AppKit
import ImageIO

final class Raccolta {
    let motore: Motore
    var ambiente: Ambiente { motore.ambiente }
    init(_ m: Motore) { motore = m }
    private var archivio: Archivio<[Programma]> { Archivio(file: motore.prefisso.appendingPathComponent("programmi.json"), vuoto: []) }
    func programmi() -> [Programma] { archivio.leggi().sorted { $0.nome.localizedStandardCompare($1.nome) == .orderedAscending } }
    func file(_ p: Programma) -> URL { motore.prefisso.appendingPathComponent(p.file) }

    /// Quelli visti l'ultima volta che si è fatto l'elenco: se cambiano, qualche programma ne ha installato un altro per conto suo.
    private var archivioVisti: Archivio<[String]> { Archivio(file: motore.prefisso.appendingPathComponent("collegamenti.json"), vuoto: []) }
    func visti() -> Set<String> { Set(archivioVisti.leggi()) }
    static func senzaScrivania(_ s: Set<String>) -> Set<String> { s.filter { !$0.contains("/Desktop/") } }

    /// I collegamenti presenti adesso, guardati dal Mac: costa poco e si può fare spesso.
    func collegamenti() -> Set<String> {
        let c = Posti.dischi(ambiente), u = c.appendingPathComponent("users")
        var posti = [c.appendingPathComponent("ProgramData/Microsoft/Windows/Start Menu"), u.appendingPathComponent("Public/Desktop"), scrivania]
        for x in (try? fm.contentsOfDirectory(at: u, includingPropertiesForKeys: nil)) ?? [] { posti.append(x.appendingPathComponent("AppData/Roaming/Microsoft/Windows/Start Menu")) }
        var e = Set<String>()
        for d in posti {
            let diretti = d == scrivania
            guard let g = fm.enumerator(at: d, includingPropertiesForKeys: [.contentModificationDateKey], options: diretti ? [.skipsSubdirectoryDescendants, .skipsPackageDescendants] : []) else { continue }
            for case let f as URL in g where f.pathExtension.lowercased() == "lnk" { e.insert(f.path + "|" + String(((try? f.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? nil)?.timeIntervalSince1970 ?? 0)) }
        }
        return e
    }
    private let scrivania = fm.homeDirectoryForCurrentUser.appendingPathComponent("Desktop")

    /// Chiede a Windows che cosa c'è, aggiorna l'elenco e gli avviatori. Restituisce i programmi nuovi e quelli spariti.
    /// «scrivaniaPrima»: i .lnk che erano già sulla Scrivania del Mac; quelli nuovi del nostro ambiente si mettono via, perché nel Mac non servono.
    @discardableResult func aggiorna(vociPrima: Set<String> = [], scrivaniaPrima: Set<String>? = nil, registro r: URL) throws -> (nuovi: [Programma], tolti: [Programma]) {
        let e = try motore.elenco(registro: r), prima = archivio.leggi()
        var trovati = Programmi.programmi(da: e, ambiente: ambiente, prima: vociPrima)
        for i in trovati.indices {   // quello che si sapeva già sul disinstallatore resta buono
            if let v = prima.first(where: { $0.id == trovati[i].id }), trovati[i].disinstalla.isEmpty, e.voci.contains(where: { $0.chiave == v.chiave }) { trovati[i].disinstalla = v.disinstalla; trovati[i].chiave = v.chiave }
        }
        trovati = trovati.filter { fm.fileExists(atPath: file($0).path) }
        // chi non ha più il collegamento resta finché il suo programma c'è (per esempio quelli aggiunti a mano)
        let restano = prima.filter { p in !trovati.contains { $0.id == p.id } && fm.fileExists(atPath: file(p).path) && (p.collegamento.isEmpty || p.chiave.isEmpty || e.voci.contains { $0.chiave == p.chiave }) && !trovati.contains { $0.programma.lowercased() == p.programma.lowercased() && $0.argomenti == p.argomenti } }
        let tutti = trovati + restano, nuovi = trovati.filter { t in !prima.contains { $0.id == t.id } }, tolti = prima.filter { p in !tutti.contains { $0.id == p.id } }
        try archivio.scrivi(tutti)
        for p in tolti { togliAvviatore(p) }
        try creaAvviatori(tutti, registro: r)
        let primaVisti = fm.fileExists(atPath: archivioVisti.file.path) ? Set(visti().map { ultimo($0.components(separatedBy: "|")[0]) }) : nil
        if let scrivaniaPrima = scrivaniaPrima ?? primaVisti {
            let sc = scrivania.resolvingSymlinksInPath().path, via = motore.prefisso.appendingPathComponent("Collegamenti della Scrivania")
            for c in e.collegamenti where c.dove == "scrivania" {
                let f = scrivania.appendingPathComponent(ultimo(c.lnkNelMac))
                // solo i collegamenti nuovi, che stanno proprio sulla Scrivania e portano a un programma di questo ambiente
                guard !scrivaniaPrima.contains(f.lastPathComponent), c.nelMac.contains("/drive_c/"), URL(fileURLWithPath: c.lnkNelMac).deletingLastPathComponent().resolvingSymlinksInPath().path == sc else { continue }
                try? fm.createDirectory(at: via, withIntermediateDirectories: true)
                try? fm.removeItem(at: via.appendingPathComponent(f.lastPathComponent)); try? fm.moveItem(at: f, to: via.appendingPathComponent(f.lastPathComponent))
            }
        }
        try? archivioVisti.scrivi(collegamenti().sorted())
        diario("elenco \(ambiente.rawValue): \(tutti.map(\.nome).sorted().joined(separator: ", ")); nuovi \(nuovi.count), tolti \(tolti.count)")
        return (nuovi, tolti)
    }
    static func sullaScrivania() -> Set<String> { Set(((try? fm.contentsOfDirectory(atPath: fm.homeDirectoryForCurrentUser.appendingPathComponent("Desktop").path)) ?? []).filter { $0.lowercased().hasSuffix(".lnk") }) }

    /// Un programma scelto a mano, per chi non crea collegamenti.
    func aggiungi(_ f: URL, nome: String, registro r: URL) throws -> Programma {
        let dentro = f.resolvingSymlinksInPath().path, c = Posti.dischi(ambiente).resolvingSymlinksInPath().path + "/"
        guard dentro.hasPrefix(c) else { throw Guaio(titolo: "Quel programma non è in «\(ambiente.nome)»", consiglio: "Scegli un file .exe dentro la cartella dell'ambiente.") }
        let rel = String(dentro.dropFirst(c.count)), win = "C:\\" + rel.replacingOccurrences(of: "/", with: "\\")
        let p = Programma(id: impronta((ambiente.rawValue + "\u{1}" + win.lowercased() + "\u{1}").utf8), nome: nome, ambiente: ambiente, programma: win, file: "drive_c/" + rel, icona: win)
        var t = archivio.leggi(); t.removeAll { $0.id == p.id }; t.append(p); try archivio.scrivi(t); try creaAvviatori(t, registro: r); return p
    }
    func dimentica(_ p: Programma) throws { var t = archivio.leggi(); t.removeAll { $0.id == p.id }; try archivio.scrivi(t); togliAvviatore(p) }

    // MARK: avviatori
    /// Quelli di questo utente, in tutte e due le cartelle, anche se li ha rinominati: vince la cartella di adesso.
    static func presenti() -> [String: URL] {
        let altra = Posti.avviatori == Posti.avviatoriMiei ? Posti.avviatoriComuni : Posti.avviatoriMiei
        return nella(altra).merging(nella(Posti.avviatori)) { $1 }
    }
    /// Quelli di un altro utente del Mac non si contano e non si toccano.
    private static func nella(_ c: URL) -> [String: URL] {
        var e: [String: URL] = [:]
        for a in (try? fm.contentsOfDirectory(at: c, includingPropertiesForKeys: nil)) ?? [] where a.pathExtension == "app" {
            var s = stat(); guard lstat(a.path, &s) == 0, s.st_uid == getuid() else { continue }
            if let d = NSDictionary(contentsOf: a.appendingPathComponent("Contents/Info.plist")), let i = d["HMLProgramma"] as? String { e[i] = a }
        }
        return e
    }
    /// Le icone fatte dalle versioni di prima, in ~/Applications, passano in Applicazioni così come sono. Quelle dei programmi aperti aspettano la volta dopo.
    static func sposta() {
        let da = Posti.avviatoriMiei, a = Posti.avviatori; guard a != da, fm.fileExists(atPath: da.path) else { return }
        let vecchi = nella(da), aperte = Set(NSWorkspace.shared.runningApplications.compactMap { $0.bundleURL?.resolvingSymlinksInPath().path }); var nuovi = nella(a)
        if !vecchi.isEmpty { try? fm.createDirectory(at: a, withIntermediateDirectories: true) }
        for (i, v) in vecchi where !aperte.contains(v.resolvingSymlinksInPath().path) {
            if nuovi[i] != nil { try? fm.removeItem(at: v); diario("doppione tolto: \(v.lastPathComponent)"); continue }
            let nome = v.deletingPathExtension().lastPathComponent; var d = a.appendingPathComponent(v.lastPathComponent), n = 2
            while fm.fileExists(atPath: d.path) { d = a.appendingPathComponent("\(nome) \(n).app"); n += 1 }
            do { try fm.moveItem(at: v, to: d); nuovi[i] = d; LSRegisterURL(d as CFURL, true); diario("spostato avviatore \(d.lastPathComponent)") } catch { diario("avviatore non spostato: \(error.localizedDescription)") }
        }
        // la cartella di prima si toglie solo se è vuota: il file nascosto del Finder non conta
        if let r = try? fm.contentsOfDirectory(atPath: da.path), r.allSatisfy({ $0 == ".DS_Store" }) { try? fm.removeItem(at: da.appendingPathComponent(".DS_Store")); rmdir(da.path) }
    }
    private func togliAvviatore(_ p: Programma) { if let a = Self.presenti()[p.id] { try? fm.removeItem(at: a); diario("tolto avviatore \(a.lastPathComponent)") } }

    func creaAvviatori(_ l: [Programma], registro r: URL) throws {
        Self.sposta()
        let qui = Posti.avviatori; var presenti = Self.presenti(), usati = Set(presenti.values.map { $0.lastPathComponent.lowercased() })
        try? fm.createDirectory(at: qui, withIntermediateDirectories: true)
        let t = Posti.base.appendingPathComponent(".avviatori-\(UUID().uuidString)"); try fm.createDirectory(at: t, withIntermediateDirectories: true); defer { try? fm.removeItem(at: t) }
        var lavori: [(p: Programma, app: URL)] = []
        for p in l {
            let vecchio = presenti[p.id].flatMap { NSDictionary(contentsOf: $0.appendingPathComponent("Contents/Info.plist")) }
            if let v = vecchio, (v["HMLImpronta"] as? String) == Self.improntaAvviatore(p) { continue }   // identico: non si tocca, così macOS non richiede i permessi
            let a = t.appendingPathComponent(p.id + ".app"), c = a.appendingPathComponent("Contents")
            try fm.createDirectory(at: c.appendingPathComponent("MacOS"), withIntermediateDirectories: true); try fm.createDirectory(at: c.appendingPathComponent("Resources"), withIntermediateDirectories: true)
            try fm.copyItem(at: risorse.appendingPathComponent("avvia"), to: c.appendingPathComponent("MacOS/avvia"))
            var i: [String: Any] = ["CFBundleIdentifier": bundleApp + ".avviatore." + p.id, "CFBundleName": p.nome, "CFBundleDisplayName": p.nome, "CFBundleExecutable": "avvia", "CFBundlePackageType": "APPL", "CFBundleIconFile": "icona",
                "CFBundleShortVersionString": "1", "CFBundleVersion": "1", "CFBundleInfoDictionaryVersion": "6.0", "LSMinimumSystemVersion": "15.0", "LSUIElement": true, "NSHighResolutionCapable": true,
                "HMLProgramma": p.id, "HMLApp": contenuti.deletingLastPathComponent().path, "HMLImpronta": Self.improntaAvviatore(p), "HMLDati": try JSONEncoder().encode(p)]
            let perché = "«\(p.nome)» apre e salva qui i tuoi documenti."
            for k in ["NSDesktopFolderUsageDescription", "NSDocumentsFolderUsageDescription", "NSDownloadsFolderUsageDescription", "NSRemovableVolumesUsageDescription", "NSNetworkVolumesUsageDescription"] { i[k] = perché }
            i["NSMicrophoneUsageDescription"] = "«\(p.nome)» vuole usare il microfono."; i["NSCameraUsageDescription"] = "«\(p.nome)» vuole usare la fotocamera."
            // «Alternate»: compare in «Apri con» e non diventa da solo il programma predefinito
            if !p.tipi.isEmpty { i["CFBundleDocumentTypes"] = p.tipi.map { ["CFBundleTypeName": "Documento \($0)", "CFBundleTypeRole": "Editor", "LSHandlerRank": "Alternate", "CFBundleTypeExtensions": [$0]] as [String: Any] } }
            try PropertyListSerialization.data(fromPropertyList: i, format: .xml, options: 0).write(to: c.appendingPathComponent("Info.plist"))
            lavori.append((p, a))
        }
        guard !lavori.isEmpty else { return }
        icone(lavori, in: t, registro: r)
        for (p, a) in lavori {
            firma(a)
            var d = presenti[p.id] ?? qui.appendingPathComponent(nomeDiFile(p.nome) + ".app")
            if presenti[p.id] == nil {   // stesso nome nell'altro ambiente, o due programmi con lo stesso nome
                var n = 2; if usati.contains(d.lastPathComponent.lowercased()) || fm.fileExists(atPath: d.path) { d = qui.appendingPathComponent("\(nomeDiFile(p.nome)) (\(ambiente.nome)).app") }
                while usati.contains(d.lastPathComponent.lowercased()) || fm.fileExists(atPath: d.path) { d = qui.appendingPathComponent("\(nomeDiFile(p.nome)) \(n).app"); n += 1 }
            } else { try? fm.removeItem(at: d) }
            try fm.moveItem(at: a, to: d); usati.insert(d.lastPathComponent.lowercased()); presenti[p.id] = d
            LSRegisterURL(d as CFURL, true); diario("avviatore \(d.lastPathComponent)")
        }
    }
    static func improntaAvviatore(_ p: Programma) -> String { let e = JSONEncoder(); e.outputFormatting = .sortedKeys; return "1-" + impronta((try? e.encode(p)) ?? Data()) }

    private func firma(_ a: URL) {
        let p = Process(); p.executableURL = URL(fileURLWithPath: "/usr/bin/codesign"); p.arguments = ["-s", "-", "-f", a.path]; p.standardError = FileHandle.nullDevice; p.standardOutput = FileHandle.nullDevice
        if (try? p.run()) != nil { p.waitUntilExit() }
    }
    /// Le icone vere, tolte dai programmi. Chi non ne ha prende quella generica dell'app.
    private func icone(_ l: [(p: Programma, app: URL)], in t: URL, registro r: URL) {
        var righe = ""; for (p, _) in l { righe += "\(p.icona)\t\(p.numeroIcona)\t\(percorsoWindows(t.appendingPathComponent(p.id + ".ico").path) ?? "")\n" }
        let f = t.appendingPathComponent("icone.txt"); try? righe.write(to: f, atomically: true, encoding: .utf8)
        _ = try? motore.esegui([Motore.strumento.path, "icone", percorsoWindows(f.path) ?? f.path], entro: 120, registro: r)
        // chi non ha un'icona dove dice il collegamento forse ce l'ha nel programma
        var seconda = ""; for (p, _) in l where !fm.fileExists(atPath: t.appendingPathComponent(p.id + ".ico").path) && p.icona != p.programma { seconda += "\(p.programma)\t0\t\(percorsoWindows(t.appendingPathComponent(p.id + ".ico").path) ?? "")\n" }
        if !seconda.isEmpty { try? seconda.write(to: f, atomically: true, encoding: .utf8); _ = try? motore.esegui([Motore.strumento.path, "icone", percorsoWindows(f.path) ?? f.path], entro: 120, registro: r) }
        for (p, a) in l {
            let d = a.appendingPathComponent("Contents/Resources/icona.icns")
            if !icns(da: t.appendingPathComponent(p.id + ".ico"), a: d) { try? fm.copyItem(at: risorse.appendingPathComponent("generica.icns"), to: d); diario("icona generica per \(p.nome)") } else { diario("icona vera per \(p.nome)") }
        }
    }
}

/// Da .ico a .icns: per ogni misura del Mac l'immagine più adatta, ingrandita solo se manca.
func icns(da ico: URL, a: URL) -> Bool {
    guard let s = CGImageSourceCreateWithURL(ico as CFURL, nil) else { return false }
    let v = (0..<CGImageSourceGetCount(s)).compactMap { CGImageSourceCreateImageAtIndex(s, $0, nil) }.sorted { ($0.width, $0.bitsPerPixel) < ($1.width, $1.bitsPerPixel) }
    guard let grande = v.last, grande.width >= 16 else { return false }
    let misure = [16, 32, 128, 256, 512]
    guard let d = CGImageDestinationCreateWithURL(a as CFURL, "com.apple.icns" as CFString, misure.count, nil) else { return false }
    for m in misure {
        let i = v.last { $0.width == m } ?? v.first { $0.width > m } ?? grande
        guard let c = CGContext(data: nil, width: m, height: m, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return false }
        c.interpolationQuality = .high; c.draw(i, in: CGRect(x: 0, y: 0, width: m, height: m))
        if let x = c.makeImage() { CGImageDestinationAddImage(d, x, nil) }
    }
    return CGImageDestinationFinalize(d)
}
