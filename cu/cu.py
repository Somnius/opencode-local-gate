#!/usr/bin/python3
"""Local computer use in a sandbox display, driven by a local vision model through oc.

Backends (both headless, nothing opens on the real desktop):
  x11      Xvfb :5, screenshots with ImageMagick `import`, input with xdotool
  wayland  headless sway (WAYLAND_DISPLAY from ~/.local/state/cu/wayland), screenshots
           with grim, input through `swaymsg seat - cursor` (needs cu-vptr-hold) and wtype

Models (any image-capable llama-swap id; answers are asked on a 0-1000 grid):
  holo31               Holo-3.1-9B, llama.cpp
  strata-qwen4-vision  Strata Qwen4-35B-A3B with its picture reader

Usage:
  cu.py shot FILE                       screenshot of the sandbox
  cu.py locate "the Save button"        print x y (sandbox pixels) the model points at
  cu.py click "the Save button"         locate + click
  cu.py clickxy X Y                     click at sandbox pixels
  cu.py type "text"                     type into the focused widget
  cu.py key Return                      press a key
Options: --backend x11|wayland (env CU_BACKEND, default x11), --model ID (env CU_MODEL, default holo31)
"""
import argparse, base64, json, os, re, subprocess, sys, time, urllib.request

GATE = os.environ.get("OC_GATE", "http://127.0.0.1:6262")
STATE = os.path.expanduser("~/.local/state/cu")
X_DISPLAY = os.environ.get("CU_X_DISPLAY", ":5")


def _wl_env():
    f = os.path.join(STATE, "wayland")
    if not os.path.exists(f):
        sys.exit("cu: wayland sandbox not running (cu/sandbox.sh start wayland)")
    wl, sock = open(f).read().split()
    live = os.environ.get("CU_LIVE_WAYLAND", "wayland-1")
    if wl == live:
        sys.exit("cu: refusing: sandbox socket equals the live desktop socket")
    return dict(os.environ, WAYLAND_DISPLAY=wl, SWAYSOCK=sock)


def env_for(backend):
    if backend == "x11":
        e = dict(os.environ, DISPLAY=X_DISPLAY)
        e.pop("WAYLAND_DISPLAY", None)
        return e
    e = _wl_env()
    e.pop("DISPLAY", None)
    return e


def run(backend, *cmd, timeout=30):
    return subprocess.run(cmd, env=env_for(backend), capture_output=True, text=True, timeout=timeout)


def shot(backend, path):
    if backend == "x11":
        r = run(backend, "import", "-window", "root", path)
    else:
        r = run(backend, "grim", path)
    if r.returncode:
        raise RuntimeError(f"screenshot failed: {r.stderr.strip()}")
    return path


def size(path):
    # PNG header: width/height at bytes 16..24
    with open(path, "rb") as f:
        h = f.read(24)
    return int.from_bytes(h[16:20], "big"), int.from_bytes(h[20:24], "big")


PROMPT = ("{what} Reply only with click(x,y): x and y on a 0-1000 grid, "
          "where (0,0) is the top-left and (1000,1000) the bottom-right of the screenshot.")


def ask(model, img, what, tries=3):
    b64 = base64.b64encode(open(img, "rb").read()).decode()
    body = {"model": model, "max_tokens": 1024, "temperature": 0,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}},
                {"type": "text", "text": PROMPT.format(what=what)}]}]}
    last = ""
    headers = {"content-type": "application/json"}
    sid = os.environ.get("CU_OC_SESSION") or ""
    if not sid and os.environ.get("CU_JOIN_HOLDER") == "1":
        # Called from inside an opencode session's tool run: that session holds the gate and is waiting
        # for us, so ride on its turn instead of queueing behind it (which would cost IDLE_RELEASE per call).
        try:
            st = json.load(urllib.request.urlopen(GATE + "/gate/status", timeout=5))
            sid = st.get("holder") or ""
        except Exception:
            sid = ""
    if sid:
        headers["x-opencode-session"] = sid
    else:
        headers["x-oc-oneshot"] = "1"     # standalone: give the gate back right after each answer
    for _ in range(tries):
        req = urllib.request.Request(GATE + "/v1/chat/completions", json.dumps(body).encode(), headers)
        r = json.load(urllib.request.urlopen(req, timeout=600))
        last = r["choices"][0]["message"].get("content") or ""
        m = re.search(r"click\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*\)", last) or \
            re.search(r"(\d+(?:\.\d+)?)\D+(\d+(?:\.\d+)?)", last)
        if m:
            return float(m.group(1)), float(m.group(2)), last
    raise RuntimeError(f"no point in model answer: {last!r}")


def to_pixels(x, y, w, h):
    # The prompt asks for a 0-1000 grid; a value above 1000 can only be pixels.
    if x > 1000 or y > 1000:
        return int(x), int(y), "px"
    return int(round(x * w / 1000)), int(round(y * h / 1000)), "grid"


def clickxy(backend, x, y):
    if backend == "x11":
        return run(backend, "xdotool", "mousemove", str(x), str(y), "click", "1")
    rs = [run(backend, "swaymsg", "-q", "seat", "-", "cursor", *c)
          for c in (("set", str(x), str(y)), ("press", "button1"), ("release", "button1"))]
    return next((r for r in rs if r.returncode), rs[-1])


def scroll(backend, x, y, direction="down", clicks=5):
    """Wheel-scroll at (x, y). X11: xdotool buttons 4/5. Wayland: wheel events from cu-vptr-scroll."""
    btn = {"up": "4", "down": "5", "left": "6", "right": "7"}.get(direction, "5")
    if backend == "x11":
        return run(backend, "xdotool", "mousemove", str(x), str(y), "click", "--repeat", str(clicks), "--delay", "40", btn)
    else:
        # sway accepts `seat cursor press button5` but apps get no wheel event; a virtual pointer axis does work.
        if direction in ("up", "down"):
            return run(backend, "cu-vptr-scroll", str(x), str(y), "1600", "1000", str(clicks if direction == "down" else -clicks))
        return run(backend, "wtype", "-k", "Right" if direction == "right" else "Left")


def type_text(backend, text):
    limit = 30 + 0.05 * len(text)     # 30 ms per character plus a margin
    if backend == "x11":
        return run(backend, "xdotool", "type", "--delay", "30", "--", text, timeout=limit)
    return run(backend, "wtype", "-s", "200", "-d", "30", "--", text, timeout=limit)


ALIAS = {"enter": "Return", "return": "Return", "esc": "Escape", "escape": "Escape", "tab": "Tab", "space": "space",
         "backspace": "BackSpace", "del": "Delete", "delete": "Delete", "up": "Up", "down": "Down", "left": "Left",
         "right": "Right", "home": "Home", "end": "End", "pageup": "Prior", "pgup": "Prior", "pagedown": "Next",
         "pgdn": "Next", "insert": "Insert", "+": "plus", "-": "minus"}
MODS = {"ctrl": "ctrl", "control": "ctrl", "alt": "alt", "shift": "shift", "super": "super", "win": "super",
        "meta": "super", "cmd": "super", "command": "super"}


def parse_key(k):
    """'Ctrl+S' -> (['ctrl'], 's'); 'enter' -> ([], 'Return'); 'F5' stays 'F5'. ValueError on an unknown modifier."""
    if k == " " or k.endswith("+ "):
        k = k[:-1] + "space"
    k = k.replace(" ", "")
    parts = [p for p in k.split("+") if p] or [k]
    if k == "+" or k.endswith("++"):     # the plus key itself: '+', 'ctrl++'
        parts = [p for p in k[:-1].split("+") if p] + ["+"]
    mods = []
    for p in parts[:-1]:
        m = MODS.get(re.sub("_[lr]$", "", p.lower()))
        if not m:
            raise ValueError(f"unknown modifier {p!r} in {k!r}")
        mods.append(m)
    last = parts[-1]
    name = ALIAS.get(last.lower(), last.lower() if len(last) == 1 and mods else last)
    return mods, name


def key(backend, k):
    try:
        mods, name = parse_key(k)
    except ValueError as e:
        return subprocess.CompletedProcess([], 1, "", str(e))
    if backend == "x11":
        r = run(backend, "xdotool", "key", "+".join(mods + [name]))
        if "No such key name" in r.stderr:     # xdotool only warns about it
            r.returncode = r.returncode or 1
        return r
    wm = {"super": "logo"}
    argv = ["wtype", "-s", "200"]
    for m in mods:
        argv += ["-M", wm.get(m, m)]
    argv += ["-k", name]
    for m in reversed(mods):
        argv += ["-m", wm.get(m, m)]
    return run(backend, *argv)


def locate(backend, model, what, img=None):
    img = img or os.path.join(STATE, f"shot-{backend}.png")
    os.makedirs(STATE, exist_ok=True)
    shot(backend, img)
    w, h = size(img)
    gx, gy, raw = ask(model, img, what)
    x, y, unit = to_pixels(gx, gy, w, h)
    return x, y, unit, raw


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backend", default=os.environ.get("CU_BACKEND", "x11"), choices=["x11", "wayland"])
    p.add_argument("--model", default=os.environ.get("CU_MODEL", "holo31"))
    p.add_argument("cmd", choices=["shot", "locate", "click", "clickxy", "type", "key"])
    p.add_argument("args", nargs="*")
    a = p.parse_args()
    try:
        r = command(a)
    except RuntimeError as e:
        sys.exit(f"cu: {e}")
    if r and r.returncode:
        sys.exit(f"cu: {a.cmd} not sent: {r.stderr.strip()}")


def command(a):
    r = None
    if a.cmd == "shot":
        print(shot(a.backend, a.args[0] if a.args else os.path.join(STATE, "shot.png")))
    elif a.cmd in ("locate", "click"):
        x, y, unit, raw = locate(a.backend, a.model, " ".join(a.args))
        if a.cmd == "click":
            r = clickxy(a.backend, x, y)
        print(x, y, unit, json.dumps(raw))
    elif a.cmd == "clickxy":
        r = clickxy(a.backend, int(a.args[0]), int(a.args[1]))
    elif a.cmd == "type":
        r = type_text(a.backend, " ".join(a.args))
    elif a.cmd == "key":
        r = key(a.backend, a.args[0])
    return r


if __name__ == "__main__":
    main()
