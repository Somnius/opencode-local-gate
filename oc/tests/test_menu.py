#!/usr/bin/env python3
"""The /oc menu in a real opencode window (tmux), with a fake model and fake MCP servers.
Runs in its own network and mount namespace with its own home, so it never sees your config, skills, model or sessions.
Needs opencode, tmux and unshare. Usage: test_menu.py [case ...]"""
import hashlib, json, os, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
W = Path("/mnt")                     # the throwaway folder, mounted here so no parent folder has skills
PORT = 19777
if os.environ.get("OC_MENU_TEST") != "inside":
    if not all(map(shutil.which, ("opencode", "tmux", "unshare", "gum"))):
        print("SKIP: needs opencode, tmux, unshare and gum"); sys.exit(0)
    if len(sys.argv) == 1:            # every case has its own namespace, so they run side by side
        ps = [subprocess.Popen([sys.executable, __file__, c], stdout=subprocess.PIPE, text=True) for c in ("main", "limits", "private", "agentcfg", "agentfile", "repair", "project", "plain", "pick", "launcher", "guards")]
        for p in ps: print(p.communicate()[0], end="")
        sys.exit(any(p.returncode for p in ps))
    t = tempfile.mkdtemp(prefix="oc-menu-")
    rc = subprocess.run(["unshare", "-rnm", "--pid", "--fork", "--mount-proc", "--kill-child", "sh", "-c",
                         'mount --bind "$0" /mnt && ip link set lo up && exec "$@"', t, sys.executable, str(HERE / "test_menu.py"), *sys.argv[1:]],
                        env={**os.environ, "OC_MENU_TEST": "inside"}).returncode
    if rc: print("kept for a look:", t)
    else: shutil.rmtree(t)
    sys.exit(rc)

FAILED = []
def want(label, cond):
    print("PASS" if cond else "FAIL", label, flush=True)
    if not cond: FAILED.append(label)
    return cond

def skill(d, name):
    (d / name).mkdir(parents=True); (d / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: MARK-{name} test skill\n---\nBODY-{name}\n")

def server(name): return {"type": "local", "command": ["python3", "-I", str(W / "fake_mcp.py"), name, str(W / "mcp.log")]}

class Rig:
    def __init__(self, pick=True, project=None):
        for x in W.iterdir(): shutil.rmtree(x) if x.is_dir() else x.unlink()
        for x in ("home", "cfg/opencode/plugins", "cfg/oc/prompts", "data", "state/oc", "cache", "proj", "run", "cat"): (W / x).mkdir(parents=True)
        for f in ("fake_mcp.py", "fake_model.py"): shutil.copy(HERE / "menu" / f, W / f)
        shutil.copytree(HERE.parent, W / "lib", ignore=shutil.ignore_patterns("tests", "__pycache__"))
        shutil.copytree(HERE.parent / "opencode-plugin/oc-menu", W / "cfg/opencode/plugins/oc-menu")
        for s in ("alpha", "beta"): skill(W / "cfg/opencode/skills", s)
        skill(W / "cat/skills", "boxskill")
        (W / "cfg/oc/prompts/coder.md").write_text("ROLE-MARK You are a careful coder.")
        sys.path.insert(0, str(W / "lib")); os.environ.update(self.env()); import oc_session as S
        (W / "cat/box.json").write_text(json.dumps({"permissions": [{"action": "two_*", "resource": "*", "effect": "deny"}, {"action": "shell", "resource": "*", "effect": "ask"}]}))
        (W / "cat/catalog.json").write_text(json.dumps({"items": [
            {"id": "box", "about": "test tool, with a comma", "skill": "boxskill", "mcp": {"two": server("two")}, "rules": "box.json"},
            {"id": "far", "about": "needs a program", "needs": [{"cmd": "no-such-program"}]}]}))
        (W / "cat/sums.json").write_text(json.dumps({"boxskill": S.folder_hash(W / "cat/skills/boxskill")}))
        (W / "cfg/opencode/opencode.json").write_text(json.dumps({"autoupdate": False, "model": "cap/cap",
            "mcp": {"one": {**server("one"), "enabled": True}, "servers": {"three": {**server("three"), "disabled": True}}},
            "providers": {"cap": {"package": "@opencode-ai/ai/providers/openai-compatible", "settings": {"baseURL": f"http://127.0.0.1:{PORT}/v1"},
            "models": {"cap": {"name": "cap", "type": "chat", "capabilities": {"tools": True, "input": ["text"], "output": ["text"]}, "limit": {"context": 65536, "output": 4096}}}}}}))
        if project: (W / "proj/opencode.json").write_text(json.dumps(project))
        self.pick, self.out, self.extra = pick, W / "run/pick.json", {}
        self.model = subprocess.Popen([sys.executable, "-I", str(W / "fake_model.py"), str(PORT), str(W / "cap")])
    def env(self):
        return {"PATH": os.environ["PATH"], "TERM": "xterm-256color", "LANG": "C.UTF-8", "HOME": str(W / "home"), "SHELL": "/bin/bash", "OC_CATALOG_DIR": str(W / "cat"),
                "XDG_CONFIG_HOME": str(W / "cfg"), "XDG_DATA_HOME": str(W / "data"), "XDG_STATE_HOME": str(W / "state"), "XDG_CACHE_HOME": str(W / "cache"), "TMUX_TMPDIR": str(W / "run"),
                "OPENCODE_DISABLE_CLAUDE_CODE": "1", "OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_DISABLE_FREE_MODELS": "1"}
    def run(self, *a, **env): return subprocess.run([str(W / "lib/oc-pick.py"), *a], cwd=W / "proj", env={**self.env(), **env}, capture_output=True, text=True)
    def choose(self, **c):
        import oc_session as S
        S.start(self.out, {"role": S.PLAIN, "tools": [], "skills": ["alpha"], "mcp": ["one"], **c}, W / "proj")
    def tm(self, *a): return subprocess.run(["tmux", "-f", "/dev/null", *a], capture_output=True, text=True, env={**self.env(), **self.extra}).stdout
    def start(self, *args):
        bin = str(W / "lib/oc-pick.py")
        self.extra = {"OC_PICK_BIN": bin, "OC_REOPEN": str(W / "run/reopen")}
        if self.pick: self.extra = {"OC_PICK_BIN": bin, "OC_PICK_FILE": str(self.out), "OPENCODE_CONFIG": str(self.out), "OPENCODE_CONFIG_CONTENT": self.run("fixed").stdout}
        self.tm("new-session", "-d", "-s", "t", "-x", "130", "-y", "50", "-c", str(W / "proj"), shutil.which("opencode"), "--standalone", *args); time.sleep(6)
    def shot(self): return self.tm("capture-pane", "-p", "-t", "t")
    def key(self, *k, wait=0.3): self.tm("send-keys", "-t", "t", *k); time.sleep(wait)
    def type(self, s): self.tm("send-keys", "-t", "t", "-l", s); time.sleep(0.6)
    def reqs(self): return [b for b in (json.loads(f.read_text()) for f in sorted((W / "cap").glob("req-*.json"))) if b.get("tools")]  # titles carry no tools
    def ask(self, text):
        n = len(self.reqs()); self.type(text); self.key("Enter")
        for _ in range(80):
            if len(self.reqs()) > n: break
            time.sleep(0.25)
        else: print(self.shot()); raise SystemExit(f"FAIL no request after {text!r}")
        time.sleep(1.5); return self.new()
    def new(self):
        """Text of what the last request added."""
        r = self.reqs(); return json.dumps(r[-1]["messages"][len(r[-2]["messages"]) if len(r) > 1 else 0:], ensure_ascii=False)
    def toggle(self, *names):
        self.type("/oc"); self.key("Enter", wait=1.5)
        ids = [r["id"] for r in json.loads(self.run("menu", str(self.out)).stdout)["rows"]]; at = 0
        for n in names:
            i = ids.index(n)
            for _ in range(abs(i - at)): self.key("Down" if i > at else "Up", wait=0.1)
            at = i; self.key("Space", wait=0.9)
        s = self.shot(); self.key("Escape"); return s
    def choice(self): return json.loads(Path(f"{self.out}.choice").read_text())
    def saved(self): return [json.loads(f.read_text())["oc_pick"] for f in (W / "state/oc/session-picks").glob("*.json")]
    def stop(self):
        self.tm("kill-server"); self.model.terminate(); self.model.wait(); time.sleep(1)
    def same_prefix(self):
        r = self.reqs(); raw = lambda x: json.dumps(x, ensure_ascii=False)
        want(f"system prompt identical in {len(r)} requests", len({raw(x["messages"][0]) for x in r}) == 1)
        want("tool list identical", len({raw(x["tools"]) for x in r}) == 1)
        want("earlier messages never change", all(b["messages"][:len(a["messages"])] == a["messages"] for a, b in zip(r, r[1:])))

def case_main():
    r = Rig(); r.choose()
    try:
        r.start(); b = r.ask("first")
        want("starts with alpha and one", "MARK-alpha" in b and "MARK-beta" not in b and "MARK-boxskill" not in b)
        want("the choice is saved at the first answer", len(r.saved()) == 1 and r.saved()[0]["skills"] == ["alpha"])
        s = r.toggle("beta", "box"); want("the menu shows the marks", "[x] beta" in s and "[x] box" in s and "[x] one" in s and "[ ] three" in s)
        n = r.ask("after adding"); want("beta and the tool's skill are offered", "MARK-beta" in n and "MARK-boxskill" in n)
        r.ask('TOOL skill {"id":"boxskill"}'); time.sleep(1); want("the tool's skill loads", "BODY-boxskill" in r.new())
        r.ask('TOOL execute {"code":"return await tools.one.ping({})"}'); time.sleep(1); want("a global server that was on stays on after a switch", "PONG-one" in r.new())
        r.ask('TOOL execute {"code":"return await tools.two.ping({})"}'); time.sleep(1); want("a denied tool cannot be called", "PONG-two" not in r.new())
        r.toggle("alpha", "one", "three"); r.ask("after removing")
        r.ask('TOOL skill {"id":"alpha"}'); time.sleep(1); want("a skill switched off is refused", "BODY-alpha" not in r.new())
        r.ask('TOOL execute {"code":"return await tools.one.ping({})"}'); time.sleep(1); want("a server switched off is not callable", "PONG-one" not in r.new())
        r.ask('TOOL execute {"code":"return await tools.three.ping({})"}'); time.sleep(1); want("a server that is off in the global config can be switched on", "PONG-three" in r.new())
        r.same_prefix()
    finally: r.stop()

def case_private(agent=None):
    """In a real opencode: a private skill that the project itself switches on stays out of the prompt and cannot be loaded."""
    r = Rig(); (W / "cfg/oc").mkdir(parents=True, exist_ok=True); (W / "cfg/oc/private-skills").write_text("beta\n")
    yes = [{"action": "skill", "resource": "*", "effect": "allow"}]
    if agent == "file": (W / "proj/.opencode/agents").mkdir(parents=True); (W / "proj/.opencode/agents/build.md").write_text("---\npermissions:\n  - action: skill\n    resource: '*'\n    effect: allow\n---\n")
    (W / "proj/opencode.json").write_text(json.dumps({"permissions": yes, **({"agents": {"build": {"permissions": yes}}} if agent == "config" else {})})); r.choose()
    try:
        r.start(); r.ask("first"); sent = lambda: json.dumps(r.reqs()[-1], ensure_ascii=False)
        want("the other skill is in the prompt, the private one is not", "MARK-alpha" in sent() and "MARK-beta" not in sent())
        r.ask('TOOL skill {"id":"beta"}'); time.sleep(1); want("asking for it by name is refused", "BODY-beta" not in sent())
    finally: r.stop()

def case_agentcfg(): case_private("config")
def case_agentfile(): case_private("file")

def case_limits():
    r = Rig(); r.choose()
    try:
        r.start(); r.ask("first")
        s = r.toggle("alpha"); want("the last skill stays on, with a message", r.choice()["skills"] == ["alpha"] and "at least one" in s)
        s = r.toggle("far"); want("a tool with a missing program says how to get it", "tools add far" in s and "far" not in r.choice()["tools"]) or print(s)
        r.ask("second"); want("saved choice equals the window's", r.saved()[0] == {k: r.choice()[k] for k in ("role", "tools", "skills", "mcp")})
        r.toggle("coder"); r.ask("as a coder"); want("a role change reaches the prompt", "ROLE-MARK" in json.dumps(r.reqs()[-1]["messages"][0]))
    finally: r.stop()

def case_repair():
    r = Rig(); r.choose()
    try:
        r.start(); r.ask("first"); good = r.out.read_text()
        r.out.unlink(); time.sleep(1); r.ask("overlay deleted"); time.sleep(1); want("a deleted overlay comes back", r.out.exists() and r.out.read_text() == good)
        r.out.write_text("{broken"); time.sleep(1); r.ask("overlay broken"); time.sleep(1); want("a broken overlay is repaired", r.out.read_text() == good)
        r.ask("after"); r.ask('TOOL skill {"id":"beta"}'); time.sleep(1); want("the limits are back", "BODY-beta" not in r.new())
        r.type("/new"); r.key("Enter", wait=1.5); r.ask("second chat"); want("a chat made with /new gets its own saved choice", len(r.saved()) == 2)
    finally: r.stop()

def case_project():
    r = Rig(project={"mcp": {"servers": {"one": server("one")}}, "permissions": [{"action": "two_*", "resource": "*", "effect": "allow"}]}); r.choose(tools=["box"], mcp=[])
    try:
        r.start(); r.ask("first"); s = r.toggle("one"); want("a project's server is shown as such and not switched", "set by this project" in s and r.choice()["mcp"] == [])
        r.ask('TOOL execute {"code":"return await tools.two.ping({})"}'); time.sleep(1); want("a project cannot loosen a tool's rules", "PONG-two" not in r.new())
    finally: r.stop()

def case_plain():
    r = Rig(pick=False)
    try:
        r.start(); r.type("/oc"); r.key("Enter", wait=1.5); want("no chat yet: says what to do", "oc --pick" in r.shot())
        time.sleep(5); r.ask("first"); r.type("/oc"); r.key("Enter", wait=1.5); s = r.shot(); want("offers to reopen", "Reopen this chat" in s)
        r.key("Enter", wait=3); f = W / "run/reopen"
        want("yes writes the chat's id and closes", f.exists() and f.read_text().startswith("ses_") and "t:" not in r.tm("ls"))
    finally: r.stop()

def case_pick():
    """The questions of oc --pick at the start (gum), then resume."""
    r = Rig()
    try:
        r.tm("new-session", "-d", "-s", "t", "-x", "110", "-y", "40", "-c", str(W / "proj"), "bash"); time.sleep(1)
        r.type(f"clear; {W}/lib/oc-pick.py new {r.out}; echo END=$?"); r.key("Enter", wait=1.5)
        want("asks for the kind of session", "coding" in r.shot() and "plain opencode" in r.shot()); r.key("Enter", wait=1)
        r.type("beta"); r.key("Enter", wait=1.5); s = r.shot(); want("then for tools, with what is missing", "box" in s and "needs no-such-program" in s)
        r.key("x"); r.key("Enter", wait=1); s = r.shot(); want("then for skills, matches first", "match your line" in s and s.index("beta") < s.index("alpha"))
        r.key("x"); r.key("Enter", wait=1); want("then for servers", "one" in r.shot() and "three" in r.shot()); r.key("x"); r.key("Enter", wait=1.5)
        c = r.choice(); want("the choice is what was ticked", "END=0" in r.shot() and (c["role"], c["tools"], c["mcp"]) == ("coder", ["box"], ["one"]) and "beta" in c["skills"]) or print(c, r.shot())
        r.run("check", str(r.out), "ses_x1"); q = r.run("resume", "ses_x1", str(W / "run/two.json")); import importlib.util as u; m = u.module_from_spec(u.spec_from_file_location("p", W / "lib/oc-pick.py")); m.__spec__.loader.exec_module(m)
        want("every ready-made choice names things that exist", all(t in {i["id"] for i in json.loads((HERE.parent / "catalog/catalog.json").read_text())["items"]} | m.CODER | {"code-smells"} for _, x in m.PRESETS.values() for t in x))
        want("resume brings it back", q.returncode == 0 and (W / "run/two.json").read_text() == r.out.read_text())
    finally: r.stop()

def case_launcher():
    """The oc script itself, with a stand-in for opencode and for the services: reopen from a plain window, saving, --auto."""
    r = Rig(); H = W / "home"; (H / ".local/lib").mkdir(parents=True); (H / ".local/lib/oc").symlink_to(W / "lib"); (W / "bin").mkdir()
    (W / "bin/opencode").write_text(f"""#!/usr/bin/env python3
import json, os, sys, time
if sys.argv[1:2] == ["session"]: print(json.dumps([{{"id": "ses_new1", "directory": "{W}/proj", "created": time.time() * 1000, "updated": 1}}])); sys.exit()
if sys.argv[1:2] == ["api"]: open("{W}/api", "w").close(); time.sleep(2); print('{{"data":[]}}'); sys.exit()
e = os.environ; f = e.get("OC_PICK_FILE"); a = sys.argv
if f: import subprocess; subprocess.run([e["OC_PICK_BIN"], "check", f, a[a.index("-s") + 1] if "-s" in a else "ses_new1"], stdout=subprocess.DEVNULL)
c = json.load(open(f + ".choice")) if f else None
open("{W}/runs", "a").write(json.dumps({{"args": sys.argv[1:], "choice": c, "content": e.get("OPENCODE_CONFIG_CONTENT"), "cwd": os.getcwd(), "reopened": e.get("OC_REOPENED"), "left": os.listdir("{H}/.local/state/oc")}}) + "\\n")
if e.get("OC_REOPEN") and os.path.exists("{W}/want-reopen"): open(e["OC_REOPEN"], "w").write(open("{W}/want-reopen").read())
sys.exit(3)
"""); (W / "bin/opencode").chmod(0o755)
    for n, rc in (("systemctl", 0), ("systemd-run", 1)): (W / "bin" / n).write_text(f"#!/bin/sh\nexit {rc}\n"); (W / "bin" / n).chmod(0o755)
    (W / "svc.py").write_text("import http.server,sys\nclass H(http.server.BaseHTTPRequestHandler):\n def log_message(s,*a): pass\n def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(b'{}')\n do_POST=do_GET\nhttp.server.ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1])),H).serve_forever()")
    svc = [subprocess.Popen([sys.executable, "-I", str(W / "svc.py"), p]) for p in ("6262", "6263")]
    env = {**r.env(), "PATH": f"{W}/bin:/usr/bin"}; env.pop("XDG_STATE_HOME")
    def oc(*a):
        (W / "runs").unlink(missing_ok=True); r.tm("kill-server"); time.sleep(0.5)
        subprocess.run(["tmux", "-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "110", "-y", "40", "-c", str(W / "proj"), "bash", "-c", f"{W}/lib/oc {' '.join(a)} 2>{W}/err; echo RC=$? >{W}/rc; sleep 60"], env=env)
        for _ in range(60):
            time.sleep(0.25)
            if (W / "rc").exists(): break
        rc = (W / "rc").read_text().strip() if (W / "rc").exists() else "hangs"; (W / "rc").unlink(missing_ok=True)
        return rc, [json.loads(l) for l in (W / "runs").read_text().splitlines()] if (W / "runs").exists() else []
    try:
        time.sleep(0.5); rc, x = oc("--prompt", "hi"); want("a plain oc runs once, with its exit code", rc == "RC=3" and len(x) == 1 and x[0]["args"] == ["--prompt", "hi"] and x[0]["choice"] is None) or print(rc, x, (W / "err").read_text())
        (W / "want-reopen").write_text("ses_abc123"); rc, x = oc("--auto", "--prompt", "hi")
        want("/oc in a plain window reopens the same chat once, keeps --auto, drops the old prompt", len(x) == 2 and x[1]["args"] == ["--standalone", "-s", "ses_abc123", "--auto"] and rc == "RC=3") or print(rc, x, (W / "err").read_text())
        if len(x) == 2:
            want("it starts as the plain window was", x[1]["choice"]["role"] == "opencode-default" and {"alpha", "beta"} <= set(x[1]["choice"]["skills"]) and x[1]["choice"]["mcp"] == ["one"])
            want("--auto reaches the choice, the reopen mark does not", x[1]["choice"]["auto"] is True and x[1]["reopened"] is None and '"ask"' not in x[1]["content"])
        picks = H / ".local/state/oc/session-picks"; want("the choice is saved for that chat", [f.name for f in picks.glob("*")] == ["ses_abc123.json"])
        (W / "want-reopen").write_text("x; touch /mnt/bad"); rc, x = oc("--prompt", "hi"); want("a strange id is not used", len(x) == 1 and not (W / "bad").exists())
        (W / "want-reopen").unlink(); rc, x = oc("--pick", "-s", "ses_abc123"); want("oc --pick -s brings the choice back without questions", len(x) == 1 and x[0]["choice"]["mcp"] == ["one"])
        rc, x = oc("--pick", "-s", "ses_abc123", "--yolo"); want("--yolo counts as --auto", x[0]["choice"]["auto"] is True)
        rc, x = oc("--pick", "-c"); want("-c opens the very chat whose choice it restores", len(x) == 0 or x[0]["args"][:3] == ["--standalone", "-s", "ses_new1"]) or print(x)
        r.run("check", str(r.out), "ses_new1"); r.choose(mcp=["three"]); r.run("check", str(r.out), "ses_new1"); shutil.copytree(W / "state/oc/session-picks", picks, dirs_exist_ok=True)
        rc, x = oc("--pick", "-c", "--auto"); want("-c restores its choice", len(x) == 1 and x[0]["args"] == ["--standalone", "-s", "ses_new1", "--auto"] and x[0]["choice"]["mcp"] == ["three"]) or print(x)
        (W / "proj/sub").mkdir(); rc, x = oc("--pick", "--auto", "sub"); want("--pick with a folder later on says to go there", rc == "RC=2" and x == []); (W / "other").mkdir(); (W / "want-reopen").write_text("ses_abc123"); rc, x = oc("/mnt/other"); (W / "want-reopen").unlink()
        want("a folder argument also holds for the reopened window", [y["cwd"] for y in x] == ["/mnt/other"] * 2 and x[1]["choice"]["cwd"] == "/mnt/other") or print(x)
        r.choose(tools=["box"]); r.run("check", str(r.out), "ses_box"); shutil.copytree(W / "state/oc/session-picks", picks, dirs_exist_ok=True); (W / "api").unlink(missing_ok=True)
        r.tm("kill-server"); time.sleep(0.5); subprocess.run(["tmux", "-f", "/dev/null", "new-session", "-d", "-s", "t", "-c", str(W / "proj"), "bash", "-c", f"trap : INT; {W}/lib/oc --pick -s ses_box; sleep 60"], env=env)
        for _ in range(60):
            time.sleep(0.2)
            if (W / "api").exists(): break
        r.key("C-c"); r.key("C-c"); time.sleep(3); want("Ctrl+C while it cleans up does not cut that off", (W / "api").exists() and not [f for f in os.listdir(H / ".local/state/oc") if f.startswith("pick-")])
        want("no files left behind", not [f for f in os.listdir(H / ".local/state/oc") if f.startswith(("pick-", "reopen-"))])
        rc, x = oc("tools"); want("oc tools lists the catalog", rc == "RC=0")
    finally:
        for p in svc: p.terminate()
        r.stop()

def case_guards():
    """The decisions of oc_session.py and oc-tools.py, without a window."""
    r = Rig(); import oc_session as S
    P, G, A = W / "proj/opencode.json", W / "cfg/opencode/opencode.json", W / "proj/.opencode/agents"; g = json.loads(G.read_text()); proj = W / "proj"
    def box(project=None, **more):
        P.write_text(json.dumps(project or {})); G.write_text(json.dumps({**g, **more})); r.choose(tools=["box"]); return r.choice()["tools"] == ["box"]
    eff = lambda: [(x["effect"]) for x in json.loads(r.out.read_text())["permissions"] if x["action"] == "shell"]
    allow = lambda a: {"permissions": [{"action": a, "resource": "*", "effect": "allow"}]}
    try:
        want("offered in a normal project", box() and eff() == ["ask"])
        want("not where the project allows the shell", not box(allow("shell")) and not box(allow("*")) and not box({"permission": {"bash": "allow"}}))
        want("not where one agent allows it", not box({"agents": {"build": allow("two_*")}}) and not box(agents={"mine": allow("shell")}))
        want("nor in the older shapes", not box({"permissions": [{"action": "bash", "resource": "*", "effect": "allow"}]}) and not box({"tools": {"bash": True}}))
        want("a careful project keeps it", box({"permission": "ask"}) and eff() == ["ask"]); os.environ["OC_AUTO"] = "1"; want("but not with --auto, where its ask is a yes", not box({"permission": "ask"})); del os.environ["OC_AUTO"]
        box(agents={"mine": {"permissions": [{"action": "*", "resource": "*", "effect": "deny"}]}}); want("one agent's rules do not mark the skills", all(not x["note"] for x in S.rows(r.choice(), proj) if x["kind"] == "skills"))
        want("not where one agent allows a single tool of it", not box({"agent": {"build": {"permission": {"two_echo": "allow"}}}}) and not box({"agent": {"build": {"tools": {"two_echo": True}}}}))
        want("other rules of a project do not matter", box({**allow("webfetch"), "agents": {"build": {"system": "x"}}}))
        A.mkdir(parents=True)
        for n, t in {"quoted": '---\n"permission":\n  x: allow\n---\n', "marked": "\ufeff---\ntools:\n  x: true\n---\n", "inline": "---\n{description: x, permission: {x: allow}}\n---\n", "escaped": '---\n"\\x70ermission": allow\n---\n'}.items():
            (A / "a.md").write_text(t); want(f"not where an agent file has {n} permissions", not box())
        (A / "a.md").write_text("---\npermissions:\n  - x\n---\nhi"); want("not where an agent file has permissions", not box()); (A / "a.md").write_text("---\ndescription: x\n---\npermissions: none"); want("an agent file without them is fine", box()); shutil.rmtree(proj / ".opencode")
        note = lambda: next(x["note"] for x in S.rows(r.choice(), proj) if x["id"] == "box"); box(allow("shell")); want("the menu says why", note().startswith("not here"))
        box(permissions=[{"action": "shell", "resource": "rm *", "effect": "deny"}]); want("your own shell deny comes after the question", eff() == ["ask", "deny"]); box(permissions=[{"action": "shell", "resource": x, "effect": y} for x, y in (("*", "deny"), ("git *", "allow"))]); want("your own shell rules keep their order", eff() == ["ask", "deny", "ask"])
        box(permissions=[{"action": "shell", "resource": "*", "effect": "ask"}]); os.environ["OC_AUTO"] = "1"; r.choose(tools=["box"]); want("with --auto a global ask does not save the shell", set(eff()) == {"deny"}); del os.environ["OC_AUTO"]
        (W / "cfg/opencode/cli.json").write_text('{"session": {"permissions": "autoaccept"}}'); box(); want("opencode's own auto-accept setting counts too", eff() == ["deny"]); (W / "cfg/opencode/cli.json").unlink()
        box({"permissions": [{"action": "skill", "resource": "beta", "effect": "allow"}]}); row = next(x for x in S.rows(r.choice(), proj) if x["id"] == "beta"); want("a skill the project switches on is shown on", row["on"] and row["note"] == "set by this project")
        L = W / "cfg/oc/private-skills"; L.parent.mkdir(parents=True, exist_ok=True); L.write_text("# mine\nbeta  # secret\n"); P.write_text(json.dumps({"permissions": [{"action": "skill", "resource": "beta", "effect": "allow"}]}))
        c, gone = S.start(r.out, {"role": S.PLAIN, "tools": [], "skills": ["alpha", "beta"], "mcp": []}, proj)
        want("a private skill is not offered, not chosen and not named", "beta" not in S.skill_ids(proj) and c["skills"] == ["alpha"] and gone == [] and not any(x["id"] == "beta" for x in S.rows(c, proj)) and "beta" not in r.out.read_text())
        want("and it is denied in the text opencode reads last", S.fixed_rules(proj)["permissions"][-1] == {"action": "skill", "resource": "beta", "effect": "deny"} and json.loads(r.run("private").stdout)["permissions"][-1]["resource"] == "beta")
        skill(W / "cfg/opencode/skills", "folder"); f = W / "cfg/opencode/skills/folder/SKILL.md"; f.write_text(f.read_text().replace("name: folder", 'name: "Hidden One"'))
        L.write_text("hidden one\nALPHA\n"); want("found by its header name or in other letters", not {"folder", "alpha"} & set(S.skill_ids(proj)) and {"folder", "Hidden One", "alpha"} <= {x["resource"] for x in S.private_config(proj)["permissions"]})
        L.unlink(); L.mkdir(); x = r.run("new", str(r.out)); y = r.run("private"); want("a list that cannot be read stops oc in one line", x.returncode and y.returncode and "Traceback" not in x.stderr + y.stderr and "private-skills" in y.stderr); L.rmdir()
        want("without the list it is back", "beta" in S.skill_ids(proj))
        box(); C = W / "cat/catalog.json"; t = C.read_text(); C.unlink(); m = S.repair(r.out); want("no catalog for a moment: the tools stay chosen", m == "" and r.choice()["tools"] == ["box"]); C.write_text(t)
        P.write_text(json.dumps(allow("shell"))); m = S.repair(r.out); want("a tool that is dropped is named", "box" in m and r.choice()["tools"] == [])
        P.write_text("{}"); import importlib.util as u; T = u.module_from_spec(u.spec_from_file_location("t", W / "lib/oc-tools.py")); T.__spec__.loader.exec_module(T)
        (W / "cat/i.sh").write_text('#!/bin/sh\nmkdir "$1"; [ -e /mnt/fail ] && exit 1; echo new > "$1/v"; touch "$1/ok"\n'); (W / "cat/i.sh").chmod(0o755)
        it = {"id": "x", "install": "i.sh", "installed": "@DATA@/x/ok"}; D = S.DATA; D.mkdir(parents=True, exist_ok=True)
        (D / "x").mkdir(); want("a half install is not ready", S.missing(it) != []); (D / "x.old").mkdir(); (D / "x.old/ok").touch(); (D / "x.old/v").write_text("old"); (W / "fail").touch()
        want("a cut-off update brings the good copy back", T.files(it) and (D / "x/v").read_text() == "old" and not (D / "x.old").exists())
        (W / "fail").unlink(); (D / "x/ok").unlink(); want("a half install is replaced", T.files(it) and (D / "x/v").read_text() == "new\n")
    finally: r.stop()

def case_rea():
    """The shipped catalog with a real REA: OC_REA_DIR=the folder "oc tools add rea" made. Not part of the default run."""
    r = Rig(); src = Path(os.environ["OC_REA_DIR"]); os.environ["OC_CATALOG_DIR"] = str(W / "lib/catalog"); env = r.env
    r.env = lambda: {**env(), "OC_CATALOG_DIR": str(W / "lib/catalog"), "DUMMY_SECRET": "sentinel"}
    import oc_session as S
    S.CATALOG = W / "lib/catalog"; (W / "data/oc").mkdir(); (W / "data/oc/rea").symlink_to(src)
    rules = json.loads((S.CATALOG / "rules/rea.json").read_text())["permissions"]
    denied = [x["action"][4:] for x in rules if x["effect"] == "deny"]; r.choose(tools=["rea"], mcp=[])
    try:
        want("the choice keeps rea", r.choice()["tools"] == ["rea"]); r.start(); b = r.ask("first"); want("its skill is offered", "Reverse engineer a shipped binary" in b)
        time.sleep(4)
        r.ask('TOOL execute {"code":"const r = await tools.rea.inspect_binary_hardening({path:\'/usr/bin/true\'}); return JSON.stringify(r).slice(0,300)"}'); time.sleep(5)
        want("a reading tool runs without a question", "sha256" in r.new() or "true" in r.new() and "rror" not in r.new()) or print(r.new()[:600])
        code = "const o=[]; for (const n of %s) { try { await tools.rea[n]({}); o.push('RAN '+n) } catch (e) { o.push(String(e.message)) } } return o.join('|')" % json.dumps(denied).replace('"', "'")
        r.ask("TOOL execute " + json.dumps({"code": code})); time.sleep(3); n = r.new()
        want(f"all {len(denied)} denied tools are unknown to the model", len(denied) == 11 and all(f"Unknown tool 'rea.{d}'" in n for d in denied) and "RAN " not in n.replace("'RAN '+n", "")) or print(n[:900])
        r.ask('TOOL shell {"command":"touch /mnt/run/ran"}'); time.sleep(2); s = r.shot(); want("the shell asks and shows the command", "ermission" in s and "touch /mnt/run/ran" in s and not (W / "run/ran").exists())
        r.key("Escape", wait=2); want("a no means it did not run", not (W / "run/ran").exists())
        ps = [p for p in Path("/proc").glob("[0-9]*") if "rea.mjs" in (p / "cmdline").read_bytes().decode(errors="replace")]
        saved = lambda: json.loads(subprocess.run(["opencode", "api", "--standalone", "permission.saved.list"], cwd=W / "proj", env=r.env(), stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout)["data"]
        t0 = int(time.time() * 1000); r.ask('TOOL shell {"command":"touch /mnt/run/always"}'); time.sleep(2); r.key("Right"); r.key("Enter", wait=1.5); r.key("Enter", wait=2)
        a = saved(); want("Allow always is stored by opencode", [x["action"] for x in a] == ["shell"] and (W / "run/always").exists()) or print(a, r.shot())
        want("REA gets no keys from the environment", bool(ps) and not any(b"DUMMY_SECRET" in (p / "environ").read_bytes() for p in ps))
    finally: r.stop()
    f = Path(f"{r.out}.choice"); c = json.loads(f.read_text()); keep = r.out.read_text(); f.write_text(json.dumps({**c, "since": t0 + 10**7}))
    q = r.run("end", str(r.out)); want("an older shell approval stays", len(saved()) == 1 and not f.exists() and not r.out.exists())
    # the same window, killed: only its files are left, named after a process that is gone
    d = W / "state/oc"; (d / "pick-4000000.json").write_text(keep); (d / "pick-4000000.json.choice").write_text(json.dumps({**c, "since": t0}))
    q = r.run("sweep"); want("a killed window's approval is removed at the next start", saved() == [] and not list(d.glob("pick-*"))) or print(q)
    a = json.loads(r.run("fixed", OC_AUTO="1").stdout)["permissions"]; want("--auto: nothing asks", a and all(x["effect"] != "ask" for x in a))
    os.environ["OC_AUTO"] = "1"; S.start(r.out, c, W / "proj"); o = json.loads(r.out.read_text())["permissions"]
    want("--auto: the shell is refused while rea is on", {"action": "shell", "resource": "*", "effect": "deny"} in o)

for name in sys.argv[1:]:
    print("==", name, flush=True); globals()[f"case_{name}"]()
print("ALL PASS" if not FAILED else f"{len(FAILED)} FAILED"); sys.exit(bool(FAILED))
