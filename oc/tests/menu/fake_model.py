"""Fake OpenAI-compatible model: fake_model.py PORT OUTDIR. Saves each request (raw bytes) as req-NNN.json.
A user text "TOOL name {json}" makes it call that tool once; anything else is answered "ok-N"."""
import http.server, json, os, re, sys, threading, time
port, out = int(sys.argv[1]), sys.argv[2]; os.makedirs(out, exist_ok=True)
n, lock = [0], threading.Lock()
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        b = json.dumps({"object": "list", "data": [{"id": "cap", "object": "model"}]}).encode()
        self.send_response(200); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("content-length") or 0)); body = json.loads(raw)
        with lock: n[0] += 1; i = n[0]; open(f"{out}/req-{i:03}.json", "wb").write(raw)
        last = body["messages"][-1]; text = json.dumps(last.get("content")) if not isinstance(last.get("content"), str) else last["content"]
        m = re.search(r"TOOL (\w+) (\{.*\})", text) if last["role"] == "user" and body.get("tools") else None
        self.send_response(200); self.send_header("content-type", "text/event-stream"); self.end_headers()
        def ev(d): self.wfile.write(b"data: " + json.dumps(d).encode() + b"\n\n"); self.wfile.flush()
        base = {"id": f"c{i}", "object": "chat.completion.chunk", "created": int(time.time()), "model": "cap"}
        delta = {"role": "assistant", "tool_calls": [{"index": 0, "id": f"call_{i}", "type": "function", "function": {"name": m[1], "arguments": m[2]}}]} if m else {"role": "assistant", "content": f"ok-{i}"}
        ev({**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]})
        ev({**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if m else "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
        self.wfile.write(b"data: [DONE]\n\n"); self.wfile.flush()
http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
