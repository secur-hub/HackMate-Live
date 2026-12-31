# Dentro lldb: dove cade un programma di Wine.   CROLLO="programma argomenti" lldb -b -o "command script import crollo.py"
import lldb, os, shlex, time

def __lldb_init_module(d, _):
    d.SetAsync(False); a = shlex.split(os.environ["CROLLO"]); t = d.CreateTarget(a[0]); i = lldb.SBLaunchInfo(a[1:]); x = os.environ.get("CROLLO_INSERISCI"); i.SetEnvironmentEntries([f"{k}={v}" for k, v in os.environ.items()] + ([f"DYLD_INSERT_LIBRARIES={x}"] if x else []), False)
    i.SetLaunchFlags(lldb.eLaunchFlagStopAtEntry | lldb.eLaunchFlagDisableASLR); e = lldb.SBError(); p = t.Launch(i, e); print("avvio:", e, p); visti = {}; fine = time.time() + 150
    if not p or not p.IsValid(): return
    for s in ("SIGUSR1", "SIGUSR2", "SIGQUIT", "SIGALRM", "SIGCHLD"): d.HandleCommand(f"process handle {s} -s false -p true -n false")
    d.HandleCommand("process handle SIGSEGV SIGBUS SIGILL SIGABRT SIGTRAP -s true -p true -n true")
    while time.time() < fine and p.GetState() == lldb.eStateStopped:
        for th in p:
            if th.GetStopReason() not in (lldb.eStopReasonSignal, lldb.eStopReasonException): continue
            f = th.GetFrameAtIndex(0); k = (f.GetModule().GetFileSpec().GetFilename(), f.GetFunctionName(), f.GetPC() & 0xffff); visti[k] = visti.get(k, 0) + 1
            if visti[k] > 1 or len(visti) > 12: continue
            print("\n== fermo:", th.GetStopDescription(200), "istruzione", hex(f.GetPC()), "pila", hex(f.GetSP())); d.HandleCommand("memory region $rip"); d.HandleCommand("disassemble -s $rip -c 4"); d.HandleCommand("register read rax rbx rcx rdx rdi rsi r8 r9 r10 r11")
            for n in range(min(th.GetNumFrames(), 32)): g = th.GetFrameAtIndex(n); print("  ", n, hex(g.GetPC()), g.GetModule().GetFileSpec().GetFilename(), g.GetFunctionName())
        if visti and max(visti.values()) > 20: break
        p.Continue()
    print("stato", p.GetState(), "uscita", p.GetExitStatus(), {str(k): v for k, v in visti.items()}); p.Kill()
