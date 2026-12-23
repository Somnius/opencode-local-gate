#!/usr/bin/python3
"""Multi-step eval for cu_agent.py: a form with a modal confirm window, and a settings window with tabs.
  cu_agent_eval.py [--backend x11|wayland] [--model holo4] [--runs 5]"""
import argparse, json, os, random, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cu, cu_agent
HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = ["harbor", "violet", "maple", "comet", "pebble", "lantern", "orbit", "saffron"]
LABELS = ["Coffee", "Tea", "Sugar", "Milk"]
TABS = {"General": ["Autosave", "Show hints"], "Display": ["Dark mode", "Large text"], "Network": ["Use proxy", "Offline mode"]}

def app(backend, mode, out, cfg):
    env = cu.env_for(backend); env["GDK_BACKEND"] = "x11" if backend == "x11" else "wayland"
    return subprocess.Popen(["/usr/bin/python3", os.path.join(HERE, "testapp.py"), mode, out, json.dumps(cfg)], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def trial(backend, model, task, i):
    out = tempfile.mktemp(suffix=".json")
    if task == "form":
        word, lab = random.choice(WORDS), random.choice(LABELS)
        goal = f"Type {word} as the name, tick {lab}, press Submit, then choose Save in the confirmation window."
        p = app(backend, "form", out, {"labels": LABELS})
        ok = lambda r: r.get("text") == word and r.get("dialog") == "Save" and [k for k, v in r["state"].items() if v] == [lab]
    else:
        tab = random.choice(list(TABS)); item = random.choice(TABS[tab])
        goal = f"Open the {tab} tab, tick {item}, then press Apply."
        p = app(backend, "tabs", out, {})
        ok = lambda r: [k for k, v in r["state"].items() if v] == [item]
    t = time.time(); steps = []
    try:
        time.sleep(2.5); t = time.time()
        ans, n = cu_agent.run(goal, backend, model, 12, log=steps.append)
    except Exception as e:
        ans, n = f"error {e}", -1
    finally:
        time.sleep(1); p.kill()
    r = json.load(open(out)) if os.path.exists(out) else {}
    res = "PASS" if r and ok(r) else "FAIL"
    print(f"{backend} {model} {task} {i} {res} {time.time() - t:.0f}s steps={n} result={json.dumps(r)} | {goal} | " + " ; ".join(steps), flush=True)
    return res == "PASS"

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--backend", default="x11"); ap.add_argument("--model", default="holo4")
    ap.add_argument("--runs", type=int, default=5); a = ap.parse_args()
    tot = 0
    for task in ("form", "tabs"):
        for i in range(a.runs):
            tot += trial(a.backend, a.model, task, i)
    print(f"TOTAL {a.backend} {a.model} {tot}/{2 * a.runs}")
