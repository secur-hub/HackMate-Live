// La parte che non dipende dal Mac: dati, regole e lettura degli elenchi. Si prova anche su Linux (prove/nucleo).
import Foundation

enum Ambiente: String, Codable, CaseIterable {
    case programmi = "Programmi", giochi = "Giochi"
    var nome: String { rawValue }
    var spiega: String { self == .programmi ? "Office e programmi classici" : "Giochi che usano la scheda grafica" }
}

/// Un programma installato, con tutto quello che serve per aprirlo.
struct Programma: Codable, Equatable {
    var id: String
    var nome: String
    var ambiente: Ambiente
    var programma: String            // C:\Program Files\...\X.EXE
    var file: String                 // lo stesso, dentro la cartella dell'ambiente: "drive_c/Program Files/.../X.EXE"
    var argomenti: String = ""
    var cartella: String = ""        // cartella di lavoro scritta nel collegamento, forma Windows
    var icona: String = ""
    var numeroIcona: Int = 0
    var collegamento: String = ""    // da quale .lnk viene; vuoto se aggiunto a mano
    var tipi: [String] = []          // estensioni dei documenti che apre, senza punto
    var disinstalla: String = ""     // riga di comando per toglierlo
    var chiave: String = ""          // la sua voce fra i programmi installati di Windows
}

struct Voce: Equatable { var chiave, nome, comando, cartella, icona: String; var msi, nascosta: Bool }
struct Collegamento: Equatable { var lnk, nome, programma, nelMac, argomenti, cartella, icona: String; var numero: Int; var prodotto, lnkNelMac, dove: String }
struct Elenco { var collegamenti: [Collegamento] = [], voci: [Voce] = [], tipi: [(est: String, programma: String)] = [], percorsi: [(programma: String, nelMac: String)] = [], intero = false }

/// Legge quello che scrive strumento.exe elenco.
func leggiElenco(_ testo: String) -> Elenco {
    var e = Elenco()
    // Wine scrive i percorsi del Mac passando dal nome del disco
    let testo = testo.replacingOccurrences(of: "/dosdevices/c:/", with: "/drive_c/")
    for r in testo.split(separator: "\n", omittingEmptySubsequences: true) {
        let c = r.components(separatedBy: "\t")
        switch (c[0], c.count) {
        case ("C", 12): e.collegamenti.append(Collegamento(lnk: c[1], nome: c[2], programma: c[3], nelMac: c[4], argomenti: c[5], cartella: c[6], icona: c[7], numero: Int(c[8]) ?? 0, prodotto: c[9], lnkNelMac: c[10], dove: c[11]))
        case ("U", 8): e.voci.append(Voce(chiave: c[1], nome: c[2], comando: c[3], cartella: c[4], icona: c[5], msi: c[6] == "1", nascosta: c[7] == "1"))
        case ("T", 4): e.tipi.append((c[1].lowercased(), c[2]))
        case ("P", 3): e.percorsi.append((c[1], c[2]))
        case ("FINE", 1): e.intero = true
        default: break
        }
    }
    return e
}

func ultimo(_ percorso: String) -> String { percorso.split(whereSeparator: { $0 == "\\" || $0 == "/" }).last.map(String.init) ?? "" }
func cartellaDi(_ percorso: String) -> String { percorso.lastIndex(of: "\\").map { String(percorso[..<$0]) } ?? "" }

/// I collegamenti che non sono il programma: disinstallatori, guide, siti, strumenti di sistema.
func daMostrare(_ c: Collegamento) -> Bool {
    let f = ultimo(c.programma).lowercased(), n = c.nome.lowercased()
    guard f.hasSuffix(".exe") else { return false }
    if c.programma.lowercased().hasPrefix("c:\\windows\\") { return false }   // comandi di sistema, msiexec /x compreso
    if ["uninst", "unins0", "uninstall", "disinstalla"].contains(where: f.hasPrefix) { return false }
    let parole = n.split(whereSeparator: { !$0.isLetter }).map(String.init)
    let via: Set = ["uninstall", "uninstaller", "disinstalla", "disinstallazione", "rimuovi", "remove", "readme", "leggimi", "website", "homepage"]
    return !parole.contains(where: via.contains)
}

/// La riga che toglie il programma. I .msi scrivono spesso /I (cambia), che qui diventa /X (togli).
func comandoPerTogliere(_ v: Voce) -> String {
    guard let a = v.comando.firstIndex(of: "{"), let b = v.comando.firstIndex(of: "}"), a < b, v.msi || v.comando.lowercased().contains("msiexec") else { return v.comando }
    return "msiexec.exe /x " + v.comando[a...b]
}

private func senzaVirgolette(_ s: String) -> String { s.trimmingCharacters(in: CharacterSet(charactersIn: "\" ")) }

/// Trova la voce «programmi installati» di un programma: dal prodotto .msi, dalla cartella, dall'icona, dal disinstallatore, dal nome;
/// se niente torna, vale l'unica voce nuova comparsa durante la stessa installazione.
func voce(per c: Collegamento, fra voci: [Voce], nuove: [Voce]) -> Voce? {
    let v = voci.filter { !$0.comando.isEmpty }, p = c.programma.lowercased()
    if !c.prodotto.isEmpty, let x = v.first(where: { $0.chiave.lowercased().hasSuffix(c.prodotto.lowercased()) }) { return x }
    func dentro(_ cartella: String) -> Bool {
        var d = senzaVirgolette(cartella).lowercased(); while d.hasSuffix("\\") { d.removeLast() }
        // mai una cartella comune a tutti: C:\Program Files non dice di chi è
        return d.split(separator: "\\").count > 2 && p.hasPrefix(d + "\\")
    }
    let adatte = v.filter { dentro($0.cartella) }.sorted { $0.cartella.count > $1.cartella.count }
    if let x = adatte.first(where: { !$0.nascosta }) ?? adatte.first { return x }
    if let x = v.first(where: { senzaVirgolette($0.icona.components(separatedBy: ",")[0]).lowercased() == p }) { return x }
    if let x = v.first(where: { k in
        guard !k.msi, let f = k.comando.lowercased().range(of: ".exe") else { return false }
        return dentro(cartellaDi(senzaVirgolette(String(k.comando[..<f.upperBound])))) }) { return x }
    if let x = v.first(where: { $0.nome.lowercased() == c.nome.lowercased() }) { return x }
    let n = nuove.filter { !$0.nascosta && !$0.comando.isEmpty }
    return n.count == 1 ? n[0] : nil
}

/// Impronta corta e stabile (FNV-1a a 64 bit): serve da nome, non da sicurezza.
func impronta(_ d: some Sequence<UInt8>) -> String {
    var h: UInt64 = 0xcbf29ce484222325
    for b in d { h = (h ^ UInt64(b)) &* 0x100000001b3 }
    return String(repeating: "0", count: 16 - String(h, radix: 16).count) + String(h, radix: 16)
}

let tipiEsclusi: Set = ["exe", "com", "bat", "cmd", "msi", "msp", "lnk", "scr", "pif", "url", "reg", "dll", "sys", "cpl", "inf", "ini", "vbs", "js", "wsf", "ps1", "appref-ms", "html", "htm", "xml", "txt", "rtf", "pdf", "jpg", "jpeg", "png", "gif", "bmp", "tif", "tiff", "ico", "zip"]

/// I programmi di Office, con i documenti che aprono se Windows non lo dice.
let programmiOffice: [String: (nome: String, tipi: [String])] = [
    "winword.exe": ("Word", ["doc", "docm", "docx", "dot", "dotm", "dotx"]), "excel.exe": ("Excel", ["xls", "xlsb", "xlsm", "xlsx", "xlt", "xltm", "xltx"]),
    "powerpnt.exe": ("PowerPoint", ["pot", "potm", "potx", "pps", "ppsm", "ppsx", "ppt", "pptm", "pptx"]), "outlook.exe": ("Outlook", ["msg"]), "onenote.exe": ("OneNote", ["one"]),
    "msaccess.exe": ("Access", ["accdb", "mdb"]), "mspub.exe": ("Publisher", ["pub"])]
/// I programmi di Windows che partono da soli e restano accesi: non dicono niente su un'installazione.
let diWindows: Set<String> = ["wineserver", "services.exe", "winedevice.exe", "plugplay.exe", "svchost.exe", "rpcss.exe", "explorer.exe", "lsass.exe", "conhost.exe", "tabtip.exe"]
/// Dagli argomenti di un processo di Wine (il primo è il file che gira nel Mac) al nome del programma di Windows.
func nomeProgramma(_ a: [String]) -> String? {
    for x in a { if let r = x.range(of: ".exe", options: .caseInsensitive) { return x[..<r.upperBound].split(whereSeparator: { $0 == "\\" || $0 == "/" }).last.map { $0.lowercased() } } }
    return a.first?.hasSuffix("/wineserver") == true ? "wineserver" : nil
}
/// Lo stesso, ma con tutto il percorso di Windows, in minuscolo.
func percorsoProgramma(_ a: [String]) -> String? {
    for x in a { if let r = x.range(of: ".exe", options: .caseInsensitive) { return x[..<r.upperBound].replacingOccurrences(of: "\"", with: "").replacingOccurrences(of: "/", with: "\\").lowercased() } }
    return nil
}
/// È uno dei programmi già installati, o sta nella sua cartella? Un installatore che alla fine lo apre ha finito, anche se lui resta aperto.
func diInstallati(_ percorso: String, _ l: [Programma]) -> Bool {
    l.contains { p in
        let x = p.programma.lowercased(), c = cartellaDi(x)   // mai una cartella comune a tutti, come C:\Program Files
        return percorso == x || (c.split(separator: "\\").count > 2 && percorso.hasPrefix(c + "\\"))
    }
}
/// Quanto spazio libero serve per installare Office. Misurato il 30/12/2026, ambiente compreso: al massimo 5,9 GB se scarica da solo, 6,3 con anche Outlook.
let spazioOffice: Int64 = 8_000_000_000
/// È l'installatore di Office? Lo dicono il nome, la cartella dei suoi file accanto, o la descrizione scritta dentro il programma.
func installaOffice(_ f: URL, _ d: Data) -> Bool {
    let n = f.lastPathComponent.lowercased(); guard f.pathExtension.lowercased() == "exe" else { return false }
    if n.hasPrefix("officesetup") || n.hasPrefix("officedeploymenttool") { return true }
    if n.hasPrefix("setup"), FileManager.default.fileExists(atPath: f.deletingLastPathComponent().appendingPathComponent("Office/Data").path) { return true }
    return ["Microsoft Office Click-to-Run", "Microsoft 365 and Office"].contains { d.range(of: $0.data(using: .utf16LittleEndian)!) != nil }
}

/// Dall'elenco ai programmi da mostrare. «prima»: le voci che c'erano già quando è cominciata l'installazione.
func programmi(da e: Elenco, ambiente: Ambiente, prima: Set<String> = []) -> [Programma] {
    var visti = Set<String>(), esito: [Programma] = []
    let nuove = e.voci.filter { !prima.contains($0.chiave) }
    func aggiungi(_ c: Collegamento) {
        guard daMostrare(c), let r = c.nelMac.range(of: "/drive_c/") else { return }
        let stesso = c.programma.lowercased() + "\u{1}" + c.argomenti
        guard visti.insert(stesso).inserted else { return }
        let v = voce(per: c, fra: e.voci, nuove: nuove)
        var t = e.tipi.filter { $0.programma.lowercased() == c.programma.lowercased() }.map { String($0.est.dropFirst()) }.filter { !tipiEsclusi.contains($0) && !$0.isEmpty }
        if t.isEmpty, c.programma.lowercased().contains("\\microsoft office\\"), let o = programmiOffice[ultimo(c.programma).lowercased()] { t = o.tipi }
        let ico = c.icona.isEmpty ? c.programma : c.icona
        esito.append(Programma(id: impronta((ambiente.rawValue + "\u{1}" + stesso).utf8), nome: c.nome, ambiente: ambiente, programma: c.programma,
            file: String(c.nelMac[c.nelMac.index(after: r.lowerBound)...]), argomenti: c.argomenti, cartella: c.cartella, icona: ico, numeroIcona: c.icona.isEmpty ? 0 : c.numero,
            collegamento: c.lnk, tipi: Array(Set(t)).sorted(), disinstalla: v.map(comandoPerTogliere) ?? "", chiave: v?.chiave ?? ""))
    }
    // prima il menu Start: il doppione sulla Scrivania si salta
    e.collegamenti.filter { $0.dove == "menu" }.forEach(aggiungi); e.collegamenti.filter { $0.dove != "menu" }.forEach(aggiungi)
    // Office senza collegamenti (succede se l'installazione viene chiusa alla fine): i suoi programmi si riconoscono dal nome
    for p in e.percorsi {
        let f = ultimo(p.programma).lowercased()
        if let n = programmiOffice[f]?.nome, !esito.contains(where: { ultimo($0.programma).lowercased() == f }) {
            aggiungi(Collegamento(lnk: "", nome: n, programma: p.programma, nelMac: p.nelMac, argomenti: "", cartella: "", icona: "", numero: 0, prodotto: "", lnkNelMac: "", dove: "menu"))
        }
    }
    return esito
}

/// Un nome che va bene per un file del Mac.
func nomeDiFile(_ n: String) -> String {
    var s = n.precomposedStringWithCanonicalMapping.map { "/:\\".contains($0) || $0.isNewline ? "-" : String($0) }.joined().trimmingCharacters(in: .whitespaces)
    while s.hasPrefix(".") { s.removeFirst() }
    return s.isEmpty ? "Programma" : String(s.prefix(100))
}

/// Il percorso di Windows di un file del Mac. Vuoto quando il nome ha caratteri che Windows non ammette: allora ci pensa strumento.exe apri.
func percorsoWindows(_ mac: String) -> String? {
    var r = "Z:"
    for x in mac.precomposedStringWithCanonicalMapping.split(separator: "/") {
        let buono = !x.contains(where: { "\\:*?\"<>|".contains($0) }) && !x.unicodeScalars.contains(where: { $0.value < 32 }) && !x.hasSuffix(".") && !x.hasSuffix(" ")
        guard let n = buono ? String(x) : nomeCorto(String(x)) else { return nil }
        r += "\\" + n
    }
    return r == "Z:" ? "Z:\\" : r
}
/// Il nome breve (8.3) con cui Wine trova un file dal nome che Windows non ammette: lo stesso conto di hash_short_file_name in ntdll.
/// Niente se anche il nome breve verrebbe vietato: succede con «:» o «\» nelle prime quattro lettere o nell'estensione.
func nomeCorto(_ nome: String) -> String? {
    let w = Array(nome.utf16), l = Array(nome.lowercased().utf16); guard w.count > 1, w.count == l.count else { return nil }
    let cifre = Array("ABCDEFGHIJKLMNOPQRSTUVWXYZ012345".utf16), punto = UInt16(46), vietati = Set("*?<>|\"+=,;[] ~.".utf16)
    var h: UInt16 = 0xbeef
    for i in 0..<l.count { h = (h << 3) ^ (h >> 5) ^ l[i] ^ (i + 1 < l.count ? l[i + 1] << 8 : 0) }
    func lettera(_ c: UInt16) -> UInt16 { c > 0x7f || vietati.contains(c) ? 95 : c }
    let inizio = (w.firstIndex { $0 != punto } ?? 0) + 1
    let est = inizio < w.count - 1 ? (inizio..<(w.count - 1)).last { w[$0] == punto } : nil
    var r = w[..<(est ?? w.count)].filter { $0 != punto }.prefix(4).map(lettera); while r.count < 5 { r.append(126) }
    r += [cifre[Int(h >> 10) & 31], cifre[Int(h >> 5) & 31], cifre[Int(h) & 31]]
    if let est { r.append(punto); r += w[(est + 1)...].prefix(3).map(lettera) }
    return r.contains { $0 == 58 || $0 == 92 || $0 < 32 } ? nil : String(decoding: r, as: UTF16.self)
}
/// Il consiglio quando nemmeno il nome breve va bene.
let consiglioNome = "Nel nome del file, o di una delle sue cartelle, ci sono segni che Windows non ammette, come «:». Cambia il nome e riprova."

/// Divide una riga di argomenti come fa Windows (virgolette e barre rovesciate).
func argomenti(_ s: String) -> [String] {
    var r: [String] = [], a = "", dentro = false, c_e = false, barre = 0
    for c in s {
        if c == "\\" { barre += 1; continue }
        if c == "\"" {
            a += String(repeating: "\\", count: barre / 2)
            if barre % 2 == 1 { a.append("\"") } else { dentro.toggle(); c_e = true }
            barre = 0; continue
        }
        a += String(repeating: "\\", count: barre); barre = 0
        if (c == " " || c == "\t") && !dentro { if c_e || !a.isEmpty { r.append(a) }; a = ""; c_e = false } else { a.append(c) }
    }
    a += String(repeating: "\\", count: barre)
    if c_e || !a.isEmpty { r.append(a) }
    return r
}

enum Formato: Equatable { case buono, arm, sedici, rotto }
/// Che programma è, letto dall'intestazione: serve per spiegare subito perché non può partire.
func formato(_ d: Data) -> Formato {
    let b = [UInt8](d.prefix(65536))
    guard b.count >= 64, b[0] == 0x4d, b[1] == 0x5a else { return .rotto }
    let o = Int(b[60]) | Int(b[61]) << 8 | Int(b[62]) << 16 | Int(b[63]) << 24
    guard o > 0, o + 6 <= b.count else { return o == 0 || o > b.count ? .sedici : .rotto }
    guard b[o] == 0x50, b[o + 1] == 0x45, b[o + 2] == 0, b[o + 3] == 0 else { return .sedici }
    switch Int(b[o + 4]) | Int(b[o + 5]) << 8 {
    case 0x14c, 0x8664: return .buono
    case 0xaa64, 0x1c4, 0x1c0: return .arm
    default: return .rotto
    }
}
func èMsi(_ d: Data) -> Bool { [UInt8](d.prefix(8)) == [0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1] }

/// Un file del registro di Windows è intero? Dopo un disco pieno o un guasto può restare vuoto: Wine allora ne farebbe uno nuovo, perdendo i programmi.
func registroSano(_ f: URL) -> Bool {
    guard let h = try? FileHandle(forReadingFrom: f), let t = try? h.read(upToCount: 23) else { return false }
    let n = (try? h.seekToEnd()) ?? 0; try? h.close()
    return t == Data("WINE REGISTRY Version 2".utf8) && n > 200
}

/// Scrive un JSON senza mai lasciarlo a metà; se quello letto è rovinato lo mette da parte e riparte da vuoto.
struct Archivio<T: Codable> {
    let file: URL, vuoto: T
    func leggi() -> T {
        guard let d = try? Data(contentsOf: file) else { return vuoto }
        if let v = try? JSONDecoder().decode(T.self, from: d) { return v }
        try? FileManager.default.moveItem(at: file, to: file.deletingPathExtension().appendingPathExtension("rovinato-\(Int(Date().timeIntervalSince1970)).json"))
        return vuoto
    }
    func scrivi(_ v: T) throws {
        let e = JSONEncoder(); e.outputFormatting = [.prettyPrinted, .sortedKeys]
        try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        try e.encode(v).write(to: file, options: .atomic)
    }
}

/// La stessa cosa con lo stesso contenuto: vale anche se il file viene spostato o rinominato.
func improntaDiFile(_ f: URL) -> String? {
    guard let h = try? FileHandle(forReadingFrom: f) else { return nil }
    defer { try? h.close() }
    guard let n = try? h.seekToEnd() else { return nil }
    try? h.seek(toOffset: 0); var d = (try? h.read(upToCount: 262144)) ?? Data()
    if n > 524288 { try? h.seek(toOffset: n - 65536); d.append((try? h.read(upToCount: 65536)) ?? Data()) }
    return "\(n)-\(impronta(d))"
}

/// Che cosa dire quando un programma o un'installazione finisce con un errore. Il Mac riceve solo gli ultimi 8 bit del codice.
func spiegaUscita(_ codice: Int32, msi: Bool) -> (testo: String, annullata: Bool, riavvio: Bool) {
    if codice == 0 { return ("", false, false) }
    if msi {
        switch codice {
        case 1602 & 0xff, 1223 & 0xff: return ("L'installazione è stata annullata.", true, false)
        case 3010 & 0xff, 1641 & 0xff: return ("L'installazione è riuscita e l'ambiente deve ripartire.", false, true)
        case 1618 & 0xff: return ("Un'altra installazione è ancora in corso in questo ambiente. Aspetta che finisca e riprova.", false, false)
        case 1619 & 0xff, 1620 & 0xff: return ("Il file .msi non si apre: forse lo scaricamento non è finito. Scaricalo di nuovo.", false, false)
        case 1638 & 0xff: return ("C'è già un'altra versione di questo programma: prima rimuovila.", false, false)
        default: return ("L'installazione non è riuscita (codice \(codice)). Riprova; se succede ancora, usa «Ripara» e riprova.", false, false)
        }
    }
    return ("Il programma si è chiuso con un errore (codice \(codice)).", false, false)
}

// MARK: file .bat e .cmd

/// I file che si eseguono con cmd.exe di Wine.
func èScript(_ nome: String) -> Bool { ["bat", "cmd"].contains((nome as NSString).pathExtension.lowercased()) }

/// Le impostazioni dei file .bat e .cmd. ambiente: «Programmi», «Giochi» o «chiedi»; uscita: «finestra» (la nostra) o «console» (quella di Wine).
struct ImpostazioniScript: Codable, Equatable {
    static let chiedi = "chiedi"
    var ambiente = Ambiente.programmi.rawValue, uscita = "finestra"
    /// L'ambiente scelto; niente se si deve chiedere ogni volta.
    var ambienteScelto: Ambiente? { ambiente == Self.chiedi ? nil : Ambiente(rawValue: ambiente) ?? .programmi }
    var inConsole: Bool { uscita == "console" }
}

/// La parte alta delle pagine di codice dei comandi di Windows (OEM): cmd.exe scrive così quando l'uscita non è una console.
private let oem437 = Array("ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜ¢£¥₧ƒáíóúñÑªº¿⌐¬½¼¡«»░▒▓│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╧╨╤╥╙╘╒╓╫╪┘┌█▄▌▐▀αßΓπΣσµτΦΘΩδ∞φε∩≡±≥≤⌠⌡÷≈°∙·√ⁿ²■\u{A0}".unicodeScalars), oem850 = Array("ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜø£Ø×ƒáíóúñÑªº¿®¬½¼¡«»░▒▓│┤ÁÂÀ©╣║╗╝¢¥┐└┴┬├─┼ãÃ╚╔╩╦╠═╬¤ðÐÊËÈıÍÎÏ┘┌█▄¦Ì▀ÓßÔÒõÕµþÞÚÛÙýÝ¯´\u{AD}±‗¾¶§÷¸°¨·¹³²■\u{A0}".unicodeScalars)
/// La pagina OEM che Wine usa con la lingua del Mac: 437 negli Stati Uniti, 850 nel resto dell'Europa occidentale.
func paginaOEM(lingua: String?, regione: String?) -> Int { regione == "US" || (regione == nil && lingua == "en") ? 437 : 850 }
/// Una riga scritta da un comando: UTF-8 se lo è davvero, se no nella pagina OEM.
func testoComando(_ d: some Collection<UInt8>, pagina: Int) -> String {
    if let s = String(bytes: Array(d), encoding: .utf8) { return s }
    let t = pagina == 437 ? oem437 : oem850
    var s = String.UnicodeScalarView(); for b in d { s.append(b < 128 ? Unicode.Scalar(b) : t[Int(b) - 128]) }
    return String(s)
}
/// Divide l'uscita in righe complete (fine riga LF o CRLF); quello che resta dopo l'ultima va tenuto per dopo.
func righeComplete(_ b: inout [UInt8], pagina: Int) -> [String] {
    var r: [String] = []
    while let i = b.firstIndex(of: 10) {
        var riga = b[..<i]; if riga.last == 13 { riga = riga.dropLast() }
        r.append(testoComando(riga, pagina: pagina)); b.removeSubrange(...i)
    }
    return r
}
/// Le prime righe di uno script, da mostrare prima di eseguirlo.
func primeRighe(_ d: Data, _ n: Int, pagina: Int) -> [String] {
    var b = [UInt8](d.prefix(8192)); if b.last != 10 { b.append(10) }
    if b.starts(with: [0xef, 0xbb, 0xbf]) { b.removeFirst(3) }
    return Array(righeComplete(&b, pagina: pagina).prefix(n)).map { String($0.prefix(200)) }
}

// MARK: avvio più veloce (F40b, F40c, F40e). Tutte e tre si spengono nelle Impostazioni; i valori di base vengono dalle misure.
/// serverAcceso: per quanti secondi Wine resta pronto dopo che l'ultimo programma di un ambiente si è chiuso (0 = come Wine, 3 secondi).
/// Così un programma riaperto entro quel tempo non rifà la partenza di Wine (wineserver, registro, servizi, scrivania).
/// preavvio: quando si apre l'app, Wine si prepara negli ambienti che ci sono già, e il primo programma lo trova pronto.
/// modello: un ambiente nuovo è una copia istantanea (APFS) di uno appena creato con lo stesso motore, invece di rifarlo da zero.
struct ImpostazioniAvvio: Codable, Equatable {
    static let scelteServer = [0, 60, 300, 600, 900, 1800]
    var serverAcceso = 600, preavvio = true, modello = true
    init(serverAcceso: Int = 600, preavvio: Bool = true, modello: Bool = true) { self.serverAcceso = serverAcceso; self.preavvio = preavvio; self.modello = modello }
    // un file scritto da una versione con meno voci non deve far perdere le altre
    init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self), b = ImpostazioniAvvio()
        serverAcceso = max(0, min(3600, (try? c.decodeIfPresent(Int.self, forKey: .serverAcceso)) ?? b.serverAcceso))
        preavvio = (try? c.decodeIfPresent(Bool.self, forKey: .preavvio)) ?? b.preavvio
        modello = (try? c.decodeIfPresent(Bool.self, forKey: .modello)) ?? b.modello
    }
}

/// I processi che Wine accende da sé in ogni ambiente (servizi, scrivania, il server), e i servizi di Office e Steam: non sono programmi dell'utente.
/// Si riconoscono dagli argomenti con cui sono partiti; la scrivania è explorer.exe con /desktop (explorer da solo è la finestra dei file).
func processoDiWine(_ argomenti: [String]) -> Bool {
    if servizioDiProgramma(argomenti) { return true }
    func nome(_ s: String) -> String { String(s.split(whereSeparator: { $0 == "/" || $0 == "\\" }).last ?? "").lowercased() }
    if argomenti.contains(where: { nome($0) == "wineserver" }) && !argomenti.contains(where: { $0.lowercased().hasSuffix(".exe") }) { return true }
    guard let i = argomenti.firstIndex(where: { $0.lowercased().hasSuffix(".exe") }) else { return false }
    let n = nome(argomenti[i])
    if n == "explorer.exe" { return argomenti[(i + 1)...].contains { $0.lowercased().hasPrefix("/desktop") } }
    return ["services.exe", "lsass.exe", "winedevice.exe", "plugplay.exe", "svchost.exe", "rpcss.exe", "wineboot.exe", "winemenubuilder.exe"].contains(n)
}

/// I servizi che Office e Steam lasciano accesi anche a programmi chiusi. Solo quando girano come servizi: lo stesso OfficeClickToRun.exe installa e toglie Office.
func servizioDiProgramma(_ argomenti: [String]) -> Bool {
    let r = argomenti.joined(separator: " ").lowercased()
    return ["\\\\officeclicktorun\\.exe\"? +/service", "\\\\appvshnotify\\.exe", "\\\\steamservice\\.exe\"? +/runasservice"].contains { r.range(of: $0, options: .regularExpression) != nil }
}
