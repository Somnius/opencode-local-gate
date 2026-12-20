#!/usr/bin/env python3
"""Image tests for a llama-swap model: button grounding (click points) and text reading.
usage: vision_eval.py MODEL [runs]   -> prints one line per test and a total."""
import base64, json, os, re, subprocess, sys, time, urllib.request
MODEL = sys.argv[1]; RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 1
D = os.path.expanduser(os.environ.get("CU_VISION_DIR", "~/.local/state/cu/vision")); os.makedirs(D, exist_ok=True)
W, H = 1600, 1000
BUTTONS = {"Save": (120, 80), "Cancel": (1300, 90), "Settings": (700, 420), "Delete": (180, 820), "Export": (1250, 760), "Help": (760, 880)}
BW, BH = 200, 64
def make_ui():
    p = f"{D}/ui.png"
    if os.path.exists(p): return p
    cmd = ["magick", "-size", f"{W}x{H}", "xc:#f2f2f2", "-font", "/usr/share/fonts/liberation/LiberationSans-Regular.ttf", "-pointsize", "28"]
    for name, (x, y) in BUTTONS.items():
        cmd += ["-fill", "#3b6fd8", "-draw", f"roundrectangle {x},{y} {x+BW},{y+BH} 10,10",
                "-fill", "white", "-annotate", f"+{x+30}+{y+43}", name]
    cmd += ["-fill", "#222", "-pointsize", "22", "-annotate", "+500+250", "Project settings - unsaved changes", p]
    subprocess.run(cmd, check=True); return p
TEXT = "Order 48213: total 312.75 EUR, ship to Volos"
def make_text():
    p = f"{D}/text.png"
    if not os.path.exists(p):
        subprocess.run(["magick", "-size", "1200x300", "xc:white", "-font", "/usr/share/fonts/liberation/LiberationSans-Regular.ttf", "-pointsize", "40",
                        "-fill", "black", "-annotate", "+40+160", TEXT, p], check=True)
    return p
def ask(img, prompt):
    b64 = base64.b64encode(open(img, "rb").read()).decode()
    body = {"model": MODEL, "max_tokens": 4000, "temperature": 0.2,
            "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}},
                                                      {"type": "text", "text": prompt}]}]}
    t = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:6263/v1/chat/completions",
        json.dumps(body).encode(), {"content-type": "application/json"}), timeout=900))
    return (r["choices"][0]["message"].get("content") or ""), time.time() - t
def hit(name, x, y):
    bx, by = BUTTONS[name]; return bx <= x <= bx + BW and by <= y <= by + BH
ok = tot = 0
ui, tx = make_ui(), make_text()
for run in range(1, RUNS + 1):
    for name in BUTTONS:
        tot += 1
        try:
            out, dt = ask(ui, f"This screenshot is {W}x{H} pixels. Where should I click to press the '{name}' button? "
                              'Answer only with JSON: {"x": <pixel x>, "y": <pixel y>}')
        except Exception as e:
            print(f"{MODEL} ground {name} run{run} ERROR {type(e).__name__}"); continue
        nums = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", out.split("</think>")[-1])][:2]
        res = "FAIL"
        if len(nums) == 2:
            x, y = nums
            if hit(name, x, y): res = "PASS(px)"
            elif hit(name, x * W / 1000, y * H / 1000): res = "PASS(0-1000)"
        ok += res.startswith("PASS")
        print(f"{MODEL} ground {name} run{run} {res} {dt:.1f}s -> {out.strip()[-60:]!r}")
    tot += 1
    try:
        out, dt = ask(tx, "Read the text in this image exactly. Answer with the text only.")
        res = "PASS" if TEXT.lower() in out.lower().replace("\n", " ") else "FAIL"
    except Exception as e:
        out, dt, res = repr(e), 0, "ERROR"
    ok += res == "PASS"
    print(f"{MODEL} read run{run} {res} {dt:.1f}s -> {out.strip()[-70:]!r}")
print(f"TOTAL {MODEL} {ok}/{tot}")
