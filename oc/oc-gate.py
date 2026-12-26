#!/usr/bin/env python3
"""oc-gate: one opencode session at a time in front of llama-swap.

Listens on GATE_LISTEN (default 127.0.0.1:6262) and forwards everything to UPSTREAM (default http://127.0.0.1:6263,
llama-swap). Inference requests (POST to a path ending in chat/completions, completions, completion, messages,
responses, embeddings, infill, rerank, images/generations, images/edits or videos/generations, also under
/upstream/<model>/...) are gated:

- A request carries its opencode session in the `x-opencode-session` header (sent by opencode 2.6 on every request;
  checked by capturing real requests). Requests without it share one session, "no-session-header".
- The session that holds the gate may send requests freely. Others wait, in arrival order (FIFO by first waiting
  request of each session), until the holder has had no request in flight for IDLE_RELEASE seconds (default 45).
  The gap covers the holder's tool runs between model turns, so a second session's work starts after the first
  session's task, not in the middle of it.
- A request with `x-oc-oneshot: 1` (oc ask, oc image, oc video) gives the gate up as soon as it finishes, instead of holding it for
  IDLE_RELEASE seconds.
- A request with `x-oc-priority: 1` (an app with people waiting on it, e.g. a game's Storyteller) goes ahead of the
  queue and does not wait for IDLE_RELEASE: it gets the gate as soon as the holder has nothing in flight, so it
  runs between a coding session's model turns, never in the middle of one. Send it with `x-oc-oneshot: 1` so the
  coding session gets the gate straight back.
- A chat request with `x-oc-only-loaded: MODEL` (oc classify) never loads or swaps a model: once it has the gate, it goes
  straight to that model's engine if the model is loaded and ready, and gets a 409 otherwise.
- MAX_HOLD (default 1800 s): if other sessions are waiting and the holder has held the gate this long, the gate is
  handed over as soon as the holder has nothing in flight, so one session cannot starve the others.
- Only one request is forwarded at a time even inside the holding session (the backend serves one anyway).
- A client that disconnects while waiting leaves the queue. A client that disconnects while its request is being
  answered (before the first byte, or between two of them) makes the gate close the upstream connection, which stops
  the generation, and the gate moves on. So does a client that stays connected but reads nothing for CLIENT_TIMEOUT.

GET /gate/status returns JSON: holder, in_flight, waiting sessions, seconds since the last request finished.
Everything else (GET /v1/models, /health, /running, /api/...) passes through without gating.

Standard library only. Run with `python3 -I oc-gate.py`.
"""
import http.client
import http.server
import json
import os
import select
import socket
import threading
import time
import urllib.parse

LISTEN = os.environ.get("GATE_LISTEN", "127.0.0.1:6262")
UPSTREAM = urllib.parse.urlsplit(os.environ.get("UPSTREAM", "http://127.0.0.1:6263"))
IDLE_RELEASE = float(os.environ.get("IDLE_RELEASE", "45"))
MAX_HOLD = float(os.environ.get("MAX_HOLD", "1800"))
UPSTREAM_TIMEOUT = float(os.environ.get("UPSTREAM_TIMEOUT", "3600"))
CLIENT_TIMEOUT = float(os.environ.get("CLIENT_TIMEOUT", "120"))   # reading a request body from a client, or one write to it
MAX_BODY = int(os.environ.get("MAX_BODY", str(64 * 1024 * 1024)))
GATED_SUFFIX = ("/chat/completions", "/completions", "/completion", "/messages", "/responses", "/embeddings",
                "/infill", "/rerank", "/images/generations", "/images/edits", "/videos/generations")
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "host", "content-length"}


def log(msg):
    try:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)
    except Exception:
        pass


class ClientGone(Exception):
    pass


def client_gone(sock):
    """True if the client closed its side of the connection (readable with nothing to read)."""
    try:
        r, _, _ = select.select([sock], [], [], 0)
        if not r:
            return False
        return sock.recv(1, socket.MSG_PEEK) == b""
    except OSError:
        return True


class Gate:
    def __init__(self):
        self.cv = threading.Condition()
        self.holder = None        # session id holding the gate
        self.since = 0.0          # when the holder got it
        self.in_flight = 0        # requests being forwarded (0 or 1)
        self.last_end = 0.0       # the holder's idle clock: when its last request finished
        self.last_done = 0.0      # when the last forwarded request of any session finished (for the status)
        self.queue = []           # session ids waiting, in arrival order (each once)
        self.waiters = {}         # session id -> number of its requests waiting
        self.prio = {}            # session id -> number of its waiting requests marked x-oc-priority
        self.paused = None        # (holder, since, last_end) a priority request took the gate from

    def _holder_yields(self, now):
        """The holder must let a waiting session in: it went idle long enough, or held too long."""
        others = [s for s in self.queue if s != self.holder]
        if not others or self.holder is None:
            return False
        if any(s in self.prio for s in others):
            return True                         # a priority request waits: hand over between requests
        return now - self.last_end >= IDLE_RELEASE or now - self.since >= MAX_HOLD

    def _free_for(self, sid, now):
        if self.in_flight:
            return False
        if self.holder == sid:
            return not self._holder_yields(now)
        if self.holder is not None and not self._holder_yields(now):
            return False
        # gate is free (or the holder yields): the first priority session in the queue goes, else the first
        # (never the holder itself: a holder that must yield goes behind the others)
        first = next((s for s in self.queue if s in self.prio and s != self.holder),
                     next((s for s in self.queue if s != self.holder), self.queue[0] if self.queue else None))
        return first == sid

    def _leave(self, sid, priority=False):
        if priority:
            self.prio[sid] -= 1
            if not self.prio[sid]:
                del self.prio[sid]
        self.waiters[sid] -= 1
        if not self.waiters[sid]:
            del self.waiters[sid]
            if sid in self.queue:
                self.queue.remove(sid)

    def acquire(self, sid, alive=lambda: True, priority=False):
        """Wait for the gate. Raises ClientGone if alive() turns false while waiting."""
        with self.cv:
            self.waiters[sid] = self.waiters.get(sid, 0) + 1
            if priority:
                self.prio[sid] = self.prio.get(sid, 0) + 1
            gone = False
            try:
                while True:
                    now = time.time()
                    if self.holder == sid and self._holder_yields(now) and sid not in self.queue:
                        self.queue.append(sid)          # the holder goes to the back of the line
                    if self.holder != sid and sid not in self.queue:
                        self.queue.append(sid)
                    if self._free_for(sid, now):
                        break
                    self.cv.wait(timeout=1.0)           # re-check deadlines and the client every second
                    if not alive():
                        gone = True
                        raise ClientGone()
            finally:
                self._leave(sid, priority)
                if gone and self.paused and self.holder == sid and not self.in_flight and not self.waiters.get(sid):
                    paused, self.paused = self.paused, None     # the one-shot that was to hand the gate back has left
                    self._hand_back(paused, time.time())
                self.cv.notify_all()
            if self.holder != sid:
                log(f"gate -> {sid} (was {self.holder}, waiting {len(self.queue)})")
                # a priority request cut in between the holder's requests: remember whose turn it interrupted
                self.paused = (self.holder, self.since, self.last_end) if priority and self.holder is not None else None
                # new holder: its idle clock starts now, not at the previous holder's last request
                self.holder, self.since, self.last_end = sid, time.time(), time.time()
            elif time.time() - self.last_end >= IDLE_RELEASE:
                self.since = time.time()    # back after its idle release ran out, nobody waited: a new hold (MAX_HOLD)
            self.in_flight += 1

    def _hand_back(self, paused, now):
        """A one-shot holder is done. Back to the session a priority one-shot interrupted, else the gate is free."""
        if paused and self.since - paused[2] < IDLE_RELEASE:    # cut-in time - its last request
            # It was mid-task (its last request ended less than IDLE_RELEASE before the cut-in). Its MAX_HOLD clock
            # keeps running; its idle clock skips the length of the cut-in, but isn't restarted: a finished session
            # must still time out.
            self.last_end = paused[2] + (now - self.since)
            self.holder, self.since = paused[0], paused[1]
        else:
            self.holder = None          # one-shot client (oc ask): the next session needn't wait idle-release

    def release(self, sid=None, oneshot=False, priority=False):
        with self.cv:
            self.in_flight -= 1
            now = self.last_end = self.last_done = time.time()
            paused, self.paused = self.paused, None     # only the request that cut in may hand the gate back
            if oneshot and priority and self.waiters.get(sid):
                self.paused = paused        # another one-shot of the same app waits: the last one hands the gate back
            if oneshot and self.holder == sid and not self.waiters.get(sid):
                self._hand_back(paused if priority else None, now)
            self.cv.notify_all()

    def status(self):
        with self.cv:
            return {"holder": self.holder, "in_flight": self.in_flight, "waiting": list(self.queue), "priority_waiting": sorted(self.prio),
                    "idle_s": round(time.time() - self.last_done, 1) if self.last_done else None,
                    "held_s": round(time.time() - self.since, 1) if self.holder else None,
                    "idle_release_s": IDLE_RELEASE, "max_hold_s": MAX_HOLD}


GATE = Gate()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        # the timeout covers only the body read, so idle keep-alive connections between turns stay open
        self.connection.settimeout(CLIENT_TIMEOUT)
        try:
            return self._read_body_inner()
        finally:
            self.connection.settimeout(None)

    def _read_body_inner(self):
        if "chunked" in (self.headers.get("transfer-encoding") or "").lower():
            parts = []
            while True:
                line = self.rfile.readline()
                if not line:
                    raise ValueError("chunked body ended early")
                size = int(line.split(b";")[0].strip(), 16)
                if size < 0:
                    raise ValueError("negative chunk size")
                if size == 0:
                    while self.rfile.readline() not in (b"\r\n", b"\n", b""):
                        pass
                    break
                if size + sum(map(len, parts)) > MAX_BODY:
                    raise ValueError("body too large")
                part = self.rfile.read(size)
                if len(part) != size:
                    raise ValueError("chunked body ended early")
                parts.append(part)
                self.rfile.readline()
            return b"".join(parts)
        n = int(self.headers.get("content-length") or 0)
        if n < 0 or n > MAX_BODY:
            raise ValueError("bad content-length")
        if not n:
            return None
        body = self.rfile.read(n)
        if len(body) != n:
            raise ValueError("body shorter than content-length")
        return body

    def _wait_upstream(self, conn):
        """Wait for the upstream's first bytes, dropping the request if our client goes away meanwhile."""
        up = conn.sock
        # a video clip sends nothing until it is done, and oc video itself waits up to 3 hours
        deadline = time.time() + UPSTREAM_TIMEOUT * (3 if self.path.split("?")[0].endswith("/videos/generations") else 1)
        while time.time() < deadline:
            r, _, _ = select.select([up, self.connection], [], [], 1.0)
            if up in r:
                return
            if self.connection in r:
                if client_gone(self.connection):
                    raise ClientGone()
                time.sleep(1.0)     # client sent more bytes but is alive: don't spin on a readable socket
        raise TimeoutError("upstream did not answer in time")

    def _watch_client(self, up, stop, gone):
        """While an answer is being sent: if the client leaves, close the upstream so a blocked read returns."""
        while not stop.wait(1.0):
            if client_gone(self.connection):
                gone.set()
                try:
                    up.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                return

    def _engine_of(self, model):
        """Address of the engine that runs `model` now, or None. Past llama-swap, which would load a model that is gone."""
        conn = http.client.HTTPConnection(UPSTREAM.hostname, UPSTREAM.port or 80, timeout=3)
        try:
            conn.request("GET", "/running")
            for m in json.loads(conn.getresponse().read(1 << 20))["running"]:
                if m["model"] == model and m["state"] == "ready":
                    u = urllib.parse.urlsplit(m["proxy"])
                    ok = u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost") and u.port
                    return u if ok and u.port not in (UPSTREAM.port, self.server.server_port) else None   # an engine, not us
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError) as e:
            log(f"could not ask llama-swap what is loaded: {e!r}")
        finally:
            conn.close()
        return None

    def _forward(self, body, to=UPSTREAM):
        conn = http.client.HTTPConnection(to.hostname, to.port or 80, timeout=UPSTREAM_TIMEOUT)
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        if body is not None:
            headers["content-length"] = str(len(body))
        stop, gone = threading.Event(), threading.Event()
        self.connection.settimeout(CLIENT_TIMEOUT)      # a client that stops reading must not hold the gate forever
        try:
            try:
                conn.request(self.command, self.path, body=body, headers=headers)
                self._wait_upstream(conn)
                up = conn.sock          # getresponse() drops it from conn when the upstream says connection: close
                r = conn.getresponse()
            except ClientGone:
                log(f"client went away before the answer started: {self.command} {self.path}")
                self.close_connection = True
                return
            except (OSError, http.client.HTTPException) as e:
                self._json(502, {"error": {"message": f"oc-gate: upstream {to.geturl()} failed: {e}"}})
                return
            no_body = self.command == "HEAD" or r.status in (204, 304) or 100 <= r.status < 200
            chunked = r.getheader("content-length") is None and not no_body
            self.send_response(r.status, r.reason)
            for k, v in r.getheaders():
                if k.lower() not in HOP or (k.lower() == "content-length" and not chunked):
                    self.send_header(k, v)
            if chunked:
                self.send_header("transfer-encoding", "chunked")
            self.end_headers()
            if no_body:
                return
            sent, done = 0, False
            threading.Thread(target=self._watch_client, args=(up, stop, gone), daemon=True).start()
            while True:
                chunk = r.read1(65536)
                if not chunk:
                    done = True
                    break
                self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk) if chunked else chunk)
                self.wfile.flush()
                sent += len(chunk)
            if gone.is_set():
                raise BrokenPipeError
            if not chunked and sent != int(r.getheader("content-length")):
                log(f"upstream closed early: {sent} of {r.getheader('content-length')} bytes ({self.path})")
                self.close_connection = True    # or the client waits for the rest
            if chunked:
                try:
                    self.wfile.write(b"0\r\n\r\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    # normal: opencode closes the connection right after the final [DONE] event
                    self.close_connection = True
        except (BrokenPipeError, ConnectionResetError):
            log(f"client went away during a response ({self.path}, {locals().get('sent', 0)} bytes sent, "
                f"upstream {'finished' if locals().get('done') else 'still sending'})")
            self.close_connection = True
        except (OSError, http.client.HTTPException) as e:
            log(f"client went away during a response ({self.path})" if gone.is_set()
                else f"response broken off ({self.path}): {e!r}")
            self.close_connection = True
        finally:
            stop.set()
            conn.close()
            try:
                self.connection.settimeout(None)
            except OSError:
                pass

    def _handle(self):
        if self.path.split("?")[0] == "/gate/status":
            return self._json(200, GATE.status())
        try:
            body = self._read_body()            # read before taking the gate: a slow client cannot block others
        except (OSError, ValueError):
            self.close_connection = True
            return
        path = self.path.split("?")[0].rstrip("/")
        gated = self.command == "POST" and path.endswith(GATED_SUFFIX)
        if not gated:
            return self._forward(body)
        sid = self.headers.get("x-opencode-session") or "no-session-header"   # such clients share one session
        t0 = time.time()
        try:
            GATE.acquire(sid, alive=lambda: not client_gone(self.connection),
                         priority=self.headers.get("x-oc-priority") == "1")
        except ClientGone:
            log(f"{sid} left the queue (client went away after {time.time() - t0:.1f}s)")
            self.close_connection = True
            return
        try:
            if time.time() - t0 > 1:
                log(f"{sid} waited {time.time() - t0:.1f}s")
            only = self.headers.get("x-oc-only-loaded")
            to = self._engine_of(only) if only is not None else UPSTREAM
            if to is None:
                self._json(409, {"error": {"message": f"oc-gate: {only} is not loaded"}})
            else:
                self._forward(body, to)
        finally:
            GATE.release(sid, oneshot=self.headers.get("x-oc-oneshot") == "1",
                         priority=self.headers.get("x-oc-priority") == "1")

    do_GET = do_POST = do_PUT = do_DELETE = do_OPTIONS = do_HEAD = do_PATCH = _handle


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    if os.name == "nt":     # Windows lets a second gate take a port that is in use, unless the first one forbids it
        allow_reuse_address = False

        def server_bind(self):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()


if __name__ == "__main__":
    host, port = LISTEN.rsplit(":", 1)
    log(f"oc-gate on {LISTEN} -> {UPSTREAM.geturl()} (idle release {IDLE_RELEASE}s, max hold {MAX_HOLD}s)")
    Server((host, int(port)), Handler).serve_forever()
