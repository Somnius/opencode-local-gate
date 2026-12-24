#!/usr/bin/env python3
"""oc-video-serve: one video clip per request with stable-diffusion.cpp (sd-cli) and MiniMax-H3 Ref2VA.

llama-swap starts it as the model `h3-video` (oc video). sd-server has a video API, but only an asynchronous one:
llama-swap does not see the job behind it and may stop the server in the middle of a clip. Here the request stays open
until the clip is finished, so the gate and llama-swap know the GPU is busy. If the client goes away, sd-cli is stopped.

POST .../videos/generations  {"prompt", "width", "height", "frames", "steps" (4|6|8, or 20 = the full model), "seed", "references": [base64 png]}
  -> 200 video/mp4, or an error as JSON. GET /health, GET /v1/models. One clip at a time; no model is loaded in between.
Usage: oc-video-serve.py --port N --models DIR [--sd-cli FILE] [--host 127.0.0.1]. Standard library only.
"""
import argparse, base64, http.server, json, os, select, signal, socket, subprocess, sys, tempfile, threading, time

DIT = "minimax_h3_ref2va_hyperflow_flash_14b-Q4_K_M.gguf"   # fast: 4, 6 or 8 steps
FULL = "minimax_h3_ref2va_pruned-Q4_K_M.gguf"               # 20 steps, optional
LLM = "qwen3vl_32b_minimax_h3-Q4_K_M.gguf"
VAE = "minimax_h3_video_vae_fp16.safetensors"
AUDIO_VAE = "minimax_h3_audio_vae_fp32.safetensors"
MAX_BODY = 64 * 1024 * 1024
busy = threading.Lock()
child = None   # the running sd-cli, for SIGTERM


def gone(sock):
    try:
        r, _, _ = select.select([sock], [], [], 0)
        return bool(r) and sock.recv(1, socket.MSG_PEEK) == b""
    except OSError:
        return True


def stop(p):
    """End sd-cli, also when oc guard has paused it (a stopped process only acts on SIGTERM after SIGCONT)."""
    for s in (signal.SIGTERM, signal.SIGCONT):
        try:
            os.killpg(p.pid, s)
        except ProcessLookupError:
            return
    try:
        p.wait(8)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()


def check(b):
    """The request as sd-cli arguments' values, or ValueError."""
    if not isinstance(b, dict) or not isinstance(b.get("prompt"), str) or not b["prompt"].strip():
        raise ValueError("prompt is missing")
    w, h, n, st, seed = (b.get(k, d) for k, d in (("width", 1344), ("height", 768), ("frames", 124), ("steps", 8), ("seed", 42)))
    if not all(type(x) is int for x in (w, h, n, st, seed)):
        raise ValueError("width, height, frames, steps and seed must be whole numbers")
    if not all(256 <= x <= 1344 and x % 32 == 0 for x in (w, h)) or w * h > 1344 * 768:
        raise ValueError("width and height must be multiples of 32 from 256, at most 1344x768 in all")
    if not 22 <= n <= 243 or n % 17 != 5:
        raise ValueError("frames must be 17k+5, from 22 to 243")
    if st not in (4, 6, 8, 20):
        raise ValueError("steps must be 4, 6 or 8, or 20 for the full model")
    if st == 20 and not os.path.exists(os.path.join(A.models, FULL)):
        raise ValueError(f"the full model is not installed: {FULL} is missing from {A.models}")
    refs = b.get("references", [])
    if not isinstance(refs, list) or len(refs) > 9:
        raise ValueError("references must be a list of at most 9 pictures")
    refs = [base64.b64decode(r, validate=True) for r in refs]
    if not all(r[:8] == b"\x89PNG\r\n\x1a\n" for r in refs):
        raise ValueError("references must be PNG pictures")
    return b["prompt"], w, h, n, st, seed % 2**31, refs


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype="application/json"):
        if ctype == "application/json":
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self.reply(200, {"status": "ok"})
        if self.path == "/v1/models":
            return self.reply(200, {"object": "list", "data": [{"id": "h3-video", "object": "model"}]})
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        size = int(self.headers.get("content-length") or 0)
        if not self.path.split("?")[0].endswith("/videos/generations") or not 0 < size <= MAX_BODY:
            self.close_connection = True
            return self.reply(404 if size <= MAX_BODY else 413, {"error": "POST a JSON body to /v1/videos/generations"})
        try:
            job = check(json.loads(self.rfile.read(size)))
        except ValueError as e:
            return self.reply(400, {"error": str(e)})
        if not busy.acquire(timeout=12):   # a stopped clip can take some seconds to end
            return self.reply(503, {"error": "a clip is already being made"})
        try:
            answer = self.make(*job)
        finally:
            busy.release()   # before the answer: the next clip in the queue may come right after it
        if answer:
            self.reply(*answer)

    def make(self, prompt, w, h, n, steps, seed, refs):
        global child
        m = lambda f: os.path.join(A.models, f)
        with tempfile.TemporaryDirectory(prefix="oc-video-") as d:
            open(f"{d}/prompt.txt", "w").write(prompt)
            cmd = [A.sd_cli, "-M", "vid_gen", "--diffusion-model", m(FULL if steps == 20 else DIT), "--llm", m(LLM), "--vae", m(VAE), "--audio-vae", m(AUDIO_VAE),
                   "--prompt-file", f"{d}/prompt.txt", "--cfg-scale", "1.0", "--sampling-method", "euler",
                   *(["--steps", "20"] if steps == 20 else ["--sigmas", f"hyperflow-h3-flash-{steps}"]), "-W", str(w), "-H", str(h), "--fps", "24", "--video-frames", str(n),
                   "-s", str(seed), "--rng", "cpu", "--offload-to-cpu", "--max-vram", "-1", "--mmap", "--vae-tiling", "-o", f"{d}/out.mp4"]
            for i, r in enumerate(refs):
                open(f"{d}/ref{i}.png", "wb").write(r)
                cmd += ["-r", f"{d}/ref{i}.png"]
            t0 = time.time()
            print(f"clip {w}x{h} frames {n} steps {steps} seed {seed} references {len(refs)}", flush=True)
            left = False
            with open(f"{d}/log", "wb") as lf:
                p = child = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
                while p.poll() is None:
                    if gone(self.connection):
                        stop(p)
                        self.close_connection = left = True
                        print(f"client gone after {time.time() - t0:.0f} s, clip stopped", flush=True)
                        break
                    time.sleep(0.5)
            child = None
            if left:
                return None
            tail = open(f"{d}/log", "rb").read()[-3000:].decode(errors="replace")
            if p.returncode or not os.path.exists(f"{d}/out.mp4"):
                print(f"sd-cli failed ({p.returncode}):\n{tail}", flush=True)
                return 500, {"error": f"sd-cli failed ({p.returncode}): {tail[-600:]}"}
            print(f"clip done in {time.time() - t0:.0f} s", flush=True)
            return 200, open(f"{d}/out.mp4", "rb").read(), "video/mp4"


def quit_(*_):
    if child:
        stop(child)
    os._exit(0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--models", required=True); ap.add_argument("--sd-cli", default=os.path.expanduser("~/.local/src/sd.cpp/build/bin/sd-cli"))
    A = ap.parse_args()
    missing = [f for f in [A.sd_cli] + [os.path.join(A.models, x) for x in (DIT, LLM, VAE, AUDIO_VAE)] if not os.path.exists(f)]
    if missing:
        sys.exit("oc-video-serve: missing " + ", ".join(missing))
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, quit_)
    http.server.ThreadingHTTPServer((A.host, A.port), H).serve_forever()
