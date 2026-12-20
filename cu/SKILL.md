---
name: local-computer-use
description: Drive GUI apps in a headless sandbox display (X11 or Wayland) with a local vision model (Holo4-35B-A3B `holo4` for multi-step jobs, Holo-3.1-9B `holo31` for single clicks, or Strata Qwen4 with its picture reader `strata-qwen4-vision`) through the oc gate. Use for local/offline computer use, clicking or typing in a GUI app with the local model, or testing GUI grounding. Never touches the real desktop.
---

# Local computer use (sandbox + local vision model)

Everything runs in a **headless sandbox display**: nothing opens on the desktop and the real cursor never moves. The model only *points*: it answers `click(x,y)` on a 0-1000 grid, and the harness converts that to pixels and clicks.

Code: the `cu/` folder of this repo (`sandbox.sh`, `cu.py`, `cu_agent.py`, `apps.py`, `cu_eval.py`, `cu_agent_eval.py`, `cu_hard_eval.py`, `testapp.py`, `build-tools.sh`). Install the skill by copying this file to your agent's skills folder (for opencode: `~/.config/opencode/skills/local-computer-use/SKILL.md`) and set `CU_DIR` to where `cu/` lives.

## Backends

| | X11 | Wayland |
|---|---|---|
| Display | `Xvfb :5` 1600x1000 | headless sway (`WLR_BACKENDS=headless`), socket saved in `~/.local/state/cu/wayland` |
| Screenshot | `import -window root` | `grim` |
| Click | `xdotool mousemove X Y click 1` | `swaymsg seat - cursor set X Y` + `press/release button1` (needs `cu-vptr-hold` running, which keeps one virtual pointer on the seat) |
| Type / key | `xdotool type` / `xdotool key` | `wtype -s 200 ...` (the 200 ms start delay stops the first letter getting lost) |
| Apps | `DISPLAY=:5 GDK_BACKEND=x11 app` | `WAYLAND_DISPLAY=<sandbox> GDK_BACKEND=wayland app` |

Avoid a nested Hyprland or a rootful `Xwayland` window as the sandbox: the nested one swallowed first clicks, and rootful Xwayland aborted after clicks and its window opened on the active workspace. Never point `WAYLAND_DISPLAY` at your live desktop socket; `cu.py` refuses `wayland-1` (set `CU_LIVE_WAYLAND` if yours differs).

## Models (through the oc gate `127.0.0.1:6262`, one at a time, auto-unload)

- `holo31`: Holo-3.1-9B Q6_K on llama.cpp via llama-swap (Strata can't run it). It reasons before answering, so keep `max_tokens` at 1024 or more, or answers come back cut off.
- `strata-qwen4-vision`: Strata Qwen4-35B-A3B with its picture reader on the CPU. It sometimes answers in pixels instead of the 0-1000 grid; `cu.py` treats any value above 1000 as pixels.
- Results (button / checkbox / type, 10 runs each): **holo31 30/30 on X11 and 30/30 on Wayland**; strata-qwen4-vision 20/30 and 13/30 (its aim is off vertically). Use holo31 for clicking. Log: `cu/results-2026-12-20.log`.
- Inside an opencode session (a shell tool call), prefix `CU_JOIN_HOLDER=1` so `cu.py` uses that session's gate turn instead of waiting 45 s behind it. Run the session on `local/strata-qwen4-vision` with `--model strata-qwen4-vision` to avoid model swaps (tested: 10 s, correct click). Mixing a text model with holo31 swaps models on every call (untested).

## Multi-step agent and real apps

- `./cu_agent.py "goal" --backend x11 --model holo4 --steps 20`: the model plans every step itself with tools `click`, `scroll`, `type_text`, `press_key`, `answer` (0-1000 grid). Default model `holo4` (the one that held up on real apps); `--model holo31` is faster and lighter for simple jobs.
- Which model (real-app eval, 8 tasks x 3 runs, judged by end state): **`holo4` 24/24 on X11, 22/24 on Wayland, median ~72 s per task, 15 GB VRAM in use**; `holo31` 15/24 and 17/24, median ~39 s per task. Use `holo4` for multi-step jobs in real apps and `holo31` for single clicks and simple dialogs. Holo-3.1's typical faults: typing without clicking the field first, looping on native drop-downs, answering "done" without checking. A cold swap from Strata Qwen4 costs ~8 s (holo31) or ~13 s (holo4), and ~17-20 s back. Logs: `cu/results-hard-2026-12-21.log`, `cu/results-swap-2026-12-21.log`.
- Scrolling: X11 uses xdotool buttons 4/5. On Wayland, sway's `seat cursor press button5` is accepted but apps get no wheel event, so `cu.py` uses `cu-vptr-scroll` (virtual-pointer axis events, built by `build-tools.sh`). Check a scroll by looking at the screenshot, not by comparing image hashes.
- Key names: `cu.py` turns `ctrl+s`, `Enter`, `down`, `esc` and the like into names xdotool and wtype accept (wtype needs `-M ctrl -k s -m ctrl` for a combo), and the agent tells the model when a key fails.
- Real apps: launch them with `apps.py` (always under `nice -n 10`; set `CU_CPUS=0-11` or similar to also pin them to CPUs) (`apps.chromium(backend, url)`, `apps.calc(backend, path)`, `apps.stop(p)`). Each launch gets a fresh profile, its own D-Bus session (`dbus-run-session`), `GTK_USE_PORTAL=0` and the matching ozone platform, so nothing reaches your running browser, LibreOffice or desktop portals. A plain `chromium URL` would open in the browser you already have running.
- `./cu_hard_eval.py --backend x11 --model holo4 --runs 3 --keep DIR` (restarts that sandbox first unless `--no-restart`): 8 real-app tasks (Chromium pages in `hard/` served from localhost, LibreOffice Calc), judged by the end state; `--keep` saves each run's screenshots. In test pages, never give an element `id="name"` (it collides with `window.name`) and always set `<meta charset="utf-8">`.

## Commands

```sh
cd "$CU_DIR"
./sandbox.sh start x11            # or: start wayland
DISPLAY=:5 GDK_BACKEND=x11 some-gtk-app &      # launch the app to drive
./cu.py --backend x11 --model holo31 click "the Save button"
./cu.py --backend x11 type "hello"; ./cu.py --backend x11 key Return
./cu.py --backend x11 shot /path/shot.png      # look at it before and after acting
./cu_eval.py --backend wayland --model holo31 --runs 10   # repeatable eval
./sandbox.sh view x11             # optional live view, floating, on workspace $CU_WORKSPACE (default 3)
./sandbox.sh stop all
```

## Rules

- Prefer headless so nothing is visible. If you open a view window on Hyprland, use `hl.dsp.exec_cmd(cmd, { workspace = "3 silent", float = true })` plus a matching window rule, and check where it landed with `hyprctl clients -j`.
- After every click, take a screenshot and check the result before the next step; one action per model call.
- Judge a job by its end state (the saved file, the page's result), never by the model's own "done": both Holo models sometimes claim success that didn't happen.
- New machine: run `./build-tools.sh` (no root: Xvfb from the signed Arch package, `cu-vptr-hold` and `cu-vptr-scroll` from their `.c` files). Needs `xdotool`, `sway`, `grim`, `wtype`, ImageMagick, gcc, `wayland-scanner`; the real-app eval also needs `chromium`, LibreOffice and `dbus-run-session`.
