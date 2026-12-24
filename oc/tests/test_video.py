#!/usr/bin/env python3
"""oc video without a GPU: the server with a stand-in sd-cli, and the command's prompt, cast and input checks.
Usage: python3 -I oc/tests/test_video.py"""
import base64, http.client, importlib.util, json, os, re, signal, socket, subprocess, sys, tempfile, threading, time

OC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = []
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def check(name, ok, info=""):
    R.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "" if ok else info)


def alive(pid):
    try:
        os.kill(pid, 0)
        return open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def post(port, body, timeout=20):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    c.request("POST", "/v1/videos/generations", json.dumps(body), {"content-type": "application/json"})
    r = c.getresponse()
    return r.status, r.getheader("content-type"), r.read()


with tempfile.TemporaryDirectory() as d:
    spec = importlib.util.spec_from_file_location("serve", f"{OC}/oc-video-serve.py"); serve = importlib.util.module_from_spec(spec); spec.loader.exec_module(serve)
    for f in (serve.DIT, serve.LLM, serve.VAE, serve.AUDIO_VAE):
        open(f"{d}/{f}", "w").close()
    fake = f"{d}/sd-cli"   # writes its pid and arguments; the prompt says how it behaves
    open(fake, "w").write(f"""#!/usr/bin/env python3
import json, os, sys, time
a = sys.argv; p = open(a[a.index('--prompt-file') + 1]).read()
json.dump([os.getpid(), a[1:]], open({d!r} + '/call.tmp', 'w')); os.rename({d!r} + '/call.tmp', {d!r} + '/call')
if 'FAIL' in p: print('out of memory'); sys.exit(1)
time.sleep(30 if 'SLOW' in p else 0.3)
open(a[a.index('-o') + 1], 'wb').write(b'\\0\\0\\0\\x18ftypmp42' + b'x' * 100)
""")
    os.chmod(fake, 0o755)
    port = free_port()
    s = subprocess.Popen([sys.executable, "-I", f"{OC}/oc-video-serve.py", "--port", str(port), "--models", d, "--sd-cli", fake], stdout=subprocess.DEVNULL)
    def call():
        for _ in range(100):
            if os.path.exists(f"{d}/call"):
                c = json.load(open(f"{d}/call")); os.remove(f"{d}/call"); return c
            time.sleep(0.05)
        return [0, []]
    def slow():
        k = socket.create_connection(("127.0.0.1", port)); b = json.dumps({"prompt": "SLOW"}).encode()
        k.sendall(b"POST /v1/videos/generations HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n" % len(b) + b)
        return k, call()[0]
    try:
        for _ in range(100):
            try: socket.create_connection(("127.0.0.1", port)).close(); break
            except OSError: time.sleep(0.05)
        st, ct, b = post(port, {"prompt": "hi", "references": [base64.b64encode(PNG).decode()] * 2})
        args = call()[1]
        check("V1 a clip comes back as MP4", (st, ct, b[4:8]) == (200, "video/mp4", b"ftyp"), (st, ct, b[:200]))
        check("V2 size, length and both pictures reach sd-cli", args.count("-r") == 2 and args[args.index("--video-frames") + 1] == "124" and args[args.index("-W") + 1] == "1344", args)
        st, _, b = post(port, {"prompt": "FAIL"}); call()
        check("V3 a failed clip is an error with the reason", st == 500 and b"out of memory" in b, (st, b))
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        c.request("POST", "/v1/videos/generations", json.dumps({"prompt": "FAIL"}), {"connection": "close"}); r = c.getresponse(); b = r.read(); call()
        check("V18 the reason also reaches a client that sends Connection: close", r.status == 500 and b"out of memory" in b, (r.status, b))
        bad = [{}, {"prompt": "x", "frames": 100}, {"prompt": "x", "width": 1000}, {"prompt": "x", "width": 1344, "height": 1344}, {"prompt": "x", "steps": 7}, {"prompt": "x", "references": ["bm8="]}, {"prompt": "x", "seed": "1"}]
        check("V4 bad requests are refused", all(post(port, x)[0] == 400 for x in bad))
        no_full = post(port, {"prompt": "x", "steps": 20})[0]; open(f"{d}/{serve.FULL}", "w").close()
        ok = post(port, {"prompt": "x", "steps": 20})[0]; args = call()[1]
        check("V13 --full uses the full model, and only when it is installed", (no_full, ok) == (400, 200) and args[args.index("--diffusion-model") + 1].endswith(serve.FULL) and "--sigmas" not in args, (no_full, ok, args))
        k, pid = slow()
        check("V5 a second clip at the same time is refused", post(port, {"prompt": "x"})[0] == 503 and alive(pid))
        os.kill(pid, signal.SIGSTOP)   # as oc guard does on a hot GPU
        k.close(); time.sleep(2)
        check("V6 client gone: sd-cli is stopped, even while paused", pid and not alive(pid), pid)
        check("V7 the next clip works after that", post(port, {"prompt": "x"})[0] == 200); call()
        check("V14 clips right after each other are all accepted", all(post(port, {"prompt": "x"})[0] == 200 for _ in range(6))); time.sleep(0.2); call()
        k, pid = slow(); s.terminate(); s.wait(10)
        check("V8 stopping the server stops sd-cli", pid and not alive(pid), pid)
    finally:
        s.kill()

    env = {**os.environ, "OC_VIDEO_CAST": f"{d}/cast", "OC_GATE": "http://127.0.0.1:9"}
    cli = lambda *a: subprocess.run([sys.executable, "-I", f"{OC}/oc-video.py", *a], env=env, capture_output=True, text=True)
    open(f"{d}/a.png", "wb").write(PNG)
    r = cli("--add", "Anna", "--ref", f"{d}/a.png", "--ref", f"{d}/a.png", "auburn hair")
    check("V9 a cast member is saved and listed", r.returncode == 0 and "auburn hair" in cli("--list").stdout, r.stderr)
    check("V10 a name is not overwritten, an unknown one is refused", cli("--add", "anna", "--ref", f"{d}/a.png", "x").returncode == 2 and cli("--cast", "bob", "hi").returncode == 2)
    import http.server
    class Clip(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"])); self.send_response(200); self.end_headers(); self.wfile.write(b"\0\0\0\x18ftypmp42")
    g = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Clip); threading.Thread(target=g.serve_forever, daemon=True).start()
    os.mkdir(f"{d}/ro", 0o555); os.mkdir(f"{d}/tmp")
    r = subprocess.run([sys.executable, "-I", f"{OC}/oc-video.py", "-o", f"{d}/ro/x.mp4", "hi"], env={**env, "OC_GATE": f"http://127.0.0.1:{g.server_port}", "TMPDIR": f"{d}/tmp"}, capture_output=True, text=True)
    check("V19 a clip that cannot be saved where asked is kept in the temporary folder", r.returncode == 0 and os.path.getsize(r.stdout.strip()) > 8 and "cannot write" in r.stderr, r.stderr)
    spec = importlib.util.spec_from_file_location("client", f"{OC}/oc-video.py"); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
    t = c.build("Anna pours coffee in the Kitchen", [{"name": "Anna", "kind": "person", "look": "auburn hair", "pictures": 2}, {"name": "kitchen", "kind": "place", "look": "white", "pictures": 1}], "rain")
    check("V11 names become references, one person is asked for", "<Subject 1> pours coffee in the <Subject 2>." in t and "Exactly one person" in t and "rain" in t, t)
    sizes = [x for v in c.SHAPES.values() for x in v]
    def accepted(x):
        try: serve.check({"prompt": "x", "width": x[0], "height": x[1]}); return True
        except ValueError: return False
    near = all(abs(x[0] / x[1] / (int(k.split(":")[0]) / int(k.split(":")[1])) - 1) < 0.02 for k, v in c.SHAPES.items() for x in v)
    check("V15 every shape is one the server accepts and has the right proportions", len(sizes) == 21 and all(map(accepted, sizes)) and near)
    said = lambda *o: re.search(r"\[(\d+x\d+)", cli(*o, "-o", f"{d}/none.mp4", "hi").stderr)[1]
    got = [said(), said("--draft"), said("--aspect", "wide"), said("-a", "1:1", "--res", "medium"), said("--draft", "--res", "full"), said("--size", "640x640")]
    check("V16 upright by default, and --aspect, --res, --draft and --size do what they say", got == ["768x1344", "480x864", "1344x768", "832x832", "768x1344", "640x640"], got)
    check("V17 a wrong shape is refused", cli("--aspect", "5:1", "hi").returncode == 2 and cli("--size", "640x640", "--res", "small", "hi").returncode == 2)
    check("V12 bad options are refused before the queue", all(cli(*x, "hi").returncode == 2 for x in (["--seconds", "60"], ["--size", "1000x700"], ["-o", "x.avi"], ["--ref", "/nope.png"])))
with tempfile.TemporaryDirectory() as d:   # oc setup: only the config part, nothing is downloaded or built
    conf = f"{d}/config.yaml"; env = {**os.environ, "OC_SWAP_CONFIG": conf, "OC_SWAP_SHIPPED": f"{OC}/llama-swap.yaml", "OC_SD_SRC": f"{d}/none"}
    open(conf, "w").write(f'macros:\n  "cpu": "nice"\n  "models": "{d}/m"\n\nmodels:\n  "mine":\n    cmd: x\n')
    subprocess.run(["git", "init", "-q", f"{d}/none"])
    sp = importlib.util.spec_from_file_location("setup0", f"{OC}/oc-setup.py"); os.environ["OC_SD_SRC"] = f"{d}/none"; m0 = importlib.util.module_from_spec(sp); sp.loader.exec_module(m0)
    check("S5 a clone stopped before its first download can go on", m0.commit() == "", m0.commit()); import shutil; shutil.rmtree(f"{d}/none")
    r = subprocess.run([sys.executable, "-I", f"{OC}/oc-setup.py"], env=env, capture_output=True, text=True)
    check("S1 oc setup alone reports and changes nothing", "engine (stable-diffusion.cpp): missing" in r.stdout and "4 of 4 files missing (33.3 GB)" in r.stdout and os.listdir(d) == ["config.yaml"], r.stdout + r.stderr)
    r = subprocess.run([sys.executable, "-I", f"{OC}/oc-setup.py", "video", "--yes"], env=env, input="no\n", capture_output=True, text=True)
    check("S2 without accepting the licence nothing happens", r.returncode and "European Union" in r.stdout and os.listdir(d) == ["config.yaml"], r.stdout + r.stderr)
    os.environ.update(env)
    spec = importlib.util.spec_from_file_location("setup", f"{OC}/oc-setup.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    for k in ("image", "video"): m.entry(k)
    t = open(conf).read(); m.entry("video")
    ship = open(f"{OC}/llama-swap.yaml").read()
    block = lambda text, n: text.split(f'  "{n}":')[1].split('\n  "')[0].strip()
    check("S3 both entries are added once and whole, your own models stay", t.count('"h3-video":') == t.count('"qwen-image":') == t.count('"mine":') == 1 and t == open(conf).read()
          and all(block(t, n) == block(ship, n) for n in ("h3-video", "qwen-image")) and len([f for f in os.listdir(d) if ".bak-" in f]) == 2, t)
    def dies(text):
        open(conf, "w").write(text)
        try: m.entry("video"); m.folder("video"); return False
        except SystemExit: return open(conf).read() == text or "h3-video" in open(conf).read()
    check("S4 a config it does not understand is left alone", dies(f'macros:\n  "cpu": "nice"\n  "models": "{d}/m"\nmodels:\n    "mine":\n        cmd: x\n') and "h3-video" not in open(conf).read()
          and dies('macros:\n  "cpu": "nice"\n  "models": "${root}/m"\nmodels:\n  "mine":\n    cmd: x\n'))
print(f"\n{sum(R)}/{len(R)} passed")
sys.exit(not all(R))
