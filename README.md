<p align="center">
  <img src="docs/img/logo.svg" width="112" alt="oc-local-opencode logo">
</p>

<h1 align="center">oc-local-opencode</h1>

<p align="center">
  opencode on a local model that loads when you need it, unloads when you don't,<br>
  and lets several sessions share one GPU without stepping on each other.
</p>

<p align="center"><sub>Not a fork: this is the normal opencode with the <code>oc</code> command around it. It isn't affiliated with the opencode project.<br>
Until December 2026 this repo was called <code>opencode-local-gate</code>; the old links still work.</sub></p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/GUIDE.md">Easy guide</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#models-i-run">Models</a> ·
  <a href="#numbers-from-my-machine">Numbers</a> ·
  <a href="#oc-tty-no-desktop-at-all">oc tty</a> ·
  <a href="#computer-use-with-a-local-model">Computer use</a> ·
  <a href="#install">Install</a> ·
  <a href="#docs">Docs</a>
</p>

---

I wanted opencode on a local model without the model sitting in my RAM all day, and without two sessions fighting
over one GPU. So I wrapped it. The `oc` command starts the model on the first request, unloads it shortly after the
last session closes, and puts every opencode window behind one gate so only one task runs on the GPU at a time.

My box: one RTX 4080 SUPER (16 GB), Ryzen 9 5950X, 64 GB RAM, Arch with Omarchy. Only one model fits at a time,
which is the whole reason this exists.

## How it fits together

<p align="center"><img src="docs/img/architecture.svg" alt="opencode and strata-ask go through oc-gate on 6262, then llama-swap on 6263, which runs one engine at a time: Strata or llama.cpp"></p>

- **oc-gate** (`oc/oc-gate.py`, port **6262**, "OC" on a phone keypad) is a small proxy. opencode sends a session
  id with every request, so the gate can hold a second session until the first session's whole task is done, not
  just its current request.
- **llama-swap** (port **6263**) starts the model a request asks for and stops the others, so there is never more
  than one engine on the GPU.
- **oc** (`oc/oc`) is the command you type. It brings the services up, opens opencode, and when the last `oc`
  closes it tells llama-swap to unload.

## What it looks like

<table>
<tr>
<td width="50%" valign="top"><img src="docs/img/oc-status.png" alt="oc status with the Strata model loaded"><br>
<sub><code>oc status</code> with the model loaded: sessions, the gate, the model, VRAM and RAM.</sub></td>
<td width="50%" valign="top"><img src="docs/img/oc-pick.png" alt="oc --pick role menu"><br>
<sub><code>oc --pick</code>: pick a role, then the skills and MCP servers for this session.</sub></td>
</tr>
<tr>
<td colspan="2" align="center"><img src="docs/img/widget-bar.png" width="300" alt="Omarchy bar widget showing strata-qwen4"><br>
<sub>The Omarchy bar widget shows the loaded model. Click it for a card with the same actions as <code>oc</code>.</sub></td>
</tr>
</table>

## Quick start

```
# grab the installer from the releases page, then:
bash oc-local-opencode-0.3.0.run --check   # look only: OS, GPU, RAM, what you already have
bash oc-local-opencode-0.3.0.run           # menu, plan, asks before doing anything
oc                                           # first message loads the model (15-30 s), then full speed
```

New to this? The [easy guide](docs/GUIDE.md) goes through everything step by step, with examples to copy.

The details (config paths, Strata run configs, the opencode provider) are under [Install](#install).

## Commands

| Command | What it does |
|---|---|
| `oc` | Opens opencode on the local model (once the provider from `examples/` is in your opencode config). First message loads it (15-30 s), then full speed. |
| `oc --pick` | Asks for a role, then which skills and MCP servers this session gets. Saved per session. |
| `oc --pick -c`, `oc --pick -s ID` | Continues the last (or a given) session with its saved role, skills and MCP servers, without asking. A session with nothing saved gets the questions once. |
| `oc --native` | Same, with the `opencode-native` client. |
| `oc --profile lean` | A fixed, smaller setup with two extra agents (`desktop`, `ops`) you switch with Tab. |
| `strata-ask "prompt"`, `oc ask` | One prompt from the shell, answer on stdout. `git diff \| strata-ask "review this"` works. `-m MODEL` picks another model. |
| `oc image "prompt"` | Makes a picture, or changes one with `--edit FILE`. Optional: `oc setup image` gets what it needs. |
| `oc video "prompt"` | Makes a short clip with sound, upright for phones; `--aspect wide` and others change the shape. `--cast NAME` keeps a saved person, place or thing the same from clip to clip. Optional: `oc setup video`. Read the [licence note](docs/GUIDE.md#1-set-up) first: the model isn't licensed in the EU, the UK, South Korea or the US. |
| `oc setup` | Shows what pictures and clips still need. |
| `oc status` | Sessions, gate state, loaded model, VRAM and RAM. |
| `oc unload`, `oc stop` | Unload now, or also stop the services. Both ask if sessions are open. |
| `oc log` | Follow the logs. |
| `oc monitor` | Strata's own live monitor (answer speed, slots, GPU, recent requests) for whichever Strata model is loaded. Waits if none is. |
| `oc guard on [HOT [RESUME]]`, `oc guard off` | Keeps the GPU cool: pauses the model for a second or two whenever the card reaches HOT °C, until it's back at RESUME °C. Off by default; `oc guard` shows the state. `oc guard on 71 60` keeps my 4080 near 75 °C. |
| `oc gui` | A small zenity window with the same actions, for desktops without the widget. |
| `oc tty` | Logs out of the desktop and runs oc on a text console. See [below](#oc-tty-no-desktop-at-all). Omarchy only for now. |

### Roles

`oc --pick` starts with a role. A role is a short master prompt that replaces opencode's base prompt for the build
agent (the default one; the plan agent keeps its own). opencode still adds your skills, AGENTS.md and the
environment block on top.

| Role | For | Skills ticked by default |
|---|---|---|
| `coder` | changes in a repo, runs the tests after editing | code-smells, risk-kiss-plan, plan, functional-design, opencode |
| `reviewer` | reads a diff and reports real bugs, changes nothing | code-smells |
| `writer` | drafts and edits text in your voice, never invents facts | none |
| `translator` | keeps formatting, code and placeholders, consistent terms | none |
| `researcher` | searches first, cites every claim, says what's unverified | none |
| `opencode-default` | opencode's own prompt | code-smells, risk-kiss-plan, plan, opencode |

The prompts are plain Markdown in `~/.config/oc/prompts/` (the installer copies them from `oc/profiles/prompts/`).
Edit them there, or drop a new `name.md` in that folder and it shows up as a new role. Reinstalling never
overwrites the ones you edited.

## Models I run

These are the entries in the shipped `oc/llama-swap.yaml`. Pick one with `/models` in opencode or `strata-ask -m ID`.
Only one is loaded at a time; switching unloads the other.

| ID | Model | Engine | Context | Notes |
|---|---|---|---|---|
| `strata-qwen4` | Qwen4-35B-A3B GSQ-RCO-Q3_K_XXS | Strata | 64k | **The default.** ~220 tok/s, 48/48. |
| `strata-qwen4-vision` | same, plus its picture reader (on the CPU) | Strata | 64k | Reads images: 14/14 on my image tests. |
| `strata-nemochonk` | Mistral 5 Nano (NemoChonk-Nano-95B-A7B) Compact | Strata | 64k | Stronger on paper, ~70 tok/s, 48/48. |
| `strata-nemochonk-vision` | same, plus its picture reader | Strata | 64k | Works since Strata 0.2.36 (14/14 on my image test with the stock engine; slow, ~80-120 s per screenshot on the CPU picture reader). 0.2.35 failed every image ([#10328](https://github.com/Niko1221/Strata/issues/10328)). |
| `muse15` | Muse Glimmer 1.5 30B UD-IQ3_XXS + DFlash-2 drafter | llama.cpp | 32k | 100-142 tok/s with the drafter, 47/48. The drafter only fits with 32k and an 8-bit KV cache, and only while desktop apps leave enough VRAM free; without it, ~46 tok/s. |
| `cascade3` | Nemotron-Labs Cascade-3 30B-A3B | llama.cpp | 64k | ~76 tok/s, 43/48. |
| `holo31` | Holo-3.1-9B + vision projector | llama.cpp | 32k | Small computer-use model, answers click points on a 0-1000 grid. 13/14. |
| `holo4` | Holo4-35B-A3B Q4_K_M + vision projector | llama.cpp | 32k | Computer-use agent for multi-step jobs; 46/48 on real apps. 15 GB VRAM in use. |
| `qwen3.8-27b`, `qwen4-unsloth` | Qwen3.8-27B, Qwen4-35B-A3B UD-Q3_K_XL | llama.cpp | 64k-96k | Older baselines, both 48/48. |

Two more entries don't chat: `qwen-image` (Qwen-Image-2.1 Omni, for `oc image`) and `h3-video` (MiniMax-H3 Ref2VA, for
`oc video`). Both run in [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) and wait in the same queue.

Uncensored (abliterated) versions of most of these run just as well. My comparison of refusals, coding and speed is in [`docs/UNCENSORED-MODELS.md`](docs/UNCENSORED-MODELS.md).

The `strata-*-vision` entries need Strata's run config with pictures on: `strata launch --vision on` (or `cpu`) once,
then copy the saved run config next to the others (see [Install](#install)).

## Numbers from my machine

Everything below was measured on the box above. The coding eval is 16 small tasks (10 easy, 6 harder), 3 runs
each, run through opencode, checked by scripts in `eval/`.

<p align="center"><img src="docs/img/eval-score.svg" alt="Coding eval runs passed out of 48 per model"></p>

<p align="center"><img src="docs/img/write-speed.svg" alt="Writing speed per model"></p>

<p align="center"><img src="docs/img/task-time.svg" alt="Median seconds per coding task"></p>

The image test is a synthetic 1600x1000 screen with six buttons (the model has to give a click point that lands on
the right one) plus one line of text it has to read back exactly, run twice:

<p align="center"><img src="docs/img/vision.svg" alt="Image test scores"></p>

One thing that test showed: Qwen4 answers in pixels most of the time but switched to a 0-1000 grid on 3 of 12 click
points. Anything that clicks for real has to pin the unit down in the prompt or check the numbers.

### Smaller prompts

Fewer tokens up front means less to read before every new session, and more room left in a 64k window:

<p align="center"><img src="docs/img/prompt-tokens.svg" alt="Prompt tokens before the first message"></p>

| | normal config | lean profile | lean + `coder` role |
|---|---|---|---|
| Coding eval, Qwen4-35B-A3B on Strata (16 tasks x 3) | 48/48 | 48/48 | 48/48 |
| Median seconds per task, easy / harder | 6 / 10.5 | 4.5 / 8 | 5 / 7 |
| Loads the right skill (4 prompts x 3) | 10/12 | 11/12 | 10/12 |

With the `coder` role, 2 of the 3 planning runs asked for the skill as `plan`, which the profile denied. It allows that
name now, but I haven't rerun the test.

RAM in use while Strata is loaded: about 52 of 62 GB, the same in all three.

A bigger window than 64k works too. Qwen4 found all six hidden facts in a 248k-token document, but my long
sessions at 128k had two mistakes and the ones at 64k had none, so I stay on 64k for now ([the numbers](docs/STRATA-CONTEXT.md)).

The raw logs stay on my machine; the numbers here are copied from them. To be clear about what this shows: the tasks are small. They show that the setup works for agent coding on one
consumer GPU. They don't show that a 35B local model matches a hosted frontier model.

## oc tty: no desktop at all

For when you want every bit of VRAM and nothing else on screen. `oc tty` (run from a terminal on the desktop):

1. Shows a warning with the apps that will be closed. Cancel is the default.
2. Asks for your password (pkexec).
3. Starts a console session on tty2 and checks it is really running there. Only then does it log the desktop out
   (`uwsm stop`, the same as Omarchy's logout). If anything fails before that point, nothing is closed.
4. The console is kmscon when it's installed: your monospace Nerd Font, full
   colour, so opencode looks like it does in a terminal. Without kmscon it falls back to the plain console, where the
   box lines and icons break.
5. When you quit opencode you get a small menu: `d` closes the console and switches to tty1 (the login screen; log
   in and Hyprland starts again with your apps), `o` opens oc again, `s` gives a shell, `r` restarts.

The oc services and the loaded model keep running across the logout (it needs user lingering, which Omarchy has on).
The desktop holds about 1.5 GB of VRAM on my machine; that is what you get back.

Two root-owned scripts make this work (`oc/tty/oc-tty-root`, `oc/tty/oc-tty-session` in `/usr/local/libexec`). The
installer offers them as an opt-in step, or run `oc/tty/install-root.sh`. Tested here: the console round trip with the
desktop kept running (tty2 opens, `d` comes back to a drawn desktop). The full logout run is new, so try it once when
you have nothing open that you care about.

## Computer use with a local model

`cu/` lets a local vision model drive GUI apps in a headless sandbox, so nothing opens on your desktop and your
mouse is never touched. The model only points (`click(x,y)` on a 0-1000 grid); the harness turns that into a real
click.

![Holo-3.1-9B ticking boxes, answering a modal dialog, typing and clicking in the sandbox](docs/img/holo-demo.gif)

*Holo-3.1-9B on the 4080, real time, recorded from the headless X11 sandbox with `cu/demo.sh` ([MP4](docs/img/holo-demo.mp4)).*

- **X11:** `Xvfb` + `xdotool`. **Wayland:** headless sway + two tiny virtual-pointer helpers (`cu-vptr-hold` for
  clicks, `cu-vptr-scroll` for the mouse wheel). `cu/build-tools.sh` builds them without root.
- **Models:** `holo4` (Holo4-35B-A3B), `holo31` (Holo-3.1-9B) or `strata-qwen4-vision` (Strata Qwen4 with its
  picture reader), through the same gate, so it queues and unloads like everything else.

| Model | X11 | Wayland |
|---|---|---|
| Holo-3.1-9B | **30/30** | **30/30** |
| Strata Qwen4 + picture reader | 20/30 | 13/30 |

Three small tasks (click the named button, tick the named checkbox and submit, type into a box and submit), 10 runs
each with random labels. Holo takes about 3-8 s a task. Qwen4's misses are aim errors, mostly up or down.

```sh
cu/sandbox.sh start x11
DISPLAY=:5 GDK_BACKEND=x11 some-gtk-app &
cu/cu.py --backend x11 --model holo31 click "the Save button"
cu/sandbox.sh stop all
```

### Multi-step jobs on real apps

`cu/cu_agent.py "goal"` lets the model plan every step itself: click, scroll, type, press keys, and say when it's done.
`cu/apps.py` starts Chromium and LibreOffice inside the sandbox with a fresh profile, their own D-Bus session and no
desktop portals, so they never open in the browser or office suite you already have running.

![Computer use on real apps: runs passed out of 48](docs/img/computer-use.svg)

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

Every run is judged by what actually happened (what the page received, what's in the saved file), never by the
model saying it's done. Holo4 had 15 GB of VRAM in use and took a median of about 72 s a task; Holo-3.1 (8.3 GB of
model files, all on the GPU) took a median of about 39 s, but it types without clicking the field first, loops on
drop-downs and sometimes says "done" when it isn't. So: Holo4 for real jobs, Holo-3.1 for single clicks. A cold swap from Strata Qwen4 costs about 8 s (Holo-3.1)
or 13 s (Holo4), and about 17-20 s back.

```sh
cu/sandbox.sh start x11
DISPLAY=:5 GDK_BACKEND=x11 python3 cu/testapp.py tabs /tmp/tabs.json '{}' &    # a small settings window to drive
cu/cu_agent.py "Open the Display tab, tick Dark mode, then press Apply." --backend x11 --model holo4
cat /tmp/tabs.json                                                               # what actually got applied
cu/cu_hard_eval.py --backend wayland --model holo4 --runs 3 --keep /tmp/cu-runs  # the real-app eval (starts its own sandbox)
```

It also works from inside an opencode session: the model runs `cu.py` as a shell command (with
`CU_JOIN_HOLDER=1`, so it uses the session's own turn at the gate). [`cu/SKILL.md`](cu/SKILL.md) is a ready skill
file for agents that read skills, and [`docs/COMPUTER-USE.md`](docs/COMPUTER-USE.md) has the details.

## Install

You need opencode 2.6+, [llama-swap](https://github.com/mostlygeek/llama-swap), Python 3, `gum` for `--pick`, and
Strata and/or llama.cpp with your model files.

The easy way is the one-file installer from the [releases page](https://github.com/Somnius/oc-local-opencode/releases):

```
bash oc-local-opencode-0.3.0.run            # checks the system, shows a menu, asks before doing anything
bash oc-local-opencode-0.3.0.run --check    # only show what it found
bash oc-local-opencode-0.3.0.run --extract DIR   # just unpack the files
```

It looks at the OS, GPU, RAM and which tools you already have, then offers only the steps you need: packages
through pacman (Arch and Omarchy for now; on other systems it lists what to install), llama-swap from its GitHub
release with the checksum checked, Strata through its own signed installer (off by default), oc itself, and on
Omarchy the bar widget. Nothing runs until you confirm the plan.

Or from a clone:

```
git clone https://github.com/Somnius/oc-local-opencode
cd oc-local-opencode
oc/install.sh
```

Either way it installs into `~/.local` (make sure `~/.local/bin` is on your `PATH`) and two systemd user units,
plus the Omarchy widget if you have Omarchy. No root. After that:

1. Edit `~/.config/llama-swap/config.yaml`. The shipped one is my config: it points at my model files, uses
   `taskset -c 0-23` for my 32-thread CPU, and expects `llama-swap` in `~/.local/bin`. Change the paths and the
   CPU list for your machine. A reinstall never overwrites it.
2. For Strata models: launch each model once with `strata launch`. Strata saves its run config in
   `~/.local/state/strata/launch/`; copy it to `~/.config/llama-swap/strata-qwen4.json` (or
   `strata-nemochonk.json`), the names the config uses.
3. Add the `local` provider from `examples/opencode.provider-example.json` (the one-file installer
   also copies it to `~/.local/share/oc-local-opencode/examples/`) to your `~/.config/opencode/opencode.json`. Without it, `oc`
   opens opencode on whatever model it used before.
4. Run `oc`.

`oc/README.md` has the full walkthrough and the limits.

Tests:

```
python3 -I oc/tests/test_gate.py   # no GPU needed, all should pass
python3 -I oc/tests/test_video.py   # oc video and oc setup with a stand-in for the model
python3 -I oc/tests/test_gate_edge.py   # clients that leave, idle clocks, priority requests
oc/tests/test_stack.sh             # 18 checks on the real GPU: cold start, sharing, swap, unload, speed
```

### Coming from opencode-local-gate

Run the new `.run` installer and restart any open `oc` session. The `oc` command, your settings and the services keep their
names. The installer moves `~/.local/share/opencode-local-gate` (docs, examples, `cu/`) to `~/.local/share/oc-local-opencode`
and leaves a link at the old path. `oc/install.sh` from a clone doesn't touch that folder.
In an old clone, set the new address once: `git remote set-url origin https://github.com/Somnius/oc-local-opencode.git`.

## Docs

- [`docs/GUIDE.md`](docs/GUIDE.md): the easy guide to coding, questions, pictures and clips.
- [`oc/README.md`](oc/README.md): how the gate, the queue and the unloading work, and what they don't do.
- [`docs/OC-SKILLS-MCP.md`](docs/OC-SKILLS-MCP.md): attaching and detaching skills and MCP servers per session or
  per agent, with the measurements.
- [`docs/HARNESS-RESEARCH.md`](docs/HARNESS-RESEARCH.md): how other coding agents build their prompts and load
  tools, skills and MCP servers, and which computer-use and browser tools work with a local model.
- [`docs/COMPUTER-USE.md`](docs/COMPUTER-USE.md): computer use with local models: the sandbox results, what didn't
  work, picture tests, and how NVIDIA's NOCA would fit.
- [`cu/SKILL.md`](cu/SKILL.md): the computer-use sandbox, commands, models and results.
- [`docs/STRATA-CONTEXT.md`](docs/STRATA-CONTEXT.md): bigger windows on the two Strata models, up to 256k: speed, RAM, and
  why I stay on 64k for daily work.
- [`docs/UNCENSORED-MODELS.md`](docs/UNCENSORED-MODELS.md): uncensored versions of each model against the original: refusals,
  coding eval and speed.
- [`eval/`](eval/): the coding tasks and the runner.

The charts are SVGs built by `docs/img/make_charts.py` (standard library only). The terminal pictures are real
`oc` output from my machine.

## License

MIT
