# Computer use with local models

What I tried for letting a local model drive GUI apps, what works, and how NVIDIA's NOCA would fit. Everything goes
through the `oc` stack (gate `127.0.0.1:6262` → llama-swap `127.0.0.1:6263`), so it queues and unloads like a normal
opencode session. Measured on an RTX 4080 SUPER 16 GB, December 2026.

## 1. What works now: `cu/` in a headless sandbox

The harness in [`cu/`](../cu/) runs the app under test on a display that is never shown, so nothing opens on the
desktop and the real mouse is never touched. The model only points: it answers `click(x,y)` on a 0-1000 grid, and
`cu.py` turns that into pixels and clicks.

| | X11 | Wayland |
|---|---|---|
| Display | `Xvfb :5`, 1600x1000 | headless sway (`WLR_BACKENDS=headless`) |
| Screenshot | ImageMagick `import -window root` | `grim` |
| Click | `xdotool mousemove X Y click 1` | `swaymsg seat - cursor set/press/release`, with `cu-vptr-hold` keeping one virtual pointer on the seat |
| Typing | `xdotool type` | `wtype -s 200` (without the start delay the first letter got lost) |

`cu/build-tools.sh` gets the helpers without root: `Xvfb` is extracted from the signed Arch package
`xorg-server-xvfb`, `cu-vptr-hold` is built from `vptr-hold.c` (about 20 lines of C), and `cu-vptr-scroll` (mouse
wheel on Wayland) from `vptr-scroll.c`.

### Results

Three small tasks in a GTK4 test window (`cu/testapp.py`), labels randomised each run, 10 runs per task. The app writes
what really happened to a file, so a pass means the right widget got the click.

| Model | Backend | Button | Checkbox + Submit | Type + Submit | Total |
|---|---|---|---|---|---|
| Holo-3.1-9B (`holo31`) | X11 | 10/10 | 10/10 | 10/10 | **30/30** |
| Holo-3.1-9B (`holo31`) | Wayland | 10/10 | 10/10 | 10/10 | **30/30** |
| Strata Qwen4 + picture reader (`strata-qwen4-vision`) | X11 | 9/10 | 3/10 | 8/10 | 20/30 |
| Strata Qwen4 + picture reader (`strata-qwen4-vision`) | Wayland | 8/10 | 4/10 | 1/10 | 13/30 |

- **Holo** took about 3-8 s per task. It thinks before it answers: with `max_tokens` 200 its answers were cut off
  (`'(50'`, finish reason `length`), and 1024 fixed that.
- **Qwen4's** misses are aim errors, mostly up or down (for example a checkbox click at y≈192 px when the boxes sit at
  63/119/175/231). Why it does worse on Wayland (the test window is dark there, light on X11) is not tested.
- Full log: [`cu/results-2026-12-20.log`](../cu/results-2026-12-20.log).

### From inside an opencode session

An `oc run -m local/strata-qwen4-vision` session was told to run
`CU_JOIN_HOLDER=1 cu/cu.py --backend x11 --model strata-qwen4-vision click 'the button labelled Share'`. The test app
recorded `Share`; it took 10 s with the model already loaded. `CU_JOIN_HOLDER=1` makes `cu.py` use the opencode
session's turn at the gate; without it, every call would wait 45 s for that session to go idle. Not tested: an
opencode session on text-only Qwen4 with `cu.py` on `holo31`, where llama-swap would swap models on every call.

[`cu/SKILL.md`](../cu/SKILL.md) is the same thing as a skill file for agents that read skills.

## 2. What didn't work

- **Nested Hyprland** (a second Hyprland inside the desktop, driven with `hyprctl dispatch` and `send_key_state`):
  Holo pointed at the right things (button 5/5, typing 4/5 in the first round), but the first click after a pointer
  move was often swallowed, reruns scored 0/15 for harness reasons, and screenshots hung while its window was not
  visible.
- **Rootful Xwayland** (`Xwayland :5 -geometry ...`, an X server in a desktop window): clicks arrived, but the server
  aborted (SIGABRT) right after clicks, and its window kept opening on the active workspace.
- **`wlrctl pointer click`** on headless sway: every call adds a virtual pointer and removes it again, so the seat has
  no pointer when the click lands (seen in sway's debug log). `cu-vptr-hold` keeps one attached instead.

## 3. Picture tests on a synthetic screen

`cu/vision_eval.py MODEL [runs]`: a 1600x1000 image with six buttons (asked for a click point, scored in pixels or on
the 0-1000 grid) and one line of text to read back exactly. 2 runs of 6 points + 1 text read each.

| Model | Score | Coordinates it answers in | Time per answer |
|---|---|---|---|
| Strata Qwen4 + picture reader (`strata-qwen4-vision`) | 14/14 | mostly pixels, but 3 of 12 answers on a 0-1000 grid | 0.6-3 s warm (17 s cold) |
| Holo-3.1-9B (`holo31`) | 13/14 | 0-1000 grid; one answer came back in pixels and missed | 2-3 s warm |
| Strata NemoChonk + picture reader | 0 (every request HTTP 400) | | |
| Strata NemoChonk, engine built from PR [#10332](https://github.com/Niko1221/Strata/pull/10332) | 14/14 | pixels | 75-90 s per 1600x1000 image (CPU picture reader) |
| Strata NemoChonk, stock engine 0.1.88 (Strata 0.2.36+) | 14/14 | pixels | 81-121 s per 1600x1000 image (CPU picture reader) |

- The big buttons on this test are forgiving; the GTK tests in section 1 have smaller targets and tell the models apart
  much more clearly.
- NemoChonk's failure is a Strata 0.2.35 bug (issues [#10328](https://github.com/Niko1221/Strata/issues/10328) and
  [#10384](https://github.com/Niko1221/Strata/issues/10384)). Strata 0.2.36 fixed it upstream, and the stock engine now
  scores the same 14/14 as the PR [#10332](https://github.com/Niko1221/Strata/pull/10332) build, so no patched build is needed.
- Strata's picture readers run on the CPU on a 16 GB card, so they don't use extra GPU memory.

## 4. NVIDIA NOCA

[NVIDIA/NOCA](https://github.com/NVIDIA/NOCA) (Apache 2.0) is a framework, not a model: a Go CLI plus a Python agent
with planner, executor (computer / browser / terminal) and assessor roles.

- **How it runs:** the agent runs in an OpenShell sandbox (Docker). The target is a separate machine: a Multipass
  Ubuntu VM made by `noca vm create`, or an existing machine over SSH, running three HTTPS controller services.
- **Models:** any OpenAI-compatible endpoint, per role. The model must accept images and tool calls, including forced
  tool calls. The CLI limits each model request to 180 s.
- **Limits from its docs:** an existing Linux target must be X11 (a Wayland-only session doesn't work), and with the
  current packages a Linux host can't complete the managed controller setup for a Linux target, so expect manual
  steps. Its router uses host port 8090, which is one reason this gate moved to 6262.
- **Their demos** used a large hosted model in every role, and they say weaker models may not finish; the longest
  runs made 260-290 model requests.
- **The sandbox is a plus:** the agent works on its own contained desktop, not yours. It is one extra setup step.
- **Fit with `oc`:** point NOCA's router at the gate `127.0.0.1:6262` to keep the one-at-a-time queue. Holo is the best
  local clicker here, but whether it handles NOCA's forced tool calls is untested.
- **Status:** not tried yet.

## 5. Multi-step agent on real apps

`cu/cu_agent.py` lets the model plan every step itself (tools `click`, `scroll`, `type_text`, `press_key`, `answer`,
0-1000 grid, the tool format from H Company's [Holo4 model card](https://huggingface.co/Hcompany/Holo4-35B-A3B),
thinking on, the last 3 screenshots kept). `cu/apps.py` starts
Chromium and LibreOffice inside the sandbox with a fresh profile, its own D-Bus session and no portals.
`cu/cu_hard_eval.py` runs 8 real-app tasks (6 Chromium pages served from localhost, 2 in LibreOffice Calc), 3 runs
each with random words and targets, at most 20 steps, judged by the end state.

| | Holo-3.1-9B (`holo31`) | Holo4-35B-A3B (`holo4`) |
|---|---|---|
| Simple GTK form and tabs windows (10 runs per backend) | 20/20 | 20/20 |
| Real apps, X11 | 15/24 | 24/24 |
| Real apps, Wayland | 17/24 | 22/24 |
| Median time per real-app task | ~39 s | ~72 s |
| Size / VRAM | 8.3 GB of model files, all layers on the GPU | 22 GB of model files; 15.0 GB VRAM in use during a run (nvidia-smi), part of the experts on the CPU |
| Cold swap from Strata Qwen4 | ~8 s | ~13 s |

Every task, 3 runs each:

| Task (3 runs each) | Holo-3.1 X11 | Holo-3.1 Wayland | Holo4 X11 | Holo4 Wayland |
|---|---|---|---|---|
| Long page: scroll, fill the form, pick from a drop-down | 0/3 | 1/3 | 3/3 | 3/3 |
| Shipping form: 30-item drop-down, radio buttons | 3/3 | 3/3 | 3/3 | 3/3 |
| Cookie banner first, then a sign-up form | 1/3 | 1/3 | 3/3 | 2/3 |
| Delete one row in a 25-row list, save | 1/3 | 1/3 | 3/3 | 3/3 |
| Menu bar with nested submenus | 3/3 | 3/3 | 3/3 | 3/3 |
| Expand a collapsed section, change two settings | 3/3 | 3/3 | 3/3 | 3/3 |
| Calc: text, number, a formula, save | 1/3 | 2/3 | 3/3 | 2/3 |
| Calc: rename the sheet through the menu, save | 3/3 | 3/3 | 3/3 | 3/3 |
| **Total** | **15/24** | **17/24** | **24/24** | **22/24** |

Where Holo-3.1 fails (from the step logs): it types without clicking the field first (cookie banner task), keeps
clicking around the native drop-down near the bottom of the page until it runs out of steps (long-page task),
answers "deleted" without pressing Save or after deleting an extra row (table task), and keeps clicking cells in
Calc without ever saving. Holo4's two misses were one typing-without-focus and one Calc run that ran out of steps.

Bugs in the harness found on the way, all fixed before the final run:
- `wtype -k` rejects key combos (`ctrl+s`) and the name `Enter` with "Unknown key" and exit code 1, and `cu.py`
  ignored the exit code, so those keys were lost without a trace. A combo needs `-M ctrl -k s -m ctrl`.
- xdotool ignores lowercase key names like `down` and `esc` and still exits 0.
- sway's `seat cursor press button5` is accepted, but apps get no wheel event; a virtual-pointer axis event works
  (`cu-vptr-scroll`).
- Once, after a killed run, the Xvfb sandbox stopped taking keystrokes while clicks still worked. Restarting the
  sandbox fixed it; the cause is not known (holding Ctrl down did not reproduce it). `cu_hard_eval.py` now restarts
  the sandbox when it starts (unless `--no-restart`) and releases modifier keys before every run, as a precaution.
- In a test page, an element with `id="name"` collides with `window.name`.

H Company's own harness (hai-agents 1.8.5 and hai-drivers 0.3.1 from PyPI, read from the source, not run): with
`--local --model-url`, `_local_client()` in `hai_agents_cli/app.py` still calls `_sign_in_if_needed()` and also opens
a cloud client for agent lookup and quota; the local desktop driver (`hai_drivers/desktop/local/driver.py`) uses
pyautogui and pynput, which work through X11 only; and its tool list includes shell and file tools
(`run_command_desktop`, `shell`, `write_file`). `cu_agent.py` is a fully offline, sandboxed alternative.

Logs: [`cu/results-agent-2026-12-20.log`](../cu/results-agent-2026-12-20.log),
[`cu/results-hard-2026-12-21.log`](../cu/results-hard-2026-12-21.log),
[`cu/results-swap-2026-12-21.log`](../cu/results-swap-2026-12-21.log).

A small settings test on Holo4's two weak tasks (Wayland, 8 runs per setting): keeping 3 screenshots with thinking on
(the default) passed 6/8, 1 screenshot 5/8, 5 screenshots 4/8, thinking off 4/8 (cookie task 1/4). Too few runs to
rank them firmly, but nothing beat the default. `CU_KEEP_SHOTS` and `CU_THINK=0` change them.
Log: [`cu/results-ablate-2026-12-21.log`](../cu/results-ablate-2026-12-21.log).
