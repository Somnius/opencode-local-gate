#!/usr/bin/env python3
"""Tests for oc-gate.py against a fake backend (no GPU). Run: python3 -I oc/tests/test_gate.py"""
import http.client
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "..", "oc-gate.py")
UP_PORT, GATE_PORT = 18091, 18090
EVENTS = []          # (t, kind, session, tag)
LOCK = threading.Lock()
ACTIVE = [0, 0]      # current, max seen


class Fake(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        b = b'{"ok":true}'
        self.send_response(200); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_POST(self):
        n = int(self.headers.get("content-length") or 0)
        req = json.loads(self.rfile.read(n))
        sid, tag, dur = self.headers.get("x-opencode-session"), req.get("tag"), req.get("dur", 0.5)
        with LOCK:
            ACTIVE[0] += 1; ACTIVE[1] = max(ACTIVE)
            EVENTS.append((time.time(), "start", sid, tag))
        if req.get("stream"):
            self.send_response(200); self.send_header("content-type", "text/event-stream"); self.send_header("connection", "close"); self.end_headers(); self.close_connection = True
            for i in range(5):
                self.wfile.write(f"data: {i}\n\n".encode()); self.wfile.flush(); time.sleep(dur / 5)
        else:
            time.sleep(dur)
            b = json.dumps({"tag": tag}).encode()
            self.send_response(200); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)
        with LOCK:
            ACTIVE[0] -= 1
            EVENTS.append((time.time(), "end", sid, tag))


def post(sid, tag, dur=0.5, stream=False, oneshot=False):
    c = http.client.HTTPConnection("127.0.0.1", GATE_PORT, timeout=120)
    h = {"content-type": "application/json"}
    if sid:
        h["x-opencode-session"] = sid
    if oneshot:
        h["x-oc-oneshot"] = "1"
    c.request("POST", "/v1/chat/completions", json.dumps({"tag": tag, "dur": dur, "stream": stream}), h)
    r = c.getresponse(); body = r.read(); c.close()
    return r.status, body


def status():
    c = http.client.HTTPConnection("127.0.0.1", GATE_PORT, timeout=5); c.request("GET", "/gate/status")
    d = json.loads(c.getresponse().read()); c.close(); return d


def order():
    return [e[3] for e in EVENTS if e[1] == "start"]


def reset():
    EVENTS.clear(); ACTIVE[1] = 0


def start_gate(idle, maxhold):
    env = dict(os.environ, GATE_LISTEN=f"127.0.0.1:{GATE_PORT}", UPSTREAM=f"http://127.0.0.1:{UP_PORT}",
               IDLE_RELEASE=str(idle), MAX_HOLD=str(maxhold))
    p = subprocess.Popen([sys.executable, "-I", GATE], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    for _ in range(50):
        try:
            c = http.client.HTTPConnection("127.0.0.1", GATE_PORT, timeout=1); c.request("GET", "/gate/status"); c.getresponse().read(); return p
        except OSError:
            time.sleep(0.1)
    raise SystemExit("gate did not start")


RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def session_a(n, gap, dur):
    for i in range(n):
        post("A", f"A{i}", dur); time.sleep(gap)


def free_ports():
    for port in (GATE_PORT, UP_PORT):
        out = subprocess.run(["ss", "-ltnpH", f"sport = :{port}"], capture_output=True, text=True).stdout
        for part in out.split("pid=")[1:]:
            pid = int(part.split(",")[0])
            if pid != os.getpid():
                os.kill(pid, 15)
    time.sleep(0.5)


if __name__ == "__main__":
    free_ports()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", UP_PORT), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    # G1: B arrives during A's task; A's turns are 1 s apart (< idle 3 s): B must wait for A's whole task
    g = start_gate(idle=3, maxhold=600)
    reset()
    ta = threading.Thread(target=session_a, args=(4, 1.0, 0.5)); ta.start(); time.sleep(0.2)
    tb = threading.Thread(target=post, args=("B", "B0", 0.5)); tb.start()
    ta.join(); tb.join()
    check("G1 second session waits for the first session's whole task", order() == ["A0", "A1", "A2", "A3", "B0"], order())
    check("G1 never two requests at the backend at once", ACTIVE[1] == 1, f"max {ACTIVE[1]}")
    b_start = [e[0] for e in EVENTS if e[3] == "B0"][0]; a_end = [e[0] for e in EVENTS if e[3] == "A3" and e[1] == "end"][0]
    check("G1 B starts about idle-release after A's last request", 2.5 <= b_start - a_end <= 5.0, f"{b_start - a_end:.1f}s")

    # G2: A pauses longer than idle release (a long tool run) -> B goes first, A waits for B
    g.terminate(); g.wait(); g = start_gate(idle=3, maxhold=600)
    reset()
    def a_long_gap():
        post("A", "A0", 0.3); time.sleep(4.0); post("A", "A1", 0.3)
    ta = threading.Thread(target=a_long_gap); ta.start(); time.sleep(0.5)
    tb = threading.Thread(target=lambda: [post("B", "B0", 0.3), time.sleep(0.5), post("B", "B1", 0.3)]); tb.start()
    ta.join(); tb.join()
    check("G2 idle holder hands over; returning holder waits its turn", order() == ["A0", "B0", "B1", "A1"], order())
    g.terminate(); g.wait()

    # G3: max hold: A never goes idle, B still gets in after MAX_HOLD
    g = start_gate(idle=30, maxhold=3)
    reset()
    stop = time.time() + 7
    def a_busy():
        i = 0
        while time.time() < stop:
            post("A", f"A{i}", 0.3); i += 1; time.sleep(0.2)
    ta = threading.Thread(target=a_busy); ta.start(); time.sleep(0.3)
    t0 = time.time(); post("B", "B0", 0.3); waited = time.time() - t0
    ta.join()
    check("G3 max hold stops starvation", 2.0 <= waited <= 5.0, f"B waited {waited:.1f}s")
    check("G3 never two at once", ACTIVE[1] == 1, f"max {ACTIVE[1]}")

    g.terminate(); g.wait(); g = start_gate(idle=3, maxhold=600)
    # G4: streaming passes through; G5: non-gated GET is not blocked while a request is in flight
    reset()
    st, body = post("C", "S", 1.0, stream=True)
    check("G4 streaming response passes through", st == 200 and body.count(b"data:") == 5, f"{st} {body[:60]!r}")
    tl = threading.Thread(target=post, args=("D", "long", 3.0)); tl.start(); time.sleep(0.5)
    c = http.client.HTTPConnection("127.0.0.1", GATE_PORT, timeout=5); t0 = time.time(); c.request("GET", "/v1/models"); c.getresponse().read()
    check("G5 GET /v1/models is not gated", time.time() - t0 < 1.0, f"{time.time() - t0:.2f}s")
    tl.join()

    # G6: three sessions at once, FIFO by arrival, never overlapping
    reset()
    ts = []
    for s in ("X", "Y", "Z"):
        t = threading.Thread(target=post, args=(s, s, 0.4)); t.start(); ts.append(t); time.sleep(0.1)
    for t in ts:
        t.join()
    check("G6 three sessions run in arrival order", order() == ["X", "Y", "Z"], order())
    check("G6 never two at once", ACTIVE[1] == 1, f"max {ACTIVE[1]}")

    # G4b: the stream arrives in pieces, not buffered until the end
    c = http.client.HTTPConnection("127.0.0.1", GATE_PORT, timeout=30); t0 = time.time()
    c.request("POST", "/v1/chat/completions", json.dumps({"tag": "S2", "dur": 2.0, "stream": True}),
              {"content-type": "application/json", "x-opencode-session": "C"})
    r = c.getresponse(); first = r.read1(100); t_first = time.time() - t0; r.read(); t_all = time.time() - t0; c.close()
    check("G4b first stream bytes arrive before the stream ends", first.startswith(b"data:") and t_first < t_all - 1.0,
          f"first {t_first:.1f}s, all {t_all:.1f}s")

    # G9: a waiting client that disconnects leaves the queue; the session behind it is not delayed by its work
    reset()
    th = threading.Thread(target=post, args=("H", "H0", 2.0)); th.start(); time.sleep(0.3)
    s = socket.create_connection(("127.0.0.1", GATE_PORT))
    body = json.dumps({"tag": "GONE", "dur": 3.0}).encode()
    s.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nhost: x\r\ncontent-type: application/json\r\n"
              b"x-opencode-session: W\r\ncontent-length: %d\r\n\r\n%s" % (len(body), body))
    time.sleep(0.5); s.close()
    th.join(); time.sleep(1.5)
    check("G9 a client that left the queue is never sent to the backend", "GONE" not in order(), order())
    check("G9 the queue is empty afterwards", status()["waiting"] == [], status())

    # G10: a client that disconnects before the first byte frees the gate at once (upstream connection closed)
    time.sleep(3.5)   # let H's hold expire so K gets the gate and its request reaches the backend
    reset()
    s = socket.create_connection(("127.0.0.1", GATE_PORT))
    body = json.dumps({"tag": "CUT", "dur": 6.0}).encode()
    s.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nhost: x\r\ncontent-type: application/json\r\n"
              b"x-opencode-session: K\r\ncontent-length: %d\r\n\r\n%s" % (len(body), body))
    time.sleep(0.5); s.close(); time.sleep(1.5)
    check("G10 the request reached the backend", "CUT" in order(), order())
    check("G10 gate shows nothing in flight soon after the client left", status()["in_flight"] == 0, status())

    # G7: requests without a session header still work (served one at a time)
    reset()
    st, _ = post(None, "anon", 0.2)
    check("G7 request without session header is served", st == 200)

    # G11: a one-shot client (oc ask) gives the gate up when its request ends; a normal holder keeps it
    g.terminate(); g.wait(); g = start_gate(idle=8, maxhold=600)
    reset()
    post("ASK", "ask", 0.5, oneshot=True)
    check("G11 one-shot holder released at once", status()["holder"] is None, status())
    t = time.time(); post("B11", "b", 0.2)
    check("G11 next session after a one-shot does not wait idle-release", time.time() - t < 2, f"{time.time() - t:.1f}s")
    th = threading.Thread(target=post, args=("ASK2", "ask2", 0.2), kwargs={"oneshot": True}); t = time.time(); th.start(); th.join()
    check("G11 one-shot still waits behind a normal holder's idle-release", time.time() - t > 6, f"{time.time() - t:.1f}s")

    # G8: upstream down -> clear 502, gate keeps running
    g.terminate(); g.wait()
    env = dict(os.environ, GATE_LISTEN=f"127.0.0.1:{GATE_PORT}", UPSTREAM="http://127.0.0.1:18099", IDLE_RELEASE="1")
    g = subprocess.Popen([sys.executable, "-I", GATE], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    for _ in range(50):
        try:
            c = http.client.HTTPConnection("127.0.0.1", GATE_PORT, timeout=1); c.request("GET", "/gate/status"); c.getresponse().read(); break
        except OSError:
            time.sleep(0.1)
    st, body = post("E", "down", 0.1)
    check("G8 upstream down gives 502 with a message", st == 502 and b"failed" in body, f"{st}")
    st2, _ = post("E", "down2", 0.1)
    check("G8 gate is not stuck after an upstream error", st2 == 502)
    g.terminate(); g.wait()

    n_fail = sum(1 for _, ok in RESULTS if not ok)
    print(f"\n{len(RESULTS) - n_fail}/{len(RESULTS)} passed")
    sys.exit(1 if n_fail else 0)
