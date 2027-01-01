// Prove della parte che non dipende dal Mac: si compila insieme ad app/Nucleo.swift.
import Foundation
var male = 0
func ok(_ n: String, _ b: Bool, _ d: Any = "") { print(b ? "ok   \(n)" : "NO   \(n) \(d)"); if !b { male += 1 } }
@main struct Prove { static func main() throws {
    let p = "/Users/io/Library/Application Support/Programmi Windows/Programmi/dosdevices/c:/"
    func c(_ lnk: String, _ n: String, _ exe: String, _ arg: String = "", _ prod: String = "", _ dove: String = "menu") -> String { ["C", lnk, n, "C:\\" + exe, p + exe.replacingOccurrences(of: "\\", with: "/"), arg, "", "", "0", prod, "", dove].joined(separator: "\t") }
    let t = [c("C:\\a\\Word.lnk", "Word", "Program Files\\Microsoft Office\\root\\Office16\\WINWORD.EXE"), c("C:\\a\\Excel.lnk", "Excel", "Program Files\\Microsoft Office\\root\\Office16\\EXCEL.EXE"),
        c("C:\\a\\Prova.lnk", "Prova è bella", "Program Files\\Prova\\p.exe", "/x \"a b\""), c("C:\\u\\Desktop\\Prova.lnk", "Prova è bella", "Program Files\\Prova\\p.exe", "/x \"a b\"", "", "scrivania"),
        c("C:\\a\\Disinstalla.lnk", "Disinstalla Prova", "Program Files\\Prova\\x.exe"), c("C:\\a\\U.lnk", "Prova via", "Program Files\\Prova\\unins000.exe"), c("C:\\a\\L.lnk", "Leggimi", "Program Files\\Prova\\leggimi.txt"),
        c("C:\\a\\M.lnk", "Pacco", "Program Files (x86)\\Pacco\\m.exe", "", "{AAAA-1}"), c("C:\\a\\R.lnk", "Regedit", "windows\\regedit.exe"), c("C:\\a\\Z.lnk", "Solo", "Giochi\\solo.exe"),
        "U\tHKLM64\\O365\tMicrosoft 365\t\"C:\\Program Files\\Common Files\\ClickToRun.exe\" scenario=uninstall\tC:\\Program Files\\Microsoft Office\t\t0\t", "U\tHKLM64\\Prova\tProva\t\"C:\\Program Files\\Prova\\unins000.exe\"\tC:\\Program Files\\Prova\\\t\t\t",
        "U\tHKLM32\\{AAAA-1}\tPacco\tMsiExec.exe /I{AAAA-1}\t\t\t1\t", "U\tHKCU\\Nuovo\tNuovo\tc:\\via.exe\t\t\t\t", "T\t.docx\tC:\\Program Files\\Microsoft Office\\root\\Office16\\WINWORD.EXE\tWord.Document.12", "T\t.exe\tC:\\Program Files\\Prova\\p.exe\texefile",
        "P\tC:\\Program Files\\Microsoft Office\\root\\Office16\\POWERPNT.EXE\t" + p + "Program Files/Microsoft Office/root/Office16/POWERPNT.EXE", "FINE"].joined(separator: "\n") + "\n"
    let e = leggiElenco(t), q = programmi(da: e, ambiente: .programmi, prima: ["HKLM64\\O365", "HKLM64\\Prova", "HKLM32\\{AAAA-1}"])
    func x(_ n: String) -> Programma? { q.first { $0.nome == n } }
    ok("elenco intero", e.intero && e.collegamenti.count == 10 && e.voci.count == 4); ok("programmi giusti", q.map(\.nome) == ["Word", "Excel", "Prova è bella", "Pacco", "Solo", "PowerPoint"], q.map(\.nome))
    ok("documenti di Office quando Windows non li dice", x("Excel")?.tipi.contains("xlsx") == true && x("PowerPoint")?.tipi.contains("pptx") == true && x("Solo")?.tipi == [])
    let oc = fm.temporaryDirectory.appendingPathComponent("office-\(UUID().uuidString)"); try fm.createDirectory(at: oc.appendingPathComponent("Office/Data"), withIntermediateDirectories: true)
    ok("installatore di Office riconosciuto", installaOffice(oc.appendingPathComponent("setup.exe"), Data()) && installaOffice(URL(fileURLWithPath: "/a/OfficeSetup (1).exe"), Data()) && installaOffice(URL(fileURLWithPath: "/a/b.exe"), Data([1, 2]) + "Microsoft Office Click-to-Run".data(using: .utf16LittleEndian)!))
    ok("e gli altri no", !installaOffice(URL(fileURLWithPath: "/a/setup.exe"), Data("Microsoft Office".utf8)) && !installaOffice(oc.appendingPathComponent("setup.msi"), Data()))
    ok("nome del programma di un processo", nomeProgramma(["/a/bin/wine", "C:\\windows\\system32\\LSASS.EXE"]) == "lsass.exe" && nomeProgramma(["/a/bin/wine", "\"C:\\Program Files\\x\\OfficeClickToRun.exe\" /service"]) == "officeclicktorun.exe" && nomeProgramma(["/a/bin/wineserver"]) == "wineserver" && nomeProgramma(["/a/bin/wine", "msiexec", "/i"]) == nil)
    let ctr = "C:\\Program Files\\Common Files\\Microsoft Shared\\ClickToRun\\", serv = "C:\\Program Files (x86)\\Common Files\\Steam\\steamservice.exe"
    ok("i servizi di Office e di Steam non sono programmi aperti", processoDiWine([ctr + "OfficeClickToRun.exe", "/service"]) && processoDiWine(["/a/bin/wine", "\"" + ctr + "OfficeClickToRun.exe\" /service"]) && processoDiWine([ctr + "AppVShNotify.exe"]) && processoDiWine([serv, "/RunAsService"]))
    ok("chi installa o toglie Office sì, e anche Steam e i giochi", !processoDiWine([ctr + "OfficeClickToRun.exe", "scenario=install", "productstoremove=x"]) && !processoDiWine([ctr + "OfficeC2RClient.exe"]) && !processoDiWine([serv, "/Install"]) && !processoDiWine(["C:\\Program Files (x86)\\Steam\\steam.exe"]) && !processoDiWine(["C:\\Program Files (x86)\\Steam\\bin\\cef\\steamwebhelper.exe", "-x"]) && !processoDiWine(["C:\\Program Files\\Microsoft Office\\root\\Office16\\WINWORD.EXE"]))
    ok("programma già installato, o uno della sua cartella", diInstallati(percorsoProgramma(["/a/bin/wine", "\"C:\\Program Files\\Prova\\p.exe\" -x"])!, q) && diInstallati(percorsoProgramma(["/a/bin/wine", "C:/Program Files/Prova/bin/Altro.EXE"])!, q))
    ok("l'installatore, un servizio o una cartella comune no", !diInstallati("z:\\users\\io\\setup.exe", q) && !diInstallati("c:\\program files\\common files\\prova\\s.exe", q) && !diInstallati("c:\\giochi\\altro.exe", q) && diInstallati("c:\\giochi\\solo.exe", q) && percorsoProgramma(["/a/bin/wineserver"]) == nil)
    ok("elenco interrotto riconosciuto", !leggiElenco("C\tx\n").intero); ok("file nell'ambiente", x("Word")?.file == "drive_c/Program Files/Microsoft Office/root/Office16/WINWORD.EXE", x("Word")?.file ?? "")
    ok("tipi di file", x("Word")?.tipi == ["docx"] && x("Prova è bella")?.tipi == []); ok("disinstallatore di Office", x("Excel")?.chiave == "HKLM64\\O365"); ok("disinstallatore dalla cartella", x("Prova è bella")?.disinstalla == "\"C:\\Program Files\\Prova\\unins000.exe\"")
    ok("msi: /I diventa /x", x("Pacco")?.disinstalla == "msiexec.exe /x {AAAA-1}", x("Pacco")?.disinstalla ?? ""); ok("voce nuova della stessa installazione", x("Solo")?.chiave == "HKCU\\Nuovo")
    ok("una cartella comune non basta", voce(per: Collegamento(lnk: "", nome: "Altro", programma: "C:\\Program Files\\Altro\\a.exe", nelMac: "", argomenti: "", cartella: "", icona: "", numero: 0, prodotto: "", lnkNelMac: "", dove: "menu"), fra: [Voce(chiave: "k", nome: "Tutto", comando: "x", cartella: "C:\\Program Files", icona: "", msi: false, nascosta: false)], nuove: []) == nil)
    ok("ambienti diversi, nomi diversi", programmi(da: e, ambiente: .giochi).first?.id != q.first?.id)
    ok("argomenti", argomenti("/x \"a b\" c\\d \"e\\\\\" \"\" f\\\"g") == ["/x", "a b", "c\\d", "e\\", "", "f\"g"], argomenti("/x \"a b\" c\\d \"e\\\\\" \"\" f\\\"g"))
    ok("percorso con accenti", percorsoWindows("/Users/io/Perche\u{300} no d'e\u{300}/a b.exe") == "Z:\\Users\\io\\Perch\u{e8} no d'\u{e8}\\a b.exe"); ok("percorsi impossibili", percorsoWindows("/a:b.exe") == nil && percorsoWindows("/prova.a:b") == nil && percorsoWindows("/") == "Z:\\")
    ok("nomi brevi di Wine", percorsoWindows("/giu/strano: che? nome.exe") == "Z:\\giu\\stra~ZGE.exe" && nomeCorto("Relazione: bozza?.docx") == "Rela~BRU.doc", percorsoWindows("/giu/strano: che? nome.exe") ?? "niente")
    ok("nome di file", nomeDiFile("..A/B: c") == "A-B- c" && nomeDiFile("") == "Programma")
    var pe = Data(count: 256); pe[0] = 0x4d; pe[1] = 0x5a; pe[60] = 128; pe[128] = 0x50; pe[129] = 0x45; pe[132] = 0x64; pe[133] = 0x86
    ok("programma buono", formato(pe) == .buono); pe[133] = 0xaa; ok("programma ARM", formato(pe) == .arm); pe[128] = 0x4e; ok("programma a 16 bit", formato(pe) == .sedici); ok("non è un programma", formato(Data("<html>".utf8)) == .rotto)
    let d = fm.temporaryDirectory.appendingPathComponent("nucleo-\(UUID().uuidString)"); try fm.createDirectory(at: d, withIntermediateDirectories: true); let f = d.appendingPathComponent("a.reg")
    ok("registro mancante", !registroSano(f)); try Data().write(to: f); ok("registro vuoto", !registroSano(f)); try Data(count: 5000).write(to: f); ok("registro di zeri", !registroSano(f)); try Data(("WINE REGISTRY Version 2\n" + String(repeating: "x", count: 300)).utf8).write(to: f); ok("registro buono", registroSano(f))
    let a = Archivio<[String: Ambiente]>(file: d.appendingPathComponent("s.json"), vuoto: [:]); try a.scrivi(["k": .giochi]); ok("scelte ricordate", a.leggi() == ["k": .giochi]); try Data("{rott".utf8).write(to: a.file); ok("scelte rovinate: si riparte e si tiene la copia", a.leggi().isEmpty && ((try? fm.contentsOfDirectory(atPath: d.path)) ?? []).contains { $0.contains("rovinato") })
    let g = d.appendingPathComponent("uno.exe"), h = d.appendingPathComponent("altro nome.exe"); try Data(repeating: 7, count: 900_000).write(to: g); try fm.copyItem(at: g, to: h); ok("stesso file, altro nome", improntaDiFile(g) == improntaDiFile(h)); var k = Data(repeating: 7, count: 900_000); k[899_999] = 1; try k.write(to: h); ok("file diverso", improntaDiFile(g) != improntaDiFile(h))
    ok("annullata", spiegaUscita(66, msi: true).annullata && spiegaUscita(194, msi: true).riavvio && !spiegaUscita(3, msi: false).testo.isEmpty)
    // file .bat e .cmd
    ok("script riconosciuti", èScript("A b.BAT") && èScript("x.cmd") && !èScript("x.exe") && !èScript("bat"))
    ok("impostazioni di base: Programmi, nella finestra", ImpostazioniScript().ambienteScelto == .programmi && !ImpostazioniScript().inConsole)
    ok("«chiedi ogni volta»", ImpostazioniScript(ambiente: "chiedi").ambienteScelto == nil && ImpostazioniScript(ambiente: "Giochi", uscita: "console").ambienteScelto == .giochi && ImpostazioniScript(uscita: "console").inConsole)
    let vecchie = Archivio<ImpostazioniScript>(file: d.appendingPathComponent("i.json"), vuoto: ImpostazioniScript()); ok("impostazioni mancanti: quelle di base", vecchie.leggi() == ImpostazioniScript())
    try vecchie.scrivi(ImpostazioniScript(ambiente: "Giochi")); ok("impostazioni ricordate", vecchie.leggi().ambienteScelto == .giochi)
    ok("pagina OEM", paginaOEM(lingua: "en", regione: "US") == 437 && paginaOEM(lingua: "it", regione: "IT") == 850 && paginaOEM(lingua: "en", regione: "GB") == 850)
    ok("uscita OEM 850 e 437: accenti", testoComando([0x50, 0x65, 0x72, 0x63, 0x68, 0x8a, 0x20, 0x63, 0x69, 0x74, 0x74, 0x85], pagina: 850) == "Perchè città" && testoComando([0x8a, 0x82, 0x97, 0x95, 0x8d], pagina: 437) == "èéùòì")
    ok("uscita OEM: dove le pagine sono diverse", testoComando([0x9b, 0xd5], pagina: 437) == "¢╒" && testoComando([0x9b, 0xd5], pagina: 850) == "øı")
    ok("uscita già in UTF-8", testoComando(Array("già fatto".utf8), pagina: 850) == "già fatto")
    var resto: [UInt8] = Array("uno\r\ndue\ntr".utf8); let r1 = righeComplete(&resto, pagina: 850); resto += Array("e\r\n".utf8); let r2 = righeComplete(&resto, pagina: 850)
    ok("righe con CRLF e LF, anche spezzate", r1 == ["uno", "due"] && r2 == ["tre"] && resto.isEmpty, "\(r1) \(r2)")
    var spezzato: [UInt8] = [0xc3]; ok("carattere UTF-8 spezzato fra due letture", righeComplete(&spezzato, pagina: 850).isEmpty && { spezzato += [0xa8, 10]; return righeComplete(&spezzato, pagina: 850) == ["è"] }())
    let inizio = primeRighe(Data([0xef, 0xbb, 0xbf] + Array("@echo off\r\nrem Perch".utf8) + [0x8a] + Array("\r\n".utf8) + Array(repeating: UInt8(ascii: "x"), count: 300)), 8, pagina: 850)
    ok("prime righe di uno script", inizio.count == 3 && inizio[0] == "@echo off" && inizio[1] == "rem Perchè" && inizio[2].count == 200, inizio)
    ok("prime righe: non più di quelle chieste", primeRighe(Data(String(repeating: "a\n", count: 50).utf8), 8, pagina: 437).count == 8)
    // avvio più veloce (F40b, F40c)
    ok("avvio: valori di base", ImpostazioniAvvio() == ImpostazioniAvvio(serverAcceso: 600, preavvio: true, modello: true) && ImpostazioniAvvio.scelteServer.contains(ImpostazioniAvvio().serverAcceso))
    let av = Archivio<ImpostazioniAvvio>(file: d.appendingPathComponent("avvio.json"), vuoto: ImpostazioniAvvio()); ok("avvio: senza file, quelli di base", av.leggi() == ImpostazioniAvvio())
    try Data("{\"serverAcceso\": 0}".utf8).write(to: av.file); ok("avvio: un file con meno voci tiene le altre", av.leggi() == ImpostazioniAvvio(serverAcceso: 0))
    try Data("{\"serverAcceso\": 99999, \"modello\": false}".utf8).write(to: av.file); ok("avvio: valori fuori misura", av.leggi() == ImpostazioniAvvio(serverAcceso: 3600, modello: false))
    try av.scrivi(ImpostazioniAvvio(serverAcceso: 60, preavvio: false)); ok("avvio: ricordate", av.leggi() == ImpostazioniAvvio(serverAcceso: 60, preavvio: false))
    ok("processi di Wine", processoDiWine(["/Applications/Programmi Windows.app/Contents/Resources/motore/bin/wineserver", "-p300"]) && processoDiWine(["C:\\windows\\system32\\services.exe"])
        && processoDiWine(["/x/bin/wine", "C:\\windows\\system32\\explorer.exe", "/desktop"]) && processoDiWine(["C:\\windows\\system32\\winedevice.exe"]) && processoDiWine(["C:\\windows\\system32\\lsass.exe"]) && processoDiWine(["c:\\windows\\system32\\SVCHOST.EXE", "-k", "x"]))
    ok("programmi dell'utente", !processoDiWine(["C:\\Program Files\\Prova Programma\\programma.exe", "/avviato da qui"]) && !processoDiWine(["C:\\windows\\explorer.exe", "C:\\"])
        && !processoDiWine(["/x/bin/wine", "Z:\\Users\\io\\Downloads\\wineserver.exe"]) && !processoDiWine(["C:\\windows\\system32\\msiexec.exe", "/i", "x.msi"]) && !processoDiWine([]))
    print(male == 0 ? "NUCLEO: tutte riuscite" : "NUCLEO: \(male) non riuscite"); exit(male == 0 ? 0 : 1)
} }
let fm = FileManager.default
