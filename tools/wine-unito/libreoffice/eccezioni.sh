#!/bin/bash
# Compila eccezioni.exe con clang e lld-link (bersaglio MSVC), usando solo le librerie di Wine (vcruntime140, kernel32).
#   eccezioni.sh USCITA.exe      (servono clang, lld-link e llvm-dlltool; niente file di Microsoft)
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd); t=$(mktemp -d)
dt=$(command -v llvm-dlltool || command -v llvm-dlltool-18 || echo "$(dirname "$(command -v clang)")/llvm-dlltool")
printf 'LIBRARY kernel32.dll\nEXPORTS\nRaiseException\nExitProcess\nGetStdHandle\nWriteFile\n' > "$t/k.def"
printf 'LIBRARY vcruntime140.dll\nEXPORTS\n__CxxFrameHandler3\n_CxxThrowException\n__current_exception\n__C_specific_handler\n__std_terminate\n??_7type_info@@6B@\n' > "$t/v.def"
"$dt" -m i386:x86-64 -d "$t/k.def" -l "$t/k.lib"; "$dt" -m i386:x86-64 -d "$t/v.def" -l "$t/v.lib"
clang --target=x86_64-pc-windows-msvc -O2 -fms-extensions -fexceptions -fcxx-exceptions -fno-builtin -fno-stack-protector \
      -fno-rtti -c "$qui/eccezioni.cpp" -o "$t/e.obj" 2>&1 | grep -v 'warning' || true
lld-link -nodefaultlib -entry:mainCRTStartup -subsystem:console "$t/e.obj" "$t/k.lib" "$t/v.lib" -out:"$1"
rm -rf "$t"; echo "fatto: $1"
