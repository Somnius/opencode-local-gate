#!/usr/bin/env python3
"""oc: opencode on a local model, for Windows. The model loads on the first question and is unloaded when idle.

  oc [opencode args...]      open opencode (starts what it needs)
  oc ask "prompt"            one question to the local model, answer on stdout (piped text is appended)
  oc model add               add a model: a llama-server.exe and a .gguf file (oc model add --help)
  oc model [list]            the models oc knows
  oc model default NAME      use this model by default
  oc model remove NAME       forget a model (its files stay)
  oc status [--json]         services, running model, queue, graphics memory, RAM
  oc unload                  free the graphics card now; the next question loads the model again
  oc stop                    unload and stop the background services
  oc log                     follow the logs (Ctrl+C to leave)
  oc help                    this text

How it fits together:
  opencode -> oc-gate 127.0.0.1:6262 (one session at a time) -> llama-swap 127.0.0.1:6263 (one model at a time)
  -> llama-server on a port llama-swap picks.
The model is unloaded after 5 minutes without a question. The two services are small and keep running until oc stop
or the next restart of Windows. Nothing listens outside this PC.
"""
import argparse
import http.client
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import winsys                                                                                       # noqa: E402

WIN = winsys.WIN
APP = Path(__file__).resolve().parent
HOME = Path(os.environ.get("OC_HOME") or Path.home())
CONF = HOME / ".config" / "oc"
MODELS = CONF / "models"        # one llama-swap file per model; the name of the file is the name of the model
SETTINGS = CONF / "oc.json"
STATE = HOME / ".local" / "state" / "oc"
SERVICES = STATE / "services.json"
SESSIONS = STATE / "sessions"    # one file per open opencode window: its PID, holding its start time
GATE_PORT = int(os.environ.get("OC_GATE_PORT") or 6262)
SWAP_PORT = int(os.environ.get("OC_SWAP_PORT") or 6263)
MODEL_PORT = int(os.environ.get("OC_MODEL_PORT") or 10001)      # the models get this port and the ones after it
TTL = 300                       # seconds without a request before llama-swap unloads the model
NOT_HERE = {"classify", "image", "video", "setup", "tty", "gui", "guard", "monitor", "--pick", "--native", "--profile"}
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")


class Stop(Exception):
    """A message for the user; oc prints it and ends with this exit code."""
    code = 1


class InUse(Stop):
    code = 3        # the setup waits for this one, and goes on after others


def say(*a):
    print("oc:", *a, file=sys.stderr, flush=True)


def log(msg):
    with open(STATE / "oc.log", "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")


def confirm(question):
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    try:
        return input(f"oc: {question} [y/N] ").strip().lower().startswith("y")
    except EOFError:        # Windows calls NUL a terminal
        return False


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return default
    except ValueError as e:
        raise Stop(f"{path} is not valid JSON ({e}). Fix or delete it.")


def write_text(path, text):
    """Whole file or nothing: a crash never leaves half a config."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    try:
        for i in range(10):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:     # Windows: another program is reading the file at this moment
                if i == 9:
                    raise
                time.sleep(0.2)
    finally:
        tmp.unlink(missing_ok=True)


def to_json(d):
    return json.dumps(d, indent=2, ensure_ascii=False) + "\n"


# ---- programs: always a full path, never the current folder (a cloned project may hold its own opencode.exe)

def find_program(name):
    for d in os.environ.get("PATH", "").split(os.pathsep):
        d = d.strip('"')
        if not os.path.isabs(d):
            continue
        p = Path(d) / (name + ".exe" if WIN else name)
        if p.is_file():
            return p
        shim = Path(d) / (name + ".cmd")
        if shim.is_file():      # npm: start the .exe it points to; cmd.exe would mangle % and & in arguments
            m = re.search(r'"%~?dp0%?\\?([^"%]*\b' + re.escape(name) + r'\.exe)"',      # not the node.exe some shims name
                          shim.read_text(encoding="utf-8", errors="replace"))
            if m and (Path(d) / m[1].replace("\\", "/")).is_file():
                return (Path(d) / m[1].replace("\\", "/")).resolve()
    return None


def env_program(var):
    v = os.environ.get(var)
    if v and not (os.path.isabs(v) and os.path.isfile(v)):
        raise Stop(f"{var} must be the full path of a program: {v}")
    return Path(v) if v else None


def opencode():
    p = env_program("OC_OPENCODE") or find_program("opencode")
    own = HOME / ".opencode" / "bin" / ("opencode.exe" if WIN else "opencode")
    p = p or (own if own.is_file() else None)
    if not p:
        raise Stop("opencode was not found. Install version 2.6 or newer from https://opencode.ai, open a new "
                   "window and try again. If it is installed, set OC_OPENCODE to the full path of opencode.exe.")
    return p


def llama_swap():
    p = env_program("OC_LLAMA_SWAP")
    if not p:
        p = APP.parent / "llama-swap" / ("llama-swap.exe" if WIN else "llama-swap")
        if not p.is_file():
            raise Stop(f"{p} is missing. Install oc again.")
    return p


def child_env(**extra):
    """The environment for programs oc starts. Requests to this PC must not go through a company proxy."""
    e = dict(os.environ, **extra)
    keep = [x for x in (e.get("NO_PROXY") or e.get("no_proxy") or "").split(",") if x]
    e["NO_PROXY"] = ",".join(keep + [x for x in ("127.0.0.1", "localhost") if x not in keep])
    if not WIN:
        e["no_proxy"] = e["NO_PROXY"]       # Windows has one variable for both spellings
    return e


# ---- the two services

def lock(name):
    return winsys.FileLock(STATE / name, waiting=lambda: say("waiting for another oc window"))


def http_json(port, path, method="GET", timeout=6):    # Windows takes about 2 s to say that a port is closed
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        c.request(method, path)
        r = c.getresponse()
        body = r.read(1 << 20)
        return r.status, json.loads(body) if body[:1] in (b"{", b"[") else None
    finally:
        c.close()


def ask_service(port, path, ours):
    """What our service answers; None if nothing listens. Something else on the port is an error: prompts go there."""
    if not winsys.listening(port):
        return None
    try:
        st, d = http_json(port, path)
    except ConnectionRefusedError:
        return None
    except TimeoutError:        # not "nothing there": a second copy would only make oc lose track of the first
        raise Stop(f"the program on port {port} of this PC does not answer. If the PC is very busy, try again in a "
                   "moment; otherwise restart Windows.")
    except (OSError, http.client.HTTPException, ValueError):
        st, d = 0, None
    if st == 200 and isinstance(d, dict) and ours(d):
        return d
    raise Stop(f"another program is using port {port} on this PC. Close it, or set OC_GATE_PORT / OC_SWAP_PORT.")


def gate_status():
    return ask_service(GATE_PORT, "/gate/status", lambda d: isinstance(d.get("waiting"), list)
                       and {"holder", "in_flight", "idle_s", "idle_release_s"} <= d.keys())


def running_models():
    d = ask_service(SWAP_PORT, "/running", lambda d: isinstance(d.get("running"), list)
                    and all(isinstance(m, dict) for m in d["running"]))
    if d is None:
        return None
    s = read_services().get("llama-swap")
    if not (s and s["start"] and winsys.started(s["pid"]) == s["start"]):      # not started by us: do our models live there?
        _, m = http_json(SWAP_PORT, "/v1/models")
        ids = {x.get("id") for x in (m or {}).get("data") or []}
        if not ids & set(model_names()):
            raise Stop(f"another llama-swap is using port {SWAP_PORT} on this PC. Close it, or set OC_SWAP_PORT.")
    return [(m.get("model"), m.get("state")) for m in d["running"]]


def tail(path, n):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 65536))
            return f.read().decode("utf-8", "replace").splitlines()[-n:]
    except OSError:
        return []


def start_one(name, cmd, up, env=None):
    logfile = STATE / f"{name}.log"
    if logfile.exists() and logfile.stat().st_size > 5 << 20:
        try:
            os.replace(logfile, logfile.with_suffix(".old.log"))
        except OSError:
            pass        # still open somewhere; keep writing to it
    d = read_services()
    old = d.get(name)
    if old and old["start"] and winsys.started(old["pid"]) == old["start"]:
        raise Stop(f"{name} already runs, but on another port. Did OC_GATE_PORT or OC_SWAP_PORT change? Run oc stop first.")
    p = winsys.spawn_hidden([str(x) for x in cmd], logfile, child_env(**(env or {})), str(STATE))
    try:
        d[name] = {"pid": p.pid, "start": winsys.started(p.pid)}
        write_text(SERVICES, to_json(d))
        end = time.monotonic() + 30
        while up() is None:
            if p.poll() is not None or time.monotonic() > end:
                raise Stop(f"{name} did not start. The end of {logfile}:\n  " + "\n  ".join(tail(logfile, 8)))
            time.sleep(0.1)
    except BaseException:       # also Ctrl+C: never leave a service behind that oc stop does not know
        p.kill()
        raise
    log(f"started {name} pid {p.pid}")


def read_services():
    try:
        d = json.loads(SERVICES.read_text(encoding="utf-8"))
        return {k: v for k, v in d.items() if isinstance(v, dict) and isinstance(v.get("pid"), int) and "start" in v}
    except (OSError, ValueError, AttributeError):
        return {}


def model_ports():
    """The first port of a free row, one for each model: llama-swap does not check whether a port is taken."""
    n = max(1, len(model_names()))
    for first in range(MODEL_PORT, MODEL_PORT + 1000, 50):
        try:
            for port in range(first, first + n):
                with socket.socket() as s:
                    if WIN:
                        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                    s.bind(("127.0.0.1", port))
            return first
        except OSError:
            continue
    raise Stop(f"no free ports from {MODEL_PORT} on for the models")


def services_up():
    if gate_status() is not None and running_models() is not None:
        return
    say("starting the local services")
    with lock("start.lock"):    # two windows opened at once start each service only once
        if running_models() is None:
            base = STATE / "llama-swap.yaml"        # JSON is valid YAML
            write_text(base, to_json({"startPort": model_ports(), "globalTTL": TTL, "healthCheckTimeout": 300,
                                      "unloadTimeout": 60, "logLevel": "info"}))
            start_one("llama-swap", [llama_swap(), "-config", base, "-config-dir", MODELS,
                                     "-listen", f"127.0.0.1:{SWAP_PORT}"], running_models)
        if gate_status() is None:
            start_one("oc-gate", [sys.executable, "-I", gate_script()], gate_status,
                      {"GATE_LISTEN": f"127.0.0.1:{GATE_PORT}", "UPSTREAM": f"http://127.0.0.1:{SWAP_PORT}"})


def script(name):
    """oc-gate.py and oc-ask.py: next to oc.py when installed, one folder up in the repository."""
    return next((p for p in (APP / name, APP.parent / name) if p.is_file()), APP / name)


def gate_script():
    return script("oc-gate.py")


def busy():
    """Answering, or an opencode session is between two steps of its work (it runs a tool, then asks again)."""
    g = gate_status()
    return bool(g and (g["in_flight"] or g["waiting"]
                       or g["holder"] and g["idle_s"] is not None and g["idle_s"] < g["idle_release_s"]))


def open_sessions():
    """How many opencode windows started by oc are open."""
    n = 0
    for f in SESSIONS.glob("*"):
        try:
            alive = winsys.started(int(f.name)) == int(f.read_text())
        except (OSError, ValueError):
            alive = False
        if alive:
            n += 1
        else:
            f.unlink(missing_ok=True)
    return n


def unload():
    if running_models():
        say("unloading the model")
        try:
            st, _ = http_json(SWAP_PORT, "/api/models/unload", "POST", timeout=120)
        except (OSError, http.client.HTTPException) as e:
            raise Stop(f"the model could not be unloaded: {e}")
        if st != 200:
            raise Stop(f"the model could not be unloaded: llama-swap answered {st}")
        log("unloaded")


def stop_services():
    """Gate first, so no new question arrives while the model is being unloaded."""
    with lock("start.lock"):
        d = read_services()
        for name, up in (("oc-gate", gate_status), ("llama-swap", running_models)):
            if name == "llama-swap":
                try:
                    unload()
                except Stop as e:
                    say(e)
            s = d.pop(name, None)
            if s and not winsys.kill(s["pid"], s["start"]):
                raise Stop(f"{name} (process {s['pid']}) does not stop. If it was started in an administrator window, "
                           "run oc stop there, or restart Windows.")
            write_text(SERVICES, to_json(d))
            if up() is not None:
                exe = "llama-swap.exe" if name == "llama-swap" else "python.exe (command line: oc-gate.py)"
                raise Stop(f"{name} still runs, but oc has lost track of it. End {exe} in Task Manager, on the "
                           "Details tab, or restart Windows.")
    log("services stopped")


# ---- models

def model_names():
    return sorted(p.stem for p in MODELS.glob("*.yaml"))


def default_model():
    names = model_names()
    d = read_json(SETTINGS, {}).get("default_model")
    return d if d in names else (names[0] if names else None)


def need_model():
    m = default_model()
    if not m:
        raise Stop("no model is set up yet. Run:  oc model add")
    return m


def server_flags(server):
    """The flags of this llama-server we have to know about. Also shows whether it runs at all."""
    try:
        r = subprocess.run([str(server), "--help"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=60, cwd=str(Path(server).parent))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Stop(f"{server} does not run: {e}")
    text = r.stdout.decode("utf-8", "replace")
    if "--ctx-size" not in text or "--port" not in text:
        if r.returncode & 0xFFFFFFFF == 0xC0000135:
            raise Stop(f"{server} is missing a DLL. Unpack all files of the llama.cpp zip, and of the cudart zip for "
                       "an NVIDIA card, into the same folder.")
        raise Stop(f"{server} does not look like llama.cpp's llama-server (exit code {r.returncode}). "
                   + " ".join(text.split())[:300])
    # Newer versions put as much of the model on the card as fits. Older ones have to be told.
    return (["--jinja"] if "--jinja" in text else []) + ([] if "--fit" in text else ["-ngl", "99"])


def check_gguf(path):
    try:
        with open(path, "rb") as f:
            magic = f.read(4)
    except OSError as e:
        raise Stop(f"cannot read the model file: {e}")
    if magic != b"GGUF":
        raise Stop(f"{path} is not a GGUF model file")
    if path.name.lower().startswith("mmproj"):
        raise Stop(f"{path.name} is only the picture reader of a model; choose the model's own .gguf")
    m = re.search(r"-(\d{5})-of-(\d{5})\.gguf$", path.name, re.I)
    if m:
        if int(m[1]) != 1:
            raise Stop("this model has several files; choose the first one (-00001-of-...)")
        parts = [path.with_name(f"{path.name[:m.start()]}-{i:05}-of-{m[2]}{path.name[-5:]}")
                 for i in range(1, int(m[2]) + 1)]
        missing = [p.name for p in parts if not p.is_file()]
        if missing:
            raise Stop("parts of this model are missing: " + ", ".join(missing))


def full_path(text, what):
    p = Path(os.path.abspath(os.path.expanduser(text.strip().strip('"'))))
    if not p.is_file():
        raise Stop(f"{what} not found: {p}")
    if "${" in str(p) or "\n" in str(p):
        raise Stop(f"llama-swap cannot handle this path: {p}")
    return p


def command_line(args):
    return subprocess.list2cmdline(args) if WIN else shlex.join(args)


def opencode_config():
    d = os.environ.get("OPENCODE_CONFIG_DIR")
    if d:
        return Path(d)
    x = os.environ.get("XDG_CONFIG_HOME")
    return (Path(x) if x else HOME / ".config") / "opencode"


def edit_opencode(change, manual):
    """Apply change(config) to opencode.json, with a backup. Files we cannot rewrite safely stay as they are."""
    f = opencode_config() / "opencode.json"
    why, d = None, {}
    if f.with_suffix(".jsonc").exists():
        why = f"you use {f.with_suffix('.jsonc')}, and oc would lose its comments"
    elif f.exists():
        try:
            d = json.loads(f.read_text(encoding="utf-8-sig"))
        except ValueError:
            why = f"{f} has comments or is not valid JSON"
        if why is None and not isinstance(d, dict):
            why = f"{f} is not a JSON object"
    if why is None:
        before = to_json(d)
        d = d or {"$schema": "https://opencode.ai/config.json"}
        why = change(d)
        if why is None:
            if to_json(d) != before:
                if f.exists():
                    bak = f.with_name(f"{f.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
                    if not bak.exists():        # two changes in one second: the first copy is the original
                        shutil.copy2(f, bak)
                write_text(f, to_json(d))
                print(f"opencode: updated {f}")
            return True
    say(f"opencode's settings were not changed: {why}")
    print(manual)
    return False


def base_url():
    return f"http://127.0.0.1:{GATE_PORT}/v1"


def provider_for(name, context):
    return {"package": "@opencode-ai/ai/providers/openai-compatible",
            # a question may wait in the queue behind another session, so give it 2 hours before the first byte
            "settings": {"baseURL": base_url(), "headerTimeout": 7200000},
            "models": {name: {"name": f"{name} (local)", "type": "chat",
                              "capabilities": {"tools": True, "input": ["text"], "output": ["text"]},
                              "limit": {"context": context, "input": context - 4096}}}}


def our_provider(d):
    """(models of our provider in opencode's config, reason why we may not touch it)"""
    provs = d.setdefault("providers", {})
    if not isinstance(provs, dict):
        return None, '"providers" has an unexpected form'
    p = provs.get("local")
    if p is None:
        return {}, None
    url = p.get("settings", {}).get("baseURL") if isinstance(p, dict) and isinstance(p.get("settings", {}), dict) else 0
    if url != base_url() or not isinstance(p.setdefault("models", {}), dict):
        return None, 'it already has a provider called "local" that is not oc\'s'
    return p["models"], None


def set_default(name):
    s = read_json(SETTINGS, {})
    if s.get("default_model") != name:
        s["default_model"] = name
        write_text(SETTINGS, to_json(s))


BUSY = "opencode or oc ask is working with the local model right now. Try again when it is done."


def restart_services():
    """llama-swap reads its models only when it starts. An open opencode window needs the services back."""
    if running_models() is not None:
        stop_services()
        services_up()


GIVE_BOTH = "give both files:  oc model add --server C:\\path\\llama-server.exe --gguf C:\\path\\model.gguf"


def model_add(a):
    if not (a.server and a.gguf) and (sys.stdin is None or not sys.stdin.isatty()):
        raise Stop(GIVE_BOTH)
    if not a.server:
        print("llama-server.exe comes with llama.cpp: https://github.com/ggml-org/llama.cpp/releases\n"
              "(for an NVIDIA card take the win-cuda zip and the cudart zip, and unpack both into one folder)")
    try:
        a.server = a.server or input("Path of llama-server.exe: ")
        a.gguf = a.gguf or input("Path of the model (.gguf): ")
    except EOFError:
        raise Stop(GIVE_BOTH)
    server, gguf = full_path(a.server, "llama-server"), full_path(a.gguf, "the model file")
    check_gguf(gguf)
    name = a.name or re.sub(r"[^a-z0-9._]+", "-", re.sub(r"(-\d{5}-of-\d{5})?\.gguf$", "", gguf.name.lower())).strip("-._")
    if not NAME.fullmatch(name):
        raise Stop(f"please give a name with --name (small letters, digits, . _ -): {name!r} does not work")
    if not 8192 <= a.context <= 1 << 20:
        raise Stop("--context must be between 8192 and 1048576")
    if a.context < 32768:
        say("note: opencode's own instructions take a good part of a context this small")
    f = MODELS / f"{name}.yaml"
    old = f.read_text(encoding="utf-8") if f.exists() else None
    cmd = [server.as_posix(), "-m", gguf.as_posix(), "-c", str(a.context), "-np", "1", *server_flags(server), *a.extra,
           "--host", "127.0.0.1", "--port", "${PORT}"]
    entry = {"cmd": command_line(cmd), "proxy": "http://127.0.0.1:${PORT}", "checkEndpoint": "/health", "ttl": TTL}
    if WIN:     # llama-swap's own default finds taskkill through PATH, and without it an unload hangs
        root = Path(os.environ.get("SystemRoot") or r"C:\Windows").as_posix()
        entry["cmdStop"] = f"{root}/System32/taskkill.exe /f /t /pid ${{PID}}"
    new = to_json({"models": {name: entry}})
    if old != new:
        if old is not None and not (a.yes or confirm(f"the model {name} exists. Replace its settings?")):
            raise Stop(f"nothing changed. Use --name for a second entry, or --yes to replace {name}")
        if busy():      # --yes means "replace", not "cut off an answer"
            raise Stop(BUSY)
        write_text(f, new)
        try:
            validate()
            restart_services()
        except BaseException:
            f.unlink() if old is None else write_text(f, old)
            if open_sessions():
                services_up()   # an open window still needs them
            raise
    if default_model() == name or a.default:
        set_default(name)
    prov = provider_for(name, a.context)

    def change(d):
        models, why = our_provider(d)
        if why:
            return why
        if d["providers"].get("local") is None:
            d["providers"]["local"] = prov
        else:
            models[name] = prov["models"][name]
        if a.default or not d.get("model"):
            d["model"] = f"local/{name}"
        return None

    used = []       # opencode's default model, after the change

    def change_and_look(d):
        why = change(d)
        used.append(d.get("model"))
        return why

    edit_opencode(change_and_look, "Add this to it yourself:\n" + to_json({"model": f"local/{name}", "providers": {"local": prov}}))
    print(f"added {name}" if old is None else f"{name}: " + ("updated" if old != new else "already set up"))
    if used and isinstance(used[0], str) and not used[0].startswith("local/"):
        print(f"note: opencode still starts with your own default, {used[0]}, which may be a cloud model.\n"
              f"      To start with the local one:  oc model default {name}")
    print("try it:  oc ask \"Say hello\"   then:  oc")


def validate():
    try:
        r = subprocess.run([str(llama_swap()), "-config-dir", str(MODELS), "-validate"], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=60, cwd=str(STATE))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Stop(f"llama-swap does not run (is it blocked by Windows or an antivirus?): {e}")
    if r.returncode:
        raise Stop("llama-swap refuses this setup: " + (r.stdout + r.stderr).decode("utf-8", "replace").strip()[-600:])


def known(name):
    if name not in model_names():
        raise Stop(f"no model called {name}. oc knows: {', '.join(model_names()) or 'none'}")
    return name


def model_default(a):
    known(a.name)
    set_default(a.name)

    def change(d):
        models, why = our_provider(d)
        if not why and a.name not in models:
            why = f"it does not list {a.name}; run oc model add again"
        if not why:
            d["model"] = f"local/{a.name}"
        return why

    edit_opencode(change, f'Set this in it yourself:  "model": "local/{a.name}"')
    print(f"default: {a.name}")


def model_remove(a):
    known(a.name)
    if busy():
        raise Stop(BUSY)
    (MODELS / f"{a.name}.yaml").unlink()
    restart_services()
    left = default_model()
    if left:
        set_default(left)

    def change(d):
        models, why = our_provider(d)
        if why:
            return why
        models.pop(a.name, None)
        if not models:
            d["providers"].pop("local", None)
        if not d["providers"]:
            del d["providers"]
        if d.get("model") == f"local/{a.name}":
            if left in models:
                d["model"] = f"local/{left}"
            else:
                del d["model"]
        return None

    done = True
    if (opencode_config() / "opencode.json").exists() or (opencode_config() / "opencode.jsonc").exists():
        done = edit_opencode(change, f"Remove {a.name} from it yourself.")
    print(f"removed {a.name} (the model's files are untouched)")
    return 0 if done else 1


def cmd_model(argv):
    p = argparse.ArgumentParser(prog="oc model", description="The models oc can load.")
    sub = p.add_subparsers(dest="what")
    sub.add_parser("list", help="the models oc knows (* = default)")
    q = sub.add_parser("add", help="add a model, or change one", formatter_class=argparse.RawDescriptionHelpFormatter,
                       description="Add a model: llama.cpp's llama-server and a .gguf file. Asks for what you leave out.",
                       epilog='Flags after -- go to llama-server:  oc model add --server ... --gguf ... -- -ctk q8_0 -ctv q8_0')
    q.add_argument("--server", metavar="EXE", help="full path of llama-server.exe")
    q.add_argument("--gguf", metavar="FILE", help="full path of the model; for one in several files, the first")
    q.add_argument("--name", help="name in oc and opencode (default: from the file name)")
    q.add_argument("--context", type=int, default=32768, metavar="N", help="context size in tokens (default 32768)")
    q.add_argument("--default", action="store_true", help="make it the default, also in opencode")
    q.add_argument("--yes", action="store_true", help="replace without asking")
    for n, h in (("default", "use this model by default"), ("remove", "forget a model; its files stay")):
        sub.add_parser(n, help=h).add_argument("name")
    argv, extra = (argv[:argv.index("--")], argv[argv.index("--") + 1:]) if "--" in argv else (argv, [])
    a = p.parse_args(argv)
    if extra and a.what != "add":
        p.error("flags after -- only work with add")
    if a.what in (None, "list"):
        d = default_model()
        for n in model_names():
            print(("* " if n == d else "  ") + n)
        if not d:
            print("none yet; run:  oc model add")
        return 0
    a.extra = extra
    if any("${" in x or "\n" in x for x in extra):
        raise Stop("llama-swap cannot handle ${ in a flag")
    with lock("model.lock"):    # two windows must not overwrite each other's change
        return {"add": model_add, "default": model_default, "remove": model_remove}[a.what](a) or 0


# ---- the other commands

def vram_mib():
    smi = find_program("nvidia-smi")
    if not smi:
        return None
    try:
        r = subprocess.run([str(smi), "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        return [tuple(int(float(x)) for x in line.split(",")) for line in r.stdout.strip().splitlines()] or None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def cmd_status(argv):
    if argv not in ([], ["--json"]):
        raise Stop("usage: oc status [--json]")
    err = []

    def get(f):
        try:
            return f()
        except Stop as e:
            err.append(str(e))
            return None
    gate, models, v, ram = get(gate_status), get(running_models), vram_mib(), winsys.ram_mib()
    if argv:
        print(json.dumps({"sessions": open_sessions(), "gate_service": gate is not None, "services": gate is not None or models is not None,
                          "model": " + ".join(m for m, _ in models) if models else None,
                          "model_state": next((s for _, s in models if s != "ready"), "ready") if models else None,
                          "gate": gate, "vram_used_mib": v[0][0] if v else None, "vram_total_mib": v[0][1] if v else None,
                          "ram_total_mib": ram and ram[0], "ram_avail_mib": ram and ram[1]}))
        return 1 if err else 0
    for e in err:
        say(e)
    print("services:", ", ".join(f"{n} {'running' if x is not None else 'stopped'}"
                                 for n, x in (("llama-swap", models), ("oc-gate", gate))))
    print("running model:", ", ".join(f"{m} ({s})" for m, s in models) if models else "none")
    if gate:
        print("queue:", "answering" if gate["in_flight"] else "idle", f"+ {len(gate['waiting'])} waiting" if gate["waiting"] else "")
    print("open opencode windows:", open_sessions())
    print("default model:", default_model() or "none yet; run: oc model add")
    print("graphics memory:", "; ".join(f"{u} of {t} MiB used" for u, t in v) if v else "unknown (no nvidia-smi)")
    if ram:
        print(f"RAM: {ram[1] / 1024:.1f} GB available of {ram[0] / 1024:.1f}")
    return 1 if err else 0


def cmd_down(argv, what):
    if argv not in ([], ["--yes"]):
        raise Stop(f"usage: oc {what} [--yes]")
    windows = open_sessions() if what == "stop" else 0      # after unload the next question loads the model again
    if not argv and (windows or busy()):
        if windows and not busy():
            question = f"{windows} opencode window(s) are open and will lose the local model. Stop anyway?"
        else:
            question = f"opencode or oc ask is working with the local model. {what.capitalize()} anyway? Its answer is lost."
        if not confirm(question):
            raise InUse("the local model is in use, so nothing changed (use --yes to do it anyway)")
    if what == "unload":
        unload()
        print("unloaded")
    else:
        stop_services()
        print("stopped")
    return 0


def cmd_log():
    files = [STATE / n for n in ("oc.log", "oc-gate.log", "llama-swap.log")]
    at = {}
    for f in files:
        print(f"==> {f}")
        print("\n".join(tail(f, 20)), flush=True)
        at[f] = f.stat().st_size if f.exists() else 0
    while True:
        time.sleep(0.5)
        for f in files:
            size = f.stat().st_size if f.exists() else 0
            if size < at[f]:
                at[f] = 0       # a fresh log after the old one was put away
            if size > at[f]:
                with open(f, "rb") as h:
                    h.seek(at[f])
                    data = h.read()
                at[f] += len(data)
                print(data.decode("utf-8", "replace"), end="", flush=True)


def cmd_ask(argv):
    if any(x in ("-h", "--help") for x in argv):
        return subprocess.call([sys.executable, "-I", str(script("oc-ask.py")), "--help"], env=child_env(OC_ASK_NAME="oc ask"))
    model = need_model()
    services_up()
    return run_client([sys.executable, "-I", str(script("oc-ask.py")), *argv],
                      child_env(OC_ASK_NAME="oc ask", OC_GATE=f"http://127.0.0.1:{GATE_PORT}", STRATA_ASK_MODEL=os.environ.get("STRATA_ASK_MODEL") or model))


def run_client(cmd, env):
    """Run it in this window. Ctrl+C is for the client; oc waits for it to end."""
    signal.signal(signal.SIGINT, lambda *a: None)       # a handler, not SIG_IGN: the client would inherit that
    return subprocess.call([str(x) for x in cmd], env=env)


def check_opencode_port():
    """opencode sends its questions where opencode.json says. After a port change that may be another program."""
    try:
        d = json.loads((opencode_config() / "opencode.json").read_text(encoding="utf-8-sig"))
        url = d["providers"]["local"]["settings"]["baseURL"]
    except (OSError, ValueError, KeyError, TypeError):
        return      # none of ours, or with comments: nothing we can tell
    if url != base_url():
        raise Stop(f'the provider "local" in {opencode_config() / "opencode.json"} points to {url}, but oc uses '
                   f"{base_url()}. Correct baseURL there, or set OC_GATE_PORT back.")


def cmd_session(argv):
    need_model()
    client = opencode()
    check_opencode_port()
    services_up()
    if not running_models():
        for used, total in vram_mib() or []:
            if used > total * 0.3:
                say(f"note: other programs already use {used} of {total} MiB of graphics memory; the model may not fit")
    log(f"session start pid {os.getpid()}")
    SESSIONS.mkdir(exist_ok=True)
    mark = SESSIONS / str(os.getpid())
    mark.write_text(str(winsys.started(os.getpid())))
    try:
        rc = run_client([client, *argv], child_env())
    finally:
        mark.unlink(missing_ok=True)
    log(f"session end pid {os.getpid()} rc {rc}")
    return rc


def main(argv):
    for s in (sys.stdout, sys.stderr):
        if s is not None:
            s.reconfigure(errors="replace")     # an old console code page must not end oc with an error
    word, rest = (argv[0], argv[1:]) if argv else ("", [])
    try:
        if word in ("help", "-h", "--help"):
            v = APP / "version.txt"
            print(__doc__ + (f"\noc-local-opencode {v.read_text().strip()} for Windows" if v.is_file() else ""))
            return 0
        if word in NOT_HERE or word.startswith("--profile="):
            raise Stop(f"{word} does not exist on Windows yet")
        for d in (STATE, MODELS):
            d.mkdir(parents=True, exist_ok=True)
        if word == "model":
            return cmd_model(rest)
        if word == "status":
            return cmd_status(rest)
        if word in ("unload", "stop"):
            return cmd_down(rest, word)
        if word == "log":
            return cmd_log()
        if word == "ask":
            return cmd_ask(rest)
        return cmd_session(argv)
    except (Stop, TimeoutError) as e:
        say(e)
        return getattr(e, "code", 1)
    except (KeyboardInterrupt, EOFError):
        return 130
    except OSError as e:        # a locked or read-only file, a blocked program
        say(f"Windows refused something: {e}" if WIN else e)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
