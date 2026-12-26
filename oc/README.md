# oc: opencode on a local model, started only when needed

`oc` opens opencode against a local model. The model starts on the first request and stops when the last
opencode session closes, so it uses no RAM or VRAM the rest of the time. Several opencode windows can be open at
once: they share one model, and only one session's task runs at a time. The second session waits until the first
one's whole task is done, not just its current request.

Built for one 16 GB GPU (RTX 4080 SUPER) with 62 GB of RAM, where only one model fits at a time.

```
opencode ──> oc-gate :6262 ──> llama-swap :6263 ──> Strata (Qwen4-35B-A3B Q3_K_XXS)     default
             one session        one model at a time,  llama-server (Qwen3.8-27B, 96k)
             at a time          starts on demand      llama-server (Qwen4-35B-A3B Unsloth Q3_K_XL)
```

## Use

| Command | What it does |
|---|---|
| `oc` | open opencode (default model `local/strata-qwen4`); any opencode arguments pass through |
| `oc --native` | open `opencode-native` (the Rust client preview) instead |
| `oc ask "prompt"`, `strata-ask "prompt"` | one prompt to the local model, answer on stdout; piped stdin is appended (`git diff \| strata-ask "review this"`). Options: `-m MODEL`, `-s SYSTEM`, `--max-tokens N`, `--json`. Exit code 1 on an error or empty answer |
| `oc image "prompt"` | make a picture (1024x1024, about 13 s from cold) and print its path; `--edit FILE` changes an existing one. Options: `-o FILE.png`, `--size WxH`, `--seed N`, `--full` (35 steps), `--open`. Saved in `~/Pictures/oc`. Set up with `oc setup image`; `--edit` needs ImageMagick |
| `oc video "prompt"` | make a clip with sound, 5 s and upright for phones (768x1344) unless told otherwise, and print its path. `--add NAME --ref FILE... "description"` saves a person, place or thing, `--cast NAME` uses it, `--list` shows them. Options: `--aspect phone\|wide\|square\|portrait\|3:4\|4:3\|cinema`, `--res full\|medium\|small`, `--draft` (small, 6 steps), `--full` (the full model, 20 steps), `--seconds 1-10`, `--sound "..."`, `--ref FILE`, `--size WxH`, `--seed N`, `--prompt-file FILE`, `-o FILE.mp4`, `--open`. Saved in `~/Videos/oc`, the cast in `~/Pictures/oc/cast`. Set up with `oc setup video` |
| `oc setup [image\|video [--full]]` | get the engine (stable-diffusion.cpp, fixed commit) and the model files (fixed sha256) and add the model to the llama-swap config, after a backup. Alone: what is missing |
| `oc status` | open sessions, gate state, loaded model, VRAM and RAM |
| `oc unload` | unload the model now (asks if sessions are open) |
| `oc stop` | unload and stop the background services (asks if sessions are open) |
| `oc gui` | a small zenity window with the same actions |
| `oc log` | follow the oc, gate and llama-swap logs |
| `oc guard [on [HOT [RESUME]] \| off]` | GPU temperature guard, off by default. When on, it runs whenever llama-swap runs and pauses the model server (SIGSTOP) while the GPU is at HOT °C or above, resuming at RESUME °C (default 73/60; RESUME defaults to HOT − 13). No arguments: status, current temperature and the last pauses. Limits go in `~/.config/oc/guard.env` |
| `oc monitor [--once]` | Strata's own live monitor (speed, slots, GPU, requests) for the loaded Strata model; waits if none is loaded. The engine gets a new port on every load, so after a reload quit (`q`) and run it again |

**`strata-ask` for scripts and other AI tools.** It runs like a short `oc` session: it starts the services if
needed, holds the session lock (so the model is unloaded about 50 s after the last user), and queues in the gate
behind any opencode session that is working. It sends `x-oc-oneshot: 1`, so the gate is handed on as soon as its
answer is sent instead of being held for the 45 s idle release. A coding agent (Claude Code, Codex...) can call it
through its shell tool as a local second model, the way it would call any CLI: see
[`docs/AI-AGENTS.md`](../docs/AI-AGENTS.md).

**Apps with people waiting (priority).** An app that serves people, such as a game's Storyteller, can share the
machine with coding sessions. It sends its own `x-opencode-session` plus `x-oc-priority: 1` and `x-oc-oneshot: 1`:
its request then goes ahead of the queue and gets the gate as soon as the holder has nothing in flight, so it runs
between a coding session's model turns (never in the middle of one), and the coding session gets the gate straight
back. Measured with ShadowRealms: a player message that arrived during a coding turn waited only for that turn, and
the coding session resumed 1 s after the reply. If the app also needs embeddings, run the embedding model on the CPU
in a persistent llama-swap group and send those requests to llama-swap directly; see `examples/llama-swap-app.yaml`.

**Keeping the GPU cool.** Two ways, measured on an RTX 4080 SUPER:
- `oc guard on 71 60` (no root). Peaks overshoot HOT by 2–4 °C because the sensor lags a sudden load, so 71 keeps
  them at about 75 °C. A pause lasts 1–3 s; requests carry on afterwards. Turning it off mid-pause resumes the
  server. It costs time only on models that heat the card: Strata Qwen4 peaked at 67–69 °C and never triggered it.
- A lower power limit, `sudo nvidia-smi -pl 250` (resets on reboot). Muse 1.5 then peaked at 70 °C instead of
  78 °C, 3–5% slower; Strata Qwen4 draws about 245 W anyway and did not change.

Pick another model inside opencode (`/models`, provider `local`). llama-swap stops the running model and starts the
new one; the two are never on the GPU together (tested, see below).

## Pieces

| File | Installed to | Role |
|---|---|---|
| `oc` | `~/.local/bin/oc` | launcher; session lock; asks before stopping other GPU users; last-exit unload |
| `oc-gate.py` | `~/.local/lib/oc/oc-gate.py` | small proxy (Python standard library): one opencode session at a time |
| `llama-swap.yaml` | `~/.config/llama-swap/config.yaml` | the models, their commands, 300 s idle stop |
| `systemd/*.service` | `~/.config/systemd/user/` | `llama-swap.service`, `oc-gate.service` (user units, localhost only), `oc-guard.service` (bound to llama-swap) |
| `oc-gui` | `~/.local/bin/oc-gui` | zenity front end |
| `oc-guard` | `~/.local/lib/oc/oc-guard` | GPU temperature guard, run by `oc-guard.service` (enabled with `oc guard on`) |
| `strata-serve` | `~/.local/lib/oc/strata-serve` | starts the Strata Control version marked active (follows `strata update`) |
| `install.sh` | | copies the above, reloads and restarts the units |
| `tests/test_gate.py` | | gate tests against a fake backend (no GPU, about 1 minute) |
| `tests/test_stack.sh` | | real-GPU tests of the whole chain (15 to 30 minutes) |
| `tests/test_longwait.sh` | | a session waits 7 minutes behind another, then must still succeed (about 9 minutes) |

Also needed: `llama-swap` (v284) in `~/.local/bin`, Strata installed with its Qwen4 model, and the Strata run config
copied to `~/.config/llama-swap/strata-qwen4.json` (taken from `~/.local/state/strata/launch/<name>.json` after one
`strata launch`; the copy used here sets `drafting: auto`, `host: 127.0.0.1`, 64k context, int8 KV).
Optional second Strata model: NemoChonk-Nano-95B-A7B Compact (`strata launch --model compact --family nemochonk
--context 64k --vision off ...` once, then copy `~/.local/state/strata/launch/compact-64k.json` to
`~/.config/llama-swap/strata-nemochonk.json`). In opencode it is `local/strata-nemochonk`; `strata-ask -m strata-nemochonk`.

## How the rules are kept

**One model on the GPU.** llama-swap runs one model at a time by default. Asking for another model stops the
running one first (SIGTERM, then up to 60 s, then SIGKILL). The Strata command uses `exec` so the stop signal reaches
Strata's server, which stops its engine (`strata-host`).

**Only while needed.** Nothing loads until the first request. A model stops after 300 s with no requests (llama-swap
`ttl`), and also when the last `oc` session closes: every `oc` holds a shared `flock` on
`~/.local/state/oc/sessions.lock` for its life. On exit it tries to take the lock exclusively; only the last one
succeeds. It then starts a small detached reaper that waits until the gate has been idle for the idle-release time
(so a plain `opencode` started without `oc` is not cut off between turns) and unloads, unless a new `oc` session
started meanwhile. The kernel drops the lock of a killed `oc`, so a crash cannot leave a stale session behind.

**One session at a time.** opencode 2.6 sends `x-opencode-session` on every request (checked by capturing real
requests). `oc-gate` lets the session holding the gate send requests; other sessions wait in arrival order. The gate
passes to the next session once the holder has had nothing in flight for 45 s (`IDLE_RELEASE`): that gap covers the
holder's tool runs between model turns, so its task is not interrupted. If others are waiting and one session has
held the gate for 30 minutes (`MAX_HOLD`), it hands over at its next gap. Only one request reaches the backend at a
time. A client that disconnects while waiting leaves the queue; one that disconnects while being answered makes the
gate close the upstream connection so the generation stops.

**Never stop other GPU users without asking.** At start `oc` looks for a Strata server from `strata launch`, a Strata
server started by hand, `llama-server` processes it did not start, LM Studio models (`lms ps`) and Ollama models
(`ollama ps`). For each it asks (terminal prompt, or zenity from the GUI). With no terminal and no GUI the answer is
no, and `oc` continues with a warning.

## Tests

Gate tests (`python3 -I oc/tests/test_gate.py`, fake backend): all pass.
They cover: whole-task priority, idle hand-over, the max-hold limit, three sessions in arrival order, streaming
passing through in pieces, ungated `GET`, no session header, upstream down (502), a waiting client that disconnects,
a client that disconnects before the first byte, and the one-shot release (`oc ask`): the gate is free at once after
a one-shot request, the next session does not wait the idle release, and a one-shot still waits behind a working
holder; and priority requests (`x-oc-priority`): one runs between a busy session's requests, never two at once, the
busy session resumes right after it, it overtakes a normal session that was already waiting, the session it interrupted gets the gate back (not the next one waiting), a session that had already finished does not get the gate back, and a priority holder that must yield cannot deadlock the queue.

Real-GPU tests (`oc/tests/test_stack.sh`) cover:
nothing loaded before the first request; two cold requests at once start one engine; a second session waits for the
first plus the idle release; a model switch never has two models on the GPU; unload returns RAM and VRAM to the
baseline; two `oc` sessions share one engine and the last exit unloads; `kill -9` of an `oc` does not leave a stale
lock; speed through the whole chain. The script logs CPU load at each step, and the speed test waits for the CPU to
be at least 60% idle, because other heavy jobs share this machine.

**Long waits.** opencode gives up on a request whose response headers take longer than its `headerTimeout` (default
300,000 ms, documented in opencode's config schema). A waiting session can wait far longer than that, so the `local`
provider sets `"headerTimeout": 7200000` (2 hours). Tested: a session waited 416 s behind another, then got the
gate 45 s after the other's last request and finished its task.

**Always reachable.** `install.sh` enables both units at login. They hold no model (about 60 MB RAM together, 0% CPU
idle), so a plain `opencode` with the `local/...` default also works; the model still loads only on demand.
`oc stop` stops them until the next `oc` or login.

## Known limits

- A single tool run longer than 45 s between model turns lets a waiting session in; the first session then waits for
  it. Raise `IDLE_RELEASE` if your tasks run long tools while others wait (see below).
- `kill -9` of the last `oc` skips its exit step. The model then stops at the 300 s idle timeout instead.
- opencode subagents (task tool) send their parent's session id, so they never wait behind their own parent
  (checked: a subagent task through `oc` ran with one session id and no hand-over in the gate log).
- opencode sometimes sends two requests at once in one session (for example a title request next to the first
  turn). The gate passes them one after the other.
- A priority client can cut in between every model turn of a coding session. Give priority only to apps where
  people wait for the answer, and keep their requests short. Back-to-back priority requests (several players at once)
  keep a coding session waiting until MAX_HOLD.
- Clients that send no `x-opencode-session` header share one session. They are still served one request at a time.
- `oc unload` and `oc stop` take the model away from open sessions after asking; their next request loads it again.
- The first request after a start or a switch waits for the model to load (Strata: about 15 to 30 s here).
- Not tested: the zenity GUI (`oc gui`) was not opened during testing, and the `opencode-native` terminal UI
  (`oc --native`) needs a real terminal. The native client's bundled server did complete a task through `oc`.
- `install.sh` restarts running services, which unloads a loaded model.
- Back-to-back sessions (scripts, evals) each wait the 45 s idle release after the previous one. Time models
  against llama-swap directly (port 6263) instead.

## Changing the gate's settings

`install.sh` overwrites `oc-gate.service`, so don't edit that file. Run `systemctl --user edit oc-gate` and put your
values in the drop-in it opens; that one survives reinstalls:

```
[Service]
Environment=IDLE_RELEASE=90
Environment=MAX_HOLD=3600
```

A later `Environment=` for the same variable wins, so list only what you change. Then run
`systemctl --user restart oc-gate` while no session is working.

## Bypass

To run Strata alone on port 8080, outside oc (stop it with `strata launch --stop`):

```
strata launch --model gsq-rco-q3_k_xxs --family qwen4-35b-a3b --context 64k --vision off \
  --access local --port 8080 --no-api-key --no-tui
```

Don't run both at once: `oc` will ask to stop it.

## Bar widget (Omarchy)

`oc/omarchy-plugin/local.oc` is a Quickshell bar widget, styled by the current Omarchy theme. It reads `oc status --json` every 10 s (every 2 s while its card is open).

- Bar icon: opencode's mark (drawn in `OcMark.qml` from opencode's `packages/identity/mark.svg`), dimmed when nothing is loaded, shows the model name when one is, and turns the urgent color while a request runs or waits.
- Left click opens a card with the model, gate state, sessions, VRAM and free RAM, and buttons: Open opencode and Native always; Unload only while a model is loaded; Stop all only while a service runs. Unload and Stop still ask (zenity, 2 min timeout = no) when sessions are open; their row stays hidden until the command has finished.
- Limits: if the shell reloads while Unload/Stop runs, that command is killed with it (run `oc stop` again). The card has no automated test. Only the idle state has been seen on screen; the loaded, working and stopping states and the Unload/Stop flow are not verified yet.
- Right click opens opencode in a new terminal, in the folder named in `~/.config/oc/workdir` (home if none).

`install.sh` copies it to `~/.config/omarchy/plugins/`; then `omarchy bar put local.oc --section right`. The zenity `oc gui` stays for other desktops.

## Choosing skills and MCP servers per session

`oc --pick` asks (gum) what kind of session it is, then which tools, skills and MCP servers it gets. The choice is saved per
session; `oc --pick -c` or `oc --pick -s ID` brings it back without asking. The choice belongs to the window: another chat opened in it runs with the same one. In the window, **`/oc`** changes it at any time: space
switches an entry, and the model gets the change with your next message. A change of role makes it read the whole chat again.
In a plain `oc` window `/oc` offers to close it and open the same chat with the menu.

`oc tools` lists the tools and what each still needs; `oc tools add NAME` installs that: a tool's own files go to
`~/.local/share/oc/NAME` (`oc tools remove NAME` deletes them), programs come from your package manager after a yes.

| Tool | Needs |
|---|---|
| `code-review`, `sources` (quotes checked against the page), `context7` (library docs, online) | nothing |
| `web-browser` | `playwright-cli` (installed with npm) |
| `ci-fix` (failing GitHub checks) | `gh`, signed in |
| `office` (Word, Excel, PDF) | LibreOffice, poppler, about 110 MB of its own |
| `rea` (reverse engineering, [REA](https://www.npmjs.com/package/rea-agents) 7.2.0) | npm with Node.js 22.23.4+, 24.22.1+ or 26.12.1+, about 240 MB of its own |

With `rea` on, reading a file is allowed; the shell, debuggers and anything that writes ask you first, and with `--auto` they are
refused. "Always allow" answers of such a session are removed when it ends; one given for the shell earlier in the same project stays and still counts. It is not a sandbox: a program you agree to run has your
rights, so open hostile files in a VM. The rules are a guard against mistakes, not a lock: a model with a free shell could edit
its own settings. In a project whose settings, or an agent of yours, allow the shell without asking, `rea` is not offered. Don't
switch opencode's own "accept everything" setting on in the middle of such a session: oc sees it only at the next answer.

Skills named in `~/.config/oc/private-skills` (one per line, `#` starts a comment) are never offered, named or allowed in
`--pick`, `/oc` and `--profile`, also when a project's config allows them. For plain `oc`, deny them in your global opencode config too:
it runs on opencode's background service, which reads only that. For your own repos, `release/pre-push` in a clone of this repo is a git hook that stops
a push whose new commits name one of them; the release build checks the same.

A server or skill that a project's own `opencode.json` sets cannot be switched here; the menu shows it as "set by this project".
`oc --profile lean` is the fixed alternative (a saved overlay with `desktop` and `ops` agents). Measurements:
`docs/OC-SKILLS-MCP.md`. How the tools are defined: `catalog/README.md`.

`oc --pick` also has an optional line, "What is this session for?": skills whose name or keywords are in it move to the top of
the list. Nothing is ticked for you and no model is asked. Your own keywords go in `~/.config/oc/skill-aliases.json`
(`{"skill": ["phrase", ...]}`; every word of a phrase must be in the line).

`oc classify "Is this about cooking?" "how long do I boil eggs"` asks the loaded Qwen4 one small question and prints `yes`, `no`,
`unsure` or `unavailable` (exit code 4). Add `-o NAME=MEANING` twice or more for your own answers, `--json` for the
probabilities. It never loads a model: with Qwen4 not loaded it says `unavailable`.
