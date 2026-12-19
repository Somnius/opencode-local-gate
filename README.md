<p align="center">
  <img src="docs/img/logo.svg" width="112" alt="opencode-local-gate logo">
</p>

<h1 align="center">opencode-local-gate</h1>

<p align="center">
  opencode on a local model that loads when you need it, unloads when you don't,<br>
  and lets several sessions share one GPU without stepping on each other.
</p>

---

I wanted opencode on a local model without the model sitting in my RAM all day, and without two sessions fighting
over one GPU. So I wrapped it. The `oc` command starts the model on the first request, unloads it shortly after the
last session closes, and puts every opencode window behind one gate so only one task runs on the GPU at a time.

My box: one RTX 4080 SUPER (16 GB), Ryzen 9 5950X, 64 GB RAM, Arch with Omarchy. Only one model fits at a time,
which is the whole reason this exists.

## How it fits together

```
 opencode ──▶ oc-gate :8090 ──▶ llama-swap :8091 ──▶ Strata      Qwen4-35B-A3B Q3_K_XXS   (default)
 opencode ─┘   one task at a      one model at a       Strata      NemoChonk-Nano-95B-A7B
 strata-ask ┘  time, the rest     time, started on     llama.cpp   any GGUF you add
               wait their turn    demand, stopped
                                  when idle
```

- **oc-gate** (`oc/oc-gate.py`) is a small proxy. opencode sends a session id with every request, so the gate can
  hold a second session until the first session's whole task is done, not just its current request.
- **llama-swap** starts the model a request asks for and stops the others, so there is never more than one engine
  on the GPU.
- **oc** (`oc/oc`) is the command you type. It brings the services up, opens opencode, and when the last `oc`
  closes it tells llama-swap to unload.

## What you get

| Command | What it does |
|---|---|
| `oc` | Opens opencode on the local model (once the provider from `examples/` is in your opencode config). First message loads it (15-30 s), then full speed. |
| `oc --pick` | Asks for a role, then which skills and MCP servers this session gets. Saved per session. |
| `oc --pick -c`, `oc --pick -s ID` | Continues the last (or a given) session with its saved role, skills and MCP servers, without asking. A session with nothing saved gets the questions once. |
| `oc --native` | Same, with the `opencode-native` client. |
| `oc --profile lean` | A fixed, smaller setup with two extra agents (`desktop`, `ops`) you switch with Tab. |
| `strata-ask "prompt"`, `oc ask` | One prompt from the shell, answer on stdout. `git diff \| strata-ask "review this"` works. |
| `oc status` | Sessions, gate state, loaded model, VRAM and RAM. |
| `oc unload`, `oc stop` | Unload now, or also stop the services. Both ask if sessions are open. |
| `oc log` | Follow the logs. |
| `oc gui` | A small zenity window with the same actions, for desktops without the widget. |
| `oc tty` | Logs out of the desktop and runs oc on a text console. See below. Omarchy only for now. |

On Omarchy there's also a bar widget that shows the loaded model and has the same buttons.

### Roles

`oc --pick` starts with a role. A role is a short master prompt that replaces opencode's base prompt for the build
agent (the default one; the plan agent keeps its own). opencode still adds your skills, AGENTS.md and the
environment block on top.

| Role | For | Skills ticked by default |
|---|---|---|
| `coder` | changes in a repo, runs the tests after editing | code-smells, risk-kiss-plan, functional-design, opencode |
| `reviewer` | reads a diff and reports real bugs, changes nothing | code-smells |
| `writer` | drafts and edits text in your voice, never invents facts | none |
| `translator` | keeps formatting, code and placeholders, consistent terms | none |
| `researcher` | searches first, cites every claim, says what's unverified | none |
| `opencode-default` | opencode's own prompt | code-smells, risk-kiss-plan, opencode |

The prompts are plain Markdown in `~/.config/oc/prompts/` (the installer copies them from `oc/profiles/prompts/`).
Edit them there, or drop a new `name.md` in that folder and it shows up as a new role. Reinstalling never
overwrites the ones you edited.

### oc tty: no desktop at all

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

## Numbers from my machine

Everything below was measured on the box above. The coding eval is 16 small tasks (10 easy, 6 harder), 3 runs
each, run through opencode, checked by scripts in `eval/`.

<p align="center"><img src="docs/img/write-speed.svg" alt="Writing speed per model"></p>

<p align="center"><img src="docs/img/task-time.svg" alt="Median seconds per coding task"></p>

Fewer tokens up front means less to read before every new session, and more room left in a 64k window:

<p align="center"><img src="docs/img/prompt-tokens.svg" alt="Prompt tokens before the first message"></p>

| | normal config | lean profile | lean + `coder` role |
|---|---|---|---|
| Coding eval, Qwen4-35B-A3B on Strata (16 tasks x 3) | 48/48 | 48/48 | 48/48 |
| Median seconds per task, easy / harder | 6 / 10.5 | 4.5 / 8 | 5 / 7 |
| Picks the right skill (4 prompts x 3) | 10/12 | 11/12 | **12/12** |

RAM in use while Strata is loaded: about 52 of 62 GB, the same in all three.

The raw logs stay on my machine; the numbers here are copied from them. To be clear about what this shows: the tasks are small. They show that the setup works for agent coding on one
consumer GPU. They don't show that a 35B local model matches a hosted frontier model.

## Install

You need opencode 2.6+, [llama-swap](https://github.com/mostlygeek/llama-swap), Python 3, `gum` for `--pick`, and
Strata and/or llama.cpp with your model files.

The easy way is the one-file installer from the [releases page](https://github.com/Somnius/opencode-local-gate/releases):

```
bash opencode-local-gate-0.1.0.run            # checks the system, shows a menu, asks before doing anything
bash opencode-local-gate-0.1.0.run --check    # only show what it found
bash opencode-local-gate-0.1.0.run --extract DIR   # just unpack the files
```

It looks at the OS, GPU, RAM and which tools you already have, then offers only the steps you need: packages
through pacman (Arch and Omarchy for now; on other systems it lists what to install), llama-swap from its GitHub
release with the checksum checked, Strata through its own signed installer (off by default), oc itself, and on
Omarchy the bar widget. Nothing runs until you confirm the plan.

Or from a clone:

```
git clone https://github.com/Somnius/opencode-local-gate
cd opencode-local-gate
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
3. Add the `local` provider from `examples/opencode.provider-example.json` (also copied to
   `~/.local/share/opencode-local-gate/examples/`) to your `~/.config/opencode/opencode.json`. Without it, `oc`
   opens opencode on whatever model it used before.
4. Run `oc`.

`oc/README.md` has the full walkthrough and the limits.

Tests:

```
python3 -I oc/tests/test_gate.py   # 21 checks, no GPU needed
oc/tests/test_stack.sh             # 18 checks on the real GPU: cold start, sharing, swap, unload, speed
```

## Docs

- [`oc/README.md`](oc/README.md): how the gate, the queue and the unloading work, and what they don't do.
- [`docs/OC-SKILLS-MCP.md`](docs/OC-SKILLS-MCP.md): attaching and detaching skills and MCP servers per session or
  per agent, with the measurements.
- [`docs/HARNESS-RESEARCH.md`](docs/HARNESS-RESEARCH.md): how other coding agents build their prompts and load
  tools, skills and MCP servers, and which computer-use and browser tools work with a local model.
- [`eval/`](eval/): the coding tasks and the runner.

The charts are SVGs built by `docs/img/make_charts.py` (standard library only).

## License

MIT
