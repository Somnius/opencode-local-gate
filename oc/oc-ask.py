#!/usr/bin/env python3
"""oc-ask: send one prompt to the local model through oc-gate and print the answer.

Run it through `oc ask` / `strata-ask`, which start the services and hold the oc session lock while it runs (so the
model is unloaded after the last user, like an opencode session). It queues behind other oc sessions in the gate.

  strata-ask "prompt"                 prompt as arguments
  echo text | strata-ask "prompt"     stdin is appended to the prompt (for files, diffs, logs)
  strata-ask -m qwen3.8-27b "prompt"  another llama-swap model (default strata-qwen4)
  options: -s SYSTEM  --max-tokens N (default 4096)  --temperature T  --json (print the raw response)
"""
import argparse, json, os, sys, time, urllib.error, urllib.request

GATE = os.environ.get("OC_GATE", "http://127.0.0.1:6262")
NAME = os.environ.get("OC_ASK_NAME", "strata-ask")      # the command the user typed


def main():
    p = argparse.ArgumentParser(prog=NAME, description="Ask the local model one question through oc-gate.")
    p.add_argument("prompt", nargs="*")
    p.add_argument("-m", "--model", default=os.environ.get("STRATA_ASK_MODEL", "strata-qwen4"))
    p.add_argument("-s", "--system")
    p.add_argument("--max-tokens", type=int, default=4096)
    p.add_argument("--temperature", type=float)
    p.add_argument("--timeout", type=float, default=7200, help="seconds, including the wait in the gate queue")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()

    prompt = " ".join(a.prompt)
    if not sys.stdin.isatty():
        raw = sys.stdin.buffer.read()
        try:
            extra = raw.decode("utf-8-sig")
        except UnicodeDecodeError:      # on Windows an old text file, in the system's own code page
            extra = raw.decode("mbcs" if os.name == "nt" else "utf-8", "replace")
        if extra.strip():
            prompt = f"{prompt}\n\n{extra}" if prompt else extra
    if not prompt.strip():
        p.error("no prompt (give it as arguments or on stdin)")

    msgs = ([{"role": "system", "content": a.system}] if a.system else []) + [{"role": "user", "content": prompt}]
    body = {"model": a.model, "messages": msgs, "max_tokens": a.max_tokens, "stream": False}
    if a.temperature is not None:
        body["temperature"] = a.temperature
    req = urllib.request.Request(
        f"{GATE}/v1/chat/completions", data=json.dumps(body).encode(),
        headers={"content-type": "application/json",
                 # its own gate session: it waits its turn behind opencode sessions and does not cut into them
                 "x-opencode-session": f"oc-ask-{os.getpid()}",
                 "x-oc-oneshot": "1"})   # and gives the gate back as soon as the answer is sent
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=a.timeout) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        print(f"{NAME}: HTTP {e.code}: {e.read().decode(errors='replace')[:500]}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"{NAME}: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(d, indent=2))
        return 0
    try:
        text = d["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError, TypeError):
        print(f"{NAME}: unexpected response: {json.dumps(d)[:500]}", file=sys.stderr)
        return 1
    print(text.strip())
    u = d.get("usage") or {}
    print(f"[{a.model}: {u.get('prompt_tokens', '?')} in, {u.get('completion_tokens', '?')} out, "
          f"{time.time() - t0:.1f} s incl. load/queue]", file=sys.stderr)
    return 0 if text.strip() else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
