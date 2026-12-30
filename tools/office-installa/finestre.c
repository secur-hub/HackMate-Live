/* Le finestre di Windows che si vedono: programma, tipo, titolo e misure. Di quelle dentro, le prime 25 (finestre.exe tutte: 90).
   finestre.exe scosta: porta le finestre di dialogo di Office sul bordo destro, senza rispondere e senza chiuderle. */
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>
static void nome( DWORD pid, WCHAR *b, DWORD n )
{
    HANDLE p = OpenProcess( PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid ); WCHAR t[MAX_PATH], *s; DWORD l = MAX_PATH;
    lstrcpynW( b, L"?", n ); if (!p) return;
    if (QueryFullProcessImageNameW( p, 0, t, &l )) { s = wcsrchr( t, '\\' ); lstrcpynW( b, s ? s + 1 : t, n ); }
    CloseHandle( p );
}
static void stampa( const char *prima, HWND h, const WCHAR *programma )
{
    WCHAR c[80] = L"", t[300] = L"", w[700]; char u[2100]; RECT r = {0}; DWORD_PTR n; WCHAR *q;
    GetClassNameW( h, c, 80 ); SendMessageTimeoutW( h, WM_GETTEXT, 300, (LPARAM)t, SMTO_ABORTIFHUNG, 500, &n ); GetWindowRect( h, &r );
    _snwprintf( w, 699, L"%ls [%ls] '%ls' %dx%d @%d,%d", programma, c, t, (int)(r.right - r.left), (int)(r.bottom - r.top), (int)r.left, (int)r.top ); w[699] = 0;
    for (q = w; *q; q++) if (*q == '\n' || *q == '\r') *q = ' ';
    WideCharToMultiByte( CP_UTF8, 0, w, -1, u, sizeof(u), 0, 0 ); printf( "%s%s\n", prima, u );
}
static int limite = 25;
static BOOL CALLBACK figlia( HWND h, LPARAM l )
{
    if (IsWindowVisible( h ) && ++*(int *)l <= limite) stampa( "     ", h, L"" );
    return TRUE;
}
static BOOL CALLBACK una( HWND h, LPARAM l )
{
    WCHAR e[80]; RECT r = {0}; DWORD pid; int k = 0;
    if (!IsWindowVisible( h )) return TRUE;
    GetWindowThreadProcessId( h, &pid ); nome( pid, e, 80 ); GetWindowRect( h, &r );
    if (!lstrcmpiW( e, L"explorer.exe" ) || r.right - r.left < 2) return TRUE;
    stampa( "  ", h, e ); ++*(int *)l; EnumChildWindows( h, figlia, (LPARAM)&k );
    return TRUE;
}
static BOOL CALLBACK scosta( HWND h, LPARAM l )
{
    WCHAR c[80] = L"";
    GetClassNameW( h, c, 80 );
    if (IsWindowVisible( h ) && !lstrcmpW( c, L"NUIDialog" ))
    {
        SetWindowPos( h, 0, GetSystemMetrics( SM_CXSCREEN ) - 60, 60, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS );
        ++*(int *)l;
    }
    return TRUE;
}
int main( int c, char **v )
{
    int n = 0;
    if (c > 1 && !strcmp( v[1], "tutte" )) limite = 90;
    else if (c > 1) { EnumWindows( scosta, (LPARAM)&n ); printf( "scostate: %d\n", n ); return 0; }
    EnumWindows( una, (LPARAM)&n ); printf( "finestre di Windows: %d, schermo %d\n", n, GetSystemMetrics( SM_CXSCREEN ) );
    return 0;
}
