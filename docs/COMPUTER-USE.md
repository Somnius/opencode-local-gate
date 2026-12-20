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

`cu/build-tools.sh` gets both helpers without root: `Xvfb` is extracted from the signed Arch package
`xorg-server-xvfb`, and `cu-vptr-hold` is built from `vptr-hold.c` (about 30 lines of C).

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

- The big buttons on this test are forgiving; the GTK tests in section 1 have smaller targets and tell the models apart
  much more clearly.
- NemoChonk's failure is a Strata 0.2.35 bug (issues [#10328](https://github.com/Niko1221/Strata/issues/10328) and
  [#10384](https://github.com/Niko1221/Strata/issues/10384)); PR #10332 fixes it. Once that ships, `strata-nemochonk-vision`
  should work as it is.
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
