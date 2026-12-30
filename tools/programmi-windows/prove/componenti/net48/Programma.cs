// .NET Framework 4.8 vero, non Wine Mono: senza il componente Wine fa girare lo stesso il programma con Mono,
// quindi si controlla chi lo sta eseguendo. Prima: NO (Mono). Dopo: ok.
using System;
using System.Windows.Forms;
using Microsoft.Win32;

static class Programma
{
    static int errori;

    static void Esito(bool bene, string cosa)
    {
        Console.WriteLine((bene ? "ok " : "NO ") + cosa);
        if (!bene) errori++;
    }

    [STAThread]
    static int Main()
    {
        bool mono = Type.GetType("Mono.Runtime") != null;
        Esito(!mono, mono ? "gira con Wine Mono, non con .NET Framework" : "non gira con Mono");
        Esito(Environment.Version.Major == 4, "versione del CLR " + Environment.Version);
        int rilascio = 0;
        using (var k = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full"))
            if (k != null && k.GetValue("Release") is int r) rilascio = r;
        Esito(rilascio >= 528040, "Release nel registro " + rilascio + " (4.8 vuol dire almeno 528040)");
        string dove = typeof(object).Assembly.Location;
        Console.WriteLine("   mscorlib da " + dove);
        Esito(dove.IndexOf(@"Microsoft.NET\Framework", StringComparison.OrdinalIgnoreCase) >= 0, "mscorlib e' quello di .NET Framework");
        try
        {
            using (var f = new Form { Text = "Prova .NET 4.8", ShowInTaskbar = false })
            {
                f.Controls.Add(new Button { Text = "ok" });
                // CreateControl() non crea l'handle di una finestra non visibile (anche su Windows): lo crea chiedere Handle
                IntPtr h = f.Handle;
                Esito(f.IsHandleCreated && h != IntPtr.Zero, "una finestra Windows Forms si crea (handle " + h + ")");
            }
        }
        catch (Exception e) { Esito(false, "Windows Forms: " + e.GetType().Name + ": " + e.Message); }
        Console.WriteLine("== net48: " + (errori == 0 ? "ok" : "NO") + " (" + errori + " errori)");
        return errori == 0 ? 0 : 1;
    }
}
