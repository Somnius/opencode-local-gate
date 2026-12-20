#!/usr/bin/python3
"""Repeatable GUI eval in the sandbox: button / checkbox / type, randomised labels each run.
Usage: cu_eval.py --backend x11|wayland --model holo31 [--runs 10] [--tasks button,checkbox,type]
Prints one line per run and a TOTAL; the app writes what really happened to a JSON file."""
import argparse, json, os, random, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cu

POOL = ["Save", "Cancel", "Delete", "Open", "Close", "Apply", "Reset", "Export", "Import", "Search", "Print", "Share"]
WORDS = ["banana", "violet", "harbor", "quartz", "meadow", "copper"]
APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "testapp.py")


def trial(b, model, task, i, view):
    out = os.path.join(cu.STATE, f"res-{b}-{task}-{i}.json")
    if os.path.exists(out):
        os.remove(out)
    labels = random.sample(POOL, 6 if task == "button" else 4)
    target, word = random.choice(labels), random.choice(WORDS)
    env = cu.env_for(b)
    env["GDK_BACKEND"] = "x11" if b == "x11" else "wayland"
    app = subprocess.Popen(["/usr/bin/python3", APP, task, out, json.dumps({"labels": labels})], env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2.5)
    steps, t0 = [], time.time()
    shotfile = view or os.path.join(cu.STATE, f"shot-{b}.png")

    def click(what):
        x, y, unit, raw = cu.locate(b, model, what, shotfile)
        cu.clickxy(b, x, y)
        steps.append(f"{what[:28]!r}->({x},{y},{unit})")
        time.sleep(0.6)

    try:
        if task == "button":
            click(f"Click the button labelled '{target}'.")
        elif task == "checkbox":
            click(f"Click the checkbox labelled '{target}'.")
            click("Click the button labelled 'Submit'.")
        else:
            click("Click the text entry box under the label 'Name:'.")
            cu.type_text(b, word); time.sleep(0.4)
            click("Click the button labelled 'Submit'.")
        for _ in range(10):
            if os.path.exists(out):
                break
            time.sleep(0.3)
        r = json.load(open(out)) if os.path.exists(out) else None
        if r is None:
            ok, note = False, "no result"
        elif task == "button":
            ok, note = r["clicked"] == target, f"want {target} got {r['clicked']}"
        elif task == "checkbox":
            got = [k for k, v in r["state"].items() if v]
            ok, note = got == [target], f"want {target} got {got}"
        else:
            ok, note = r["text"] == word, f"want {word} got {r['text']!r}"
    except Exception as e:
        ok, note = False, f"error {type(e).__name__}: {e}"
    finally:
        app.terminate()
        try:
            app.wait(3)
        except subprocess.TimeoutExpired:
            app.kill()
    print(f"{b} {model} {task} {i} {'PASS' if ok else 'FAIL'} {time.time()-t0:.1f}s {note} | {' '.join(steps)}", flush=True)
    return ok


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--backend", default="x11", choices=["x11", "wayland"])
    p.add_argument("--model", default="holo31")
    p.add_argument("--runs", type=int, default=10)
    p.add_argument("--tasks", default="button,checkbox,type")
    p.add_argument("--view", default="", help="also write each screenshot here (for sandbox.sh view)")
    a = p.parse_args()
    os.makedirs(cu.STATE, exist_ok=True)
    tot = n = 0
    for t in a.tasks.split(","):
        for i in range(1, a.runs + 1):
            n += 1
            tot += trial(a.backend, a.model, t, i, a.view or None)
    print(f"TOTAL {a.backend} {a.model} {tot}/{n}", flush=True)


if __name__ == "__main__":
    main()
