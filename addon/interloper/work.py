"""Work in the background: the AI runs in a Python of its own, outside of Blender, and is looked after from here."""
import json
import os
import subprocess
import sys
import time

import bpy

HERE = os.path.dirname(__file__)
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
JOB = {}
JOB_LAST = {"text": ""}
LEASH = []
NEEDS = {"sam2matting", "body", "people", "hand", "depth3"}


def python():
    """The Python that comes with Blender."""
    v = "%d.%d" % bpy.app.version[:2]
    root = os.path.dirname(bpy.app.binary_path)
    for p in (os.path.join(root, v, "python", "bin", "python.exe"), os.path.join(sys.prefix, "bin", "python.exe"), os.path.join(root, v, "python", "bin", "python3.13")):
        if os.path.exists(p):
            return p
    raise RuntimeError("Blender's own Python was not found")


def ready_in(folder):
    """Everything is there, also what newer versions of the add-on need."""
    return NEEDS <= set(note(os.path.join(folder, "ready.json")))


def ai_folder():
    """Where the AI files are. The Liminal add-on uses most of the same ones, so they are not fetched twice: what is missing is added there."""
    a = bpy.context.preferences.addons.get(__package__)
    own = bpy.path.abspath(a.preferences.folder) if a and a.preferences and a.preferences.folder else ""
    if own:
        return own
    home = os.path.expanduser("~")
    mine, other = os.path.join(home, "InterloperAI"), os.path.join(home, "LiminalAI")
    return other if os.path.isfile(os.path.join(other, "ready.json")) and not os.path.isfile(os.path.join(mine, "ready.json")) else mine


def ai_ready():
    return ready_in(ai_folder())


def kernel():
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = w.HANDLE, (w.LPVOID, w.LPCWSTR)
    k.SetInformationJobObject.argtypes = (w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD)
    k.AssignProcessToJobObject.argtypes = (w.HANDLE, w.HANDLE)
    k.TerminateJobObject.argtypes = (w.HANDLE, w.UINT)
    k.CloseHandle.argtypes = (w.HANDLE,)
    return k


def leash(handle):
    """Ties a helper, and whatever it starts itself, to this Blender: Windows ends them together, however Blender ends, also when it crashes
    or is ended in the Task Manager. Else a cutout would work on unseen, hold on to its files and fill the graphics card."""
    if sys.platform != "win32" or not handle:
        return
    import ctypes
    from ctypes import wintypes as w

    class Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", w.DWORD), ("sets", ctypes.c_size_t * 2), ("processes", w.DWORD), ("affinity", ctypes.c_size_t),
                    ("classes", w.DWORD * 2), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]
    k, q = kernel(), Limits(flags=0x2000)  # everything in it ends when its last handle is closed, which Windows does with Blender
    h = k.CreateJobObjectW(None, None)
    if h and k.SetInformationJobObject(h, 9, ctypes.byref(q), ctypes.sizeof(q)) and k.AssignProcessToJobObject(h, int(handle)):
        LEASH.append(h)
        return
    print("Interloper: a helper cannot be tied to Blender", ctypes.get_last_error())
    if h:
        k.CloseHandle(h)


def untie(end=False):
    """The helper is done, or with end it has to be, with everything it started."""
    while LEASH:
        h, k = LEASH.pop(), kernel()
        if end:
            k.TerminateJobObject(h, 1)
        k.CloseHandle(h)


def end_work(text=""):
    """Ends the helper that is at work and waits until its files are free."""
    p, log = JOB.get("proc"), JOB.get("log")
    if p is not None and p.poll() is None:
        p.terminate()
        untie(True)
        for _ in range(50):
            if p.poll() is not None:
                break
            time.sleep(.1)
    if log:
        log.close()
    if JOB:
        JOB_LAST["text"] = text
    JOB.clear()


class Left:
    """A helper that an earlier Blender started and that is still at work."""

    def __init__(self, pid):
        self.pid, self.returncode, self.h = pid, None, None
        if sys.platform == "win32" and pid:
            import ctypes
            from ctypes import wintypes
            self.k = k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.OpenProcess.restype, k.OpenProcess.argtypes = wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
            for f in (k.WaitForSingleObject, k.TerminateProcess):
                f.argtypes = (wintypes.HANDLE, wintypes.DWORD)
            k.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
            h = k.OpenProcess(0x101101, False, pid)  # wait for it, end it, tie it to this Blender, ask its name
            name, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            # numbers are given out again: it must be Blender's Python
            if h and k.QueryFullProcessImageNameW(h, 0, name, ctypes.byref(n)) and os.path.normcase(os.path.abspath(name.value)) == os.path.normcase(os.path.abspath(python())):
                self.h = h
        if self.poll() is None:
            return
        self.returncode = 1

    def poll(self):
        if self.h and self.k.WaitForSingleObject(self.h, 0) == 258:
            return None
        self.returncode = 0
        return 0

    def terminate(self):
        if self.h:
            self.k.TerminateProcess(self.h, 1)


def note(path):
    try:
        with open(path, encoding="utf8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def begin(kind, args, folder, after, keep=(), older=False):
    """Starts a helper unseen and looks after it with a timer. With keep (the files it works from), a helper that is still
    at work on the same thing since Blender was closed is taken over, and finished work is not done twice.
    older: finished work also counts when only the add-on's own helpers have changed since."""
    if JOB:
        raise RuntimeError("Something is still running: " + JOB["text"])
    os.makedirs(folder, exist_ok=True)
    pr, jo = os.path.join(folder, "progress.json"), os.path.join(folder, "job.json")
    what = [list(args[1:]), [[os.path.getsize(p), int(os.path.getmtime(p))] for p in keep]]
    old, state = note(jo), note(pr)
    left = Left(old.get("pid", 0)) if old else None
    if older and state.get("done") and old.get("what"):
        own = [i for i, q in enumerate(keep) if os.path.normcase(os.path.abspath(q)).startswith(os.path.normcase(os.path.abspath(HERE)))]
        less = lambda w: [w[0], [v for i, v in enumerate(w[1]) if i not in own]]
        if len(old["what"][1]) == len(what[1]) and less(old["what"]) == less(what):
            what = old["what"]
    p = log = None
    if keep and old.get("what") == what and (left.poll() is None or state.get("done")):
        p = left
        leash(left.h)
    else:
        if left and left.poll() is None:  # it would only take the graphics card away
            left.terminate()
            time.sleep(1)
        for q in (pr, jo):
            if os.path.exists(q):
                os.remove(q)
        log = open(os.path.join(folder, kind + ".log"), "w", encoding="utf8", errors="replace")
        p = subprocess.Popen([python(), "-I", *args], stdout=log, stderr=subprocess.STDOUT, creationflags=QUIET)
        leash(getattr(p, "_handle", None))
        if keep:
            with open(jo, "w", encoding="utf8") as f:
                json.dump({"pid": p.pid, "what": what}, f)
    JOB.update(proc=p, bound=kind != "fetch", progress=pr, after=after, text=state.get("text", "Starting") if p is left else "Starting", share=0., log=log, name=os.path.join(folder, kind + ".log"))
    if not bpy.app.background:
        bpy.app.timers.register(watch, first_interval=.5, persistent=True)


def watch():
    p = JOB.get("proc")
    if p is None:
        return None
    try:
        with open(JOB["progress"]) as f:
            JOB.update({k: v for k, v in json.load(f).items() if k in ("text", "share", "error")})
    except (OSError, ValueError):
        pass
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                a.tag_redraw()
    if p.poll() is None:
        return .5
    ended = p.returncode or (isinstance(p, Left) and not note(JOB["progress"]).get("done"))
    after, err = JOB["after"], JOB.get("error") or ("The helper stopped, see " + JOB["name"] if ended else None)
    if JOB["log"]:
        JOB["log"].close()
    untie()
    JOB.clear()
    JOB_LAST["text"] = err or ""
    if not err and after:
        try:
            after()
        except (RuntimeError, ValueError, OSError) as e:
            JOB_LAST["text"] = str(e)
    return None


def wait():
    """Only without a window: stay until the helper is done."""
    while JOB:
        if watch() is not None:
            time.sleep(.5)
    if JOB_LAST["text"]:
        raise RuntimeError(JOB_LAST["text"])
