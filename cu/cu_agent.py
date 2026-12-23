#!/usr/bin/python3
"""Multi-step computer use: a local agent model (Holo4) decides every action itself in the sandbox.

  cu_agent.py "goal text" [--backend x11|wayland] [--model holo4] [--steps 15]

Loop: screenshot -> model (tools: click, type_text, press_key, answer) -> run the action -> new screenshot.
Coordinates are on a 0-1000 grid. Only the last 3 screenshots are kept in the conversation.
"""
import argparse, base64, json, os, sys, tempfile, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cu

TOOLS = [
    {"type": "function", "function": {"name": "click", "description": "Click at (x, y) coordinates",
        "parameters": {"type": "object", "required": ["element", "x", "y"], "properties": {
            "element": {"type": "string", "description": "What is being clicked"},
            "x": {"type": "integer", "description": "X coordinate as integer in [0, 1000]"},
            "y": {"type": "integer", "description": "Y coordinate as integer in [0, 1000]"}}}}},
    {"type": "function", "function": {"name": "scroll", "description": "Scroll with the mouse wheel over the element at (x, y)",
        "parameters": {"type": "object", "required": ["element", "x", "y", "direction"], "properties": {
            "element": {"type": "string", "description": "What is being scrolled"},
            "x": {"type": "integer", "description": "X coordinate as integer in [0, 1000]"},
            "y": {"type": "integer", "description": "Y coordinate as integer in [0, 1000]"},
            "direction": {"type": "string", "enum": ["up", "down"]},
            "amount": {"type": "integer", "description": "Wheel steps, 1-15 (default 5)"}}}}},
    {"type": "function", "function": {"name": "type_text", "description": "Type text into the focused field",
        "parameters": {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "press_key", "description": "Press a key, e.g. Return, Tab, Escape, ctrl+a",
        "parameters": {"type": "object", "required": ["key"], "properties": {"key": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "answer", "description": "Provide a final answer when the task is done",
        "parameters": {"type": "object", "required": ["content"], "properties": {"content": {"type": "string"}}}}},
]
SYSTEM = ("You control a computer screen to complete the user's task. After each action you get a new screenshot. "
          "Use one tool call per step. When the task is finished, call answer.")


def img_part(path):
    return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(open(path, "rb").read()).decode()}}


def trim_images(msgs, n=3):
    seen = 0
    for m in reversed(msgs):
        if isinstance(m.get("content"), list):
            parts = []
            for p in reversed(m["content"]):
                if p.get("type") == "image_url":
                    seen += 1
                    if seen > n:
                        p = {"type": "text", "text": "(older screenshot removed)"}
                parts.append(p)
            m["content"] = list(reversed(parts))


KEEP_SHOTS = int(os.environ.get("CU_KEEP_SHOTS", "3"))
THINK = os.environ.get("CU_THINK", "1") != "0"


def call(model, msgs):
    body = {"model": model, "messages": msgs, "tools": TOOLS, "tool_choice": "required", "temperature": 0.8,
            "max_tokens": 4096, "chat_template_kwargs": {"enable_thinking": THINK}}
    req = urllib.request.Request(cu.GATE + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"content-type": "application/json", "x-opencode-session": "cu-agent-" + str(os.getpid())})
    return json.load(urllib.request.urlopen(req, timeout=900))["choices"][0]["message"]


def run(goal, backend, model, steps, log=print):
    tmp = tempfile.mkdtemp(prefix="cu-agent-")
    shot = cu.shot(backend, os.path.join(tmp, "s0.png")); w, h = cu.size(shot)
    log(f"shots {tmp}")
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": [{"type": "text", "text": "Task: " + goal}, img_part(shot)]}]
    for i in range(1, steps + 1):
        t = time.time(); m = call(model, msgs)
        tcs = m.get("tool_calls") or []
        if not tcs:
            log(f"step {i}: no tool call ({(m.get('content') or '')[:120]!r})"); return None, i
        tc = tcs[0]; name = tc["function"]["name"]
        try:
            a = json.loads(tc["function"]["arguments"] or "{}")
        except json.JSONDecodeError:
            a = None
        bad = not isinstance(a, dict)
        if bad:
            a = {}
        log(f"step {i} ({time.time() - t:.1f}s): {name} {json.dumps(a)}"); result = "done"
        msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": [tc]})
        r = None
        if bad:
            result = "error: the arguments are not valid JSON, nothing was done"
        elif name == "answer":
            return a.get("content", ""), i
        elif name == "click":
            try:
                px, py, _ = cu.to_pixels(float(a["x"]), float(a["y"]), w, h)
            except (KeyError, TypeError, ValueError):
                result = "error: click needs integer x and y"
            else:
                r = cu.clickxy(backend, px, py)
        elif name == "scroll":
            px, py, _ = cu.to_pixels(float(a.get("x", 500)), float(a.get("y", 500)), w, h)
            r = cu.scroll(backend, px, py, a.get("direction", "down"), max(1, min(15, int(a.get("amount") or 5))))
        elif name == "type_text":
            r = cu.type_text(backend, a.get("text", ""))
        elif name == "press_key":
            r = cu.key(backend, a.get("key", ""))
        if r and r.returncode:
            result = "error: " + (r.stderr.strip() or f"{name} not sent")[:200]
        time.sleep(1.0)
        shot = cu.shot(backend, os.path.join(tmp, f"s{i}.png"))
        msgs.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": result})
        msgs.append({"role": "user", "content": [{"type": "text", "text": "Screenshot after the action:"}, img_part(shot)]})
        trim_images(msgs, KEEP_SHOTS)
    return None, steps


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("goal"); ap.add_argument("--backend", default=os.environ.get("CU_BACKEND", "x11"))
    ap.add_argument("--model", default=os.environ.get("CU_MODEL", "holo4")); ap.add_argument("--steps", type=int, default=15)
    a = ap.parse_args()
    try:
        ans, n = run(a.goal, a.backend, a.model, a.steps)
    except RuntimeError as e:
        sys.exit(f"cu: {e}")
    print(f"RESULT steps={n} answer={ans!r}")
