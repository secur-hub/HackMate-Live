// Prove dei difetti minori: attività pianificate, funzioni di licenza private, immagini rimpicciolite, piccole risposte.
//   prova-minori.exe scrivi NOME FILE [SECONDI]    lo lanciano le attività: lascia una riga in FILE
//   prova-minori.exe prima FILE    registra le attività e aspetta (circa due minuti e mezzo)
//   prova-minori.exe dopo FILE     nella sessione dopo: recupero e accesso (circa un minuto e mezzo)
//   prova-minori.exe rete FILE     da lanciare dove la rete non c'è (mezzo minuto)
//   prova-minori.exe costo 1|2     quanto costa chiedere se c'è la rete, in un processo nuovo
//   prova-minori.exe altre         il resto, pochi secondi
//   prova-minori.exe foto VOLTE    quanto ci mette una foto a rimpicciolirsi, passo per passo
#undef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#undef NTDDI_VERSION
#define NTDDI_VERSION 0x0A000000
#include <winsock2.h>
#include <windows.h>
#include <ws2ipdef.h>
#include <iphlpapi.h>
#include <initguid.h>
#include <objbase.h>
#include <taskschd.h>
#include <wincodec.h>
#include <xmllite.h>
#include <winhttp.h>
#include <shlwapi.h>
#include <stdio.h>
#include <string>
#include <vector>
#include <algorithm>
using std::wstring; using std::vector; using std::min; using std::max;

static int male, bene;
static void esito(const char *nome, bool ok, const char *f = "", ...) {
    char b[400]; va_list a; va_start(a, f); vsnprintf(b, sizeof b, f, a); va_end(a);
    printf("%s %-28s %s\n", ok ? "ok" : "NO", nome, b); fflush(stdout); ok ? ++bene : ++male;
}

// ---- quello che lanciano le attività
static int scrivi(int c, wchar_t **v) {
    wchar_t st[64] = L"?"; DWORD n; SYSTEMTIME t; char riga[300]; GetLocalTime(&t);
    GetUserObjectInformationW(GetProcessWindowStation(), UOI_NAME, st, sizeof st, &n);
    auto riga_di = [&](const char *fase) {
        int l = snprintf(riga, sizeof riga, "%ls %s %02d:%02d:%02d %ls %lx %d\n", v[2], fase, t.wHour, t.wMinute, t.wSecond, st,
                         GetPriorityClass(GetCurrentProcess()), GetConsoleWindow() != NULL);
        HANDLE h = CreateFileW(v[3], FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_ALWAYS, 0, NULL);
        WriteFile(h, riga, l, &n, NULL); CloseHandle(h);
    };
    riga_di("parte");
    if (c > 4) { Sleep(_wtoi(v[4]) * 1000); GetLocalTime(&t); riga_di("finisce"); }
    return 7;
}

struct Riga { std::string nome, fase, ora, stazione, priorita; int console; };
static vector<Riga> leggi(const wchar_t *file) {
    vector<Riga> r; FILE *f = _wfopen(file, L"rb"); if (!f) return r;
    char a[64], b[64], o[64], s[64], p[64]; int c;
    while (fscanf(f, "%63s %63s %63s %63s %63s %d", a, b, o, s, p, &c) == 6) r.push_back({a, b, o, s, p, c});
    fclose(f); return r;
}
static vector<Riga> di(const vector<Riga> &r, const char *nome, const char *fase = "parte") {
    vector<Riga> u; for (auto &x : r) if (x.nome == nome && x.fase == fase) u.push_back(x); return u;
}
static std::string ore(const vector<Riga> &r) { std::string s; for (auto &x : r) s += x.ora + " "; return s.empty() ? "mai" : s; }

static wstring tra(int secondi, bool utc = false) {     // un orario fra tanti secondi, come lo scrive Windows
    FILETIME f; SYSTEMTIME s; ULARGE_INTEGER u; GetSystemTimeAsFileTime(&f); u.LowPart = f.dwLowDateTime; u.HighPart = f.dwHighDateTime;
    u.QuadPart += secondi * 10000000LL; f.dwLowDateTime = u.LowPart; f.dwHighDateTime = u.HighPart;
    FileTimeToSystemTime(&f, &s); if (!utc) { SYSTEMTIME l; SystemTimeToTzSpecificLocalTime(NULL, &s, &l); s = l; }
    wchar_t b[64]; swprintf(b, 64, L"%04d-%02d-%02dT%02d:%02d:%02d%ls", s.wYear, s.wMonth, s.wDay, s.wHour, s.wMinute, s.wSecond, utc ? L"Z" : L"");
    return b;
}
static int secondi_da(const wstring &ora, const std::string &hms) {     // differenza in secondi, solo ore del giorno
    int h, m, s, h2, m2, s2; swscanf(ora.c_str() + 11, L"%d:%d:%d", &h, &m, &s); sscanf(hms.c_str(), "%d:%d:%d", &h2, &m2, &s2);
    int d = (h2 - h) * 3600 + (m2 - m) * 60 + s2 - s; return d < -43200 ? d + 86400 : d;
}

static ITaskFolder *radice; static wstring me, registro;
static wstring comando(const wchar_t *nome, const wchar_t *altro = L"") {
    return L"<Exec><Command>" + me + L"</Command><Arguments>scrivi " + nome + L" \"" + registro + L"\"" + altro + L"</Arguments></Exec>";
}
static HRESULT registra(const wchar_t *nome, const wstring &orari, const wstring &impostazioni = L"", const wchar_t *altro = L"",
                        const wchar_t *utente = L"", const wstring &secondo = L"", LONG come = TASK_CREATE_OR_UPDATE, IRegisteredTask **fatta = NULL) {
    wstring x = L"<?xml version=\"1.0\" encoding=\"UTF-16\"?>\n<Task version=\"1.2\" xmlns=\"http://schemas.microsoft.com/windows/2004/02/mit/task\">"
        L"<RegistrationInfo><Author>prova &amp; prova</Author></RegistrationInfo><Triggers>" + orari + L"</Triggers><Principals><Principal id=\"Author\">" + utente +
        L"</Principal></Principals><Settings><Enabled>true</Enabled><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>" + impostazioni +
        L"</Settings><Actions Context=\"Author\">" + comando(nome, altro) + secondo + L"</Actions></Task>";
    IRegisteredTask *t = NULL; VARIANT v; VariantInit(&v); BSTR p = SysAllocString((wstring(L"ProvaMinori\\") + nome).c_str()), s = SysAllocString(x.c_str());
    HRESULT hr = radice->RegisterTask(p, s, come, v, v, TASK_LOGON_INTERACTIVE_TOKEN, v, &t);
    if (hr != S_OK) printf("   %ls: %08lx\n", nome, hr);
    if (fatta) *fatta = t; else if (t) t->Release();
    SysFreeString(p); SysFreeString(s); return hr;
}
static IRegisteredTask *prendi(const wchar_t *nome) {
    IRegisteredTask *t = NULL; BSTR p = SysAllocString((wstring(L"\\ProvaMinori\\") + nome).c_str()); radice->GetTask(p, &t); SysFreeString(p); return t;
}
static bool collega() {
    ITaskService *s = NULL; VARIANT v; VariantInit(&v);
    if (FAILED(CoCreateInstance(CLSID_TaskScheduler, NULL, CLSCTX_INPROC_SERVER, IID_ITaskService, (void **)&s))) return false;
    if (FAILED(s->Connect(v, v, v, v))) return false;
    BSTR r = SysAllocString(L"\\"); bool ok = SUCCEEDED(s->GetFolder(r, &radice)); SysFreeString(r); return ok;
}
static wstring orario(const wstring &quando, const wchar_t *altro = L"") {
    return L"<TimeTrigger>" + wstring(altro) + L"<StartBoundary>" + quando + L"</StartBoundary><Enabled>true</Enabled></TimeTrigger>";
}
static DWORD servizio(SC_HANDLE *s) {
    SC_HANDLE m = OpenSCManagerW(NULL, NULL, 0); *s = OpenServiceW(m, L"Schedule", SERVICE_ALL_ACCESS);
    SERVICE_STATUS_PROCESS p = {}; DWORD n; QueryServiceStatusEx(*s, SC_STATUS_PROCESS_INFO, (BYTE *)&p, sizeof p, &n); return p.dwProcessId;
}
static double processore(DWORD pid) {      // millisecondi usati finora
    HANDLE h = OpenProcess(PROCESS_QUERY_INFORMATION, FALSE, pid); FILETIME a, b, k, u; double r = -1;
    if (GetProcessTimes(h, &a, &b, &k, &u)) r = (((ULONGLONG)k.dwHighDateTime << 32 | k.dwLowDateTime) + ((ULONGLONG)u.dwHighDateTime << 32 | u.dwLowDateTime)) / 1e4;
    CloseHandle(h); return r;
}

static const wchar_t *giorni[] = {L"Sunday", L"Monday", L"Tuesday", L"Wednesday", L"Thursday", L"Friday", L"Saturday"};
static const wchar_t *mesi[] = {L"January", L"February", L"March", L"April", L"May", L"June", L"July", L"August", L"September", L"October", L"November", L"December"};
struct Lungo { LONG *p; operator LONG *() const { return p; } operator short *() const { return (short *)p; } };     // mingw lo dichiara corto, ma scrive un LONG
static wstring mensile(const wstring &da, const wstring &giorno, int mese) {
    return L"<CalendarTrigger><StartBoundary>" + da + L"</StartBoundary><ScheduleByMonth><DaysOfMonth><Day>" + giorno + L"</Day></DaysOfMonth><Months><" + mesi[mese] + L" /></Months></ScheduleByMonth></CalendarTrigger>";
}
static wstring mensile_settimana(const wstring &da, const wstring &settimana, int giorno) {
    return L"<CalendarTrigger><StartBoundary>" + da + L"</StartBoundary><ScheduleByMonthDayOfWeek><Weeks><Week>" + settimana + L"</Week></Weeks><DaysOfWeek><" + giorni[giorno] + L" /></DaysOfWeek></ScheduleByMonthDayOfWeek></CalendarTrigger>";
}
static int prima() {
    DeleteFileW(registro.c_str());
    ULONGLONG t0 = GetTickCount64(); wstring base = tra(0);
    // La stessa ora di ieri o di una settimana fa: conta il giorno, non la data d'inizio.
    wstring q20 = tra(20), ieri = tra(20 - 86400), sette = tra(20 - 7 * 86400);
    SYSTEMTIME l; GetLocalTime(&l); int oggi = l.wDayOfWeek; if (q20.substr(8, 2) != base.substr(8, 2)) oggi = (oggi + 1) % 7;
    registra(L"orario", orario(q20)); registra(L"orario-utc", orario(tra(20, true)));
    registra(L"giorno", L"<CalendarTrigger><StartBoundary>" + ieri + L"</StartBoundary><ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>");
    registra(L"giorno-no", L"<CalendarTrigger><StartBoundary>" + ieri + L"</StartBoundary><ScheduleByDay><DaysInterval>2</DaysInterval></ScheduleByDay></CalendarTrigger>");
    registra(L"settimana", L"<CalendarTrigger><StartBoundary>" + sette + L"</StartBoundary><ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek><" + giorni[oggi] + L" /></DaysOfWeek></ScheduleByWeek></CalendarTrigger>");
    registra(L"settimana-no", L"<CalendarTrigger><StartBoundary>" + sette + L"</StartBoundary><ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek><" + giorni[(oggi + 2) % 7] + L" /></DaysOfWeek></ScheduleByWeek></CalendarTrigger>");
    // Orari mensili: il giorno del mese, l'ultimo se è l'ultimo, e il secondo martedì o quello che è oggi.
    int g, m, a; swscanf(q20.c_str(), L"%d-%d-%d", &a, &m, &g); int altro = g > 15 ? g - 10 : g + 10;
    SYSTEMTIME fm = {(WORD)(m == 12 ? a + 1 : a), (WORD)(m % 12 + 1), 0, 1}; FILETIME ff; SystemTimeToFileTime(&fm, &ff); ULARGE_INTEGER uf = {{ff.dwLowDateTime, ff.dwHighDateTime}}; uf.QuadPart -= 864000000000ULL;
    ff.dwLowDateTime = uf.LowPart; ff.dwHighDateTime = uf.HighPart; FileTimeToSystemTime(&ff, &fm); int fine = fm.wDay; wstring vecchio = tra(20 - 40 * 86400).substr(0, 11) + q20.substr(11);
    registra(L"mese", mensile(vecchio, std::to_wstring(g), m - 1)); registra(L"mese-no", mensile(vecchio, std::to_wstring(altro), m - 1)); registra(L"mese-altro", mensile(vecchio, std::to_wstring(g), m % 12));
    registra(L"mese-ultimo", mensile(vecchio, L"Last", m - 1)); registra(L"mese-settimana", mensile_settimana(vecchio, g > 28 ? L"Last" : std::to_wstring((g - 1) / 7 + 1), oggi));
    registra(L"mese-settimana-no", mensile_settimana(vecchio, std::to_wstring(((g - 1) / 7 + 1) % 4 + 1), oggi)); registra(L"mese-fine", mensile_settimana(vecchio, L"Last", oggi));
    registra(L"con-rete", orario(q20), L"<RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>");
    registra(L"accesso", L"<LogonTrigger><Enabled>true</Enabled></LogonTrigger>");
    registra(L"accesso-ritardo", L"<LogonTrigger><Enabled>true</Enabled><Delay>PT45S</Delay></LogonTrigger>");
    registra(L"ripete", orario(tra(15), L"<Repetition><Interval>PT1M</Interval></Repetition>"));
    registra(L"ripete-poco", orario(tra(15), L"<Repetition><Interval>PT1M</Interval><Duration>PT2M</Duration></Repetition>"));
    registra(L"lunga", orario(tra(15), L"<Repetition><Interval>PT1M</Interval><Duration>PT2M</Duration></Repetition>"), L"", L" 70");
    registra(L"troppo-lunga", orario(q20), L"<ExecutionTimeLimit>PT20S</ExecutionTimeLimit>", L" 60");
    registra(L"persa-si", orario(tra(165)), L"<StartWhenAvailable>true</StartWhenAvailable>"); registra(L"persa-no", orario(tra(165)));
    registra(L"spenta", orario(q20)); registra(L"spenta-2", orario(q20), L"", L"", L"", L"", TASK_CREATE_OR_UPDATE | TASK_DISABLE);
    registra(L"tolta", orario(q20)); registra(L"rifatta", orario(q20)); for (int i = 0; i < 4; ++i) registra(L"rifatta", orario(q20));
    registra(L"sistema", orario(q20), L"<Priority>4</Priority>", L"", L"<UserId>S-1-5-18</UserId>");
    registra(L"caso", orario(q20, L"<RandomDelay>PT40S</RandomDelay>").c_str());
    registra(L"registrata", L"<RegistrationTrigger><Enabled>true</Enabled></RegistrationTrigger>"); wstring dopo_reg = tra(0);
    registra(L"due", orario(q20), L"", L" 3", L"", comando(L"seconda"));

    { IRegisteredTask *r = prendi(L"persa-si"); if (r) { r->put_Enabled(VARIANT_TRUE); r->Release(); } }     // era già accesa: non cambia niente
    IRegisteredTask *t = prendi(L"spenta"); VARIANT_BOOL e = VARIANT_TRUE; TASK_STATE st = TASK_STATE_UNKNOWN; HRESULT hr = t ? t->put_Enabled(VARIANT_FALSE) : E_FAIL;
    if (t) { t->Release(); t = prendi(L"spenta"); t->get_Enabled(&e); t->get_State(&st); t->Release(); }
    esito("spegnere-un-attivita", hr == S_OK && !e && st == TASK_STATE_DISABLED, "%08lx, accesa %d, stato %d", hr, e, st);
    BSTR n = SysAllocString(L"\\ProvaMinori\\tolta"); hr = radice->DeleteTask(n, 0); SysFreeString(n);
    DATE d = 0; SYSTEMTIME s = {}; t = prendi(L"ripete"); hr = t ? t->get_NextRunTime(&d) : E_FAIL; VariantTimeToSystemTime(d, &s);
    char b[32]; sprintf(b, "%02d:%02d:%02d", s.wHour, s.wMinute, s.wSecond); int manca = secondi_da(base, b);
    esito("prossima-volta", hr == S_OK && manca >= 13 && manca <= 18, "%08lx, fra %d secondi", hr, manca);
    LONG res = 0; hr = t ? t->get_LastTaskResult(&res) : E_FAIL; esito("mai-partita", hr == S_OK && res == 0x41303, "%08lx, %08lx", hr, res); if (t) t->Release();
    d = 0; s = {}; t = prendi(L"mese-altro"); hr = t ? t->get_NextRunTime(&d) : E_FAIL; if (t) t->Release(); VariantTimeToSystemTime(d, &s);
    if (g <= 28) esito("prossima-del-mese", hr == S_OK && s.wDay == g && s.wMonth == m % 12 + 1, "%08lx, %d/%d", hr, s.wDay, s.wMonth);
    t = prendi(L"mese"); ITaskDefinition *df = NULL; ITriggerCollection *tc = NULL; ITrigger *tr = NULL; IMonthlyTrigger *mt = NULL; LONG quali = 0; short qm = 0;
    if (t) t->get_Definition(&df); if (df) df->get_Triggers(&tc); if (tc) tc->get_Item(1, &tr); if (tr) tr->QueryInterface(IID_IMonthlyTrigger, (void **)&mt); if (mt) { mt->get_DaysOfMonth(Lungo{&quali}); mt->get_MonthsOfYear(&qm); mt->Release(); }
    if (tr) tr->Release(); if (tc) tc->Release(); if (df) df->Release(); if (t) t->Release(); esito("mese-riletto", (DWORD)quali == 1u << (g - 1) && qm == 1 << (m - 1), "%08lx %04x", quali, qm);
    long usati = (GetTickCount64() - t0) / 1000; printf("   registrate in %ld s\n", usati);

    Sleep(28000 - min(27000, (int)(GetTickCount64() - t0)));   // a 28 s: "lunga" è in corso
    t = prendi(L"lunga"); st = TASK_STATE_UNKNOWN; if (t) { t->get_State(&st); t->Release(); } esito("in-corso", st == TASK_STATE_RUNNING, "stato %d", st);

    // Fra 90 e 110 secondi il servizio non ha niente da fare.
    Sleep((DWORD)(90000 - (GetTickCount64() - t0))); SC_HANDLE sv; DWORD pid = servizio(&sv); double p1 = processore(pid); Sleep(20000); double p2 = processore(pid);
    esito("processore-a-riposo", p1 >= 0 && p2 - p1 <= 20, "%.0f ms in 20 s, %.0f in tutto", p2 - p1, p2);
    // Il servizio che riparte nella stessa sessione non è un accesso nuovo, e non rifà niente.
    SERVICE_STATUS ss; ControlService(sv, SERVICE_CONTROL_STOP, &ss);
    for (int i = 0; i < 50 && QueryServiceStatus(sv, &ss) && ss.dwCurrentState != SERVICE_STOPPED; ++i) Sleep(100);
    BOOL ri = StartServiceW(sv, 0, NULL); esito("servizio-riavviato", ss.dwCurrentState == SERVICE_STOPPED && ri, "stato %lu, %d", ss.dwCurrentState, ri);
    Sleep((DWORD)(155000 - (GetTickCount64() - t0)));

    auto r = leggi(registro.c_str()); auto conta = [&](const char *n) { return di(r, n).size(); };
    for (const char *q : {"orario", "orario-utc", "giorno", "settimana", "mese", "mese-settimana", "con-rete", "rifatta", "due", "sistema"}) {
        auto u = di(r, q); int rit = u.empty() ? -999 : secondi_da(q20, u[0].ora);
        esito(q, u.size() == 1 && rit >= 0 && rit <= 5, "%d volte, ritardo %d s", (int)u.size(), rit);
    }
    for (const char *q : {"giorno-no", "settimana-no", "mese-no", "mese-altro", "mese-settimana-no", "accesso", "accesso-ritardo", "persa-si", "persa-no", "spenta", "spenta-2", "tolta"})
        esito((std::string("non-parte-") + q).c_str(), conta(q) == 0, "%s", ore(di(r, q)).c_str());
    esito("mese-ultimo", conta("mese-ultimo") == (g == fine), "%d volte, oggi e' il %d di %d", (int)conta("mese-ultimo"), g, fine);
    esito("mese-fine", conta("mese-fine") == (g + 7 > fine), "%d volte", (int)conta("mese-fine"));
    auto u = di(r, "ripete"); esito("ripete", u.size() == 3 && secondi_da(base, u[2].ora) - secondi_da(base, u[0].ora) >= 118, "%s", ore(u).c_str());
    esito("ripete-poco", conta("ripete-poco") == 2, "%s", ore(di(r, "ripete-poco")).c_str());
    esito("una-alla-volta", conta("lunga") == 1, "%s", ore(di(r, "lunga")).c_str());
    esito("tempo-massimo", conta("troppo-lunga") == 1 && di(r, "troppo-lunga", "finisce").empty(), "partita %d, finita %d", (int)conta("troppo-lunga"), (int)di(r, "troppo-lunga", "finisce").size());
    u = di(r, "caso"); int rit = u.empty() ? -1 : secondi_da(q20, u[0].ora); esito("ritardo-a-caso", u.size() == 1 && rit >= 0 && rit <= 45, "%d volte, dopo %d s", (int)u.size(), rit);
    u = di(r, "registrata"); rit = u.empty() ? -1 : secondi_da(dopo_reg, u[0].ora); esito("alla-registrazione", u.size() == 1 && rit <= 5, "%d volte, dopo %d s", (int)u.size(), rit);
    auto d1 = di(r, "due", "finisce"), d2 = di(r, "seconda"); esito("due-comandi", d1.size() == 1 && d2.size() == 1 && d2[0].ora >= d1[0].ora, "%s poi %s", ore(d1).c_str(), ore(d2).c_str());
    u = di(r, "orario"); esito("dove-sta-l-utente", !u.empty() && u[0].stazione == "WinSta0" && !u[0].console && u[0].priorita == "4000", "%s, console %d, priorita' %s", u.empty() ? "?" : u[0].stazione.c_str(), u.empty() ? -1 : u[0].console, u.empty() ? "?" : u[0].priorita.c_str());
    u = di(r, "sistema"); esito("fuori-vista-se-di-sistema", !u.empty() && u[0].stazione != "WinSta0" && !u[0].console && u[0].priorita == "20", "%s, priorita' %s", u.empty() ? "?" : u[0].stazione.c_str(), u.empty() ? "?" : u[0].priorita.c_str());
    t = prendi(L"orario"); d = 0; res = 0; hr = t ? t->get_LastRunTime(&d) : E_FAIL; if (t) t->get_LastTaskResult(&res); VariantTimeToSystemTime(d, &s); sprintf(b, "%02d:%02d:%02d", s.wHour, s.wMinute, s.wSecond);
    rit = secondi_da(q20, b); esito("ultima-volta", hr == S_OK && res == 7 && rit >= 0 && rit <= 5, "%08lx, risultato %ld, ritardo %d s", hr, res, rit); if (t) t->Release();
    CloseServiceHandle(sv); return 0;
}

static int dopo() {
    ULONGLONG t0 = GetTickCount64(); wstring base = tra(0);
    Sleep(85000 - (DWORD)(GetTickCount64() - t0));
    auto nuove = leggi(registro.c_str());      // tutte e due le sessioni: quelle di prima devono restare una sola volta
    auto u = di(nuove, "accesso"); int rit = u.empty() ? -1 : secondi_da(base, u[0].ora); esito("accesso", u.size() == 1 && rit >= 15, "%d volte, dopo %d s", (int)u.size(), rit);
    u = di(nuove, "accesso-ritardo"); rit = u.empty() ? -1 : secondi_da(base, u[0].ora); esito("accesso-ritardo", u.size() == 1 && rit >= 30, "%d volte, dopo %d s", (int)u.size(), rit);
    u = di(nuove, "persa-si"); rit = u.empty() ? -1 : secondi_da(base, u[0].ora); esito("recuperata", u.size() == 1 && rit >= 30, "%d volte, dopo %d s", (int)u.size(), rit);
    for (const char *q : {"orario", "giorno", "settimana", "mese", "mese-settimana", "caso", "due", "registrata"})
        esito((std::string("non-riparte-") + q).c_str(), di(nuove, q).size() == 1, "%s", ore(di(nuove, q)).c_str());
    for (const char *q : {"persa-no", "spenta", "tolta"}) esito((std::string("non-parte-") + q).c_str(), di(nuove, q).empty(), "%s", ore(di(nuove, q)).c_str());
    IRegisteredTask *t = prendi(L"persa-no"); LONG n = -1; HRESULT hr = t ? t->get_NumberOfMissedRuns(&n) : E_FAIL; esito("quante-perse", hr == S_OK && n == 1, "%08lx, %ld", hr, n); if (t) t->Release();
    return 0;
}

// Senza rete quella che la vuole non parte, e si conta come persa.
static int rete() {
    DeleteFileW(registro.c_str()); wstring q = tra(8); registra(L"vuole-la-rete", orario(q), L"<RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>"); registra(L"non-la-vuole", orario(q));
    Sleep(16000); auto r = leggi(registro.c_str()); esito("senza-rete-non-parte", di(r, "vuole-la-rete").empty(), "%s", ore(di(r, "vuole-la-rete")).c_str()); esito("senza-rete-parte-l-altra", di(r, "non-la-vuole").size() == 1, "%s", ore(di(r, "non-la-vuole")).c_str());
    IRegisteredTask *t = prendi(L"vuole-la-rete"); LONG n = -1; HRESULT hr = t ? t->get_NumberOfMissedRuns(&n) : E_FAIL; esito("persa-senza-rete", hr == S_OK && n == 1, "%08lx, %ld", hr, n); if (t) t->Release();
    return 0;
}

// ---- il resto
static IWICImagingFactory *wic;
static HRESULT ridimensiona(const vector<BYTE> &da, UINT w, UINT h, REFGUID formato, UINT b, UINT w2, UINT h2, WICBitmapInterpolationMode modo, vector<BYTE> &a) {
    IWICBitmap *m = NULL; IWICBitmapScaler *s = NULL; a.assign(w2 * h2 * b, 1);
    HRESULT hr = wic->CreateBitmapFromMemory(w, h, formato, w * b, da.size(), (BYTE *)da.data(), &m);
    if (hr == S_OK) hr = wic->CreateBitmapScaler(&s);
    if (hr == S_OK) hr = s->Initialize(m, w2, h2, modo);
    if (hr == S_OK) hr = s->CopyPixels(NULL, w2 * b, a.size(), a.data());
    // riga per riga deve dare la stessa cosa
    if (hr == S_OK) { vector<BYTE> r(w2 * b); for (UINT y = 0; y < h2; ++y) { WICRect q = {0, (INT)y, (INT)w2, 1}; if (s->CopyPixels(&q, w2 * b, r.size(), r.data()) != S_OK || memcmp(r.data(), &a[y * w2 * b], r.size())) hr = E_UNEXPECTED; } }
    if (s) s->Release(); if (m) m->Release(); return hr;
}
static double ms() { LARGE_INTEGER f, q; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&q); return q.QuadPart * 1e3 / f.QuadPart; }
// Accanto alla foto si misurano due cose che con le immagini non c'entrano, un conto sempre uguale e otto mega di memoria nuova:
// se rallentano anche quelle, a rallentare è la macchina.
static void foto(int volte) {
    if (!wic) CoCreateInstance(CLSID_WICImagingFactory, NULL, CLSCTX_INPROC_SERVER, IID_IWICImagingFactory, (void **)&wic);
    const UINT n = 1600 * 1200 * 4; vector<BYTE> da(n, 77), a(400 * 300 * 4), giu(n, 1); vector<double> tutte; bool ok = true;
    printf("   foto, ms       conto memoria |  crea rilegge prepara copia | punto\n");
    for (int i = 0; i < volte; ++i) {
        double t[9]; IWICBitmap *m = NULL; IWICBitmapScaler *s = NULL, *p = NULL; std::fill(a.begin(), a.end(), 0);
        t[0] = ms(); { volatile float f = 1; for (int k = 0; k < 5000000; ++k) f = f * 0.999f + 1; }
        t[1] = ms(); { void *v = VirtualAlloc(NULL, n, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); memset(v, 1, n); VirtualFree(v, 0, MEM_RELEASE); }
        t[2] = ms(); ok &= wic->CreateBitmapFromMemory(1600, 1200, GUID_WICPixelFormat32bppPBGRA, 6400, n, da.data(), &m) == S_OK;
        t[3] = ms(); ok &= m->CopyPixels(NULL, 6400, n, giu.data()) == S_OK;
        t[4] = ms(); wic->CreateBitmapScaler(&s); ok &= s->Initialize(m, 400, 300, WICBitmapInterpolationModeCubic) == S_OK;
        t[5] = ms(); ok &= s->CopyPixels(NULL, 1600, a.size(), a.data()) == S_OK && a[0] == 77 && a.back() == 77;
        t[6] = ms(); wic->CreateBitmapScaler(&p); p->Initialize(m, 400, 300, WICBitmapInterpolationModeNearestNeighbor);
        t[7] = ms(); p->CopyPixels(NULL, 1600, a.size(), a.data()); t[8] = ms(); p->Release(); s->Release(); m->Release();
        printf("   foto %2d       %6.1f %7.1f |%6.1f %7.1f %7.1f %5.1f | %5.1f\n", i + 1, t[1] - t[0], t[2] - t[1], t[3] - t[2], t[4] - t[3], t[5] - t[4], t[6] - t[5], t[8] - t[7]);
        tutte.push_back(t[3] - t[2] + t[6] - t[4]);
    }
    double prima = tutte[0], peggio = 0; for (size_t i = 1; i < tutte.size(); ++i) peggio = max(peggio, tutte[i]); std::sort(tutte.begin(), tutte.end());
    esito("foto", ok, "%d volte: la prima %.0f ms, in mezzo %.0f, la peggiore delle altre %.0f", volte, prima, tutte[tutte.size() / 2], peggio);
}
// Quanto costa sapere se c'è una rete: il servizio usa la prima strada, la seconda guarda anche percorsi e nomi.
static void costo_rete() {
    LARGE_INTEGER f, a, b, c; MIB_UNICASTIPADDRESS_TABLE *t = NULL; ULONG n = 65536; vector<BYTE> v(n); QueryPerformanceFrequency(&f); QueryPerformanceCounter(&a);
    DWORD e = GetUnicastIpAddressTable(AF_UNSPEC, &t), q = e ? 0 : t->NumEntries; if (!e) FreeMibTable(t); QueryPerformanceCounter(&b);
    DWORD e2 = GetAdaptersAddresses(AF_UNSPEC, GAA_FLAG_SKIP_ANYCAST | GAA_FLAG_SKIP_MULTICAST | GAA_FLAG_SKIP_DNS_SERVER | GAA_FLAG_SKIP_FRIENDLY_NAME, NULL, (IP_ADAPTER_ADDRESSES *)v.data(), &n); QueryPerformanceCounter(&c);
    double m = (b.QuadPart - a.QuadPart) * 1e3 / f.QuadPart; esito("costo-della-rete", !e && q && m < 1000, "%.0f ms per %lu indirizzi; l'altra strada %.0f ms (%lu)", m, q, (c.QuadPart - b.QuadPart) * 1e3 / f.QuadPart, e2);
}
// Una strada sola in un processo nuovo, compreso il caricamento: 1 è quella del servizio, 2 quella di prima.
static void costo(int quale) {
    double t = ms(); HMODULE m = LoadLibraryW(L"iphlpapi.dll"); auto leggera = (decltype(&GetUnicastIpAddressTable))GetProcAddress(m, "GetUnicastIpAddressTable"); auto libera = (decltype(&FreeMibTable))GetProcAddress(m, "FreeMibTable");
    auto pesante = (decltype(&GetAdaptersAddresses))GetProcAddress(m, "GetAdaptersAddresses"); double carica = ms() - t, c[3]; DWORD e = 0;
    for (double &x : c) { t = ms(); if (quale == 1) { MIB_UNICASTIPADDRESS_TABLE *p = NULL; if (!(e = leggera(AF_UNSPEC, &p))) libera(p); }
        else { ULONG n = 65536; vector<BYTE> v(n); e = pesante(AF_UNSPEC, GAA_FLAG_SKIP_ANYCAST | GAA_FLAG_SKIP_MULTICAST | GAA_FLAG_SKIP_DNS_SERVER | GAA_FLAG_SKIP_FRIENDLY_NAME, NULL, (IP_ADAPTER_ADDRESSES *)v.data(), &n); } x = ms() - t; }
    printf("   %-24s carica %.0f ms, poi %.1f %.1f %.1f ms, errore %lu\n", quale == 1 ? "GetUnicastIpAddressTable" : "GetAdaptersAddresses", carica, c[0], c[1], c[2], e);
}
static int altre() {
    costo_rete();
    CoCreateInstance(CLSID_WICImagingFactory, NULL, CLSCTX_INPROC_SERVER, IID_IWICImagingFactory, (void **)&wic);
    vector<BYTE> a, u; vector<BYTE> righe(64 * 64 * 4);     // colonne bianche e nere di un punto
    for (int i = 0; i < 64 * 64; ++i) for (int c = 0; c < 4; ++c) righe[i * 4 + c] = c == 3 ? 255 : (i & 1) ? 255 : 0;
    const char *nomi[] = {"", "lineare", "cubica", "fant", "cubica-alta"};
    for (int modo = 1; modo <= 4; ++modo) {
        HRESULT hr = ridimensiona(righe, 64, 64, GUID_WICPixelFormat32bppPBGRA, 4, 16, 16, (WICBitmapInterpolationMode)modo, u); int lo = 255, hi = 0;
        for (UINT i = 0; i < u.size(); i += 4) { lo = min(lo, (int)u[i]); hi = max(hi, (int)u[i]); }
        esito((std::string("rimpicciolita-") + nomi[modo]).c_str(), hr == S_OK && lo > 100 && hi < 155, "%08lx, grigi da %d a %d", hr, lo, hi);
    }
    vector<BYTE> due = {0, 0, 0, 255, 255, 255, 255, 255}; HRESULT hr = ridimensiona(due, 2, 1, GUID_WICPixelFormat32bppBGR, 4, 8, 1, WICBitmapInterpolationModeLinear, u);
    bool sale = u[0] == 0 && u[28] == 255; for (int i = 1; i < 8; ++i) sale &= u[i * 4] >= u[i * 4 - 4]; esito("ingrandita", hr == S_OK && sale && u[12] > 60 && u[12] < 130, "%08lx, %d %d %d %d", hr, u[0], u[12], u[16], u[28]);
    vector<BYTE> tra_ = {0, 0, 255, 255, 0, 255, 0, 0}; hr = ridimensiona(tra_, 2, 1, GUID_WICPixelFormat32bppBGRA, 4, 1, 1, WICBitmapInterpolationModeFant, u);
    esito("trasparenza", hr == S_OK && u[1] == 0 && u[2] == 255 && u[3] >= 126 && u[3] <= 129, "%08lx, %d %d %d %d", hr, u[0], u[1], u[2], u[3]);
    foto(8); LARGE_INTEGER f, q1, q2; QueryPerformanceFrequency(&f);

#ifdef _WIN64
    for (const wchar_t *dll : {L"sppc.dll", L"slc.dll"}) {      // tutte quelle che cominciano per SLp, prese dall'elenco della libreria
        BYTE *m = (BYTE *)LoadLibraryW(dll); int n = 0, bene_ = 0; std::string storte; if (!m) { esito("licenze-private", false, "%ls manca", dll); continue; }
        auto *nt = (IMAGE_NT_HEADERS *)(m + ((IMAGE_DOS_HEADER *)m)->e_lfanew); auto *e = (IMAGE_EXPORT_DIRECTORY *)(m + nt->OptionalHeader.DataDirectory[0].VirtualAddress);
        for (DWORD i = 0; i < e->NumberOfNames; ++i) {
            const char *nome = (char *)m + ((DWORD *)(m + e->AddressOfNames))[i]; if (strncmp(nome, "SLp", 3)) continue; ++n;
            if (((HRESULT(*)(void *, void *, void *, void *, void *, void *, void *, void *))GetProcAddress((HMODULE)m, nome))(0, 0, 0, 0, 0, 0, 0, 0) == (HRESULT)0xC004F016) ++bene_; else storte += std::string(" ") + nome;
        }
        esito(dll[1] == L'p' ? "licenze-private-sppc" : "licenze-private-slc", n >= 8 && n == bene_, "%d su %d dicono non supportato%s", bene_, n, storte.c_str());
    }
#endif
    HKEY k; DWORD sd = 0; RegOpenKeyExW(HKEY_CURRENT_USER, L"Software", 0, KEY_READ, &k); LSTATUS ls = RegQueryInfoKeyW(k, 0, 0, 0, 0, 0, 0, 0, 0, 0, &sd, 0); RegCloseKey(k); esito("chiave-sicurezza", !ls && sd > 20, "%ld, %lu byte", ls, sd);
    HINTERNET w = WinHttpOpen(L"prova", WINHTTP_ACCESS_TYPE_NO_PROXY, NULL, NULL, 0), c = WinHttpConnect(w, L"localhost", 80, 0), r = WinHttpOpenRequest(c, NULL, NULL, NULL, NULL, NULL, 0); DWORD p = WINHTTP_AUTOLOGON_SECURITY_LEVEL_HIGH, l = 4;
    BOOL b1 = WinHttpSetOption(r, WINHTTP_OPTION_AUTOLOGON_POLICY, &p, 4); p = 99; BOOL b2 = WinHttpQueryOption(r, WINHTTP_OPTION_AUTOLOGON_POLICY, &p, &l); esito("accesso-automatico", b1 && b2 && p == WINHTTP_AUTOLOGON_SECURITY_LEVEL_HIGH, "%d %d %lu", b1, b2, p);
    wchar_t tmp[MAX_PATH]; GetTempPathW(MAX_PATH, tmp); wcscat(tmp, L"hm-file2.txt"); CREATEFILE2_EXTENDED_PARAMETERS ep = {sizeof ep}; ep.dwFileAttributes = FILE_ATTRIBUTE_NORMAL; ep.dwFileFlags = FILE_FLAG_DELETE_ON_CLOSE; ep.dwSecurityQosFlags = SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION;
    HANDLE h = CreateFile2(tmp, GENERIC_WRITE | DELETE, 0, CREATE_ALWAYS, &ep); bool ap = h != INVALID_HANDLE_VALUE; if (ap) CloseHandle(h); esito("file-con-opzioni", ap && GetFileAttributesW(tmp) == INVALID_FILE_ATTRIBUTES, "aperto %d", ap);
    // quanto costa chiedere sessantamila volte la stessa cosa, come fa Word all'avvio
    static const char xml[] = "<a b=\"c\"/>"; IStream *st = SHCreateMemStream((const BYTE *)xml, sizeof xml - 1); IXmlReader *x = NULL; CreateXmlReader(__uuidof(IXmlReader), (void **)&x, NULL); XmlNodeType tipo; BOOL def = FALSE;
    x->SetInput(st); x->Read(&tipo); hr = x->MoveToFirstAttribute(); QueryPerformanceCounter(&q1); for (int i = 0; i < 60000; ++i) def |= x->IsDefault(); QueryPerformanceCounter(&q2);
    esito("xml-attributi", hr == S_OK && !def, "%.0f ms per 60000 domande", (q2.QuadPart - q1.QuadPart) * 1e3 / f.QuadPart); x->Release(); st->Release();
    return 0;
}

int main() {
    int c; wchar_t **v = CommandLineToArgvW(GetCommandLineW(), &c); wchar_t b[MAX_PATH]; GetModuleFileNameW(NULL, b, MAX_PATH); me = b;
    if (c > 3 && !wcscmp(v[1], L"scrivi")) return scrivi(c, v);
    if (!GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "wine_get_version")) { puts("Solo dentro Wine."); return 2; }
    CoInitializeEx(NULL, COINIT_MULTITHREADED);
    if (c > 1 && !wcscmp(v[1], L"altre")) altre();
    else if (c > 2 && !wcscmp(v[1], L"foto")) foto(max(1, (int)_wtoi(v[2])));
    else if (c > 2 && !wcscmp(v[1], L"costo")) costo(_wtoi(v[2]));
    else if (c > 2) { registro = v[2]; if (!collega()) esito("servizio", false, "non risponde"); else if (!wcscmp(v[1], L"prima")) prima(); else if (!wcscmp(v[1], L"rete")) rete(); else dopo(); }
    printf("%d prove riuscite, %d no\n", bene, male); fflush(stdout); return male != 0;
}
