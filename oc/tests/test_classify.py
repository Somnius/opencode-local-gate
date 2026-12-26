#!/usr/bin/env python3
"""oc classify, the skill matcher, the --pick line and jev.sh against fakes: no model, no network, no real HOME."""
import http.server, json, math, os, subprocess, sys, tempfile, threading, time
from pathlib import Path

OC = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(OC)); import oc_match
S = {"running": [("strata-qwen4", "ready")], "top": {"A": .9, "B": .1}, "delay": 0, "codes": [], "seen": [], "raw": None}
ok = bad = 0


def check(name, got, want):
    global ok, bad
    good = got == want; ok += good; bad += not good
    print(("ok   " if good else "FAIL ") + name + ("" if good else f": got {got!r}, want {want!r}"))


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, d, code=200):
        b = json.dumps(d).encode(); self.send_response(code); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if S["running"] == "drip":      # a byte now and then: urlopen's own timeout never fires
            self.send_response(200); self.send_header("content-length", "99"); self.end_headers()
            try:
                for _ in range(20): self.wfile.write(b" "); self.wfile.flush(); time.sleep(.3)
            except OSError: pass
            return
        self.reply(S["running"] if isinstance(S["running"], dict) else {"running": [{"model": m, "state": s} for m, s in S["running"]]})
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["content-length"]))); S["seen"].append((self.path, {k.lower(): v for k, v in self.headers.items()}, b)); time.sleep(S["delay"])
        try:
            if self.path == "/jev": return self.reply(S["raw"] or {}, S["codes"].pop(0) if S["codes"] else 200)
            self.reply(S["raw"] if S["raw"] is not None else {"choices": [{"logprobs": {"content": [{"top_logprobs": [{"token": k, "logprob": math.log(v)} for k, v in S["top"].items()]}]}}]})
        except OSError: pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{srv.server_port}"; T = Path(tempfile.mkdtemp(prefix="oc-classify-test-")); env = {"PATH": f"{T}/bin:/usr/bin:/bin", "HOME": str(T), "OC_GATE": U, "LANG": "C.UTF-8"}


def oc(*a, stdin="", **st):
    S.update({"running": [("strata-qwen4", "ready")], "top": {"A": .9, "B": .1}, "delay": 0, "raw": None, "seen": []}); S.update(st)
    r = subprocess.run([sys.executable, OC / "oc-classify.py", *a], input=stdin, capture_output=True, text=True, env=env); return r.stdout.strip(), r.returncode


check("yes", oc("q?", "t"), ("yes", 0)); h, b = S["seen"][0][1], S["seen"][0][2]
check("one token, thinking off, no session kept", (b["max_tokens"], b["reasoning_effort"], b["strata_checkpoint"]), (1, "none", False))
check("cuts in between turns and hands the gate back", (h.get("x-oc-oneshot"), h.get("x-oc-priority")), ("1", "1"))
check("asks the gate never to load a model", h.get("x-oc-only-loaded"), "strata-qwen4")
check("a CPU model next to it is fine", oc("q?", "t", running=[("sr-bge-m3", "ready"), ("strata-qwen4", "ready")]), ("yes", 0))
check("no", oc("q?", "t", top={"A": .05, "B": .95}), ("no", 0))
check("unsure", oc("q?", "t", top={"A": .6, "B": .4}), ("unsure", 3))
check("options", oc("q?", "t", "-o", "code=x", "-o", "prose", top={"B": .97, "A": .01}), ("prose", 0))
for n, st in {"nothing loaded": {"running": []}, "another model": {"running": [("strata-nemochonk", "ready")]}, "still loading": {"running": [("strata-qwen4", "starting")]}}.items():
    check(f"{n}: unavailable, and no request sent", (oc("q?", "t", **st), len(S["seen"])), (("unavailable", 4), 0))
check("not an option letter", oc("q?", "t", top={"The": .9, "A": .05}), ("unavailable", 4))
check("no logprobs", oc("q?", "t", raw={"choices": [{"message": {"content": "A"}}]}), ("unavailable", 4))
t0 = time.time(); check("busy: gives up", oc("q?", "t", "--timeout", "0.7", delay=3), ("unavailable", 4)); check("in time", time.time() - t0 < 1.6, True)
t0 = time.time(); check("slow drip: gives up", oc("q?", "t", "--timeout", "0.7", running="drip"), ("unavailable", 4)); check("drip: in time", time.time() - t0 < 1.8, True)
for n, r in {"no list": {"x": 1}, "null": {"running": None}, "odd entries": {"running": ["a"]}}.items(): check(f"running {n}: unavailable", oc("q?", "t", running=r), ("unavailable", 4))
check("text that starts with a dash", oc("--timeout", "2", "q?", "--", "-rf is a flag"), ("yes", 0)); check("bad timeout", oc("q?", "t", "--timeout", "0")[1], 2)
env["OC_CLASSIFY_STDIN_WAIT"] = "0.5"; r = subprocess.Popen([sys.executable, OC / "oc-classify.py", "q?"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
try: check("stdin that never ends", r.wait(3), 2)
except subprocess.TimeoutExpired: check("stdin that never ends", "hangs", 2); r.kill()
del env["OC_CLASSIFY_STDIN_WAIT"]
oc("q?", stdin="a" * 9000 + "END"); m = S["seen"][0][2]["messages"][0]["content"]; check("long text cut, end kept", (len(m) < 4400, "END" in m), (True, True))
check("no text", oc("q?")[1], 2); check("one option", oc("q?", "t", "-o", "a")[1], 2); check("double option", oc("q?", "t", "-o", "a=1", "-o", "a=2")[1], 2)

al = oc_match.load_aliases(OC / "skill-aliases.json"); sk = {"code-smells": "Final diff inspection", "omarchy": "Customise the desktop", "pdf": "Read and make PDF files", "xlsx": "Spreadsheets", "plan": "Planning"}
first = lambda t: (oc_match.rank(t, sk, al) or [(None,)])[0][0]
check("match: alias", first("change my hyprland keybindings"), "omarchy"); check("match: Greek", first("Φτιάξε μου ένα πλάνο για αύριο"), "plan")
sk |= {"omarchy-make-plugin": "Make a plugin for the bar", "omarchy-make-theme": "Make a theme", "omarchy-contribute": "Report a bug", "laptop-screen": "See the screen of the laptop: format, click, usb"}
W = oc_match.words
check("words meet", [W(a) == W(b) for a, b in (("themes", "theme"), ("created", "create"), ("creating", "creates"), ("planning", "plan"), ("widgets", "widget"), ("boxes", "box"), ("reviewing", "review"), ("Σχέδιο", "σχεδιο"))], [True] * 8)
check("words stay apart", [W(a) == W(b) for a, b in (("them", "theme"), ("class", "clas"), ("string", "str"), ("need", "ne"))], [False] * 4)
check("match: a word from a description is not enough", oc_match.rank("format the usb stick", sk, al), [])
check("match: a shared family word suggests only its own skill", [s for s, _ in oc_match.rank("omarchy is nice", sk, al)], ["omarchy"])
check("match: a path counts only by its file type", [[s for s, _ in oc_match.rank(t, sk, al)] for t in ("see /srv/dev/omarchy-sync now", "read `~/omarchy/list.pdf`.", "https://omarchy.org/theme")], [[], ["pdf"], []])
check("match: pdf/docx is two words, a relative path is not", [[s for s, _ in oc_match.rank(t, sk, al)] for t in ("convert pdf/docx files", "edit src/omarchy/main now")], [["pdf"], []])
check("match: Greek forms meet", [oc_match.words(t)[0] for t in ("πλάνα", "πλάνου", "έρευνες", "σχεδίου")], [oc_match.words(t)[0] for t in ("πλάνο", "πλάνο", "έρευνα", "σχέδιο")])
check("match: a Greek verb is not the slide deck", oc_match.words("παρουσιάζεται") == oc_match.words("παρουσίαση"), False)
_t = time.monotonic(); [oc_match.rank(c * 100000, sk, al) for c in ("a", "/", ".", "a/", "α")]
check("match: 100k characters without a space stay quick", time.monotonic() - _t < 2, True)
check("match: the longer phrase first", first("make a new theme for omarchy"), "omarchy-make-theme")
f0 = T / "al.json"; f0.write_text('{"pdf": ["scan", 5, null], "x": "y"}'); check("aliases: wrong entries dropped", oc_match.load_aliases(f0), {"pdf": ["scan"]})
f0.write_text("[1]"); check("aliases: wrong shape", oc_match.load_aliases(f0), {})
check("match: nothing", oc_match.rank("hello there", sk, al), []); check("match: empty", oc_match.rank("", sk, al), [])
f = T / "S.md"
for y, w in (("description: plain one", "plain one"), ('description: "quoted: one"', "quoted: one"), ("description: >\n  folded\n  text\nother: x", "folded text"), ("name: x", "")):
    f.write_text(f"---\nname: a\n{y}\n---\nbody"); check(f"description {y[:18]!r}", oc_match.describe(f), w)

# the picker with a fake gum: writes what it was shown, answers from GUM_*
(T / "bin").mkdir(); g = T / "bin/gum"; g.write_text('''#!/usr/bin/python3
import os,sys
a=sys.argv[1:]; open(os.environ["HOME"]+"/gum.log","a").write("\\x1f".join(a)+"\\n")
if a[0]=="input": print(os.environ.get("GUM_GOAL","")); sys.exit(int(os.environ.get("GUM_RC","0")))
h=a[a.index("--header")+1]
if h.startswith("What kind"): print("coding")
elif h.startswith("Skills"): print(os.environ.get("GUM_SKILLS","").replace(",","\\n"))
'''); g.chmod(0o755)
for n, d in (("omarchy", "Customise the desktop"), ("zebra", "Stripes")):
    (T / f".claude/skills/{n}").mkdir(parents=True); (T / f".claude/skills/{n}/SKILL.md").write_text(f"---\nname: {n}\ndescription: {d}\n---\n")
(T / ".config/oc/prompts").mkdir(parents=True); (T / ".config/oc/prompts/coder.md").write_text("You code."); (T / ".config/oc/skill-aliases.json").write_text('{"zebra": ["giraffe"]}'); (T / "w").mkdir()


def pick(goal, rc=0, skills="omarchy"):
    (T / "gum.log").write_text(""); o = T / "o.json"; o.unlink(missing_ok=True)
    r = subprocess.run([sys.executable, OC / "oc-pick.py", "new", o], cwd=T / "w", capture_output=True, text=True, env={**env, "GUM_GOAL": goal, "GUM_RC": str(rc), "GUM_SKILLS": skills})
    s = next((l.split("\x1f") for l in (T / "gum.log").read_text().splitlines() if "\x1fSkills" in l), None)
    return r.returncode, s, json.loads(o.read_text()) if o.exists() else None


_, s, o = pick("fix my hyprland workspace"); check("pick: match first, nothing ticked by it", (s[s.index("--header") + 2 if "--selected" not in s else s.index("--selected") + 2:][0], "omarchy" in ",".join(s[s.index("--selected") + 1:][:1]) if "--selected" in s else False), ("omarchy", False))
check("pick: only the ticked skill allowed", [p["resource"] for p in o["permissions"] if p["action"] == "skill" and p["effect"] == "allow"], ["omarchy"])
_, s, _ = pick("a giraffe"); check("pick: own alias file", "zebra" in s and s.index("zebra") < s.index("omarchy"), True)
_, s, _ = pick(""); check("pick: no line, order as before", [x for x in s if x in ("omarchy", "opencode", "report", "zebra")][-4:], ["omarchy", "opencode", "report", "zebra"])
_, s, o = pick("x", rc=1); check("pick: Esc on the line only skips it", (s is not None, o is not None), (True, True))
check("pick: cancelled writes nothing", (pick("x", rc=130)[0] != 0, pick("x", rc=130)[2]), (True, None))

J = OC.parent / ".claude/jev.sh"
if J.exists():      # not part of the public repo
    (T / "dev").mkdir(); (T / "dev/.env").write_text("TYPESAFE_API" "_KEY=dummy-key\n")
    def jev(raw, codes=(), *a):
        S.update(raw=raw, codes=list(codes), seen=[], delay=0); r = subprocess.run(["bash", J, *(a or ("noul", "q?", "state"))], capture_output=True, text=True, env={**env, "JEV_URL": U + "/jev"}); return r.returncode, r.stdout.strip()
    yes = {"answers": {"q": {"noul": 0.0}}}
    c, out = jev(yes); check("jev: 0.0 is an answer", (c, json.loads(out)["noul"]), (0, 0)); check("jev: fixed version, key sent", (S["seen"][0][2]["model"], S["seen"][0][1]["authorization"]), ("jev-1.16.0", "Bearer dummy-key"))
    check("jev: no answer is an error", jev({"answers": {}})[0], 1); check("jev: refused at once", (jev(yes, [401])[0], len(S["seen"])), (1, 1)); check("jev: busy, then fine", (jev(yes, [429])[0], len(S["seen"])), (0, 2))
    check("jev: choice", jev({"answers": {"q": {"choice": "a"}}}, (), "choice", "q?", "s", "a=1", "b=2")[0], 0); check("jev: an answer that was not offered", jev({"answers": {"q": {"choice": "c"}}}, (), "choice", "q?", "s", "a=1", "b=2")[0], 1); check("jev: option without =", (jev(yes, (), "choice", "q?", "s", "a", "b=2")[0], len(S["seen"])), (2, 0)); check("jev: usage", jev(yes, (), "noul", "q?")[0], 2)
    check("jev: key not on a command line", "Bearer $key" in J.read_text() or "Bearer '\"$key" in J.read_text(), False)
# a reinstall keeps changed profiles
h2 = T / "h2"; (h2 / ".config/oc/profiles").mkdir(parents=True); src = (OC / "install.sh").read_text(); a = src.index("mkdir -p ~/.config/oc/profiles"); b = src.index("# role prompts"); (h2 / ".config/oc/profiles/lean.json").write_text("mine")
subprocess.run(["bash", "-euc", f'here="{OC}"\n' + src[a:b]], env={**env, "HOME": str(h2)}, capture_output=True, check=True)
check("install: changed profile kept, shipped one beside it", ((h2 / ".config/oc/profiles/lean.json").read_text(), (h2 / ".config/oc/profiles/lean.json.shipped").read_text() == (OC / "profiles/lean.json").read_text()), ("mine", True))
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
