// Wine: dove sta, come si avvia, e la vita di un ambiente (creato, aggiornato, riparato). Tutto fuori dal filo principale.
import AppKit

struct Guaio: Error { var titolo: String, consiglio: String, registro: URL? = nil, riparabile = false, perso = false }

let bundleApp = "org.hackmate.programmi-windows"
let fm = FileManager.default

enum Posti {
    static let base = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Programmi Windows")
    /// Le icone dei programmi stanno in Applicazioni, accanto all'app; se lì non si può scrivere senza password, o quella cartella è di un altro
    /// utente del Mac, in ~/Applications. Si ricontrolla ogni volta.
    static let applicazioni = URL(fileURLWithPath: "/Applications"), avviatoriComuni = applicazioni.appendingPathComponent("Programmi Windows")
    static let avviatoriMiei = fm.homeDirectoryForCurrentUser.appendingPathComponent("Applications/Programmi Windows")
    static var avviatori: URL {
        var s = stat(); let c = avviatoriComuni.path
        if lstat(c, &s) == 0 { return s.st_mode & S_IFMT == S_IFDIR && s.st_uid == getuid() && access(c, W_OK | X_OK) == 0 ? avviatoriComuni : avviatoriMiei }
        return access(applicazioni.path, W_OK | X_OK) == 0 ? avviatoriComuni : avviatoriMiei
    }
    static let registri = base.appendingPathComponent("Registri")
    static let preparazione = base.appendingPathComponent("In preparazione")
    static let daParte = base.appendingPathComponent("Messi da parte")
    static func ambiente(_ a: Ambiente) -> URL { base.appendingPathComponent(a.rawValue) }
    static func dischi(_ a: Ambiente) -> URL { ambiente(a).appendingPathComponent("drive_c") }
    static func copie(_ a: Ambiente) -> URL { base.appendingPathComponent("Copie del registro/\(a.rawValue)") }
    /// un ambiente appena creato da wineboot, da cui si copiano (copia istantanea di APFS) quelli nuovi con lo stesso motore
    static let modello = base.appendingPathComponent("Modello")
}

/// La cartella Contents dell'app che contiene questa libreria: vale anche quando la usa un avviatore.
let contenuti: URL = {
    var i = Dl_info(); dladdr(#dsohandle, &i)
    return URL(fileURLWithPath: String(cString: i.dli_fname)).resolvingSymlinksInPath().deletingLastPathComponent().deletingLastPathComponent()
}()
let risorse = contenuti.appendingPathComponent("Resources")

// MARK: prove automatiche. Con HML_PROVA=cartella l'app scrive lì che cosa fa, e HML_RISPOSTE risponde alle domande («ambiente=Giochi;rimuovi=1»).
let prova = ProcessInfo.processInfo.environment["HML_PROVA"]
func diario(_ s: String) {
    guard let prova, let d = "\(getpid()) \(s)\n".data(using: .utf8) else { return }
    let f = open(prova + "/diario.txt", O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0o644); guard f >= 0 else { return }
    _ = d.withUnsafeBytes { write(f, $0.baseAddress, d.count) }; close(f)
}
func risposta(_ chiave: String) -> String? {
    guard let prova else { return nil }
    let t = (try? String(contentsOfFile: prova + "/risposte.txt", encoding: .utf8)) ?? ""
    return t.split(separator: "\n").map { $0.split(separator: "=", maxSplits: 1).map(String.init) }.last { $0.count == 2 && $0[0] == chiave }?[1]
}

/// Una serratura fra l'app e gli avviatori: si apre da sola se chi la tiene muore.
final class Serratura {
    private let f: Int32
    func lascia() { flock(f, LOCK_UN) }
    init?(_ a: Ambiente, esclusiva: Bool, aspetta: TimeInterval = 0) {
        try? fm.createDirectory(at: Posti.base, withIntermediateDirectories: true)
        f = open(Posti.base.appendingPathComponent(".\(a.rawValue).serratura").path, O_RDWR | O_CREAT | O_CLOEXEC, 0o644)
        guard f >= 0 else { return nil }
        let fine = Date().addingTimeInterval(aspetta)
        while flock(f, (esclusiva ? LOCK_EX : LOCK_SH) | LOCK_NB) != 0 {
            if Date() >= fine { close(f); return nil }
            usleep(200_000)
        }
    }
    deinit { close(f) }
}

/// Il registro di quello che fa un programma: un file per avvio, si tengono gli ultimi quaranta.
func nuovoRegistro(_ nome: String) -> URL {
    try? fm.createDirectory(at: Posti.registri, withIntermediateDirectories: true)
    let vecchi = ((try? fm.contentsOfDirectory(at: Posti.registri, includingPropertiesForKeys: nil)) ?? []).filter { $0.pathExtension == "log" }.sorted { $0.lastPathComponent < $1.lastPathComponent }
    vecchi.dropLast(39).forEach { try? fm.removeItem(at: $0) }
    let d = DateFormatter(); d.locale = Locale(identifier: "en_US_POSIX"); d.dateFormat = "yyyyMMdd-HHmmss-SSS"
    return Posti.registri.appendingPathComponent("\(d.string(from: Date())) \(nomeDiFile(nome)).log")
}

final class Motore {
    let ambiente: Ambiente
    var prefisso: URL
    init(_ a: Ambiente, prefisso p: URL? = nil) { ambiente = a; prefisso = p ?? Posti.ambiente(a) }

    static let cartella = risorse.appendingPathComponent("motore")
    static let wine = cartella.appendingPathComponent("bin/wine"), wineserver = cartella.appendingPathComponent("bin/wineserver")
    static let versione = ((try? String(contentsOf: cartella.appendingPathComponent("versione.txt"), encoding: .utf8)) ?? "?").trimmingCharacters(in: .whitespacesAndNewlines)
    static let strumento = risorse.appendingPathComponent("strumento.exe")

    /// Le variabili per Wine. Programmi: il Direct3D di Wine, come office.sh. Giochi: DXMT sopra Metal, con l'adattatore delle finestre di Arrack.
    func variabili(_ segno: String? = nil) -> [String: String] {
        var v = ProcessInfo.processInfo.environment.filter { !$0.key.hasPrefix("WINE") && !$0.key.hasPrefix("DYLD_") && !$0.key.hasPrefix("DXMT") && !$0.key.hasPrefix("ARRACK") && !$0.key.hasPrefix("HML_") }
        v["WINEPREFIX"] = prefisso.path; v["WINEMSYNC"] = "1"; v["WINEDLLOVERRIDES"] = "winemenubuilder.exe=d"
        v["WINEDEBUG"] = risposta("debug") ?? (ambiente == .giochi ? "-all,err+module,err+mscoree" : "fixme-all")   // le DLL mancanti si devono leggere: servono al riconoscimento dei componenti
        // i programmi .NET 5 e più nuovi senza il loro .NET: niente finestra di Microsoft «scarica .NET», solo il messaggio nel registro,
        // così l'app riconosce quale .NET manca e lo installa lei (dotnetRichiesto)
        v["DOTNET_DISABLE_GUI_ERRORS"] = "1"
        if let l = risposta("libreria"), ambiente == .programmi { v["DYLD_INSERT_LIBRARIES"] = l }   // solo nelle prove: i Mac di GitHub non hanno scheda grafica
        // la cache dei caratteri del motore (cache-caratteri.patch): ogni processo guarda solo la data dei file dei caratteri invece di
        // aprirli e leggerli tutti, e l'elenco dei caratteri chiesto dai programmi si prende già misurato (C:\windows\fontfiles.dat)
        v["WINE_CACHE_CARATTERI"] = "1"
        // e quella dei certificati radice (cache-certificati.patch): il confronto con i certificati del Mac si rifà solo se sono cambiati.
        // Aprire l'archivio ROOT: 0,4-0,9 s senza, 0,1 s con; Notepad++ e Paint.NET circa 0,4-0,7 s prima (giro 52907596482)
        v["WINE_CACHE_CERTIFICATI"] = "1"
        // services.exe (servizi-dopo.patch): i driver partono subito come prima, gli altri servizi in un filo a parte mentre il programma
        // si apre. A freddo la prima finestra arriva prima (x0,82-0,94, giro 52878858613)
        v["WINE_SERVIZI_DOPO"] = "1"
        v["HML_AMBIENTE"] = ambiente.rawValue; if let segno { v["HML_ATTIVITA"] = segno }
        if ambiente == .programmi { v["WINEDLLPATH_FIRST"] = Self.cartella.appendingPathComponent("lib/wine-wined3d").path } else {
            v["DYLD_INSERT_LIBRARIES"] = Self.cartella.appendingPathComponent("lib/winbridge.dylib").path; v["DXMT_LOG_PATH"] = "none"
            v["ARRACK_CPUS"] = ProcessInfo.processInfo.activeProcessorCount > 12 ? "12" : "0"
        }
        return v
    }

    /// Avvia Wine e torna subito. extra: variabili in più (o al posto di quelle di base); uscite: dove va quello che scrive, se non nel registro.
    func avvia(_ argomenti: [String], in cartella: URL? = nil, segno: String? = nil, registro: URL, extra: [String: String] = [:], uscite: (Pipe, Pipe)? = nil) throws -> Process {
        let p = Process(); p.executableURL = Self.wine; p.arguments = argomenti; p.environment = variabili(segno).merging(extra) { $1 }
        if let cartella, fm.fileExists(atPath: cartella.path) { p.currentDirectoryURL = cartella } else { p.currentDirectoryURL = Posti.dischi(ambiente).deletingLastPathComponent().path == prefisso.path && fm.fileExists(atPath: prefisso.path) ? prefisso : fm.homeDirectoryForCurrentUser }
        let f = open(registro.path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0o644)
        let h = f >= 0 ? FileHandle(fileDescriptor: f, closeOnDealloc: true) : FileHandle.nullDevice
        if let uscite { p.standardOutput = uscite.0; p.standardError = uscite.1 } else { p.standardOutput = h; p.standardError = h }; p.standardInput = FileHandle.nullDevice
        diario("wine \(ambiente.rawValue) \(argomenti.joined(separator: " "))")
        let appenaAcceso = tieniPronto()
        do { try p.run() } catch {
            if appenaAcceso { server("-k") }   // il server acceso adesso, senza nessuno che lo usi, non deve restare
            throw Guaio(titolo: "Il motore di Programmi Windows non parte", consiglio: "Copia di nuovo l'app nella cartella Applicazioni e riprova. Se macOS l'ha bloccata, apri Impostazioni di Sistema › Privacy e sicurezza e premi «Apri comunque».", registro: registro)
        }
        return p
    }
    /// Avvia Wine e aspetta, fino a un tempo massimo.
    @discardableResult func esegui(_ argomenti: [String], entro: TimeInterval, registro: URL, fermati: (() -> Bool)? = nil) throws -> Int32 {
        let p = try avvia(argomenti, registro: registro), fine = Date().addingTimeInterval(entro)
        while p.isRunning {
            if fermati?() == true { p.terminate(); kill(p.processIdentifier, SIGKILL); throw Guaio(titolo: "Operazione interrotta", consiglio: "Non è stato cambiato niente: puoi ricominciare quando vuoi.") }
            if Date() > fine { p.terminate(); kill(p.processIdentifier, SIGKILL); throw Guaio(titolo: "Wine non risponde", consiglio: "Riavvia il Mac e riprova. Se succede ancora, usa «Ripara».", registro: registro, riparabile: true) }
            usleep(100_000)
        }
        return p.terminationStatus
    }
    @discardableResult func server(_ a: String, entro: TimeInterval = 30) -> Int32 {
        let p = Process(); p.executableURL = Self.wineserver; p.arguments = [a]; p.environment = variabili()
        p.standardOutput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice; p.standardInput = FileHandle.nullDevice
        guard (try? p.run()) != nil else { return -1 }
        let fine = Date().addingTimeInterval(entro)
        while p.isRunning { if Date() > fine { kill(p.processIdentifier, SIGKILL); return -2 }; usleep(50_000) }
        return p.terminationStatus
    }
    var acceso: Bool { fm.fileExists(atPath: prefisso.path) && server("-k0") == 0 }

    // MARK: Wine pronto (F40b): il server resta acceso qualche minuto dopo l'ultimo programma, con registro, servizi e scrivania già caricati
    static let archivioAvvio = Archivio<ImpostazioniAvvio>(file: Posti.base.appendingPathComponent("impostazioni-avvio.json"), vuoto: ImpostazioniAvvio())
    static var avvio: ImpostazioniAvvio { archivioAvvio.leggi() }
    /// Solo nell'ambiente vero, intero e già allineato a questo motore: creazione, aggiornamento e riparazione restano come prima.
    private var daTenerePronto: Bool { prefisso == Posti.ambiente(ambiente) && sano && archivioStato.leggi().motore == Self.versione }
    /// Accende il server di Wine con «-p»: dopo l'ultimo programma resta acceso per i secondi scelti, poi si spegne da solo con i servizi.
    /// Se c'è già (anche acceso da Wine senza «-p») non cambia niente. Vero se l'ha acceso adesso.
    @discardableResult func tieniPronto() -> Bool {
        let s = Self.avvio.serverAcceso
        guard s > 0, daTenerePronto else { return false }
        let t = Date(), c = server("-p\(s)", entro: 20)
        if c == 0 { diario("server pronto in \(ambiente.rawValue) per \(s) s, acceso in \(Int(Date().timeIntervalSince(t) * 1000)) ms") }
        return c == 0
    }
    /// I programmi dell'utente aperti in questo ambiente, senza i processi che Wine tiene accesi da sé.
    func programmiAperti() -> Set<pid_t> { tuttiProcessi().filter { !processoDiWine(argomentiDi($0) ?? []) } }
    /// Il server acceso e nient'altro, nemmeno i servizi di Wine: succede solo se chi l'ha acceso non è mai partito.
    func soloIlServer() -> Bool {
        let t = tuttiProcessi()
        return !t.isEmpty && t.allSatisfy { p in (argomentiDi(p) ?? []).first.map { $0 == "wineserver" || $0.hasSuffix("/wineserver") } == true }
    }
    /// Acceso, ma senza programmi dell'utente né finestre: si può spegnere senza che nessuno se ne accorga, e senza chiedere di chiudere quello che non si vede.
    /// Un servizio, come quello di Office, tiene acceso Wine anche a programmi chiusi: a lui si chiede di fermarsi, come quando si spegne Windows.
    func spegniSeLibero() -> Bool {
        guard acceso, programmiAperti().isEmpty else { return false }
        let p = tuttiProcessi(); guard finestre(di: p).isEmpty else { return false }
        if p.contains(where: { servizioDiProgramma(argomentiDi($0) ?? []) }) {
            let bene = chiudi(forza: false); diario("spengo i servizi di \(ambiente.rawValue): \(bene ? "spenti" : "ancora accesi")"); return bene
        }
        server("-k"); server("-w"); diario("server di \(ambiente.rawValue) spento: nessun programma aperto"); return true
    }
    /// Solo in Programmi: i controller dei giochi senza SDL. Con SDL il driver dei controller (winebus in winedevice.exe) si sveglia
    /// cento volte al secondo e usa il processore anche quando non succede niente, tanto più con Wine tenuto pronto. I controller
    /// restano visti da IOHID di macOS; nei Giochi SDL resta (serve ai controller). Vale dalla prossima accensione di Wine.
    private var segnoSDL: URL { prefisso.appendingPathComponent("hackmate-senza-sdl") }
    @discardableResult func senzaSDL(registro r: URL) throws -> Bool {
        guard ambiente == .programmi, !fm.fileExists(atPath: segnoSDL.path) else { return false }
        guard try esegui(["reg", "add", "HKLM\\System\\CurrentControlSet\\Services\\winebus", "/v", "Enable SDL", "/t", "REG_DWORD", "/d", "0", "/f"], entro: 120, registro: r) == 0 else { return false }
        fm.createFile(atPath: segnoSDL.path, contents: Data()); diario("SDL spento in \(ambiente.rawValue)"); return true
    }
    /// All'apertura dell'app: Wine si prepara nell'ambiente, così il primo programma trova server, servizi e scrivania già pronti.
    /// strumento.exe pronto non mostra niente: chiede la scrivania e carica le librerie più usate. Solo se nessuno ci sta lavorando.
    func preavvia() {
        let a = Self.avvio
        guard a.preavvio, a.serverAcceso > 0, esiste, daTenerePronto, let s = Serratura(ambiente, esclusiva: false) else { return }
        defer { withExtendedLifetime(s) {} }
        let t = Date(), r = nuovoRegistro("Preparazione di \(ambiente.nome)")
        if (try? senzaSDL(registro: r)) == true { _ = spegniSeLibero() }   // gli ambienti di prima, una volta sola; vale dalla prossima accensione
        guard !acceso else { tieniPronto(); return }   // già acceso: basta che resti
        copiaRegistro(); try? archivioAcceso.scrivi(Self.versione)   // prima di accendere, come in prepara: con Wine tenuto pronto il momento buono non torna
        let c = try? esegui([Self.strumento.path, "pronto"], entro: 120, registro: r)
        diario("preavvio \(ambiente.rawValue): codice \(c.map(String.init) ?? "-") in \(Int(Date().timeIntervalSince(t) * 1000)) ms")
    }

    // MARK: stato dell'ambiente
    struct Stato: Codable { var motore = "", creato = Date() }
    var archivioStato: Archivio<Stato> { Archivio(file: prefisso.appendingPathComponent("hackmate.json"), vuoto: Stato()) }
    var archivioAcceso: Archivio<String> { Archivio(file: Posti.base.appendingPathComponent(".\(ambiente.rawValue).acceso.json"), vuoto: "") }
    var esiste: Bool { fm.fileExists(atPath: prefisso.path) }
    var sano: Bool { fm.fileExists(atPath: prefisso.appendingPathComponent("drive_c/windows/system32").path) && fm.fileExists(atPath: prefisso.appendingPathComponent("drive_c/windows/syswow64").path)
        && !archivioStato.leggi().motore.isEmpty && ["system.reg", "user.reg"].allSatisfy { registroSano(prefisso.appendingPathComponent($0)) } }

    /// Prima di avviare qualcosa: l'ambiente c'è, è intero e va d'accordo con questo motore. Se manca lo crea.
    func prepara(crea: Bool, passo: @escaping (String) -> Void, fermati: (() -> Bool)? = nil) throws {
        if let s = Serratura(ambiente, esclusiva: false) {   // il caso di tutti i giorni
            defer { withExtendedLifetime(s) {} }
            if esiste, sano, archivioStato.leggi().motore == Self.versione { try stessoMotore(); if !acceso { copiaRegistro(); try? archivioAcceso.scrivi(Self.versione) } else if copiaIndietro { copiaRegistro(sempre: true) }; return }
        }
        passo("Aspetto che finisca un'altra operazione su «\(ambiente.nome)»…")
        guard let s = Serratura(ambiente, esclusiva: true, aspetta: 600) else {
            throw Guaio(titolo: "«\(ambiente.nome)» è occupato", consiglio: "Un'altra operazione non è ancora finita. Aspetta qualche minuto e riprova.")
        }
        defer { withExtendedLifetime(s) {} }
        if !esiste {
            guard crea else { throw Guaio(titolo: "L'ambiente «\(ambiente.nome)» non c'è più", consiglio: "Apri Programmi Windows e installa di nuovo il programma.") }
            try creaDaZero(passo: passo, fermati: fermati)
        } else if !sano {
            throw Guaio(titolo: "«\(ambiente.nome)» va riparato", consiglio: "Qualche file di Windows è rovinato, forse per uno spegnimento improvviso. Premi «Ripara»: programmi e documenti restano.", riparabile: true)
        } else if archivioStato.leggi().motore != Self.versione {
            if acceso { passo("Preparo «\(ambiente.nome)» per la versione nuova…") }   // stessoMotore spegne quello che resta acceso senza programmi
            try stessoMotore()
            for _ in 0..<40 where acceso && !spegniSeLibero() { usleep(200_000) }   // dopo l'ultimo programma Wine resta acceso ancora qualche secondo
            if acceso { throw Guaio(titolo: "Chiudi prima i programmi di «\(ambiente.nome)»", consiglio: "Programmi Windows è stato aggiornato: chiudi i programmi aperti in «\(ambiente.nome)» e riprova.") }
            try aggiorna(passo: passo)
        }
        try? archivioAcceso.scrivi(Self.versione)
    }
    /// Due motori diversi non possono usare lo stesso ambiente nello stesso momento.
    private func stessoMotore() throws {
        let v = archivioAcceso.leggi()
        if !v.isEmpty, v != Self.versione, acceso, !spegniSeLibero() {   // il server tenuto pronto dal motore di prima si spegne, i programmi no
            throw Guaio(titolo: "Chiudi prima i programmi di «\(ambiente.nome)»", consiglio: "Programmi Windows è stato aggiornato mentre erano aperti. In Programmi Windows premi «Chiudi tutto» accanto a «\(ambiente.nome)», poi riprova.")
        }
    }

    private func creaDaZero(passo: (String) -> Void, fermati: (() -> Bool)?) throws {
        if let liberi = spazioLibero(), liberi < 3_000_000_000 { throw Guaio(titolo: "Non c'è abbastanza spazio sul disco", consiglio: "Servono almeno 3 GB liberi. Svuota il Cestino o sposta qualche file, poi riprova.") }
        // Si costruisce in una cartella a parte e si mette al suo posto solo quando è finito: se il Mac si spegne non resta niente a metà
        let r = nuovoRegistro("Creazione di \(ambiente.nome)"), qui = Posti.preparazione.appendingPathComponent("\(ambiente.rawValue)-\(UUID().uuidString)")
        do {
            for v in (try? fm.contentsOfDirectory(at: Posti.preparazione, includingPropertiesForKeys: nil)) ?? [] where v.lastPathComponent.hasPrefix(ambiente.rawValue + "-") {
                Motore(ambiente, prefisso: v).server("-k"); try? fm.removeItem(at: v)   // resto di una creazione interrotta: solo file di Wine
            }
            try fm.createDirectory(at: Posti.preparazione, withIntermediateDirectories: true)
        } catch { throw Guaio(titolo: "Non riesco a scrivere sul disco", consiglio: "Controlla lo spazio libero e riprova. (\(error.localizedDescription))") }
        let m = Motore(ambiente, prefisso: qui), t0 = Date(), usaModello = Self.avvio.modello
        do {
            if usaModello, Self.modelloPronto(), clonefile(Posti.modello.path, qui.path, 0) == 0 {
                passo("Creo l'ambiente «\(ambiente.nome)» da quello già pronto (1 di 3)"); try? fm.removeItem(at: qui.appendingPathComponent("hackmate.json"))
                diario("ambiente \(ambiente.rawValue) copiato dal modello in \(Int(Date().timeIntervalSince(t0) * 1000)) ms")
            } else {
                do { try fm.createDirectory(at: qui, withIntermediateDirectories: true) } catch { throw Guaio(titolo: "Non riesco a scrivere sul disco", consiglio: "Controlla lo spazio libero e riprova. (\(error.localizedDescription))") }
                passo("Creo l'ambiente «\(ambiente.nome)»: un minuto o due, solo la prima volta (1 di 3)")
                try m.esegui(["wineboot", "--init"], entro: 900, registro: r, fermati: fermati)
                guard fm.fileExists(atPath: qui.appendingPathComponent("drive_c/windows/syswow64").path) else { throw Guaio(titolo: "La creazione di «\(ambiente.nome)» non è riuscita", consiglio: "Riavvia il Mac e riprova.", registro: r) }
                diario("wineboot --init di \(ambiente.rawValue) in \(Int(Date().timeIntervalSince(t0) * 1000)) ms")
                if usaModello { m.server("-k"); m.server("-w"); m.salvaModello() }
            }
            passo("Metto le impostazioni in «\(ambiente.nome)» (2 di 3)"); try m.impostazioni(registro: r)
            passo("Controllo e salvo (3 di 3)"); m.server("-k"); m.server("-w")
            try m.archivioStato.scrivi(Stato(motore: Self.versione, creato: Date()))
            guard m.sano else { throw Guaio(titolo: "La creazione di «\(ambiente.nome)» non è riuscita", consiglio: "Controlla di avere spazio sul disco e riprova.", registro: r) }
            // le copie del registro di un ambiente di prima non valgono per questo: «Ripara» non deve rimetterle
            let c = Posti.copie(ambiente)
            if fm.fileExists(atPath: c.path) { try fm.createDirectory(at: Posti.daParte, withIntermediateDirectories: true); try fm.moveItem(at: c, to: Posti.daParte.appendingPathComponent("Copie del registro di \(ambiente.nome) \(Int(Date().timeIntervalSince1970))")) }
            try fm.moveItem(at: qui, to: prefisso)
        } catch {
            m.server("-k"); m.server("-w"); try? fm.removeItem(at: qui)
            throw error as? Guaio ?? Guaio(titolo: "La creazione di «\(ambiente.nome)» non è riuscita", consiglio: "Riprova. (\(error.localizedDescription))", registro: r)
        }
        diario("creato \(ambiente.rawValue)")
    }
    // MARK: il modello degli ambienti nuovi: quello che lascia wineboot --init, prima delle impostazioni di Programmi, per questo motore
    static func modelloPronto() -> Bool {
        let m = Motore(.programmi, prefisso: Posti.modello)
        guard m.esiste else { return false }
        if m.sano, m.archivioStato.leggi().motore == versione { return true }
        try? fm.removeItem(at: Posti.modello); diario("modello di un altro motore tolto"); return false
    }
    /// Copia istantanea (APFS: i file si condividono finché non cambiano). Se il disco non lo permette non si fa niente.
    private func salvaModello() {
        let parte = Posti.base.appendingPathComponent(".modello-\(UUID().uuidString)")
        for v in (try? fm.contentsOfDirectory(at: Posti.base, includingPropertiesForKeys: nil)) ?? [] where v.lastPathComponent.hasPrefix(".modello-") { try? fm.removeItem(at: v) }
        guard clonefile(prefisso.path, parte.path, 0) == 0 else { diario("modello non salvato: copia istantanea non possibile (\(errno))"); return }
        do {
            try Motore(ambiente, prefisso: parte).archivioStato.scrivi(Stato(motore: Self.versione, creato: Date()))
            try? fm.removeItem(at: Posti.modello); try fm.moveItem(at: parte, to: Posti.modello); diario("modello salvato da \(ambiente.rawValue)")
        } catch { try? fm.removeItem(at: parte); diario("modello non salvato: \(error.localizedDescription)") }
    }

    /// Le impostazioni che Office vuole, solo in Programmi. Niente che riguardi licenza, privacy o accesso: quelle pagine le vede l'utente.
    /// In Giochi due, solo per il browser di Steam, altrimenti resta sulla schermata di caricamento: pagine web senza scheda grafica (se il valore c'è già l'ha scelto
    /// l'utente dentro Steam, e resta il suo), disegnate con il Vulkan che Steam porta con sé, con cui le pagine di Steam sono state provate. I giochi usano quello del motore.
    private func impostazioni(registro r: URL) throws {
        guard ambiente == .programmi else {
            let v = ["HKCU\\Software\\Valve\\Steam", "/v", "GPUAccelWebViewsV3"]
            if try esegui(["reg", "query"] + v, entro: 180, registro: r) == 1 { try esegui(["reg", "add"] + v + ["/t", "REG_DWORD", "/d", "0", "/f"], entro: 180, registro: r) }
            try esegui(["reg", "add", "HKCU\\Software\\Wine\\AppDefaults\\steamwebhelper.exe\\DllOverrides", "/v", "vulkan-1", "/d", "native", "/f"], entro: 180, registro: r)
            return
        }
        try senzaSDL(registro: r)
        try esegui(["winecfg", "-v", "win11"], entro: 180, registro: r)
        try esegui(["regedit", "/S", percorsoWindows(risorse.appendingPathComponent("office.reg").path) ?? risorse.appendingPathComponent("office.reg").path], entro: 180, registro: r)
    }
    private func aggiorna(passo: (String) -> Void) throws {
        let r = nuovoRegistro("Aggiornamento di \(ambiente.nome)"); copiaRegistro(sempre: true)
        passo("Programmi Windows è stato aggiornato: sistemo «\(ambiente.nome)», un minuto circa")
        try esegui(["wineboot", "--update"], entro: 900, registro: r); try impostazioni(registro: r); server("-k"); server("-w")
        var s = archivioStato.leggi(); s.motore = Self.versione; try archivioStato.scrivi(s)
        diario("aggiornato \(ambiente.rawValue) a \(Self.versione)")
    }

    // MARK: copie del registro di Windows, che tiene l'elenco dei programmi installati
    static let pezzi = ["system.reg", "user.reg", "userdef.reg"]
    func copiaRegistro(sempre: Bool = false) {
        guard sano else { return }
        let c = Posti.copie(ambiente), d = DateFormatter(); d.locale = Locale(identifier: "en_US_POSIX"); d.dateFormat = "yyyyMMdd-HHmmss"
        func data(_ u: URL) -> Date { ((try? fm.attributesOfItem(atPath: u.path)[.modificationDate]) as? Date) ?? .distantPast }
        let vecchie = copie()
        if !sempre, let u = vecchie.last, data(u.appendingPathComponent("system.reg")) >= data(prefisso.appendingPathComponent("system.reg")), data(u.appendingPathComponent("user.reg")) >= data(prefisso.appendingPathComponent("user.reg")) { return }
        let qui = c.appendingPathComponent(d.string(from: Date())), parte = c.appendingPathComponent(".parte-\(UUID().uuidString)")
        do {
            try fm.createDirectory(at: parte, withIntermediateDirectories: true)
            for p in Self.pezzi where fm.fileExists(atPath: prefisso.appendingPathComponent(p).path) { try fm.copyItem(at: prefisso.appendingPathComponent(p), to: parte.appendingPathComponent(p)) }
            guard ["system.reg", "user.reg"].allSatisfy({ registroSano(parte.appendingPathComponent($0)) }), !fm.fileExists(atPath: qui.path) else { try? fm.removeItem(at: parte); return }
            try fm.moveItem(at: parte, to: qui); vecchie.dropLast(5).forEach { try? fm.removeItem(at: $0) }
        } catch { try? fm.removeItem(at: parte) }
    }
    /// Vero se dall'ultima copia sono arrivati programmi nuovi: il servizio di Office tiene Wine sempre acceso, e se l'app si chiude subito dopo
    /// l'installazione la copia non si farebbe più. Wine scrive il registro sul disco entro mezzo minuto.
    private var copiaIndietro: Bool {
        func data(_ u: URL, _ k: FileAttributeKey) -> Date? { (try? fm.attributesOfItem(atPath: u.path)[k]) as? Date }
        guard let i = data(prefisso.appendingPathComponent("programmi.json"), .modificationDate)?.addingTimeInterval(35), Date() > i else { return false }
        return (copie().last.flatMap { data($0, .creationDate) } ?? .distantPast) < i
    }
    private func copie() -> [URL] {
        ((try? fm.contentsOfDirectory(at: Posti.copie(ambiente), includingPropertiesForKeys: nil)) ?? []).filter { !$0.lastPathComponent.hasPrefix(".") }.sorted { $0.lastPathComponent < $1.lastPathComponent }
    }

    /// Ripara senza cancellare niente: rimette i file di Windows, il registro dall'ultima copia buona se è rovinato, e le impostazioni.
    func ripara(passo: (String) -> Void) throws {
        guard esiste else { throw Guaio(titolo: "«\(ambiente.nome)» non esiste ancora", consiglio: "Si crea da solo la prima volta che ci installi un programma.") }
        guard let s = Serratura(ambiente, esclusiva: true, aspetta: 60) else { throw Guaio(titolo: "«\(ambiente.nome)» è occupato", consiglio: "Aspetta che finisca l'altra operazione e riprova.") }
        defer { withExtendedLifetime(s) {} }
        let r = nuovoRegistro("Riparazione di \(ambiente.nome)")
        passo("Controllo l'elenco dei programmi (1 di 3)"); server("-k"); server("-w")
        let malati = ["system.reg", "user.reg"].filter { !registroSano(prefisso.appendingPathComponent($0)) }
        if malati.isEmpty { copiaRegistro(sempre: true) } else {
            let parte = Posti.daParte.appendingPathComponent("Registro di \(ambiente.nome) \(Int(Date().timeIntervalSince1970))"); try? fm.createDirectory(at: parte, withIntermediateDirectories: true)
            // si rimettono tutti insieme: metà vecchi e metà nuovi non vanno d'accordo
            if let u = copie().last(where: { c in ["system.reg", "user.reg"].allSatisfy { registroSano(c.appendingPathComponent($0)) } }) {
                for p in Self.pezzi where fm.fileExists(atPath: u.appendingPathComponent(p).path) {
                    try? fm.moveItem(at: prefisso.appendingPathComponent(p), to: parte.appendingPathComponent(p))
                    do { try fm.copyItem(at: u.appendingPathComponent(p), to: prefisso.appendingPathComponent(p)) } catch { throw Guaio(titolo: "La riparazione non è riuscita", consiglio: "Controlla lo spazio sul disco e riprova. (\(error.localizedDescription))") }
                }
                diario("registro rimesso da \(u.lastPathComponent)")
            } else { malati.forEach { try? fm.moveItem(at: prefisso.appendingPathComponent($0), to: parte.appendingPathComponent($0)) } }
        }
        passo("Rimetto i file di Windows: un minuto circa (2 di 3)"); try rimettiFile()
        try esegui(["wineboot", "--update"], entro: 900, registro: r)
        passo("Rimetto le impostazioni (3 di 3)"); try impostazioni(registro: r); server("-k"); server("-w")
        var st = archivioStato.leggi(); st.motore = Self.versione; try? archivioStato.scrivi(st); try? archivioAcceso.scrivi(Self.versione)
        guard sano, try esegui(["cmd", "/c", "exit", "0"], entro: 180, registro: r) == 0 else {
            throw Guaio(titolo: "«\(ambiente.nome)» resta rovinato", consiglio: "Puoi metterlo da parte e ricominciare con un ambiente nuovo: la cartella di adesso resta in «Messi da parte».", registro: r)
        }
        diario("riparato \(ambiente.rawValue)")
    }

    /// I file di Windows che mancano o sono vuoti: senza user32.dll non parte nemmeno la riparazione di Wine. Quelli buoni, anche messi da un programma, non si toccano.
    private func rimettiFile() throws {
        var n = 0
        for (da, a) in [("x86_64-windows", "system32"), ("i386-windows", "syswow64")] {
            let origine = Self.cartella.appendingPathComponent("lib/wine/\(da)"), meta = prefisso.appendingPathComponent("drive_c/windows/\(a)")
            do {
                try fm.createDirectory(at: meta, withIntermediateDirectories: true)
                for f in try fm.contentsOfDirectory(atPath: origine.path) where [".dll", ".exe", ".drv"].contains(where: f.hasSuffix) {
                    let x = meta.appendingPathComponent(f)
                    if let h = try? FileHandle(forReadingFrom: x) { let due = try? h.read(upToCount: 2); try? h.close(); if due == Data("MZ".utf8) { continue } }
                    try? fm.removeItem(at: x); try fm.copyItem(at: origine.appendingPathComponent(f), to: x); n += 1
                }
            } catch { throw Guaio(titolo: "La riparazione non è riuscita", consiglio: "Non riesco a rimettere i file di Windows. Controlla lo spazio sul disco e riprova. (\(error.localizedDescription))") }
        }
        diario("rimessi \(n) file di Windows in \(ambiente.rawValue)")
    }

    /// Chiede ai programmi di chiudersi, come quando si spegne Windows. Vero se dopo non resta acceso niente.
    func chiudi(forza: Bool) -> Bool {
        guard acceso else { return true }
        if forza { server("-k"); server("-w"); return !acceso }
        let r = nuovoRegistro("Chiusura di \(ambiente.nome)")
        _ = try? esegui(["wineboot", "--end-session", "--shutdown"], entro: 25, registro: r)
        let fine = Date().addingTimeInterval(5)
        repeat { if finestre(di: tuttiProcessi()).isEmpty { server("-k"); server("-w"); return !acceso }; usleep(300_000) } while Date() < fine
        return false
    }

    // MARK: processi. Wine passa le nostre variabili a tutto quello che un programma avvia: così si riconoscono.
    func tuttiProcessi() -> Set<pid_t> { processi { $0["WINEPREFIX"] == self.prefisso.path } }

    /// L'elenco di quello che c'è installato, chiesto a Windows.
    func elenco(registro r: URL) throws -> Elenco {
        let f = fm.temporaryDirectory.appendingPathComponent("elenco-\(UUID().uuidString).txt"); defer { try? fm.removeItem(at: f) }
        try esegui([Self.strumento.path, "elenco", percorsoWindows(f.path) ?? f.path], entro: 120, registro: r)
        let e = leggiElenco((try? String(contentsOf: f, encoding: .utf8)) ?? "")
        guard e.intero else { throw Guaio(titolo: "Non riesco a leggere i programmi installati", consiglio: "Usa «Ripara» accanto a «\(ambiente.nome)»: programmi e documenti restano.", registro: r, riparabile: true) }
        return e
    }
    /// Office tiene alcune sue librerie nella cartella del servizio Click-to-Run e le aggiunge da sé solo su Windows: qui si copiano accanto ai programmi.
    /// Si rifà quando Office si aggiorna: le librerie vecchie accanto ai programmi nuovi non andrebbero d'accordo.
    func sistemaOffice() {
        let o = prefisso.appendingPathComponent("drive_c/Program Files/Microsoft Office/root/Office16"), t = prefisso.appendingPathComponent("drive_c/Program Files/Common Files/microsoft shared/ClickToRun")
        guard fm.fileExists(atPath: o.path) else { return }
        func data(_ u: URL) -> Date? { (try? fm.attributesOfItem(atPath: u.path)[.modificationDate]) as? Date }
        for f in (try? fm.contentsOfDirectory(at: t, includingPropertiesForKeys: nil)) ?? [] {
            let n = f.lastPathComponent, l = n.lowercased(), d = o.appendingPathComponent(n)
            guard (l.hasPrefix("appv") && l.hasSuffix("64.dll")) || l == "c2r64.dll" else { continue }
            if let q = data(d) { guard let s = data(f), s > q, !fm.contentsEqual(atPath: f.path, andPath: d.path) else { continue } }
            let x = o.appendingPathComponent(".\(n)-\(getpid())")   // prima a parte, poi al suo posto in un colpo: un programma aperto tiene la sua
            guard (try? fm.copyItem(at: f, to: x)) != nil else { continue }
            if rename(x.path, d.path) == 0 { diario("libreria di Office: \(n)") } else { try? fm.removeItem(at: x) }
        }
    }
}

/// Lo spazio che macOS può dare, contando quello che sa liberare da solo. Niente se non lo dice.
func spazioLibero() -> Int64? {
    if let p = risposta("liberi").flatMap(Int64.init) { return p }
    let l = (try? fm.homeDirectoryForCurrentUser.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]).volumeAvailableCapacityForImportantUsage) ?? nil
    return l.flatMap { $0 > 0 ? $0 : nil }
}

/// Le variabili con cui è partito un processo dell'utente.
func variabiliDi(_ pid: pid_t) -> [String: String]? {
    var m = [CTL_KERN, KERN_PROCARGS2, pid], n = 0
    guard sysctl(&m, 3, nil, &n, nil, 0) == 0, n > 8 else { return nil }
    var b = [UInt8](repeating: 0, count: n)
    guard sysctl(&m, 3, &b, &n, nil, 0) == 0, n > 8 else { return nil }
    var v: [String: String] = [:]
    for p in b[4..<n].split(separator: 0) { if let i = p.firstIndex(of: 61), i > p.startIndex, let k = String(bytes: p[..<i], encoding: .utf8), v[k] == nil { v[k] = String(decoding: p[(i + 1)...], as: UTF8.self) } }
    return v
}
func processi(_ giusto: ([String: String]) -> Bool) -> Set<pid_t> {
    var e = Set<pid_t>(), l = [pid_t](repeating: 0, count: 8192); let n = Int(proc_listallpids(&l, Int32(l.count * 4)))
    for p in l.prefix(max(0, n)) where p > 1 && p != getpid() { if let v = variabiliDi(p), giusto(v) { e.insert(p) } }
    return e
}
/// I processi di un programma avviato dall'app. Senza quelli che Wine accende da sé: li possono aver avviati per primi
/// con le variabili del programma, ma restano accesi per tutto l'ambiente (e con Wine tenuto pronto, anche dopo).
func processi(segno: String) -> Set<pid_t> { processi { $0["HML_ATTIVITA"] == segno }.filter { !processoDiWine(argomentiDi($0) ?? []) } }
/// Gli argomenti con cui è partito un processo dell'utente (il primo è il programma).
func argomentiDi(_ pid: pid_t) -> [String]? {
    var m = [CTL_KERN, KERN_PROCARGS2, pid], n = 0
    guard sysctl(&m, 3, nil, &n, nil, 0) == 0, n > 8 else { return nil }
    var b = [UInt8](repeating: 0, count: n)
    guard sysctl(&m, 3, &b, &n, nil, 0) == 0, n > 8 else { return nil }
    let quanti = Int(b[0]) | Int(b[1]) << 8 | Int(b[2]) << 16 | Int(b[3]) << 24
    var i = 4; while i < n, b[i] != 0 { i += 1 }; while i < n, b[i] == 0 { i += 1 }   // il percorso del programma, poi gli zeri
    var a: [String] = []
    while a.count < quanti, i < n { var j = i; while j < n, b[j] != 0 { j += 1 }; a.append(String(decoding: b[i..<j], as: UTF8.self)); i = j + 1 }
    return a
}

/// Il programma di Windows che gira in quel processo, solo il nome e in minuscolo.
func programmaDi(_ pid: pid_t) -> String? { rigaDi(pid).flatMap(nomeProgramma) }
/// Com'è stato avviato: il file che gira nel Mac e i primi argomenti.
func rigaDi(_ pid: pid_t) -> [String]? {
    var m = [CTL_KERN, KERN_PROCARGS2, pid], n = 0
    guard sysctl(&m, 3, nil, &n, nil, 0) == 0, n > 8 else { return nil }
    var b = [UInt8](repeating: 0, count: n)
    guard sysctl(&m, 3, &b, &n, nil, 0) == 0, n > 8 else { return nil }
    return b[4..<n].split(separator: 0).prefix(4).map { String(decoding: $0, as: UTF8.self) }
}
/// Quelli di un'installazione ancora in corso: senza i programmi di Windows, che restano accesi per conto loro anche se li ha fatti partire lei.
func alLavoro(segno: String) -> Set<pid_t> { processi(segno: segno).filter { p in programmaDi(p).map { !diWindows.contains($0) } ?? true } }

/// Chi resta acceso dopo che l'installatore è uscito, senza finestre: lavora ancora, o aspetta e basta?
final class Resti {
    private var prima: [pid_t: (cpu: Double, scritti: Double)] = [:], da = Date()
    // l'unità del tempo di processore cambia da Mac a Mac: si ricava da noi stessi
    private let unita: Double = { var r = rusage(); getrusage(RUSAGE_SELF, &r); let s = Double(r.ru_utime.tv_sec + r.ru_stime.tv_sec) + Double(r.ru_utime.tv_usec + r.ru_stime.tv_usec) / 1e6; return max(1, (Resti.conta(getpid())?.cpu ?? 0) / max(s, 0.001)) }()
    private static func conta(_ p: pid_t) -> (cpu: Double, scritti: Double)? {
        var u = rusage_info_v2()
        let e = withUnsafeMutablePointer(to: &u) { $0.withMemoryRebound(to: rusage_info_t?.self, capacity: 1) { proc_pid_rusage(p, RUSAGE_INFO_V2, $0) } }
        return e == 0 ? (Double(u.ri_user_time) + Double(u.ri_system_time), Double(u.ri_diskio_byteswritten)) : nil
    }
    /// Si chiede una volta al secondo. Vero dopo un minuto in cui sono sempre gli stessi e insieme hanno usato meno dell'1% di processore e scritto meno di 1 MB.
    func fermi(_ vivi: Set<pid_t>, occupati: Bool) -> Bool {
        var ora: [pid_t: (cpu: Double, scritti: Double)] = [:]; for p in vivi { ora[p] = Self.conta(p) ?? (0, 0) }
        let cpu = ora.reduce(0) { $0 + $1.value.cpu - (prima[$1.key]?.cpu ?? 0) } / unita, scritti = ora.reduce(0) { $0 + $1.value.scritti - (prima[$1.key]?.scritti ?? 0) }
        if occupati || vivi.isEmpty || Set(prima.keys) != vivi || cpu > 0.6 || scritti > 1_000_000 { prima = ora; da = Date(); return false }
        return Date().timeIntervalSince(da) >= 60
    }
}

/// Le finestre sullo schermo di quei processi. macOS le conta senza chiedere permessi.
func finestre(di p: Set<pid_t>) -> [(pid: pid_t, numero: Int)] {
    let l = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
    return l.compactMap { w in
        guard let q = w[kCGWindowOwnerPID as String] as? Int, p.contains(pid_t(q)), let b = w[kCGWindowBounds as String] as? NSDictionary, let r = CGRect(dictionaryRepresentation: b), r.width > 40, r.height > 40 else { return nil }
        return (pid_t(q), w[kCGWindowNumber as String] as? Int ?? 0)
    }
}
