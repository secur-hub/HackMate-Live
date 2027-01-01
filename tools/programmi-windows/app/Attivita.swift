// Quello che è in corso: creazione di un ambiente, installazioni, rimozioni, riparazioni. Il lavoro sta fuori dal filo principale,
// la finestra legge da qui e dice sempre che cosa sta succedendo e da quanto.
import AppKit

final class Attivita {
    enum Stato { case lavora, aperto, finita, guaio }
    let id: String, ambiente: Ambiente, titolo: String, inizio = Date()
    var testo = "", stato = Stato.lavora, guaio: Guaio?, nuovi: [Programma] = [], fermabile = false, riprova: (() -> Void)?
    private var ferma = false; private let chiave = NSLock()
    var fermata: Bool { chiave.lock(); defer { chiave.unlock() }; return ferma }
    func interrompi() { chiave.lock(); ferma = true; chiave.unlock() }
    init(_ t: String, _ a: Ambiente, id i: String = UUID().uuidString) { titolo = t; ambiente = a; id = i }
}

/// Un'installazione che forse è stata interrotta: si scrive prima di cominciare e si toglie alla fine.
struct Sospesa: Codable, Equatable { var id: String, file: String, ambiente: Ambiente, quando: Date, pid: Int32 }

final class Centro {
    static let solo = Centro()
    private(set) var attivita: [Attivita] = []
    var cambiato: (() -> Void)?
    let motori = Dictionary(uniqueKeysWithValues: Ambiente.allCases.map { ($0, Motore($0)) })
    let raccolte: [Ambiente: Raccolta]
    let scelte = Archivio<[String: Ambiente]>(file: Posti.base.appendingPathComponent("scelte.json"), vuoto: [:])
    let sospese = Archivio<[Sospesa]>(file: Posti.base.appendingPathComponent("in-corso.json"), vuoto: [])
    private let code = Dictionary(uniqueKeysWithValues: Ambiente.allCases.map { ($0, DispatchQueue(label: "ambiente.\($0.rawValue)")) })
    private let codaElenchi = Dictionary(uniqueKeysWithValues: Ambiente.allCases.map { ($0, DispatchQueue(label: "elenco.\($0.rawValue)")) })
    private init() { raccolte = motori.mapValues(Raccolta.init) }

    var inCorso: Bool { attivita.contains { $0.stato == .lavora || $0.stato == .aperto } }
    func occupato(_ a: Ambiente) -> Bool { attivita.contains { $0.ambiente == a && $0.stato == .lavora } }

    func principale(_ f: @escaping () -> Void) { DispatchQueue.main.async { f(); self.cambiato?() } }
    private func passo(_ t: Attivita) -> (String) -> Void { { s in diario("passo \(t.ambiente.rawValue): \(s)"); self.principale { t.testo = s } } }
    private let serratura = NSLock()
    private func cambiaSospese(_ f: (inout [Sospesa]) -> Void) { serratura.lock(); defer { serratura.unlock() }; var s = sospese.leggi(); f(&s); try? sospese.scrivi(s) }
    func togli(_ t: Attivita) { attivita.removeAll { $0 === t }; cambiato?() }

    /// Fa un lavoro mostrando i passi. Uno alla volta per ambiente; i due ambienti non si aspettano.
    func fai(_ titolo: String, _ a: Ambiente, fermabile: Bool = false, _ lavoro: @escaping (Attivita, @escaping (String) -> Void) throws -> Void, poi: ((Attivita) -> Void)? = nil) {
        let t = Attivita(titolo, a); t.testo = "Comincio…"; t.fermabile = fermabile
        attivita.removeAll { $0.stato == .finita }   // quello che è andato bene non serve più
        attivita.append(t); cambiato?()
        code[a]!.async {
            do { try lavoro(t, self.passo(t)); self.principale { t.fermabile = false; if t.stato == .lavora { t.stato = .finita }; poi?(t) } }
            catch {
                let g = error as? Guaio ?? Guaio(titolo: "Qualcosa non ha funzionato", consiglio: error.localizedDescription)
                diario("guaio \(a.rawValue): \(g.titolo)"); self.principale { t.stato = .guaio; t.guaio = g; t.testo = g.titolo; t.fermabile = false; poi?(t) }
            }
        }
    }

    // MARK: aprire un .exe o un .msi
    static func controlla(_ f: URL) throws -> Bool {   // vero se è un .msi
        let h: FileHandle
        do { h = try FileHandle(forReadingFrom: f) } catch {
            throw Guaio(titolo: "Non posso leggere «\(f.lastPathComponent)»", consiglio: "Se macOS ha chiesto il permesso e hai risposto No, apri Impostazioni di Sistema › Privacy e sicurezza › File e cartelle e accendi Programmi Windows. Altrimenti controlla che il disco sia ancora collegato.")
        }
        let d = (try? h.read(upToCount: 65536)) ?? Data(); try? h.close()
        if f.pathExtension.lowercased() == "msi" {
            guard èMsi(d) else { throw Guaio(titolo: "«\(f.lastPathComponent)» non è un pacchetto di installazione valido", consiglio: "Forse lo scaricamento non è finito: scaricalo di nuovo.") }
            return true
        }
        switch formato(d) {
        case .buono: return false
        case .arm: throw Guaio(titolo: "«\(f.lastPathComponent)» è per PC con processore ARM", consiglio: "Dal sito del programma scarica la versione «x64» o «64 bit» e apri quella.")
        case .sedici: throw Guaio(titolo: "«\(f.lastPathComponent)» è troppo vecchio", consiglio: "È un programma per DOS o per Windows a 16 bit. Cerca una versione per Windows XP o successivi.")
        case .rotto: throw Guaio(titolo: "«\(f.lastPathComponent)» non è un programma Windows valido", consiglio: "Forse lo scaricamento non è finito: scaricalo di nuovo.")
        }
    }

    /// In quale ambiente va, se si sa già: perché sta dentro un ambiente o perché l'utente l'ha già scelto per questo file.
    func ambienteNoto(_ f: URL) -> Ambiente? { ambienteDentro(f) ?? improntaDiFile(f).flatMap { scelte.leggi()[$0] } }
    /// L'ambiente nella cui cartella sta il file, se sta in uno.
    func ambienteDentro(_ f: URL) -> Ambiente? {
        let p = f.resolvingSymlinksInPath().path
        return Ambiente.allCases.first { p.hasPrefix(Posti.ambiente($0).resolvingSymlinksInPath().path + "/") }
    }
    func ricorda(_ f: URL, _ a: Ambiente) { if let i = improntaDiFile(f) { var s = scelte.leggi(); s[i] = a; try? scelte.scrivi(s) } }

    /// essenziali: i componenti di Microsoft da preparare prima, se l'utente l'ha chiesto e ne ha accettato la licenza.
    func apri(_ f: URL, in a: Ambiente, msi: Bool, essenziali: [Componente] = []) {
        let m = motori[a]!, racc = raccolte[a]!, nome = f.lastPathComponent
        fai(nome, a, fermabile: true, { t, passo in
            t.riprova = { self.togli(t); self.apri(f, in: a, msi: msi) }
            try m.prepara(crea: true, passo: passo, fermati: { t.fermata })
            if t.fermata { throw Guaio(titolo: "Operazione interrotta", consiglio: "Non è stato cambiato niente: puoi ricominciare quando vuoi.") }
            if !essenziali.isEmpty {
                let lista = daInstallare(essenziali.map(\.id), catalogo: Componenti.catalogo(), installati: m.componentiInstallati()); var mancati: [String] = []
                for (i, k) in lista.enumerated() where !t.fermata {
                    do { try m.installaComponente(k, avanzamento: { passo("Componenti essenziali di Microsoft (\(i + 1) di \(lista.count)): \($0)") }, fermati: { t.fermata }) }
                    catch { mancati.append(k.nome); diario("essenziale non installato: \(k.id): \((error as? Guaio)?.consiglio ?? "")") }   // non ferma l'installazione del programma
                }
                diario("essenziali in \(a.rawValue): \(lista.count - mancati.count) di \(lista.count)")
                if !mancati.isEmpty { passo("Non installati: \(mancati.joined(separator: ", ")). Si possono riprovare da «Componenti di Windows…».") }
                if t.fermata { throw Guaio(titolo: "Operazione interrotta", consiglio: "L'ambiente è pronto: puoi ricominciare quando vuoi.") }
            }
            passo("Apro «\(nome)»…"); self.principale { t.fermabile = false }
            let r = nuovoRegistro(nome), scrivania = Raccolta.sullaScrivania(), prima = racc.collegamenti()
            let voci = Set((try m.elenco(registro: r)).voci.map(\.chiave)); m.copiaRegistro()
            let p: Process; guard let w = percorsoWindows(f.path) else { throw Guaio(titolo: "«\(nome)» ha un nome che Windows non accetta", consiglio: consiglioNome) }
            self.cambiaSospese { $0.append(Sospesa(id: t.id, file: f.path, ambiente: a, quando: Date(), pid: getpid())) }
            // solo nelle prove automatiche (HML_PROVA): parametri in più per l'installatore, per esempio quelli per installare senza domande
            let piu = risposta("argomenti").map(argomenti) ?? []
            if msi { p = try m.avvia(["msiexec", "/i", w] + piu, in: f.deletingLastPathComponent(), segno: t.id, registro: r) }
            else { p = try m.avvia([w] + piu, in: f.deletingLastPathComponent(), segno: t.id, registro: r) }
            self.principale { t.stato = .aperto; t.testo = "Sto aprendo la finestra di «\(nome)»…" }
            // da qui in poi l'ambiente è libero: si può installare o aprire altro insieme
            DispatchQueue.global().async { self.segui(t, p, f, m, racc, r, prima, voci, scrivania, msi) }
        })
    }

    private func segui(_ t: Attivita, _ p: Process?, _ f: URL, _ m: Motore, _ racc: Raccolta, _ r: URL, _ prima: Set<String>, _ voci: Set<String>, _ scrivania: Set<String>, _ msi: Bool) {
        var visti = prima, ultimi = prima, finestra = false, vuoti = 0, lasciati = ""; let nome = f.lastPathComponent, resti = Resti()
        func scansione() -> [Programma] {
            var n: [Programma] = []
            codaElenchi[m.ambiente]!.sync { do { n = try racc.aggiorna(vociPrima: voci, scrivaniaPrima: scrivania, registro: r).nuovi } catch { diario("elenco non riuscito: \((error as? Guaio)?.titolo ?? error.localizedDescription)") } }
            if !n.isEmpty { principale { t.nuovi += n.filter { x in !t.nuovi.contains { $0.id == x.id } } } }
            return n
        }
        while true {
            sleep(1)
            var vivi = alLavoro(segno: t.id); let primo = p?.isRunning == true; if primo { vivi.insert(p!.processIdentifier) }
            // l'installatore è uscito e ha lasciato aperto il programma appena installato (come fa Steam): da qui in poi è un programma aperto, non un'installazione
            else if !vivi.isEmpty { let gia = racc.programmi(), suoi = vivi.filter { x in rigaDi(x).flatMap(percorsoProgramma).map { diInstallati($0, gia) } ?? false }; vivi.subtract(suoi); lasciati = suoi.compactMap(programmaDi).sorted().joined(separator: ", ") }
            if vivi.isEmpty { vuoti += 1; if vuoti >= 3 { if !lasciati.isEmpty { diario("\(nome) ha lasciato acceso: \(lasciati)") }; break } } else { vuoti = 0 }   // alcuni installatori si passano la mano fra due processi
            let mostra = !finestre(di: vivi).isEmpty; if mostra, !finestra { finestra = true; diario("finestra di \(nome)") }
            // l'installatore è uscito e chi ha lasciato acceso (un servizio, un programma vicino all'orologio) non mostra e non fa niente: è finita
            if resti.fermi(vivi, occupati: primo || mostra) { diario("\(nome) ha lasciato acceso: \(vivi.compactMap(programmaDi).sorted().joined(separator: ", "))"); break }
            let da = Int(Date().timeIntervalSince(t.inizio))
            let testo = finestra ? "«\(nome)» è aperto: segui le sue finestre." : da < 60 ? "Sto aprendo la finestra di «\(nome)»…" : "«\(nome)» lavora senza mostrare finestre. Può metterci qualche minuto."
            principale { if t.stato == .aperto { t.testo = testo } }
            // un collegamento nuovo e fermo da un giro: il programma è già installato, l'icona si fa subito
            let ora = racc.collegamenti(); if ora != visti, ora == ultimi { visti = ora; _ = scansione() }; ultimi = ora
        }
        if m.ambiente == .programmi { m.sistemaOffice() }
        _ = scansione()
        cambiaSospese { $0.removeAll { $0.id == t.id } }
        let codice = p?.terminationStatus ?? 0, u = spiegaUscita(codice, msi: msi)
        if u.riavvio, alLavoro(segno: t.id).isEmpty, finestre(di: m.tuttiProcessi()).isEmpty { m.server("-k"); m.server("-w") }
        diario("finito \(nome) in \(m.ambiente.rawValue): codice \(codice)")
        // si è chiuso senza finestra e con un errore: gli manca un componente di Microsoft?
        let mancano = t.nuovi.isEmpty && !finestra && codice != 0 && !u.annullata && !u.riavvio && Componenti.cartella != nil ? m.componentiMancanti(registro: r) : []
        principale {
            if !mancano.isEmpty {
                t.stato = .guaio; t.guaio = Guaio(titolo: "A «\(nome)» manca \(elencoNomi(mancano))", consiglio: "È un componente gratuito di Microsoft: si scarica da Microsoft dopo che ne hai accettato la licenza.", registro: r); t.testo = t.guaio!.titolo
                DispatchQueue.main.async { self.componenti(mancano, per: nome, t) { self.apri(f, in: m.ambiente, msi: msi) } }
            } else if !t.nuovi.isEmpty { t.stato = .finita; t.testo = (t.nuovi.count == 1 ? "Installato: " : "Installati: ") + t.nuovi.map(\.nome).joined(separator: ", ") }
            else if u.annullata || codice == 0 || u.riavvio { t.stato = .finita; t.testo = u.annullata ? u.testo : "«\(nome)» ha finito." }
            else if finestra && !msi { t.stato = .finita; t.testo = "«\(nome)» si è chiuso." }
            else { t.stato = .guaio; t.guaio = Guaio(titolo: "«\(nome)» non è andato a buon fine", consiglio: u.testo, registro: r, riparabile: true); t.testo = t.guaio!.titolo }
        }
        // il registro di Windows arriva sul disco entro mezzo minuto: si tiene una copia con i programmi nuovi
        DispatchQueue.global().asyncAfter(deadline: .now() + 35) { m.copiaRegistro() }
    }

    /// Ogni tanto: un programma ne ha installato un altro da solo, o un servizio ha finito dopo l'installatore? Allora si fanno le icone.
    private var ultimiVisti: [Ambiente: Set<String>] = [:], tentati: [Ambiente: Set<String>] = [:], guardando = false, soloServer: [Ambiente: Int] = [:]
    func sorveglia() {
        guard !guardando else { return }; guardando = true
        let liberi = Ambiente.allCases.filter { a in !attivita.contains { $0.ambiente == a && ($0.stato == .lavora || $0.stato == .aperto) } }
        DispatchQueue.global(qos: .utility).async {
            // un server di Wine rimasto senza nessuno (né programmi né servizi) per mezzo minuto: chi l'ha acceso non è mai partito, si spegne
            for a in Ambiente.allCases {
                let m = self.motori[a]!; self.soloServer[a] = m.soloIlServer() ? (self.soloServer[a] ?? 0) + 1 : 0
                if self.soloServer[a]! >= 6 { m.server("-k"); self.soloServer[a] = 0; diario("server di \(a.rawValue) spento: era rimasto senza nessuno") }
            }
            var cambiati: [Ambiente] = [], ora: [Ambiente: Set<String>] = [:]
            for a in liberi where self.motori[a]!.sano { ora[a] = Raccolta.senzaScrivania(self.raccolte[a]!.collegamenti()) }
            for (a, s) in ora where s != Raccolta.senzaScrivania(self.raccolte[a]!.visti()) && s == self.ultimiVisti[a] { cambiati.append(a) }   // cambiati, e fermi da un giro
            DispatchQueue.main.async {
                self.ultimiVisti = ora; self.guardando = false
                for a in cambiati where !self.occupato(a) && self.tentati[a] != ora[a] {
                    self.tentati[a] = ora[a]   // se non riesce non si insiste
                    self.fai("Nuovi programmi in «\(a.nome)»", a, { t, passo in
                        try self.motori[a]!.prepara(crea: false, passo: passo); passo("Aggiorno le icone di «\(a.nome)»…"); if a == .programmi { self.motori[a]!.sistemaOffice() }
                        var n: [Programma] = []; try self.codaElenchi[a]!.sync { n = try self.raccolte[a]!.aggiorna(registro: nuovoRegistro("Icone di \(a.nome)")).nuovi }
                        self.principale { t.nuovi = n; t.testo = n.isEmpty ? "Icone aggiornate." : "Installati: " + n.map(\.nome).joined(separator: ", ") }
                    }, poi: { t in if t.stato == .finita && t.nuovi.isEmpty { self.togli(t) } })
                }
            }
        }
    }

    /// All'avvio: le installazioni cominciate dall'app di prima. Se girano ancora si seguono; se no si guarda che cosa hanno lasciato,
    /// e se non hanno finito (il Mac si è spento, o sono state chiuse di forza) si propone di rifarle.
    func riprendi() {
        for s in sospese.leggi() where s.pid != getpid() || !attivita.contains(where: { $0.id == s.id }) {
            let f = URL(fileURLWithPath: s.file), m = motori[s.ambiente]!, racc = raccolte[s.ambiente]!, nome = f.lastPathComponent
            if !alLavoro(segno: s.id).isEmpty {
                let t = Attivita(nome, s.ambiente, id: s.id); t.stato = .aperto; t.testo = "«\(nome)» è ancora aperto."; attivita.append(t); cambiato?(); let ora = racc.collegamenti()
                DispatchQueue.global().async { self.segui(t, nil, f, m, racc, nuovoRegistro(nome), ora, [], Raccolta.sullaScrivania(), false) }
                continue
            }
            cambiaSospese { $0.removeAll { $0.id == s.id } }
            guard m.esiste else { continue }
            fai("Controllo di «\(nome)»", s.ambiente, { t, passo in
                try m.prepara(crea: false, passo: passo); passo("Controllo com'è finita l'installazione di «\(nome)»…"); var nuovi: [Programma] = []
                try self.codaElenchi[s.ambiente]!.sync { nuovi = try racc.aggiorna(registro: nuovoRegistro("Controllo di \(nome)")).nuovi }
                if nuovi.isEmpty { diario("interrotta \(nome)"); throw Guaio(titolo: "L'installazione di «\(nome)» si era interrotta", consiglio: "Rifalla da capo: gli altri programmi e i tuoi documenti sono a posto.") }
                self.principale { t.nuovi = nuovi; t.testo = "Installati: " + nuovi.map(\.nome).joined(separator: ", ") }
            }, poi: { t in if t.stato == .guaio, t.guaio?.riparabile == false, fm.fileExists(atPath: f.path) { t.riprova = { self.togli(t); self.apri(f, in: s.ambiente, msi: f.pathExtension.lowercased() == "msi") } } })
        }
    }

    /// A un programma aperto dall'app mancano componenti di Microsoft: con il permesso si scaricano, si installano e il programma si riapre.
    func componenti(_ c: [Componente], per nome: String, _ t: Attivita, riapri: @escaping () -> Void) {
        let a = t.ambiente, m = motori[a]!
        guard Componenti.permesso(c, programma: nome) else {
            diario("componenti non scaricati per \(nome)"); t.guaio?.consiglio = "Non ho scaricato niente. Quando vuoi, riaprilo e premi «Accetto», oppure usa «Componenti di Windows…»."; cambiato?(); return
        }
        togli(t)
        fai("Componenti per «\(nome)»", a, fermabile: true, { x, passo in
            let lista = daInstallare(c.map(\.id), catalogo: Componenti.catalogo(), installati: m.componentiInstallati())
            for (i, k) in lista.enumerated() { try m.installaComponente(k, avanzamento: { passo(lista.count > 1 ? "(\(i + 1) di \(lista.count)) \($0)" : $0) }, fermati: { x.fermata }) }
            diario("installato da solo \(lista.map(\.id).joined(separator: ",")) per \(nome)")
            self.principale { x.testo = "Fatto: \(elencoNomi(lista.isEmpty ? c : lista)) di Microsoft è installato. Riapro «\(nome)»…" }
        }, poi: { x in if x.stato == .finita { self.togli(x); riapri() } })
    }

    // MARK: programmi installati
    func avvia(_ p: Programma) {
        // si usa lo stesso avviatore di Applicazioni, così c'è una strada sola
        if let a = Raccolta.presenti()[p.id] { NSWorkspace.shared.openApplication(at: a, configuration: NSWorkspace.OpenConfiguration()) { _, e in if let e { diario("avviatore: \(e.localizedDescription)") } }; return }
        fai("Icona di \(p.nome)", p.ambiente, { _, passo in
            passo("Rifaccio l'icona di «\(p.nome)»…"); try self.raccolte[p.ambiente]!.creaAvviatori([p], registro: nuovoRegistro("Icona di \(p.nome)"))
        }, poi: { t in if t.stato == .finita { self.togli(t); if let a = Raccolta.presenti()[p.id] { NSWorkspace.shared.openApplication(at: a, configuration: NSWorkspace.OpenConfiguration()) } } })
    }
    func rimuovi(_ p: Programma) {
        let m = motori[p.ambiente]!, racc = raccolte[p.ambiente]!
        fai("Rimozione di \(p.nome)", p.ambiente, { t, passo in
            try m.prepara(crea: false, passo: passo); passo("Apro il disinstallatore di «\(p.nome)»: segui la sua finestra.")
            let r = nuovoRegistro("Rimozione di \(p.nome)"); m.copiaRegistro()
            let f = fm.temporaryDirectory.appendingPathComponent("comando-\(t.id).txt"); try p.disinstalla.write(to: f, atomically: true, encoding: .utf8); defer { try? fm.removeItem(at: f) }
            let c = try m.avvia([Motore.strumento.path, "esegui", percorsoWindows(f.path) ?? f.path], segno: t.id, registro: r)
            let resti = Resti(); var vuoti = 0
            while vuoti < 3 {
                sleep(1); let vivi = alLavoro(segno: t.id); vuoti = c.isRunning || !vivi.isEmpty ? 0 : vuoti + 1
                if resti.fermi(vivi, occupati: c.isRunning || !finestre(di: vivi).isEmpty) { break }
            }
            var tolti: [Programma] = []
            try self.codaElenchi[p.ambiente]!.sync { tolti = try racc.aggiorna(registro: r).tolti }
            let via = tolti.contains { $0.id == p.id }; diario("rimozione di \(p.nome): \(via ? "tolto" : "ancora presente")")
            self.principale { t.testo = via ? "«\(p.nome)» è stato rimosso." : "«\(p.nome)» è ancora installato: la rimozione è stata annullata o non è finita." }
        })
    }
    func togliIcona(_ p: Programma) { try? raccolte[p.ambiente]!.dimentica(p); cambiato?() }

    func aggiungi(_ f: URL, nome: String, in a: Ambiente) {
        fai(nome, a, { _, passo in try self.motori[a]!.prepara(crea: false, passo: passo); passo("Preparo l'icona di «\(nome)»…"); _ = try self.raccolte[a]!.aggiungi(f, nome: nome, registro: nuovoRegistro(nome)) }, poi: { t in if t.stato == .finita { t.testo = "«\(nome)» è pronto." } })
    }
    func ripara(_ a: Ambiente) {
        let m = motori[a]!
        fai("Riparazione di «\(a.nome)»", a, { t, passo in
            do { try m.ripara(passo: passo) } catch var g as Guaio { g.perso = m.esiste; g.riparabile = true; throw g }   // riprovare, o ricominciare
            if a == .programmi { m.sistemaOffice() }
            passo("Rifaccio le icone dei programmi"); let r = nuovoRegistro("Icone di \(a.nome)")
            try self.codaElenchi[a]!.sync { _ = try self.raccolte[a]!.aggiorna(registro: r) }
            self.principale { t.testo = "«\(a.nome)» è a posto. Programmi e documenti sono rimasti." }
        })
    }
    func chiudi(_ a: Ambiente, forza: Bool, poi: @escaping (Bool) -> Void) {
        let m = motori[a]!; var bene = false
        fai("Chiusura dei programmi di «\(a.nome)»", a, { t, passo in
            passo(forza ? "Chiudo tutto…" : "Chiedo ai programmi di chiudersi: se uno domanda di salvare, rispondi nella sua finestra."); bene = m.chiudi(forza: forza)
            diario("chiusura di \(a.rawValue): \(bene ? "tutto chiuso" : "qualcosa resta aperto")"); self.principale { t.testo = bene ? "I programmi di «\(a.nome)» sono chiusi." : "Qualche programma di «\(a.nome)» è ancora aperto." }
        }, poi: { _ in poi(bene) })
    }
    /// Mette da parte un ambiente che non si ripara: niente si cancella.
    func ricomincia(_ a: Ambiente) {
        fai("Nuovo inizio per «\(a.nome)»", a, { t, passo in
            let m = self.motori[a]!
            guard let s = Serratura(a, esclusiva: true, aspetta: 60) else { throw Guaio(titolo: "«\(a.nome)» è occupato", consiglio: "Aspetta che finisca l'altra operazione e riprova.") }
            m.server("-k"); m.server("-w"); try fm.createDirectory(at: Posti.daParte, withIntermediateDirectories: true)
            let d = DateFormatter(); d.locale = Locale(identifier: "en_US_POSIX"); d.dateFormat = "yyyy-MM-dd HH.mm.ss"
            let icone = self.raccolte[a]!.programmi()
            try withExtendedLifetime(s) { try fm.moveItem(at: m.prefisso, to: Posti.daParte.appendingPathComponent("\(a.nome) \(d.string(from: Date()))")) }
            s.lascia(); diario("messo da parte \(a.rawValue)"); let ci = Raccolta.presenti(); for p in icone { if let x = ci[p.id] { try? fm.removeItem(at: x) } }
            try m.prepara(crea: true, passo: passo); self.principale { t.testo = "«\(a.nome)» è nuovo. Quello di prima è in «Messi da parte»." }
        })
    }
}
