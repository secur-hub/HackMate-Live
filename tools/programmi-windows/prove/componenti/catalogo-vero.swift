// Il catalogo vero (componenti/catalogo.json) letto come lo legge l'app: si compila con app/Riconosci.swift, anche su Linux.
//   catalogo-vero CATALOGO.json    Solo nomi e messaggi: nessun file di Microsoft.
import Foundation
var male = 0
func ok(_ n: String, _ b: Bool) { print(b ? "ok   \(n)" : "NO   \(n)"); if !b { male += 1 } }
@main struct CatalogoVero { static func main() throws {
    let dati = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1]))
    let c = leggiCatalogo(dati) ?? []
    ok("l'app legge il catalogo vero: \(c.count) componenti", c.count >= 10)
    let attesi: [(String, String)] = [("msvbvm60.dll", "vb6run"), ("msvcp140.dll", "vcrun2022"), ("msvcr120.dll", "vcrun2013"),
        ("msvcr100.dll", "vcrun2010"), ("d3dx9_43.dll", "d3dx9"), ("d3dcompiler_47.dll", "d3dcompiler_47"), ("msxml6.dll", "msxml6"), ("mscoree.dll", "dotnet48")]
    for (d, id) in attesi {
        let r = componentiPer(dll: [d], catalogo: c).first?.componente.id ?? "nessuno"
        ok("\(d) porta a \(id) (trovato: \(r))", r == id)
    }
    let wine = "err:module:import_dll Library msvbvm60.dll (which is needed by L\"Z:\\\\Users\\\\x\\\\Desktop\\\\chiede.exe\") not found"
    ok("il messaggio di Wine per chiede.exe porta a vb6run", componentiPer(dll: dllMancanti(wine), catalogo: c).map(\.componente.id) == ["vb6run"])
    ok("gli essenziali hanno il gruppo", c.first { $0.id == "vcrun2022" }?.essenziale == true)
    print(male == 0 ? "CATALOGO VERO: tutto bene" : "CATALOGO VERO: \(male) non riuscite"); exit(male == 0 ? 0 : 1)
} }
