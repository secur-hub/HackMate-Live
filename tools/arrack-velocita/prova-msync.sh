#!/bin/bash
# Compila e lancia prova-msync.c per ogni gruppo di modifiche.   prova-msync.sh SORGENTE_WINE_CORRETTO [secondi]
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd); w=$(cd "$1" && pwd); s=${2:-6}; t=$(mktemp -d)
piu=()
if [ "$(uname)" = Linux ]; then # gli os_sync_* di macOS rifatti con futex, quanto basta alla prova
    mkdir -p "$t/os" "$t/sys"; : > "$t/os/clock.h"; : > "$t/sys/proc.h"
    cat > "$t/os/os_sync_wait_on_address.h" <<'F'
#include <linux/futex.h>
#include <sys/syscall.h>
#include <limits.h>
#include <errno.h>
#include <time.h>
#include <unistd.h>
#define OS_SYNC_WAIT_ON_ADDRESS_SHARED 1
#define OS_SYNC_WAKE_BY_ADDRESS_SHARED 1
#define OS_CLOCK_MACH_ABSOLUTE_TIME 32
#define CLOCK_UPTIME_RAW CLOCK_MONOTONIC
static inline unsigned long long clock_gettime_nsec_np(int c) { struct timespec t; clock_gettime(c, &t); return t.tv_sec * 1000000000ull + t.tv_nsec; }
static inline int os_sync_wait_on_address(void *a, unsigned long long v, size_t n, int f) { int r = syscall(SYS_futex, a, FUTEX_WAIT, (unsigned)v, NULL, 0, 0); return r < 0 && errno == EAGAIN ? 0 : r; }
static inline int os_sync_wait_on_address_with_timeout(void *a, unsigned long long v, size_t n, int f, int c, unsigned long long ns) { struct timespec t = {ns / 1000000000ull, ns % 1000000000ull}; int r = syscall(SYS_futex, a, FUTEX_WAIT, (unsigned)v, &t, 0, 0); return r < 0 && errno == EAGAIN ? 0 : r; }
static inline int finto_sveglia(void *a, int n) { int r = syscall(SYS_futex, a, FUTEX_WAKE, n, 0, 0, 0); if (!r) { errno = ENOENT; return -1; } return 0; }
#define os_sync_wake_by_address_any(a, n, f) finto_sveglia(a, 1)
#define os_sync_wake_by_address_all(a, n, f) finto_sveglia(a, INT_MAX)
F
    cat > "$t/libproc.h" <<'F'
#define PROC_PIDTBSDINFO 3
#define SZOMB 5
struct proc_bsdinfo { unsigned pbi_status; };
static inline int proc_pidinfo(int p, int f, unsigned long a, void *b, int n) { ((struct proc_bsdinfo *)b)->pbi_status = 0; return n; }
F
    piu=(-D__APPLE__ -D_GNU_SOURCE -D_POSIX_TIMERS=1 -I"$t" -Wno-unused-parameter)
    CC=clang
fi
esito=0
prova() { # nome opzioni...
    local n=$1; shift
    ${CC:-cc} -O2 -Wall "${piu[@]+"${piu[@]}"}" -I"$w/include" -I"$w/server" "$@" -o "$t/$n" "$qui/prova-msync.c" -lpthread
    echo "== $n"; "$t/$n" "$s" || esito=1
}
prova arrack
prova segnali -DV_SEGNALI -DV_PAUSA=4000
prova uno -DV_SEGNALI -DV_PAUSA=4000 -DV_UNO -DV_ABB
prova tutto -DV_SEGNALI -DV_PAUSA=4000 -DV_ATTESA=20000 -DV_UNO -DV_ABB
prova corsia -DV_SEGNALI -DV_PAUSA=4000 -DV_ATTESA=20000 -DV_UNO -DV_ABB -DV_CORSIA
exit $esito
