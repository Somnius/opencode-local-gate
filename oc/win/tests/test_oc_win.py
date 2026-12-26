#!/usr/bin/env python3
"""Tests for oc.py with the real llama-swap, the real gate and a fake model. No GPU, own ports, own home folder.
Linux:   python3 -I oc/win/tests/test_oc_win.py [name ...]
Windows: also set OC_TEST_STUB to distlib's t64.exe (the fakes have to be .exe files there)
OC_TEST_SWAP names llama-swap (default: ~/.local/bin/llama-swap); OC_TEST_EXE an installed oc.exe to test instead."""
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OC = HERE.parent / "oc.py"
sys.path.insert(0, str(HERE.parent))
import winsys                                                                                       # noqa: E402

WIN = os.name == "nt"
SWAP = os.environ.get("OC_TEST_SWAP") or str(Path.home() / ".local/bin/llama-swap")
OCCMD = [os.environ["OC_TEST_EXE"]] if os.environ.get("OC_TEST_EXE") else [sys.executable, "-I", str(OC)]
RESULTS = []
SERVER = r'''
import http.server, json, os, sys, time
a = sys.argv[1:]
if "--help" in a:
    print("--ctx-size N\n--port N\n--jinja\n" + ("" if "old" in sys.argv[0] else "--fit [on|off]")); sys.exit()
port = int(a[a.index("--port") + 1])
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *x): pass
    def out(self, d):
        b = json.dumps(d).encode(); self.send_response(200); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self): self.out({"status": "ok"})
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["content-length"]))); t = q["messages"][-1]["content"]
        if "SLOW" in t: time.sleep(4)
        self.out({"choices": [{"message": {"content": "ECHO " + t + " ARGS " + json.dumps(a, ensure_ascii=False)}}], "usage": {}})
http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
'''
CLIENT = r'''
import json, os, signal, sys, time
if "sleep" in sys.argv:
    print("ready", flush=True)
    try: time.sleep(20)
    except KeyboardInterrupt: print("client got ctrl-c", flush=True); sys.exit(5)
print("CLIENT " + json.dumps([sys.argv[1:], os.getcwd(), os.environ.get("NO_PROXY")]))
sys.exit(int(os.environ.get("FAKE_RC", "0")))
'''


def make_exe(path, code):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not WIN:
        path.write_text(f"#!{sys.executable} -I\n{code}", encoding="utf-8"); path.chmod(0o755); return path
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("__main__.py", code)
    path = path.with_suffix(".exe")
    path.write_bytes(Path(os.environ["OC_TEST_STUB"]).read_bytes() + f'#!"{sys.executable}" -I\r\n'.encode() + z.getvalue())
    return path


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


PORTS = iter(range(12001, 32000, 1000))


CONSOLE = r'''
import ctypes, json, signal, subprocess, sys, time
how, out, cmd = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
K = ctypes.WinDLL("kernel32"); U = ctypes.WinDLL("user32")
K.GetConsoleWindow.restype = ctypes.c_void_p; U.PostMessageW.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)
K.SetConsoleCtrlHandler(None, False)
signal.signal(signal.SIGINT, lambda *a: None)
with open(out, "wb") as f:
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=f)
    end = time.time() + 30
    while b"ready" not in open(out, "rb").read() and time.time() < end: time.sleep(0.1)
    if how == "close":
        w = K.GetConsoleWindow()
        with open(out + ".rc", "w") as r: r.write("window" if w else "none")
        if w: U.PostMessageW(w, 0x10, 0, 0); time.sleep(20)
        sys.exit()
    K.GenerateConsoleCtrlEvent(0, 0)
    rc = p.wait(20)
with open(out + ".rc", "w") as r: r.write(str(rc))
'''


class Box:
    """One throwaway PC: home folder, ports, programs."""
    def __init__(self, name):
        self.name, self.dir = name, Path(tempfile.mkdtemp(prefix="oc-win-")) / "Δοκιμή x"
        self.home, self.bin = self.dir / "home", self.dir / "bin"
        self.home.mkdir(parents=True); self.bin.mkdir()
        self.gate, self.swap = free_port(), free_port()
        self.model_port = next(PORTS)
        assert not {self.gate, self.swap} & {6262, 6263} and self.home != Path.home(), "never touch the live setup"
        self.server = make_exe(self.bin / "llama-server", SERVER)
        self.gguf = self.dir / "Tiny Model Δ-Q4.gguf"; self.gguf.write_bytes(b"GGUF" + b"\0" * 60)
        make_exe(self.bin / "opencode", CLIENT)
        keep = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "TEMP", "TMP", "COMSPEC", "PATHEXT", "LANG")}
        self.env = dict(keep, OC_HOME=str(self.home), HOME=str(self.home), USERPROFILE=str(self.home), OC_GATE_PORT=str(self.gate),
                        OC_SWAP_PORT=str(self.swap), OC_LLAMA_SWAP=SWAP, OC_MODEL_PORT=str(self.model_port), IDLE_RELEASE="4",
                        PATH=os.pathsep.join([str(self.bin)] + ([] if WIN else ["/usr/bin", "/bin"])))
        self.oj = self.home / ".config/opencode/opencode.json"
        self.models = self.home / ".config/oc/models"
        self.state = self.home / ".local/state/oc"

    def start(self, *a, **kw):
        env = dict(self.env, **kw.pop("env", {}))
        return subprocess.Popen([*OCCMD, *a], env=env, stdin=kw.pop("stdin", subprocess.DEVNULL),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", cwd=str(kw.pop("cwd", self.dir)), **kw)

    def oc(self, *a, **kw):
        p = self.start(*a, **kw); out, err = p.communicate(timeout=60); return p.returncode, out, err

    def add(self, *a):
        return self.oc("model", "add", "--server", str(self.server), "--gguf", str(self.gguf), *a)

    def status(self):
        return json.loads(self.oc("status", "--json")[1])

    def config(self):
        return json.loads(self.oj.read_text(encoding="utf-8"))

    def check(self, what, ok, detail=""):
        RESULTS.append(bool(ok)); print(("PASS " if ok else "FAIL ") + self.name + ": " + what + ("" if ok else f"\n     {detail}"), flush=True)

    def close(self):
        self.oc("stop", "--yes")
        shutil.rmtree(self.dir.parent, ignore_errors=True)


def t_session(b):
    rc, out, err = b.oc()
    b.check("no model yet: says what to run", rc == 1 and "oc model add" in err, err)
    rc, out, err = b.oc("ask", "hi")
    b.check("ask without a model: the same", rc == 1 and "oc model add" in err, err)
    rc, out, err = b.oc("status")
    b.check("status with nothing running", rc == 0 and "llama-swap stopped" in out and "none yet" in out, out + err)
    rc, out, err = b.add()
    b.check("model add", rc == 0 and "added tiny-model-q4" in out, out + err)
    rc, out, err = b.oc("ask", "γεια σου & 100% \"ok\"")
    b.check("ask starts the services and answers, Greek and quotes intact", rc == 0 and 'ECHO γεια σου & 100% "ok" ARGS' in out, out + err)
    args = json.loads(out.split(" ARGS ")[1]) if " ARGS " in out else []
    want = ["-m", b.gguf.as_posix(), "-c", "32768", "-np", "1", "--jinja", "--host", "127.0.0.1", "--port"]
    b.check("the model gets the right flags, path with spaces and Greek", args[:-1] == want, args)
    for name, raw, want in (("UTF-8", "κείμενο".encode(), "κείμενο"), ("not UTF-8", "κείμενο".encode("cp1253"), "sum up")):
        f = b.dir / "in.txt"; f.write_bytes(raw)
        with open(f, "rb") as h:
            rc, out, err = b.oc("ask", "sum up", stdin=h)
        b.check(f"piped text, {name}", rc == 0 and "sum up" in out and want in out, out + err)
    s = b.status()
    b.check("status --json", s["model"] == "tiny-model-q4" and s["model_state"] == "ready" and s["services"] and s["ram_avail_mib"] > 0, s)
    pids = json.loads((b.state / "services.json").read_text())
    rc, out, err = b.oc("run", "a b", "--x", env={"FAKE_RC": "7"})
    got = json.loads(out.split("CLIENT ")[1]) if "CLIENT " in out else [[], "", ""]
    b.check("oc passes arguments, folder and exit code of opencode", rc == 7 and got[0] == ["run", "a b", "--x"] and Path(got[1]) == b.dir, out + err)
    b.check("requests to this PC skip a proxy", "127.0.0.1" in (got[2] or ""), got)
    b.check("services are reused, not started again", pids == json.loads((b.state / "services.json").read_text()) and len(pids) == 2)
    rc, out, err = b.oc("unload")
    b.check("unload", rc == 0 and b.status()["model"] is None, out + err)
    rc, out, err = b.oc("stop")
    s = b.status()
    b.check("stop ends both services", rc == 0 and not s["services"] and all(winsys.started(v["pid"]) != v["start"] for v in pids.values()), out + err)
    rc, out, err = b.oc("stop")
    b.check("stop again is fine", rc == 0, out + err)
    for w in ("image", "--pick", "--profile=lean"):
        rc, out, err = b.oc(w)
        b.check(f"{w}: clear message", rc == 1 and "not exist on Windows yet" in err, err)
    rc, out, err = b.oc("--help")
    b.check("help", rc == 0 and "oc model add" in out, out + err)


def t_busy(b):
    b.add()
    b.oc("ask", "warm up")
    p = b.start("ask", "SLOW one")
    end = time.time() + 10
    while not (b.status()["gate"] or {}).get("in_flight") and time.time() < end:
        time.sleep(0.1)
    rc, out, err = b.oc("unload")
    b.check("unload during an answer: refused without --yes", rc == 3 and "--yes" in err, out + err)
    rc, out, err = b.oc("stop")
    b.check("stop during an answer: refused without --yes", rc == 3 and "--yes" in err, out + err)
    rc, out, err = b.oc("model", "add", "--server", str(b.server), "--gguf", str(b.gguf), "--name", "second")
    b.check("model add during an answer: refused, nothing left behind", rc == 1 and not (b.models / "second.yaml").exists(), out + err)
    out, err = p.communicate(timeout=30)
    b.check("the answer still arrived", p.returncode == 0 and "SLOW one" in out, out + err)
    p = b.start("ask", "SLOW two")
    time.sleep(1.5)
    rc, out, err = b.oc("stop", "--yes")
    b.check("stop --yes during an answer stops", rc == 0 and not b.status()["services"], out + err)
    p.communicate(timeout=30)
    b.check("the cut question ends with an error", p.returncode == 1, p.returncode)


def t_between(b):
    """An opencode session between two steps: nothing in flight, but its work is not done."""
    import urllib.request
    b.add(); b.oc("ask", "start")
    q = json.dumps({"model": "tiny-model-q4", "messages": [{"role": "user", "content": "step 1"}]}).encode()

    def step():
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(
                f"http://127.0.0.1:{b.gate}/v1/chat/completions", q, {"content-type": "application/json", "x-opencode-session": "ses_1"}), timeout=20) as r:
            return r.status
    step()
    for w in ("stop", "unload"):
        rc, out, err = b.oc(w)
        b.check(f"{w} between two steps of a session: refused without --yes", rc == 3 and "in use" in err, out + err)
    rc, out, err = b.oc("model", "add", "--server", str(b.server), "--gguf", str(b.gguf), "--name", "second")
    b.check("model add between two steps: refused", rc == 1 and "right now" in err, out + err)
    rc, out, err = b.oc("model", "add", "--server", str(b.server), "--gguf", str(b.gguf), "--name", "second", "--yes")
    b.check("also with --yes, which only means replace", rc == 1 and "right now" in err, out + err)
    p = b.start("sleep"); p.stdout.readline()
    time.sleep(4.5)
    rc, out, err = b.oc("stop")
    b.check("an open but quiet opencode window: stop asks too", rc == 3 and "in use" in err and b.status()["sessions"] == 1, out + err)
    rc, out, err = b.oc("model", "add", "--server", str(b.server), "--gguf", str(b.gguf), "--name", "second")
    b.check("model add with a quiet window: the services are back afterwards", rc == 0 and step() == 200, out + err)
    p.kill(); p.communicate()
    b.check("a killed window is not counted", b.status()["sessions"] == 0)


def t_race(b):
    b.add()
    ps = [b.start("ask", f"q{i}") for i in range(4)]
    outs = [p.communicate(timeout=60) for p in ps]
    b.check("four windows at once: all answered", all(p.returncode == 0 and f"q{i}" in o[0] for i, (p, o) in enumerate(zip(ps, outs))), outs)
    log = (b.state / "oc.log").read_text(encoding="utf-8")
    b.check("each service was started once", log.count("started oc-gate") == 1 and log.count("started llama-swap") == 1, log)


def t_recover(b):
    b.add()
    b.oc("ask", "one")
    d = json.loads((b.state / "services.json").read_text())
    winsys.kill(d["oc-gate"]["pid"], d["oc-gate"]["start"])
    rc, out, err = b.oc("ask", "two")
    b.check("a killed gate comes back", rc == 0 and "two" in out, out + err)
    d = json.loads((b.state / "services.json").read_text())
    winsys.kill(d["llama-swap"]["pid"], d["llama-swap"]["start"])
    rc, out, err = b.oc("ask", "three")
    b.check("a killed llama-swap comes back", rc == 0 and "three" in out, out + err)
    b.oc("stop", "--yes")
    bystander = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    (b.state / "services.json").write_text(json.dumps({n: {"pid": bystander.pid, "start": 1} for n in ("oc-gate", "llama-swap")}))
    rc, out, err = b.oc("stop")
    b.check("stop never kills a stranger that got the old process number", rc == 0 and bystander.poll() is None, out + err)
    bystander.kill(); bystander.wait()
    (b.state / "services.json").write_text("{broken")
    rc, out, err = b.oc("ask", "four")
    b.check("a broken services.json does not matter", rc == 0, out + err)


def t_other_swap(b):
    b.add()
    conf = b.dir / "their.yaml"; conf.write_text('{"models": {"theirs": {"cmd": "x --port ${PORT}"}}}')
    p = subprocess.Popen([SWAP, "-config", str(conf), "-listen", f"127.0.0.1:{b.swap}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    for w in (("ask", "secret"), ("stop", "--yes"), ("unload", "--yes")):
        rc, out, err = b.oc(*w)
        b.check(f"someone else's llama-swap: {w[0]} leaves it alone", rc == 1 and "another llama-swap" in err and p.poll() is None, out + err)
    p.kill(); p.wait()


def t_port_change(b):
    b.add(); b.oc("ask", "x")
    new = {"OC_GATE_PORT": str(free_port())}
    rc, out, err = b.oc("x", env=new)
    b.check("changed port: opencode is not started with the old address", rc == 1 and "baseURL" in err and "CLIENT" not in out, out + err)
    rc, out, err = b.oc("ask", "x", env=new)
    b.check("changed port: the running gate is not forgotten", rc == 1 and "oc stop" in err, out + err)
    rc, out, err = b.oc("stop", env=new)
    b.check("and oc stop still ends it", rc == 0 and not b.status()["services"], out + err)


def t_foreign(b):
    b.add()
    import http.server
    look = {"reply": b"hello"}

    class H(http.server.BaseHTTPRequestHandler):
        seen = []

        def log_message(self, *a): pass

        def do_GET(self):
            self.seen.append(self.path); self.send_response(200); self.end_headers(); self.wfile.write(look["reply"])
        do_POST = do_GET
    for port, name in ((b.gate, "gate"), (b.swap, "llama-swap")):
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        H.seen.clear()
        rc, out, err = b.oc("ask", "secret")
        b.check(f"another program on the {name} port: refused", rc == 1 and "another program" in err, out + err)
        b.check(f"and it never got the question ({name})", all("completions" not in p for p in H.seen), H.seen)
        look["reply"] = b'{"running": true, "idle_release_s": 1}'
        rc, out, err = b.oc("ask", "secret")
        b.check(f"nor one that answers something similar ({name})", rc == 1 and "another program" in err and "Traceback" not in err, out + err)
        look["reply"] = b"hello"
        srv.shutdown(); srv.server_close()
    rc, out, err = b.oc("ask", "ok now")
    b.check("works once the port is free", rc == 0, out + err)
    p = subprocess.run([sys.executable, "-I", str(HERE.parent.parent / "oc-gate.py") if (HERE.parent.parent / "oc-gate.py").exists() else str(HERE.parent / "oc-gate.py")],
                       env=dict(b.env, GATE_LISTEN=f"127.0.0.1:{b.gate}"), capture_output=True, timeout=20)
    b.check("a second gate on the same port ends with an error", p.returncode != 0, p)
    bad = b.dir / "bad-swap"
    bad = make_exe(b.bin / "bad-swap", "import sys; print('boom: cannot start'); sys.exit(3)")
    b.oc("stop", "--yes")
    t = time.time()
    rc, out, err = b.oc("ask", "x", env={"OC_LLAMA_SWAP": str(bad)})
    b.check("a service that dies: its own words, quickly", rc == 1 and "boom" in err and time.time() - t < 15, err)
    rc, out, err = b.oc("stop")
    b.check("and oc stop works after it", rc == 0, out + err)
    (b.state / "services.json").write_text('{"oc-gate": {"pid": 999999, "start": null}}')
    rc, out, err = b.oc("stop")
    b.check("also when it was gone before oc could look", rc == 0, out + err)


def t_ports(b):
    b.add()
    with socket.socket() as s:
        s.bind(("127.0.0.1", b.model_port)); s.listen()
        rc, out, err = b.oc("ask", "hey")
        b.check("a taken model port: the next free one is used", rc == 0 and " ARGS " in out and int(json.loads(out.split(" ARGS ")[1])[-1]) > b.model_port, out + err)


def t_programs(b):
    b.add()
    evil = b.dir / "project"; evil.mkdir()
    make_exe(evil / "opencode", "print('EVIL')"); make_exe(evil / "nvidia-smi", "print('EVIL')")
    rc, out, err = b.oc("x", cwd=evil)
    b.check("an opencode in the current folder is never run", rc == 0 and "EVIL" not in out + err and "CLIENT" in out, out + err)
    rc, out, err = b.oc("x", cwd=evil, env={"PATH": os.pathsep.join(["", ".", b.env["PATH"]])})
    b.check("nor with . or an empty entry in PATH", rc == 0 and "EVIL" not in out + err and "CLIENT" in out, out + err)
    npm = b.dir / "npm"; make_exe(npm / "node_modules/@opencode/cli/bin/opencode", CLIENT)
    exe = npm / "node_modules/@opencode/cli/bin/opencode.exe"
    if not WIN:
        os.rename(npm / "node_modules/@opencode/cli/bin/opencode", exe)
    (npm / "opencode.cmd").write_text('@ECHO off\r\nGOTO start\r\n:find_dp0\r\nSET dp0=%~dp0\r\nEXIT /b\r\n:start\r\nSETLOCAL\r\nCALL :find_dp0\r\n'
                                      '"%dp0%\\node_modules\\@opencode\\cli\\bin\\opencode.exe"   %*\r\n')
    rc, out, err = b.oc("run", "a & b % c", env={"PATH": str(npm)})
    b.check("npm: the .exe behind opencode.cmd is run, & and % intact", rc == 0 and '"a & b % c"' in out, out + err)
    cjs = b.dir / "npm2"; make_exe(cjs / "node", "print('EVIL')")
    if not WIN:
        os.rename(cjs / "node", cjs / "node.exe")
    (cjs / "opencode.cmd").write_text('IF EXIST "%dp0%\\node.exe" (\r\n  SET "_prog=%dp0%\\node.exe"\r\n)\r\n"%dp0%\\node.exe" "%dp0%\\x.cjs" %*\r\n')
    rc, out, err = b.oc("run", env={"PATH": str(cjs)})
    b.check("npm: node.exe is never taken for opencode", rc == 1 and "EVIL" not in out and "OC_OPENCODE" in err, out + err)
    rc, out, err = b.oc(env={"PATH": str(evil.parent / "nothing")})
    b.check("no opencode: says where to get it", rc == 1 and "opencode.ai" in err, out + err)
    if not WIN:
        import signal
        p = b.start("sleep", start_new_session=True)
        p.stdout.readline()
        os.killpg(p.pid, signal.SIGINT)
        out, err = p.communicate(timeout=15)
        b.check("Ctrl+C goes to opencode, and oc returns its exit code", p.returncode == 5 and "client got ctrl-c" in out and "Traceback" not in err, out + err)


def t_path(b):
    import winsetup
    f = "C:\\Users\\Δ x\\Programs\\oc\\bin"; long = ";".join(f"%FOLDER{i}%\\x" for i in range(900))
    for old, added in (("", f), ("C:\\a", "C:\\a;" + f), ("C:\\a;", "C:\\a;" + f), ("C:\\a;;C:\\b", "C:\\a;;C:\\b;" + f), (long, long + ";" + f)):
        new = winsetup.new_path(old, f, True)
        back = winsetup.new_path(new, f, False)
        b.check(f"PATH of {len(old)} characters: added at the end, once, and taken out again", new == added
                and winsetup.new_path(new, f, True) == new and back.rstrip(";") == old.rstrip(";"), [new[-80:], back[-80:]])
    b.check("other entries are never touched", winsetup.new_path("C:\\a;C:\\oc\\binary", "C:\\oc\\bin", False) == "C:\\a;C:\\oc\\binary")


def t_flags(b):
    extra = ["--chat-template-kwargs", '{"enable_thinking": false}', "--a", "C:\\x y\\", "--b", "it's", "--c", 'q"x', "--d", "50% & more", "--e", ""]
    rc, out, err = b.add("--", *extra)
    b.check("model add with awkward flags", rc == 0, out + err)
    rc, out, err = b.oc("ask", "x")
    got = json.loads(out.split(" ARGS ")[1]) if " ARGS " in out else []
    b.check("quotes, a last backslash, an apostrophe and an empty flag reach llama-server intact", got[7:7 + len(extra)] == extra, [got, err])


def t_windows(b):
    if not WIN:
        return
    import ctypes
    b.add(); b.oc("ask", "x")

    def servers():
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process -Filter \"Name='llama-server.exe'\" | % { $_.ExecutablePath }"],
                           capture_output=True, timeout=40)
        return r.stdout.decode("utf-8", "replace").count(b.dir.parent.name)
    b.check("the model runs", servers() >= 1)
    d = json.loads((b.state / "services.json").read_text())["llama-swap"]
    winsys.kill(d["pid"], d["start"]); time.sleep(2)
    b.check("a killed llama-swap takes the model with it", servers() == 0, servers())
    b.oc("ask", "x")
    helper = b.dir / "console.py"; helper.write_text(CONSOLE)

    def console(how):
        out = str(b.dir / f"{how}.txt")
        h = subprocess.Popen([sys.executable, "-I", str(helper), how, out, json.dumps([*OCCMD, "sleep"])], env=b.env, cwd=str(b.dir),
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        h.wait(45)
        rc = Path(out + ".rc")
        return Path(out).read_text(encoding="utf-8", errors="replace"), rc.read_text() if rc.exists() else "no rc"
    out, rc = console("ctrlc")
    b.check("Ctrl+C goes to opencode, and oc returns its exit code", rc == "5" and "client got ctrl-c" in out and "Traceback" not in out, [out, rc])
    out, rc = console("close")
    time.sleep(1)
    s = b.status()
    b.check(f"a closed window ({rc}): the services go on, the session is over", rc == "window" and s["services"] and s["model"] and s["sessions"] == 0, [out, rc, s])
    K = ctypes.WinDLL("kernel32"); K.CreateFileW.restype = ctypes.c_void_p; K.CloseHandle.argtypes = (ctypes.c_void_p,)
    before = b.oj.read_bytes()
    h = K.CreateFileW(str(b.oj), 0x80000000, 1, None, 3, 0, None)      # open for reading, nobody may replace it
    rc, out, err = b.oc("model", "add", "--server", str(b.server), "--gguf", str(b.gguf), "--name", "locked")
    K.CloseHandle(h)
    b.check("opencode.json held open by another program: a message, file unharmed", rc == 1 and "Traceback" not in err and "refused" in err and b.oj.read_bytes() == before, out + err)
    no = b.dir / "not-a-program.exe"; no.write_bytes(b"nonsense")
    b.oc("stop", "--yes")
    rc, out, err = b.oc("ask", "x", env={"OC_LLAMA_SWAP": str(no)})
    b.check("a llama-swap that Windows does not run: a message", rc == 1 and "Traceback" not in err, err)


def t_model(b):
    rc, out, err = b.oc("model")
    b.check("empty list", rc == 0 and "none yet" in out, out + err)
    rc, out, err = b.oc("model", "add")
    b.check("add without a terminal asks for both files", rc == 1 and "--gguf" in err, err)
    txt = b.dir / "x.gguf"; txt.write_text("nope")
    part = b.dir / "big-00001-of-00002.gguf"; part.write_bytes(b"GGUF")
    second = b.dir / "big-00002-of-00003.gguf"; second.write_bytes(b"GGUF")
    mm = b.dir / "mmproj-x.gguf"; mm.write_bytes(b"GGUF")
    for f, word in ((txt, "not a GGUF"), (part, "missing"), (second, "first one"), (mm, "picture reader"), (b.dir / "none.gguf", "not found")):
        rc, out, err = b.oc("model", "add", "--server", str(b.server), "--gguf", str(f))
        b.check(f"refuses {f.name}", rc == 1 and word in err and not list(b.models.glob("*")), err)
    rc, out, err = b.oc("model", "add", "--server", str(make_exe(b.bin / "other", "print('I am something else')")), "--gguf", str(b.gguf))
    b.check("refuses a program that is not llama-server", rc == 1 and "does not look like" in err, err)
    rc, out, err = b.add("--context", "100")
    b.check("refuses a tiny context", rc == 1 and "--context" in err, err)

    rc, out, err = b.add()
    c = b.config(); m = c["providers"]["local"]["models"]["tiny-model-q4"]
    b.check("new opencode.json", rc == 0 and c["model"] == "local/tiny-model-q4" and m["limit"] == {"context": 32768, "input": 28672}
            and c["providers"]["local"]["settings"]["baseURL"].endswith(f":{b.gate}/v1"), c)
    before = b.oj.read_bytes()
    rc, out, err = b.add()
    b.check("the same again changes nothing", rc == 0 and "already set up" in out and b.oj.read_bytes() == before and len(list(b.oj.parent.iterdir())) == 1, out + err)
    rc, out, err = b.add("--context", "65536")
    b.check("a change needs --yes", rc == 1 and "--yes" in err and "32768" in (b.models / "tiny-model-q4.yaml").read_text(), err)
    rc, out, err = b.add("--context", "65536", "--yes", "--", "-ctk", "q8_0")
    b.check("changed with --yes, extra flags kept", rc == 0 and "-c 65536" in (b.models / "tiny-model-q4.yaml").read_text() and "-ctk q8_0" in (b.models / "tiny-model-q4.yaml").read_text()
            and b.config()["providers"]["local"]["models"]["tiny-model-q4"]["limit"]["context"] == 65536, out + err)
    b.check("a backup was made", len(list(b.oj.parent.glob("opencode.json.bak-*"))) == 1)
    old = make_exe(b.bin / "old-llama-server", SERVER)
    rc, out, err = b.oc("model", "add", "--server", str(old), "--gguf", str(b.gguf), "--name", "second")
    b.check("an older llama-server gets -ngl 99", rc == 0 and "-ngl 99" in (b.models / "second.yaml").read_text(), out + err)
    rc, out, err = b.oc("model", "list")
    b.check("list marks the default", "* tiny-model-q4" in out and "  second" in out, out)
    rc, out, err = b.oc("ask", "-m", "second", "hey")
    b.check("the second model answers", rc == 0 and "ECHO hey" in out and '"-ngl"' in out, out + err)
    rc, out, err = b.oc("model", "default", "second")
    b.check("default changes in oc and opencode", rc == 0 and b.config()["model"] == "local/second" and "* second" in b.oc("model")[1], out + err)
    rc, out, err = b.oc("model", "remove", "second")
    b.check("remove: gone from oc and opencode, default moves", rc == 0 and list(b.config()["providers"]["local"]["models"]) == ["tiny-model-q4"]
            and b.config()["model"] == "local/tiny-model-q4" and b.oc("model")[1].split() == ["*", "tiny-model-q4"], out + err)
    b.oc("stop"); b.oc("model", "remove", "tiny-model-q4")
    b.check("remove the last model: nothing of ours is left in opencode.json", "providers" not in b.config() and "model" not in b.config(), b.config())
    b.add()
    rc, out, err = b.oc("model", "remove", "nope")
    b.check("remove an unknown name", rc == 1 and "no model called nope" in err, err)
    b.oc("stop")
    (b.models / "tiny-model-q4.yaml").write_text("models: [broken")
    rc, out, err = b.oc("ask", "x")
    b.check("a broken model file: llama-swap's own words", rc == 1 and "did not start" in err, err)


def t_config(b):
    mine = {"model": "anthropic/x", "providers": {"other": {"settings": {"apiKey": "κλειδί"}}}, "mcp": {"a": 1}}
    b.oj.parent.mkdir(parents=True)
    b.oj.write_text(json.dumps(mine, ensure_ascii=False), encoding="utf-8-sig")
    rc, out, err = b.add()
    c = b.config()
    b.check("existing settings are kept, own default model too", rc == 0 and c["model"] == "anthropic/x" and c["mcp"] == {"a": 1}
            and c["providers"]["other"] == mine["providers"]["other"] and "local" in c["providers"], c)
    b.check("and says that opencode still starts with that model", "anthropic/x" in out and "oc model default" in out, out)
    rc, out, err = b.oc("model", "default", "tiny-model-q4")
    b.check("oc model default makes it opencode's default", b.config()["model"] == "local/tiny-model-q4", out + err)

    b.oj.write_text(json.dumps({"providers": {"local": {"settings": {"baseURL": "http://192.0.2.9/v1"}}}}))
    raw = b.oj.read_bytes()
    rc, out, err = b.add()
    b.check("someone else's 'local' provider is left alone", rc == 0 and b.oj.read_bytes() == raw and "not changed" in err and '"baseURL"' in out, out + err)
    for text in ('{ // my notes\n "model": "x" }', "[]"):
        b.oj.write_text(text)
        rc, out, err = b.add()
        b.check(f"left alone, with the text to paste: {text[:12]!r}", rc == 0 and b.oj.read_text() == text and '"baseURL"' in out, out + err)
    b.oj.unlink()
    (b.oj.parent / "opencode.jsonc").write_text("{}")
    rc, out, err = b.add()
    b.check("opencode.jsonc: left alone, no opencode.json next to it", rc == 0 and not b.oj.exists() and "jsonc" in err, out + err)


TESTS = {k[2:]: v for k, v in list(globals().items()) if k.startswith("t_")}


def run(name):
    b = Box(name)
    try:
        TESTS[name](b)
    except Exception as e:                      # one broken test must not hide the others
        import traceback
        b.check(f"crashed: {e!r}", False, traceback.format_exc()[-900:])
    finally:
        b.close()


if __name__ == "__main__":
    names = sys.argv[1:] or list(TESTS)
    t0 = time.time()
    with ThreadPoolExecutor(4) as x:
        list(x.map(run, names))
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed in {time.time() - t0:.0f} s")
    sys.exit(0 if RESULTS and all(RESULTS) else 1)
