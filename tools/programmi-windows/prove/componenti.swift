// Prove del riconoscimento dei componenti di Microsoft: si compila insieme ad app/Riconosci.swift, anche su Linux.
// Solo nomi e messaggi di Wine scritti qui: nessun file di Microsoft.
import Foundation
var male = 0
func ok(_ n: String, _ b: Bool, _ d: Any = "") { print(b ? "ok   \(n)" : "NO   \(n) \(d)"); if !b { male += 1 } }
@main struct Prove { static func main() throws {
    // un catalogo con la stessa forma di componenti/catalogo.json, e uno finto come quello delle prove sul Mac
    let catalogo = leggiCatalogo(Data("""
    {"versione": 1, "componenti": [
     {"id": "vcrun2022", "nome": {"it": "Visual C++ 2015-2022", "en": "Visual C++ 2015-2022"}, "descrizione": {"it": "Librerie di C++"}, "licenza": {"nome": "Condizioni di licenza", "url": "https://visualstudio.microsoft.com/license-terms/"}, "gruppi": ["essenziali"], "dimensione_mb": 25},
     {"id": "vcrun2010", "nome": "Visual C++ 2010", "licenza": "https://example.invalid/vc2010", "gruppi": ["essenziali"]},
     {"id": "dotnet48", "nome": ".NET Framework 4.8", "gruppi": [".NET"], "dipendenze": ["vcrun2022"], "file": [{"dimensione": 1000}, {"dimensione": 24}]},
     {"id": "d3dx9", "nome": "DirectX 9 (d3dx9)", "gruppi": ["essenziali"]},
     {"id": "xaudio", "nome": "DirectX (XAudio)"},
     {"id": "vb6", "nome": "Visual Basic 6", "dipendenze": ["mancante"]},
     {"nome": "senza id"}
    ]}
    """.utf8)) ?? []
    ok("catalogo letto", catalogo.count == 6, catalogo.count); let vc = catalogo.first!
    ok("nome e descrizione in italiano", vc.nome == "Visual C++ 2015-2022" && vc.descrizione == "Librerie di C++")
    ok("licenza con link", vc.licenza == "Condizioni di licenza" && vc.link.hasPrefix("https://visualstudio.microsoft.com/") && catalogo[1].link == "https://example.invalid/vc2010")
    ok("dimensioni", vc.dimensione == 25 * 1_048_576 && catalogo[2].dimensione == 1024 && dimensioneLeggibile(vc.dimensione) == "25 MB", catalogo.map(\.dimensione))
    ok("gruppi", catalogo.filter(\.essenziale).map(\.id) == ["vcrun2022", "vcrun2010", "d3dx9"] && catalogo.filter(\.dotnet).map(\.id) == ["dotnet48"])
    ok("catalogo come elenco semplice", leggiCatalogo(Data(#"[{"id":"a","nome":"A"}]"#.utf8))?.first?.nome == "A"); ok("catalogo rovinato", leggiCatalogo(Data("{x".utf8)) == nil)

    // i messaggi veri di Wine
    let registro = """
    0024:err:module:import_dll Library MSVCP140.dll (which is needed by L"C:\\\\Program Files\\\\Prova\\\\prova.exe") not found
    0024:err:module:import_dll Library VCRUNTIME140_1.dll (which is needed by L"C:\\\\Program Files\\\\Prova\\\\prova.exe") not found
    0024:err:module:loader_init Importing dlls for L"C:\\\\Program Files\\\\Prova\\\\prova.exe" failed, status c0000135
    0030:err:module:import_dll Library d3dx9_43.dll (which is needed by L"C:\\\\Giochi\\\\gioco.exe") not found
    wine: Call from 00006FFFFFC3D9C9 to unimplemented function XAudio2_7.dll.XAudio2Create, aborting
    0040:err:module:import_dll Library MSVBVM60.DLL (which is needed by L"C:\\\\vecchio.exe") not found
    0050:err:module:import_dll Library hmlfinta.dll (which is needed by L"Z:\\\\prova\\\\manca.exe") not found
    0060:err:mscoree:CLRRuntimeInfo_GetRuntimeHost Wine Mono is not installed
    """
    let d = dllMancanti(registro)
    ok("DLL mancanti trovate, in ordine", d == ["msvcp140.dll", "vcruntime140_1.dll", "d3dx9_43.dll", "xaudio2_7.dll", "msvbvm60.dll", "hmlfinta.dll", "mscoree.dll"], d)
    ok("niente se non manca niente", dllMancanti("0024:fixme:ver:GetCurrentPackageId stub\n0024:err:ole:CoGetClassObject class not registered\n").isEmpty)
    let c = componentiPer(dll: d, catalogo: catalogo)
    ok("tabella DLL → componente", c.map(\.componente.id) == ["vcrun2022", "d3dx9", "xaudio", "vb6", "dotnet48"], c.map { "\($0.dll)→\($0.componente.id)" })
    ok("una DLL che nessuno porta resta fuori", !c.contains { $0.dll == "hmlfinta.dll" })
    ok("vale il primo id che il catalogo ha", componentiPer(dll: ["msvcp140.dll"], catalogo: [Componente(id: "vcrun2015", nome: "VC 2015")]).first?.componente.id == "vcrun2015")
    ok("le DLL dichiarate nel catalogo vincono", componentiPer(dll: ["hmlfinta.dll", "msvcp140.dll"], catalogo: [Componente(id: "finto-vc", nome: "Finto", dll: ["hmlfinta.dll", "msvcp140.dll"])]).map(\.componente.id) == ["finto-vc"])
    ok("versioni vecchie di Visual C++", componentiPer(dll: ["msvcr100.dll", "mfc140u.dll"], catalogo: catalogo).map(\.componente.id) == ["vcrun2010", "vcrun2022"])
    ok("niente se il catalogo non c'è", componentiPer(dll: d, catalogo: []).isEmpty)

    // ordine e dipendenze
    ok("prima le dipendenze", daInstallare(["dotnet48"], catalogo: catalogo, installati: []).map(\.id) == ["vcrun2022", "dotnet48"])
    ok("quelli installati si saltano", daInstallare(["dotnet48", "d3dx9"], catalogo: catalogo, installati: ["vcrun2022"]).map(\.id) == ["dotnet48", "d3dx9"])
    ok("dipendenza che non c'è e doppioni", daInstallare(["vb6", "vb6"], catalogo: catalogo, installati: []).map(\.id) == ["vb6"])
    ok("installati, forme diverse", leggiInstallati(Data(#"["a","b"]"#.utf8)) == ["a", "b"] && leggiInstallati(Data(#"[{"id":"a"},{"id":"b","installato":false}]"#.utf8)) == ["a"]
        && leggiInstallati(Data(#"{"installati":[{"id":"c"}]}"#.utf8)) == ["c"] && leggiInstallati(Data(#"{"x":true,"y":false,"z":{"versione":"1"}}"#.utf8)) == ["x", "z"] && leggiInstallati(Data("".utf8)).isEmpty)

    // le parole per l'utente
    ok("la domanda", domandaComponenti(programma: "Prova", [vc]) == "A «Prova» serve Visual C++ 2015-2022 di Microsoft. Vuoi scaricarlo da Microsoft?", domandaComponenti(programma: "Prova", [vc]))
    ok("la domanda con due", domandaComponenti(programma: "P", [catalogo[3], catalogo[4]]).contains("servono DirectX 9 (d3dx9) e DirectX (XAudio) di Microsoft"))
    ok("errori chiari", spiegaComponente(2, "X").contains("non ho scaricato niente") && spiegaComponente(3, "X").contains("connessione") && spiegaComponente(4, "X").contains("non l'ho installato") && spiegaComponente(5, "X").contains("registro"))
    ok("avanzamento in italiano", rigaAvanzamento("SCARICO vcrun2022 vc_redist.x64.exe 25635768") == "scarico da Microsoft vc_redist.x64.exe (24 MB)" && rigaAvanzamento("INSTALLO vcrun2022 esegui 2/3") == "installo (passo 2 di 3)" && rigaAvanzamento("PIANO a b") == nil && rigaAvanzamento("ERRORE 3 x non raggiungibile") == "non raggiungibile", rigaAvanzamento("SCARICO vcrun2022 vc_redist.x64.exe 25635768") ?? "")
    print(male == 0 ? "COMPONENTI: tutte riuscite" : "COMPONENTI: \(male) non riuscite"); exit(male == 0 ? 0 : 1)
} }
