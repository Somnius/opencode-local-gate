"""winsys: the few things oc.py needs from the system. The POSIX branches exist so the tests can run on Linux."""
import os
import subprocess
import time

WIN = os.name == "nt"
if WIN:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    K = ctypes.WinDLL("kernel32", use_last_error=True)
    K.OpenProcess.restype = wintypes.HANDLE
    K.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    K.CloseHandle.argtypes = (wintypes.HANDLE,)
    K.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
    K.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    K.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    NO_WINDOW, NEW_GROUP, BREAKAWAY = 0x08000000, 0x00000200, 0x01000000
else:
    import fcntl
    import signal


def spawn_hidden(cmd, logfile, env, cwd):
    """Start a program that outlives this one: no window, own process group, output to logfile."""
    with open(logfile, "ab") as log:
        kw = dict(stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=env, cwd=cwd, close_fds=True)
        if not WIN:
            return subprocess.Popen(cmd, start_new_session=True, **kw)
        try:    # out of the caller's job, or it dies with an ssh session or a terminal that closes its job
            return subprocess.Popen(cmd, creationflags=NO_WINDOW | NEW_GROUP | BREAKAWAY, **kw)
        except OSError:     # some jobs forbid leaving them (seen from a scheduled task)
            return subprocess.Popen(cmd, creationflags=NO_WINDOW | NEW_GROUP, **kw)


def _win_start(h):
    t = [wintypes.FILETIME() for _ in range(4)]
    if not K.GetProcessTimes(h, *(ctypes.byref(x) for x in t)):
        return None
    if K.WaitForSingleObject(h, 0) == 0:    # ended; the handle alone keeps it visible
        return None
    return t[0].dwHighDateTime << 32 | t[0].dwLowDateTime


def started(pid):
    """When this process started, or None if it is gone. PID and start time together name one process for good."""
    if WIN:
        h = K.OpenProcess(0x1000 | 0x100000, False, pid)    # QUERY_LIMITED_INFORMATION | SYNCHRONIZE
        if not h:
            return None
        try:
            return _win_start(h)
        finally:
            K.CloseHandle(h)
    try:
        with open(f"/proc/{pid}/stat") as f:
            s = f.read().rsplit(")", 1)[1].split()
        return None if s[0] == "Z" else int(s[19])
    except (OSError, IndexError, ValueError):
        return None


def kill(pid, start, wait=10):
    """Stop the process that had this PID and start time. True when it is gone (also if it was gone already)."""
    if start is None:       # it had ended before oc could look at it
        return True
    if WIN:
        h = K.OpenProcess(0x1000 | 0x100000 | 1, False, pid)    # and TERMINATE; the open handle pins the PID
        if not h:
            return started(pid) != start
        try:
            if _win_start(h) != start:
                return True
            K.TerminateProcess(h, 1)
            return K.WaitForSingleObject(h, int(wait * 1000)) == 0
        finally:
            K.CloseHandle(h)
    if started(pid) != start:
        return True
    os.kill(pid, signal.SIGTERM)
    end = time.monotonic() + wait
    while started(pid) == start:
        if time.monotonic() > end:
            return False
        time.sleep(0.05)
    return True


class FileLock:
    """One holder at a time across processes; the system drops it when the holder dies."""
    def __init__(self, path, wait=200, waiting=lambda: None):     # longer than starting (60 s) or stopping (140 s) can take
        self.path, self.wait, self.waiting = path, wait, waiting    # waiting() is called once, after 2 s

    def __enter__(self):
        self.f = open(self.path, "a+b")
        end, tell = time.monotonic() + self.wait, time.monotonic() + 2
        while True:
            try:
                if WIN:
                    self.f.seek(0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.monotonic() > end:
                    self.f.close()
                    raise TimeoutError(f"another oc window has been busy with the same thing for {self.wait} s; try again")
                if tell and time.monotonic() > tell:
                    self.waiting()
                    tell = None
                time.sleep(0.1)

    def __exit__(self, *a):
        if WIN:
            self.f.seek(0)
            msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
        self.f.close()


def listening(port):
    """False when nothing listens on this port, for sure. Windows needs 2 seconds to refuse a connection, a look at
    its table of listeners takes none."""
    if not WIN:
        return True         # the connection itself tells, at once
    size = wintypes.DWORD(0)
    table = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    buf = None
    for _ in range(5):      # the table can grow between asking for its size and reading it
        r = table(buf, ctypes.byref(size), False, 2, 3, 0)      # AF_INET, TCP_TABLE_OWNER_PID_LISTENER
        if r == 0 and buf is not None:
            n = int.from_bytes(buf.raw[:4], "little")           # rows of 6 DWORDs; the port is the third, big-endian
            return any(int.from_bytes(buf.raw[4 + i * 24 + 8:4 + i * 24 + 10], "big") == port for i in range(n))
        if r not in (0, 122):                                   # ERROR_INSUFFICIENT_BUFFER
            return True
        buf = ctypes.create_string_buffer(size.value + 480)
        size.value = len(buf)
    return True


def ram_mib():
    """(total, available) in MiB, or None."""
    if WIN:
        class Mem(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("load", wintypes.DWORD)] + [
                (n, ctypes.c_ulonglong) for n in ("total", "avail", "tpage", "apage", "tvirt", "avirt", "axvirt")]
        m = Mem()
        m.size = ctypes.sizeof(m)
        return (m.total >> 20, m.avail >> 20) if K.GlobalMemoryStatusEx(ctypes.byref(m)) else None
    try:
        with open("/proc/meminfo") as f:
            d = {x.split(":")[0]: int(x.split()[1]) >> 10 for x in f}
        return d["MemTotal"], d["MemAvailable"]
    except (OSError, KeyError, ValueError, IndexError):
        return None
