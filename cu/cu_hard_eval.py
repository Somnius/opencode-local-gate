#!/usr/bin/python3
"""Harder multi-step eval on real apps (Chromium pages served from localhost, LibreOffice Calc), judged by end state.
  cu_hard_eval.py --backend x11|wayland --model holo31 [--runs 3] [--tasks a,b] [--steps 20] [--keep DIR]"""
import argparse, http.server, json, os, random, re, shutil, subprocess, sys, tempfile, threading, time, urllib.request, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cu, cu_agent, apps
HARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hard")
WORDS = ["harbor", "violet", "maple", "comet", "pebble", "lantern", "orbit", "saffron"]
RESULT = {}

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=HARD, **k)
    def log_message(self, *a): pass
    def do_POST(self):
        n = int(self.headers.get("content-length", 0)); RESULT["r"] = json.loads(self.rfile.read(n) or b"{}")
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")

def serve():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1]

def col(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26); s = chr(65 + r) + s
    return s

def ods(path):
    x = zipfile.ZipFile(path).read("content.xml").decode()
    sheets = re.findall(r'<table:table table:name="([^"]+)"', x)
    cells = {}
    for ri, row in enumerate(re.findall(r"<table:table-row[^>]*>(.*?)</table:table-row>", x, re.S)):
        ci = 0
        for m in re.finditer(r"<table:table-cell([^>]*?)(/>|>(.*?)</table:table-cell>)", row, re.S):
            attrs, body = m.group(1), m.group(3) or ""
            rep = int((re.search(r'number-columns-repeated="(\d+)"', attrs) or [0, 1])[1])
            txt = " ".join(re.findall(r"<text:p>(.*?)</text:p>", body))
            f = (re.search(r'table:formula="([^"]+)"', attrs) or [0, ""])[1]
            if txt or f:
                cells[col(ci) + str(ri + 1)] = {"text": txt, "formula": f}
            ci += min(rep, 50)
    return sheets, cells

def web_task(name, port):
    w, n = random.choice(WORDS), random.randint(10, 99)
    if name == "scroll_form":
        topic = random.choice(["Releases", "Security", "Events", "Jobs"]); email = f"{w}@example.org"
        return (f"Subscribe to the newsletter at the bottom of the page with the email {email} and the topic {topic}.", "scroll_form",
                lambda r: r.get("email") == email and r.get("topic") == topic)
    if name == "shipping":
        c = random.choice(["Greece", "Norway", "Portugal", "Japan", "Turkey", "Sweden"]); sp = random.choice(["Express", "Overnight"])
        return (f"Fill in the shipping form: full name {w.title()} Smith, country {c}, delivery speed {sp}. Then press Continue.", "shipping",
                lambda r: r.get("name") == f"{w.title()} Smith" and r.get("country") == c and r.get("speed") == sp)
    if name == "cookie":
        news = random.choice([True, False])
        return (f"Create an account with the username {w}{n}" + (" and tick the product news box." if news else " without product news.")
                + " Allow only necessary cookies.", "cookie",
                lambda r: r.get("user") == f"{w}{n}" and r.get("news") is news and r.get("cookies") == "necessary")
    if name == "table":
        who = random.choice(["Rosa Diaz", "Tara Singh", "Vera Kral", "Xenia Roth", "Yusuf Demir", "Sami Haddad"])
        return (f"Delete the contact {who} from the list, then press Save changes.", "table", lambda r: r.get("deleted") == [who])
    if name == "menu":
        z = random.choice(["75%", "150%", "200%"]); t = random.choice(["Dark", "Sepia"])
        return (f"Using the View menu, set the zoom to {z} and the theme to {t}, then press Apply settings.", "menu",
                lambda r: r.get("zoom") == z and r.get("theme") == t)
    if name == "advanced":
        cache = random.choice(["1 GB", "2 GB", "4 GB"])
        return (f"In the advanced settings, turn off usage statistics and set the cache size to {cache}. Leave everything else as it is, then press Save.",
                "advanced", lambda r: r == {"updates": True, "telemetry": False, "cache": cache, "experimental": False})

def trial(backend, model, task, i, steps, keep, port):
    RESULT.clear(); t0 = time.time(); log = []; swaps = []
    def running():
        try: return [m["model"] for m in json.load(urllib.request.urlopen(f"http://127.0.0.1:6263/running", timeout=5)).get("running", [])]
        except Exception: return ["?"]
    def lg(s):
        log.append(s); r = running()
        r = [m for m in r if not m.startswith("sr-")]
        if r and r != [model]: swaps.append(r)
    if backend == "x11":  # precaution: release modifiers (Xvfb once stopped taking keys after a killed run; cause unknown)
        cu.run(backend, "xdotool", "keyup", "Control_L", "Control_R", "Shift_L", "Shift_R", "Alt_L", "Alt_R", "Super_L")
    work = tempfile.mkdtemp(prefix="cu-hard-")
    if task in ("calc_fill", "calc_rename"):
        doc = os.path.join(work, "book.ods"); shutil.copy(os.path.join(HARD, "blank.ods"), doc)
        w, n = random.choice(WORDS), random.randint(10, 99)
        if task == "calc_fill":
            goal = f"In this spreadsheet type {w} in cell A1 and {n} in cell B1, put a formula in B2 that doubles B1, then save with ctrl+s."
            ok = lambda sh, c: c.get("A1", {}).get("text") == w and c.get("B1", {}).get("text") == str(n) and \
                re.sub(r"\s", "", c.get("B2", {}).get("formula", "")).lower() in ("of:=[.b1]*2", "of:=2*[.b1]", "of:=[.b1]+[.b1]")
        else:
            goal = f"Rename the sheet to {w} using the Sheet menu, then save with ctrl+s."
            ok = lambda sh, c: sh == [w]
        p = apps.calc(backend, doc); wait = 9
    else:
        goal, page, okr = web_task(task, port)
        p = apps.chromium(backend, f"http://127.0.0.1:{port}/{page}.html"); wait = 6
    try:
        time.sleep(wait)
        ans, n_steps = cu_agent.run(goal, backend, model, steps, log=lg)
    except Exception as e:
        ans, n_steps = f"error {e}", -1
    finally:
        time.sleep(2); apps.stop(p)
    shots = next((l[6:] for l in log if l.startswith("shots ")), "")
    time.sleep(1)
    if task.startswith("calc"):
        try: sh, c = ods(doc); res = ok(sh, c); r = {"sheets": sh, "cells": c}
        except Exception as e: res, r = False, {"error": str(e)}
    else:
        r = RESULT.get("r", {}); res = bool(r) and okr(r)
    verdict = "PASS" if res else "FAIL"
    if keep and shots and os.path.isdir(shots):
        dst = os.path.join(keep, f"{backend}-{model}-{task}-{i}-{verdict}"); shutil.copytree(shots, dst, dirs_exist_ok=True)
    shutil.rmtree(shots, ignore_errors=True)
    print(f"{backend} {model} {task} {i} {verdict} {time.time() - t0:.0f}s steps={n_steps} swaps={len(swaps)} "
          f"load={os.getloadavg()[0]:.1f} answer={ans!r} result={json.dumps(r)[:300]} | {goal} | " +
          " ; ".join(l for l in log if not l.startswith("shots ")), flush=True)
    return res

TASKS = ["scroll_form", "shipping", "cookie", "table", "menu", "advanced", "calc_fill", "calc_rename"]
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--backend", default="x11"); ap.add_argument("--model", default="holo31")
    ap.add_argument("--runs", type=int, default=3); ap.add_argument("--tasks", default=",".join(TASKS))
    ap.add_argument("--steps", type=int, default=20); ap.add_argument("--keep", default="")
    ap.add_argument("--no-restart", action="store_true", help="use the running sandbox instead of restarting it")
    a = ap.parse_args(); port = serve(); tot = cnt = 0
    if not a.no_restart:  # start from a fresh sandbox (an X11 one once stopped taking keys after a killed run)
        sb = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sandbox.sh")
        subprocess.run([sb, "stop", a.backend], capture_output=True); time.sleep(1)
        subprocess.run([sb, "start", a.backend], capture_output=True, check=True)
    if a.keep: os.makedirs(a.keep, exist_ok=True)
    for task in a.tasks.split(","):
        for i in range(a.runs):
            tot += trial(a.backend, a.model, task, i, a.steps, a.keep, port); cnt += 1
    print(f"TOTAL {a.backend} {a.model} {tot}/{cnt}")
