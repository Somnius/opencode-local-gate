#!/usr/bin/python3
"""Time model swaps through the oc gate: a 1-token request to each model in turn, cold (right after a swap) and warm.
  swap_bench.py [--seq strata-qwen4,holo31,strata-qwen4,holo4,strata-qwen4] [--rounds 2]"""
import argparse, json, time, urllib.request
GATE = "http://127.0.0.1:6262"

def ask(model):
    body = {"model": model, "messages": [{"role": "user", "content": "Say OK."}], "max_tokens": 1, "temperature": 0,
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(GATE + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"content-type": "application/json", "x-opencode-session": "swap-bench", "x-oc-oneshot": "1"})
    t = time.time(); urllib.request.urlopen(req, timeout=900).read(); return time.time() - t

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--seq", default="strata-qwen4,holo31,strata-qwen4,holo4,strata-qwen4")
    ap.add_argument("--rounds", type=int, default=2); a = ap.parse_args()
    prev = None
    for r in range(a.rounds):
        for m in a.seq.split(","):
            cold = ask(m); warm = ask(m)
            c = "(already loaded)" if m == prev else f"cold {cold:6.1f}s"; prev = m
            print(f"round {r} {m:16s} {c}  warm {warm:5.2f}s", flush=True)
