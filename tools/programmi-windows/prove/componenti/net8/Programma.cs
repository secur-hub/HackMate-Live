// .NET 8 desktop: il runtime c'è, è almeno l'8 e porta Windows Forms. Prima: NO (manca dotnet.exe). Dopo: ok.
using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;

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
        Esito(Environment.Version.Major >= 8, RuntimeInformation.FrameworkDescription + " " + RuntimeInformation.ProcessArchitecture);
        string dove = typeof(Form).Assembly.Location;
        Console.WriteLine("   Windows Forms da " + dove);
        Esito(dove.Contains("Microsoft.WindowsDesktop.App", StringComparison.OrdinalIgnoreCase), "Windows Forms viene dal Desktop Runtime");
        try
        {
            Application.EnableVisualStyles();
            using var f = new Form { Text = "Prova .NET 8", ShowInTaskbar = false };
            f.Controls.Add(new Button { Text = "ok" });
            // CreateControl() non crea l'handle di una finestra non visibile (anche su Windows): lo crea chiedere Handle
            IntPtr h = f.Handle;
            Esito(f.IsHandleCreated && h != IntPtr.Zero, "una finestra Windows Forms si crea (handle " + h + ")");
        }
        catch (Exception e) { Esito(false, "Windows Forms: " + e.GetType().Name + ": " + e.Message); }
        Console.WriteLine("== net8: " + (errori == 0 ? "ok" : "NO") + " (" + errori + " errori)");
        return errori == 0 ? 0 : 1;
    }
}
