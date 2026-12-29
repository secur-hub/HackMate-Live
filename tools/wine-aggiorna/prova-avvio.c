/* Una finestra si apre davvero? E se no, che cosa manca.
 *   prova-avvio.exe NOME              apre una finestra, dice con quale driver e dopo quanto; esce con 0 se il driver c'è
 *   prova-avvio.exe servizio          è un servizio automatico esigente, come quello di installazione di Office: prima di dirsi pronto apre una
 *                                     finestra sulla scrivania dell'utente e registra una classe COM, che vuole RpcSs
 *   prova-avvio.exe proprio           è un servizio automatico che, prima di ogni altra cosa, crea una finestra PROPRIA: classe sua, nel filo di
 *                                     ServiceMain, con padre HWND_MESSAGE. Se la crea sulla scrivania dell'utente nessun programma apre più finestre
 *   prova-avvio.exe metti-proprio     registra quello invece dell'altro
 *   prova-avvio.exe metti             registra il servizio (automatico) e non lo avvia */
#define COBJMACROS
#include <windows.h>
#include <objbase.h>
#include <stdio.h>
#include <wchar.h>

static SERVICE_STATUS_HANDLE stato;
static HANDLE fine;

/* una fabbrica che non fabbrica niente: basta per registrarsi */
static HRESULT STDMETHODCALLTYPE fab_chiedi( IClassFactory *i, REFIID id, void **o )
{
    if (IsEqualGUID( id, &IID_IUnknown ) || IsEqualGUID( id, &IID_IClassFactory )) { *o = i; return S_OK; }
    *o = NULL; return E_NOINTERFACE;
}
static ULONG STDMETHODCALLTYPE fab_conta( IClassFactory *i ) { return 2; }
static HRESULT STDMETHODCALLTYPE fab_crea( IClassFactory *i, IUnknown *u, REFIID id, void **o ) { *o = NULL; return E_NOTIMPL; }
static HRESULT STDMETHODCALLTYPE fab_blocca( IClassFactory *i, BOOL b ) { return S_OK; }
static IClassFactoryVtbl fab_v = { fab_chiedi, fab_conta, fab_conta, fab_crea, fab_blocca };
static IClassFactory fabbrica = { &fab_v };

static void WINAPI comando( DWORD c )
{
    SERVICE_STATUS s = { SERVICE_WIN32_OWN_PROCESS, c == SERVICE_CONTROL_STOP ? SERVICE_STOPPED : SERVICE_RUNNING, SERVICE_ACCEPT_STOP };
    SetServiceStatus( stato, &s );
    if (c == SERVICE_CONTROL_STOP) SetEvent( fine );
}

static BOOL solo_proprio;

static LRESULT CALLBACK procedura( HWND w, UINT m, WPARAM a, LPARAM b ) { return DefWindowProcW( w, m, a, b ); }

static void finestra_propria(void)
{
    WNDCLASSW k = { .lpfnWndProc = procedura, .hInstance = GetModuleHandleW( NULL ), .lpszClassName = L"HmlFinestraPropria" };
    WCHAR stazione[100] = L"?", scrivania[100] = L"?";
    DWORD n, t = GetTickCount();
    HWND w;
    FILE *f;

    RegisterClassW( &k );
    w = CreateWindowExW( 0, k.lpszClassName, L"propria", 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, k.hInstance, NULL );
    GetUserObjectInformationW( GetProcessWindowStation(), UOI_NAME, stazione, sizeof(stazione), &n );
    GetUserObjectInformationW( GetThreadDesktop( GetCurrentThreadId() ), UOI_NAME, scrivania, sizeof(scrivania), &n );
    if ((f = fopen( "C:\\hml-proprio.txt", "a" )))
    {
        fprintf( f, "%s proprio: finestra %s dopo %lu ms, stazione %ls, scrivania %ls\n", w ? "ok" : "NO", w ? "creata" : "no", GetTickCount() - t, stazione, scrivania );
        fclose( f );
    }
}

static void WINAPI servizio( DWORD n, WCHAR **v )
{
    SERVICE_STATUS s = { SERVICE_WIN32_OWN_PROCESS, SERVICE_START_PENDING, 0, 0, 0, 1, 30000 };
    static const GUID classe = { 0x6f0d1c52, 0x3a7e, 0x4c1b, { 0x9d, 0x55, 0x21, 0x7e, 0x0b, 0x64, 0xa3, 0x10 } };
    DWORD t = GetTickCount(), t1, k;
    HRESULT h;
    FILE *f;
    STARTUPINFOW si = { sizeof(si) };
    PROCESS_INFORMATION pi;
    WCHAR io[MAX_PATH], riga[MAX_PATH + 40], scrivania[] = L"WinSta0\\Default";

    fine = CreateEventW( NULL, TRUE, FALSE, NULL );
    stato = RegisterServiceCtrlHandlerW( L"HmlAvvio", comando );
    SetServiceStatus( stato, &s );
    if (solo_proprio)
    {
        finestra_propria();
        s.dwCurrentState = SERVICE_RUNNING; s.dwControlsAccepted = SERVICE_ACCEPT_STOP; s.dwCheckPoint = s.dwWaitHint = 0;
        SetServiceStatus( stato, &s );
        WaitForSingleObject( fine, INFINITE );
        return;
    }
    GetModuleFileNameW( NULL, io, MAX_PATH );
    _snwprintf( riga, ARRAYSIZE(riga), L"\"%ls\" dal-servizio", io );
    si.lpDesktop = scrivania;
    if (CreateProcessW( NULL, riga, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi )) { CloseHandle( pi.hThread ); CloseHandle( pi.hProcess ); }
    CoInitializeEx( NULL, COINIT_MULTITHREADED );
    h = CoRegisterClassObject( &classe, (IUnknown *)&fabbrica, CLSCTX_LOCAL_SERVER, REGCLS_MULTIPLEUSE, &k );
    t1 = GetTickCount() - t;
    CreateWindowExA( 0, "STATIC", "servizio", 0, 0, 0, 10, 10, NULL, NULL, NULL, NULL );
    s.dwCurrentState = SERVICE_RUNNING; s.dwControlsAccepted = SERVICE_ACCEPT_STOP; s.dwCheckPoint = s.dwWaitHint = 0;
    SetServiceStatus( stato, &s );
    if ((f = fopen( "C:\\hml-com.txt", "a" ))) { fprintf( f, "%s servizio: classe COM registrata con %08lx dopo %lu ms, pronto dopo %lu ms\n", h ? "NO" : "ok", (unsigned long)h, t1, GetTickCount() - t ); fclose( f ); }
    WaitForSingleObject( fine, INFINITE );
}

static int metti( const WCHAR *modo )
{
    WCHAR io[MAX_PATH], riga[MAX_PATH + 20];
    SC_HANDLE m = OpenSCManagerW( NULL, NULL, SC_MANAGER_ALL_ACCESS ), s;
    DWORD e = 0;

    GetModuleFileNameW( NULL, io, MAX_PATH );
    _snwprintf( riga, ARRAYSIZE(riga), L"\"%ls\" %ls", io, modo );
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
    if (!strcmp( nome, "proprio" )) { solo_proprio = TRUE; return !StartServiceCtrlDispatcherW( tabella ); }
    if (!strcmp( nome, "metti-proprio" )) return metti( L"proprio" );
    if (!strcmp( nome, "metti" )) return metti( L"servizio" );
    if (!strcmp( nome, "dal-servizio" )) freopen( "C:\\hml-servizio.txt", "a", stdout );   /* nessuno legge quello che scrive un servizio */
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
