/* Quanto costa a ogni processo di Wine l'elenco dei caratteri del Mac: lo stesso lavoro di load_mac_fonts (CoreText) e di
 * add_unix_face (FreeType apre ogni file e ogni faccia), fuori da Wine.   caratteri-costo LIBFREETYPE.dylib [CARTELLA...]
 * Stampa i file, le facce, i byte e i millisecondi delle due parti. Le CARTELLE in più (per esempio C:\windows\Fonts del
 * prefisso) si leggono come load_directory_fonts. */
#include <CoreText/CoreText.h>
#include <dlfcn.h>
#include <dirent.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <mach/mach_time.h>
typedef void *FT_Library; typedef struct { long num_faces; } *FT_Face_min;
static int (*pInit)(FT_Library *); static int (*pNew)(FT_Library, const char *, long, void **); static int (*pDone)(void *);
static double ora(void) { static mach_timebase_info_data_t b; if (!b.denom) mach_timebase_info(&b); return (double)mach_absolute_time() * b.numer / b.denom / 1e6; }
static FT_Library lib; static long facce, file_, byte_;
static void apri(const char *p) {
    long i = 0, n = 1; struct stat s; if (stat(p, &s)) return; file_++; byte_ += s.st_size;
    do { void *f; if (pNew(lib, p, i, &f)) break; n = ((FT_Face_min)f)->num_faces; /* num_faces è il primo campo di FT_FaceRec */ facce++; pDone(f); } while (++i < n);
}
static void cb(const void *v, void *ctx) {
    char p[4096]; CFStringRef s = CFURLCopyFileSystemPath((CFURLRef)v, kCFURLPOSIXPathStyle);
    if (s && CFStringGetFileSystemRepresentation(s, p, sizeof p)) apri(p); if (s) CFRelease(s);
}
int main(int argc, char **argv) {
    if (argc < 2) return 2;
    void *h = dlopen(argv[1], RTLD_NOW); if (!h) { fprintf(stderr, "%s\n", dlerror()); return 1; }
    pInit = dlsym(h, "FT_Init_FreeType"); pNew = dlsym(h, "FT_New_Face"); pDone = dlsym(h, "FT_Done_Face"); pInit(&lib);
    double t0 = ora();
    const void *k = kCTFontCollectionRemoveDuplicatesOption, *val = kCFBooleanTrue;
    CFDictionaryRef o = CFDictionaryCreate(NULL, &k, &val, 1, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CTFontCollectionRef col = CTFontCollectionCreateFromAvailableFonts(o); CFArrayRef d = CTFontCollectionCreateMatchingFontDescriptors(col);
    CFMutableSetRef urls = CFSetCreateMutable(NULL, 0, &kCFTypeSetCallBacks);
    for (CFIndex i = 0; i < CFArrayGetCount(d); i++) {
        CFURLRef u = CTFontDescriptorCopyAttribute(CFArrayGetValueAtIndex(d, i), kCTFontURLAttribute); if (!u) continue;
        CFStringRef e = CFURLCopyPathExtension(u); int salta = e && (CFStringCompare(e, CFSTR("pfa"), kCFCompareCaseInsensitive) == 0 || CFStringCompare(e, CFSTR("pfb"), kCFCompareCaseInsensitive) == 0);
        if (e) CFRelease(e); if (!salta) CFSetAddValue(urls, u); CFRelease(u);
    }
    double t1 = ora();
    CFSetApplyFunction(urls, cb, NULL);
    double t2 = ora();
    printf("mac: descrittori %ld, file %ld, facce %ld, %.1f MB; CoreText %.0f ms, FreeType %.0f ms\n", (long)CFArrayGetCount(d), file_, facce, byte_ / 1048576.0, t1 - t0, t2 - t1);
    for (int a = 2; a < argc; a++) {
        DIR *dd = opendir(argv[a]); struct dirent *de; file_ = facce = byte_ = 0; double t3 = ora();
        while (dd && (de = readdir(dd))) { if (de->d_name[0] == '.') continue; char p[4096]; snprintf(p, sizeof p, "%s/%s", argv[a], de->d_name); apri(p); }
        if (dd) closedir(dd);
        printf("cartella %s: file %ld, facce %ld, %.1f MB; FreeType %.0f ms\n", strrchr(argv[a], '/') ? strrchr(argv[a], '/') + 1 : argv[a], file_, facce, byte_ / 1048576.0, ora() - t3);
    }
    return 0;
}
