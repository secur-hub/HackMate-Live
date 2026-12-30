// I componenti gratuiti di Microsoft (Visual C++, .NET, DirectX…): il catalogo, quali DLL mancano a un programma e quale componente le porta.
// Niente di AppKit: si prova anche su Linux (prove/componenti.swift). Qui non c'è nessun file di Microsoft: solo nomi e link.
import Foundation

struct Componente: Equatable {
    var id: String, nome: String, descrizione: String = "", licenza: String = "", link: String = ""
    var dipendenze: [String] = [], gruppi: [String] = [], dll: [String] = [], dimensione: Int64 = 0
    var essenziale: Bool { gruppi.contains { ["essenziali", "essenziale", "essential", "essentials"].contains($0.lowercased()) } }
    var dotnet: Bool { gruppi.contains { [".net", "dotnet", "net"].contains($0.lowercased()) } }
}

/// Un testo del catalogo: una stringa, oppure le due lingue {"it": …, "en": …}. L'app parla italiano.
func testoItaliano(_ v: Any?) -> String {
    if let s = v as? String { return s }
    if let d = v as? [String: Any] { return (d["it"] as? String) ?? (d["en"] as? String) ?? "" }
    return ""
}
private func numero(_ v: Any?) -> Double? { (v as? NSNumber)?.doubleValue ?? (v as? String).flatMap(Double.init) }
private func elenco(_ v: Any?) -> [String] { (v as? [Any])?.compactMap { ($0 as? String) ?? ($0 as? [String: Any]).flatMap { $0["id"] as? String } } ?? [] }

/// Quanto pesa lo scaricamento: in byte o in MB, nella voce o nei suoi file.
private func peso(_ d: [String: Any]) -> Int64 {
    for k in ["dimensione", "dimensione_byte", "byte", "size", "bytes"] { if let n = numero(d[k]) { return Int64(n) } }
    for k in ["dimensione_mb", "mb", "size_mb"] { if let n = numero(d[k]) { return Int64(n * 1_048_576) } }
    var t: Int64 = 0
    for k in ["file", "files", "download", "scaricamenti", "downloads"] {
        if let a = d[k] as? [[String: Any]] { t += a.map(peso).reduce(0, +) } else if let x = d[k] as? [String: Any] { t += peso(x) }
    }
    return t
}

/// Legge catalogo.json: un elenco di voci, oppure {"componenti": [...]}. Le voci senza id si saltano.
func leggiCatalogo(_ dati: Data) -> [Componente]? {
    guard let j = try? JSONSerialization.jsonObject(with: dati) else { return nil }
    // catalogo.json di componenti/ ha {"componenti": {id: voce}, "gruppi": {nome: {"componenti": [id]}}}: si porta alla forma di qui
    var voci: [[String: Any]]
    if let a = (j as? [[String: Any]]) ?? ((j as? [String: Any])?["componenti"] as? [[String: Any]]) { voci = a }
    else if let m = (j as? [String: Any])?["componenti"] as? [String: [String: Any]] {
        let gruppi = ((j as? [String: Any])?["gruppi"] as? [String: [String: Any]]) ?? [:]
        voci = m.keys.sorted().map { k in
            var d = m[k]!; if d["id"] == nil { d["id"] = k }
            if d["dll"] == nil, let r = d["riconosci"] as? [String: Any] { d["dll"] = r["dll"] }
            if d["gruppi"] == nil { d["gruppi"] = gruppi.keys.sorted().filter { ((gruppi[$0]?["componenti"] as? [String]) ?? []).contains(k) } }
            return d
        }
    } else { return nil }
    return voci.compactMap { d in
        guard let id = d["id"] as? String, !id.isEmpty else { return nil }
        var c = Componente(id: id, nome: testoItaliano(d["nome"] ?? d["name"]))
        if c.nome.isEmpty { c.nome = id }
        c.descrizione = testoItaliano(d["descrizione"] ?? d["description"])
        switch d["licenza"] ?? d["license"] {
        case let s as String: if s.hasPrefix("http") { c.link = s } else { c.licenza = s }
        case let l as [String: Any]:
            c.licenza = testoItaliano(l["nome"] ?? l["name"] ?? l["titolo"] ?? l["nota"]); c.link = (l["url"] as? String) ?? (l["link"] as? String) ?? testoItaliano(l["url"] ?? l["link"])
        default: break
        }
        if c.link.isEmpty { c.link = (d["licenza_url"] as? String) ?? (d["link_licenza"] as? String) ?? "" }
        if c.licenza.isEmpty { c.licenza = "Licenza di Microsoft" }
        c.dipendenze = elenco(d["dipendenze"] ?? d["dependencies"]); c.gruppi = elenco(d["gruppi"] ?? d["groups"])
        c.dll = elenco(d["dll"] ?? d["dlls"]).map { $0.lowercased() }; c.dimensione = peso(d)
        return c
    }
}

/// Legge quello che scrive elenco-componenti.sh: gli id dei componenti installati, in qualunque delle forme semplici di JSON.
func leggiInstallati(_ dati: Data) -> Set<String> {
    guard let j = try? JSONSerialization.jsonObject(with: dati) else { return [] }
    func dentro(_ v: Any) -> Set<String> {
        if let a = v as? [String] { return Set(a) }
        if let a = v as? [[String: Any]] { return Set(a.compactMap { x in (x["installato"] as? Bool) == false ? nil : x["id"] as? String }) }
        if let d = v as? [String: Any] {
            for k in ["installati", "componenti", "installed"] { if let x = d[k] { return dentro(x) } }
            return Set(d.compactMap { k, x in (x as? Bool) == true || x is [String: Any] ? k : nil })
        }
        return []
    }
    return dentro(j)
}

/// Le DLL che mancano, lette nei messaggi di Wine di un avvio, in ordine e senza doppioni (minuscole). Un .NET 5 o più
/// nuovo che manca si scrive «dotnetdesktopN» (N = versione maggiore), al posto della DLL.
/// «err:module:import_dll Library MSVCP140.dll (which is needed by L"…") not found», le funzioni che mancano
/// («Call from … to unimplemented function d3dx9_43.dll.D3DXCreateFont…») e i messaggi di mscoree, che vuol dire .NET Framework.
func dllMancanti(_ testo: String) -> [String] {
    var r: [String] = []
    func metti(_ s: String) { let d = s.lowercased(); if !r.contains(d) { r.append(d) } }
    let modi = [#"import_dll Library ([^\s()]+) \(which is needed by"#, #"to unimplemented function ([^\s,]+?\.(?:dll|ocx))\."#]
    let tutto = NSRange(testo.startIndex..., in: testo)
    var trovati: [(Int, String)] = []
    for m in modi {
        guard let e = try? NSRegularExpression(pattern: m) else { continue }
        for x in e.matches(in: testo, range: tutto) { if let g = Range(x.range(at: 1), in: testo) { trovati.append((x.range.location, String(testo[g]))) } }
    }
    // un programma .NET 5 o più nuovo senza il suo .NET: lo dice il suo .exe (l'apphost di .NET), non Wine. Allora non è .NET Framework
    if let n = dotnetRichiesto(testo) { trovati.append((n.dove, "dotnetdesktop\(n.versione)")) }
    else {
        for x in [#"err:mscoree:"#, #"\.NET Framework[^\n]* (?:is )?(?:required|richiesto|not installed)"#] {
            if let e = try? NSRegularExpression(pattern: x), let m = e.firstMatch(in: testo, range: tutto) { trovati.append((m.range.location, "mscoree.dll")) }
        }
    }
    trovati.sorted { $0.0 < $1.0 }.forEach { metti($0.1) }
    return r
}

/// L'ultima parte di un registro (al massimo `ultimi` byte), come testo.
func codaDelRegistro(_ f: URL, ultimi: UInt64 = 4_000_000) -> String {
    guard let h = try? FileHandle(forReadingFrom: f) else { return "" }
    let n = (try? h.seekToEnd()) ?? 0; try? h.seek(toOffset: n > ultimi ? n - ultimi : 0); let d = (try? h.readToEnd()) ?? Data(); try? h.close()
    return String(decoding: d, as: UTF8.self)
}

/// Quale .NET (5, 6, 8, 10…) chiede un programma che non parte, dal messaggio che il suo .exe scrive quando .NET manca o è vecchio:
/// «You must install or update .NET to run this application.» con «Framework: 'Microsoft.WindowsDesktop.App', version '10.0.0' (x64)»,
/// oppure, se di .NET non c'è niente, «You must install .NET to run this application.» (o «… .NET Desktop Runtime …») con
/// «App host version: 10.0.1»; nel link di Microsoft «framework_version=10.0.0» o «apphost_version=10.0.1».
/// Vale la versione maggiore; il Desktop Runtime contiene anche Microsoft.NETCore.App. nil se il messaggio non c'è.
func dotnetRichiesto(_ testo: String) -> (versione: Int, dove: Int)? {
    let tutto = NSRange(testo.startIndex..., in: testo)
    func cerca(_ m: String) -> (versione: Int, dove: Int)? {
        guard let e = try? NSRegularExpression(pattern: m), let x = e.firstMatch(in: testo, range: tutto), let g = Range(x.range(at: 1), in: testo),
              let n = Int(testo[g]), n >= 5 else { return nil }
        return (n, x.range.location)
    }
    guard let e = try? NSRegularExpression(pattern: #"You must install (?:or update )?\.NET(?: Desktop Runtime)? to run this application|aka\.ms/dotnet-core-applaunch\?"#),
          let avviso = e.firstMatch(in: testo, range: tutto)?.range.location else { return nil }
    let quale = cerca(#"Framework: 'Microsoft\.(?:WindowsDesktop|NETCore)\.App', version '(\d+)\."#)
        ?? cerca(#"framework=Microsoft\.(?:WindowsDesktop|NETCore)\.App&framework_version=(\d+)\."#)
        ?? cerca(#"App host version: (\d+)\."#) ?? cerca(#"apphost_version=(\d+)\."#)
    return quale.map { (versione: $0.versione, dove: avviso) }
}

/// La tabella DLL → componente. Per ogni gruppo di DLL (inizio del nome) gli id possibili nel catalogo, nell'ordine:
/// vale il primo che il catalogo ha. Se una voce del catalogo elenca da sé le sue DLL («dll»), vince quella.
let dllComponenti: [(dll: [String], id: [String], nome: String)] = [
    (["msvcp140", "vcruntime140", "concrt140", "vccorlib140", "mfc140", "vcomp140", "vcamp140", "ucrtbase", "api-ms-win-crt-"], ["vcrun2022", "vcredist2022", "vc2015-2022", "vcrun2015", "vcredist2015", "vcredist", "vcrun"], "Visual C++ 2015-2022"),
    (["msvcr120", "msvcp120", "mfc120", "vcomp120"], ["vcrun2013", "vcredist2013", "vc2013"], "Visual C++ 2013"),
    (["msvcr110", "msvcp110", "mfc110", "vcomp110"], ["vcrun2012", "vcredist2012", "vc2012"], "Visual C++ 2012"),
    (["msvcr100", "msvcp100", "mfc100", "vcomp100"], ["vcrun2010", "vcredist2010", "vc2010"], "Visual C++ 2010"),
    (["msvcr90", "msvcp90", "mfc90", "vcomp90"], ["vcrun2008", "vcredist2008", "vc2008"], "Visual C++ 2008"),
    (["msvcr80", "msvcp80", "mfc80", "vcomp"], ["vcrun2005", "vcredist2005", "vc2005"], "Visual C++ 2005"),
    (["mscoree", "mscorwks", "mscorlib", "clr.dll"], ["dotnet48", "netfx48", "dotnet-framework-48", "dotnetfx48", "dotnet"], ".NET Framework 4.8"),
    (["hostfxr", "hostpolicy", "coreclr"], ["dotnetdesktop10", "dotnet-desktop-10", "windowsdesktop10", "dotnet10", "dotnetdesktop8", "dotnet-desktop-8", "windowsdesktop8", "dotnet8", "dotnetdesktop6", "dotnet-desktop-6", "windowsdesktop6", "dotnet6"], ".NET Desktop Runtime"),
    (["d3dx9_", "d3dx10", "d3dx11", "d3dxof"], ["d3dx9", "directx-d3dx9", "directx9", "directx"], "DirectX (d3dx9)"),
    (["d3dcompiler_"], ["d3dcompiler_47", "d3dcompiler", "d3dcompiler_43", "directx-d3dcompiler", "d3dx9", "directx"], "DirectX (d3dcompiler)"),
    (["xaudio2_", "x3daudio1_", "xactengine", "xapofx"], ["xact", "xaudio", "xaudio2", "xaudio2_7", "directx-xaudio", "directx"], "DirectX (XAudio)"),
    (["msxml4"], ["msxml4", "msxml"], "MSXML 4"),
    (["msxml6", "msxml3"], ["msxml6", "msxml"], "MSXML 6"),
    (["msvbvm60", "msvbvm50", "mscomctl.ocx", "mscomct2.ocx", "comdlg32.ocx", "richtx32.ocx", "msflxgrd.ocx", "tabctl32.ocx", "comct332.ocx", "msstdfmt"], ["vb6run", "vb6", "vbrun6", "vbrun60", "vbrun"], "Visual Basic 6"),
]

/// Quale componente porta ciascuna DLL mancante. Le DLL che nessun componente porta restano fuori (le dice il registro).
func componentiPer(dll: [String], catalogo: [Componente]) -> [(dll: String, componente: Componente)] {
    var r: [(dll: String, componente: Componente)] = []
    for d in dll.map({ $0.lowercased() }) {
        // «dotnetdesktop10»: il .NET che il programma ha chiesto (dotnetRichiesto). Proprio quella versione: un programma
        // per .NET 8 non parte con .NET 10, quindi se il catalogo non l'ha resta fuori
        if d.hasPrefix("dotnetdesktop"), let n = Int(d.dropFirst("dotnetdesktop".count)) {
            let id = ["dotnetdesktop\(n)", "dotnet\(n)desktop", "dotnet-desktop-\(n)", "windowsdesktop\(n)", "dotnet\(n)"]
            if let c = id.lazy.compactMap({ i in catalogo.first { $0.id.lowercased() == i } }).first, !r.contains(where: { $0.componente.id == c.id }) { r.append((d, c)) }
            continue
        }
        let c = catalogo.first { $0.dll.contains(d) } ?? dllComponenti.first { $0.dll.contains(where: d.hasPrefix) }.flatMap { t in
            t.id.lazy.compactMap { id in catalogo.first { $0.id.lowercased() == id } }.first }
        if let c, !r.contains(where: { $0.componente.id == c.id }) { r.append((d, c)) }
    }
    return r
}

/// I componenti da installare, nell'ordine giusto: prima quelli da cui dipendono. Quelli già installati si saltano.
func daInstallare(_ ids: [String], catalogo: [Componente], installati: Set<String>) -> [Componente] {
    var r: [Componente] = [], visti = Set<String>()
    func metti(_ id: String) {
        guard visti.insert(id).inserted, let c = catalogo.first(where: { $0.id == id }) else { return }
        c.dipendenze.forEach(metti)
        if !installati.contains(id) { r.append(c) }
    }
    ids.forEach(metti)
    return r
}

/// «Visual C++ 2015-2022», «A e B», «A, B e C».
func elencoNomi(_ c: [Componente]) -> String {
    let n = c.map(\.nome)
    return n.count < 2 ? (n.first ?? "") : n.dropLast().joined(separator: ", ") + " e " + n.last!
}
/// La domanda quando a un programma manca qualcosa.
func domandaComponenti(programma: String, _ c: [Componente]) -> String {
    c.count == 1 ? "A «\(programma)» serve \(c[0].nome) di Microsoft. Vuoi scaricarlo da Microsoft?"
        : "A «\(programma)» servono \(elencoNomi(c)) di Microsoft. Vuoi scaricarli da Microsoft?"
}
/// Che cosa dire quando installa-componente.sh finisce male.
func spiegaComponente(_ codice: Int32, _ nome: String) -> String {
    switch codice {
    case 0: return ""
    case 1: return "Non posso installare \(nome) adesso: l'ambiente non c'è o è occupato da un'altra installazione. Riprova fra poco."
    case 2: return "La licenza di \(nome) non è stata accettata: non ho scaricato niente."
    case 3: return "Non riesco a scaricare \(nome) da Microsoft. Controlla la connessione a internet e riprova."
    case 4: return "Il file di \(nome) scaricato da Microsoft non è quello atteso, quindi non l'ho installato. Riprova più tardi."
    case 5: return "L'installazione di \(nome) non è riuscita. Guarda il registro e riprova; se succede ancora usa «Ripara»."
    default: return "L'installazione di \(nome) non è riuscita (codice \(codice)). Riprova."
    }
}
/// Una riga di installa-componente.sh («SCARICO id nome byte», «INSTALLO id verbo n/tot»…) detta in italiano; nil se non dice niente all'utente.
func rigaAvanzamento(_ r: String) -> String? {
    let p = r.split(separator: " ").map(String.init); guard let primo = p.first else { return nil }
    switch primo {
    case "SCARICO": return "scarico da Microsoft\(p.count > 3 ? " " + p[2] : "")\(p.count > 3 ? " (" + dimensioneLeggibile(Int64(p[3]) ?? 0) + ")" : "")"
    case "CACHE": return "già scaricato"
    case "INSTALLO": return "installo" + (p.count > 3 ? " (passo \(p[3].replacingOccurrences(of: "/", with: " di ")))" : "")
    case "COMPONENTE", "PIANO", "LICENZA", "REGISTRO", "GIA": return nil
    case "FATTO": return "fatto"
    case "ERRORE": return p.count > 3 ? p[3...].joined(separator: " ") : "errore"
    default: return r.count < 140 ? r : nil
    }
}
func dimensioneLeggibile(_ b: Int64) -> String {
    b <= 0 ? "" : b < 1_048_576 ? "\(max(1, b / 1024)) KB" : b < 1_073_741_824 ? "\(Int((Double(b) / 1_048_576).rounded())) MB" : String(format: "%.1f GB", Double(b) / 1_073_741_824)
}
