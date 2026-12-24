#!/usr/bin/env python3
"""More oc-gate.py tests: clients and backends that misbehave, and the hold/idle clocks. No GPU, own ports.
Run: python3 -I oc/tests/test_gate_edge.py   (can run at the same time as test_gate.py)"""
import http.server
import json
import os
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_gate as T
from test_gate import check, order, post, reset, start_gate, status


class Bad(T.Fake):
    """Fake backend; the tag picks a fault: SILENT = headers then nothing, HUGE = endless body, SHORT = cut-off body."""
    def do_POST(self):
        tag = json.loads(self.rfile.peek(65536)[:int(self.headers["content-length"])])["tag"]
        if tag not in ("SILENT", "HUGE", "SHORT"):
            return super().do_POST()
        self.close_connection = True
        T.EVENTS.append((time.time(), "start", self.headers.get("x-opencode-session"), tag))
        self.send_response(200)
        if tag == "SHORT":
            self.send_header("content-length", "1000"); self.end_headers(); self.wfile.write(b"x" * 10); return
        self.send_header("content-type", "text/event-stream"); self.end_headers(); self.wfile.flush()
        try:
            for _ in range(1000):
                if tag == "SILENT":
                    if self.connection.recv(1) == b"":      # the gate hung up on us
                        T.EVENTS.append((time.time(), "cut", None, tag)); return
                self.wfile.write(b"x" * 65536)
        except OSError:
            T.EVENTS.append((time.time(), "cut", None, tag))


def raw(sid, tag, extra=b""):
    s = socket.create_connection(("127.0.0.1", T.GATE_PORT)); b = json.dumps({"tag": tag}).encode()
    s.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nhost: x\r\nx-opencode-session: %s\r\ncontent-length: %d\r\n%s\r\n%s"
              % (sid.encode(), len(b), extra, b))
    return s


def bg(*a, **k):
    t = threading.Thread(target=post, args=a, kwargs=k); t.start(); return t


def turns(sid, n, gap, dur):
    def f():
        for i in range(n):
            post(sid, f"{sid}{i}", dur); time.sleep(gap)
    t = threading.Thread(target=f); t.start(); return t


if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", T.UP_PORT), Bad)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    os.environ["CLIENT_TIMEOUT"] = "3"

    # E1: the client leaves after the headers, while the backend is silent: the gate must notice and cut the backend
    g = start_gate(idle=2, maxhold=600)
    s = raw("K", "SILENT"); time.sleep(0.7); s.close(); time.sleep(2.5)
    check("E1 client gone in a silent stream frees the gate", status()["in_flight"] == 0, status())
    check("E1 and the backend is cut off", any(e[1] == "cut" for e in T.EVENTS))

    # E2: a connected client that never reads its answer loses the gate after CLIENT_TIMEOUT
    time.sleep(2); reset()
    s = raw("L", "HUGE"); time.sleep(1.0)
    check("E2 the unread answer is in flight", status()["in_flight"] == 1, status())
    time.sleep(5)
    check("E2 a client that stops reading does not hold the gate", status()["in_flight"] == 0, status())
    s.close()

    # E3: the backend dies in a body with a content-length: the client sees the end instead of waiting
    s = raw("M", "SHORT"); s.settimeout(6); got = b""
    try:
        while (d := s.recv(4096)):
            got += d
        ended = True
    except TimeoutError:
        ended = False
    check("E3 a cut-off body ends the client's connection", ended and got.endswith(b"x" * 10), got[-30:])
    g.terminate(); g.wait()

    # E4: MAX_HOLD counts from the start of a task, not from a request long before it
    g = start_gate(idle=2, maxhold=5); reset()
    post("A", "old", 0.1); time.sleep(5.2)
    ta = turns("A", 4, 0.4, 0.4); time.sleep(0.6); tb = bg("B", "b", 0.1); ta.join(); tb.join()
    check("E4 an old idle hold does not cut into a new task", order() == ["old", "A0", "A1", "A2", "A3", "b"], order())
    g.terminate(); g.wait()

    # E5: priority one-shots don't keep a finished session's hold alive
    g = start_gate(idle=3, maxhold=60); reset()
    post("A", "a", 0.1); t0 = time.time(); td = bg("D", "d", 0.1); idle = []
    while td.is_alive() and time.time() - t0 < 12:
        time.sleep(1.0); post("SR", "p", 0.1, oneshot=True, priority=True)
        idle.append(status()["idle_s"])
    td.join(); w = [e[0] for e in T.EVENTS if e[3] == "d"][0] - t0
    check("E5 a waiting session gets in after idle-release despite priority requests", 2.5 < w < 5.5, f"{w:.1f}s")
    check("E5 idle_s is the time since any request, not the holder's clock", max(idle) < 1.0, idle)
    time.sleep(3.2)

    # E6: two priority one-shots of the same app at once: the interrupted session still gets the gate back
    reset(); ta = turns("A", 4, 0.5, 0.6); time.sleep(0.2); td = bg("D", "d", 0.1); time.sleep(0.1)
    ps = [bg("SR", "p", 0.2, oneshot=True, priority=True) for _ in range(2)]
    for t in [ta, td] + ps:
        t.join()
    check("E6 overlapping priority one-shots hand the gate back", order() == ["A0", "p", "p", "A1", "A2", "A3", "d"], order())
    g.terminate(); g.wait()

    # E7: as E6, but the second one-shot's client leaves just before the first one ends
    g = start_gate(idle=8, maxhold=600); reset()
    post("A", "a0", 0.1); tp = bg("SR", "p", 2.5, oneshot=True, priority=True); time.sleep(0.3)
    s = raw("SR", "gone", b"x-oc-priority: 1\r\nx-oc-oneshot: 1\r\n"); time.sleep(2.1); s.close(); tp.join()
    t0 = time.time(); post("A", "a1", 0.1); w = time.time() - t0
    check("E7 a one-shot that leaves the queue doesn't keep the gate", w < 2.5 and "gone" not in order(), f"{w:.1f}s {order()}")
    g.terminate(); g.wait()

    # E8: a picture request (oc image) waits for the holding session like any other, then gives the gate back at once
    g = start_gate(idle=2, maxhold=600); reset()
    ta = turns("A", 3, 0.4, 0.4); time.sleep(0.2); tp = bg("I", "img", 0.2, oneshot=True, path="/v1/images/generations")
    ta.join(); tp.join(); holder = status()["holder"]
    check("E8 a picture request queues and frees the gate", order() == ["A0", "A1", "A2", "img"] and holder is None, (order(), holder))
    g.terminate(); g.wait()

    # E9: the same for a clip (oc video), which goes through /upstream/<model>/
    g = start_gate(idle=2, maxhold=600); reset()
    ta = turns("A", 3, 0.4, 0.4); time.sleep(0.2); tp = bg("V", "vid", 0.2, oneshot=True, path="/upstream/h3-video/v1/videos/generations")
    ta.join(); tp.join(); holder = status()["holder"]
    check("E9 a clip request queues and frees the gate", order() == ["A0", "A1", "A2", "vid"] and holder is None, (order(), holder))
    g.terminate(); g.wait()

    bad = sum(not ok for _, ok in T.RESULTS)
    print(f"\n{len(T.RESULTS) - bad}/{len(T.RESULTS)} passed")
    sys.exit(1 if bad else 0)
