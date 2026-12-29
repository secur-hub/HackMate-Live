/* Una finestra si apre davvero? E se no, che cosa manca.
 *   prova-avvio.exe NOME              apre una finestra, dice con quale driver e dopo quanto; esce con 0 se il driver c'è
 *   prova-avvio.exe servizio          è un servizio automatico: appena parte apre una finestra sulla scrivania dell'utente
 *   prova-avvio.exe metti             registra il servizio (automatico) e non lo avvia */
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

static SERVICE_STATUS_HANDLE stato;
static HANDLE fine;

static void WINAPI comando( DWORD c )
{
    SERVICE_STATUS s = { SERVICE_WIN32_OWN_PROCESS, c == SERVICE_CONTROL_STOP ? SERVICE_STOPPED : SERVICE_RUNNING, SERVICE_ACCEPT_STOP };
    SetServiceStatus( stato, &s );
    if (c == SERVICE_CONTROL_STOP) SetEvent( fine );
}

static void WINAPI servizio( DWORD n, WCHAR **v )
{
    SERVICE_STATUS s = { SERVICE_WIN32_OWN_PROCESS, SERVICE_RUNNING, SERVICE_ACCEPT_STOP };
    STARTUPINFOW si = { sizeof(si) };
    PROCESS_INFORMATION pi;
    WCHAR io[MAX_PATH], riga[MAX_PATH + 40], scrivania[] = L"WinSta0\\Default";

    fine = CreateEventW( NULL, TRUE, FALSE, NULL );
    stato = RegisterServiceCtrlHandlerW( L"HmlAvvio", comando );
    SetServiceStatus( stato, &s );
    GetModuleFileNameW( NULL, io, MAX_PATH );
    _snwprintf( riga, ARRAYSIZE(riga), L"\"%ls\" dal-servizio", io );
    si.lpDesktop = scrivania;
    if (CreateProcessW( NULL, riga, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi )) { CloseHandle( pi.hThread ); CloseHandle( pi.hProcess ); }
    WaitForSingleObject( fine, INFINITE );
}

static int metti(void)
{
    WCHAR io[MAX_PATH], riga[MAX_PATH + 20];
    SC_HANDLE m = OpenSCManagerW( NULL, NULL, SC_MANAGER_ALL_ACCESS ), s;
    DWORD e = 0;

    GetModuleFileNameW( NULL, io, MAX_PATH );
    _snwprintf( riga, ARRAYSIZE(riga), L"\"%ls\" servizio", io );
    s = CreateServiceW( m, L"HmlAvvio", L"HmlAvvio", SERVICE_ALL_ACCESS, SERVICE_WIN32_OWN_PROCESS, SERVICE_AUTO_START, SERVICE_ERROR_NORMAL, riga, NULL, NULL, NULL, NULL, NULL );
    if (!s) e = GetLastError();
    printf( "servizio: %s %lu\n", s || e == ERROR_SERVICE_EXISTS ? "messo" : "NO", e );
    return !s && e != ERROR_SERVICE_EXISTS;
}

int main( int c, char **v )
{
    static const SERVICE_TABLE_ENTRYW tabella[] = { { (WCHAR *)L"HmlAvvio", servizio }, { NULL, NULL } };
    const char *nome = c > 1 ? v[1] : "prova";
    WNDCLASSA k = { .lpfnWndProc = DefWindowProcA, .hInstance = GetModuleHandleA( NULL ), .lpszClassName = "hml-avvio" };
    char chiave[160], guid[60] = "", driver[40] = "", errore[90] = "";
    DWORD t = GetTickCount(), t1, pid = 0, n;
    HWND w, d;
    HANDLE atomo;
    HKEY h;
    LONG r;

    if (!strcmp( nome, "servizio" )) return !StartServiceCtrlDispatcherW( tabella );
    if (!strcmp( nome, "metti" )) return metti();
    RegisterClassA( &k );
    w = CreateWindowExA( 0, "hml-avvio", nome, WS_OVERLAPPEDWINDOW | WS_VISIBLE, 60, 60, 300, 200, NULL, NULL, k.hInstance, NULL );
    t1 = GetTickCount() - t;
    d = GetDesktopWindow();
    GetWindowThreadProcessId( d, &pid );
    atomo = GetPropA( d, "__wine_display_device_guid" );
    if (atomo) GlobalGetAtomNameA( (ATOM)(ULONG_PTR)atomo, guid, sizeof(guid) );
    snprintf( chiave, sizeof(chiave), "System\\CurrentControlSet\\Control\\Video\\{%s}\\0000", guid );
    if (!(r = RegOpenKeyExA( HKEY_LOCAL_MACHINE, chiave, 0, KEY_READ, &h )))
    {
        n = sizeof(driver); RegQueryValueExA( h, "GraphicsDriver", NULL, NULL, (BYTE *)driver, &n );
        n = sizeof(errore); RegQueryValueExA( h, "DriverError", NULL, NULL, (BYTE *)errore, &n );
        RegCloseKey( h );
    }
    printf( "%s %s %d bit: finestra %s dopo %lu ms, winemac %s, padrone della scrivania %lu, identificativo %s, chiave %s, driver [%s], errore [%s], schermo %dx%d\n",
            w && GetModuleHandleA( "winemac.drv" ) ? "ok" : "NO", nome, (int)sizeof(void *) * 8, w ? "aperta" : "no", t1, GetModuleHandleA( "winemac.drv" ) ? "caricato" : "NO",
            pid, guid[0] ? "presente" : "MANCA", r ? "MANCA" : "presente", driver, errore, GetSystemMetrics( SM_CXSCREEN ), GetSystemMetrics( SM_CYSCREEN ) );
    fflush( stdout );
    if (!strcmp( nome, "dal-servizio" )) Sleep( 20000 );
    return !(w && GetModuleHandleA( "winemac.drv" ));
}
