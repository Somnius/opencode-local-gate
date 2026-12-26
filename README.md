<p align="center">
  <img src="docs/img/logo.svg" width="112" alt="oc-local-opencode logo">
</p>

<h1 align="center">oc-local-opencode</h1>

<p align="center">
  Run <a href="https://opencode.ai">opencode</a> on a model that lives on your own PC.<br>
  One command, <code>oc</code>, loads the model when you need it and unloads it when you don't.
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#your-first-session">First session</a> ·
  <a href="#examples">Examples</a> ·
  <a href="#tools">Tools</a> ·
  <a href="#which-model">Which model</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#numbers-from-my-pc">Numbers</a> ·
  <a href="#when-something-goes-wrong">Problems</a> ·
  <a href="#docs">Docs</a>
</p>

<p align="center"><sub>Not a fork: it runs the normal opencode and adds the <code>oc</code> command around it. It isn't affiliated with the opencode project.<br>
Until December 2026 this repo was called <code>opencode-local-gate</code>. <a href="#updating-from-opencode-local-gate">Updating from it</a> is one installer run.</sub></p>

---

## What it does

A good local coding model can fill a 16 GB graphics card and a lot of your RAM. That's fine while you work, and a waste the
rest of the day. It also means two opencode windows end up fighting over the same card. `oc` takes care of both:

- **Loads on demand.** Nothing is loaded until your first message.
- **Cleans up after itself.** When you close the last window, the model goes and your RAM and VRAM are free again.
- **Takes turns.** Open as many windows as you like. One task runs at a time and the rest wait in line.
- **Switches models.** Pick another one inside opencode. The old one is stopped before the new one starts.
- **Tools when you need them.** Type `/oc` in a chat to switch on Office files, a browser, code review, reverse engineering and more.
- **Does more than code.** Quick questions from the shell, pictures, short clips and computer use go through the same line.

The model runs on your PC. Your code goes to a hosted model only if you pick one in opencode yourself.

<table>
<tr>
<td width="50%" valign="top"><img src="docs/img/oc-status.png" alt="oc status with the Strata model loaded"><br>
<sub><code>oc status</code>: open sessions, the line, the loaded model, VRAM and RAM.</sub></td>
<td width="50%" valign="top"><img src="docs/img/oc-pick.png" alt="oc --pick asking what kind of session this is"><br>
<sub><code>oc --pick</code>: say what kind of session it is, then check the tools and skills it gets.</sub></td>
</tr>
</table>

## How it works

<p align="center"><img src="docs/img/architecture.svg" alt="opencode and strata-ask go through oc-gate on 6262, then llama-swap on 6263, which runs one engine at a time: Strata or llama.cpp"></p>

| Part | Address | Its job |
|---|---|---|
| **oc** | the command you type | Starts the services, opens opencode, and unloads the model after the last window closes. |
| **oc-gate** | `127.0.0.1:6262` ("OC" on a phone keypad) | The line (queue). It lets one session work until its whole task is done, then the next. |
| **[llama-swap](https://github.com/mostlygeek/llama-swap)** | `127.0.0.1:6263` | Starts the model a request asks for and stops the one before it. |
| **[Strata](https://github.com/Niko1221/Strata)** or **[llama.cpp](https://github.com/ggml-org/llama.cpp)** | a port chosen on each load | The engine that runs the model. |

This is what happens when two windows want the card at the same time:

<p align="center"><img src="docs/img/timeline.svg" alt="Timeline: window 1 sends the first message, the model loads, task 1 runs while window 2 waits, task 2 runs after 45 seconds of quiet, and the model unloads within about 50 seconds of both windows closing"></p>

The 45 seconds are there because a coding agent stops to run tests or edit files between messages. Without that gap, the
second window would cut in halfway through the first one's task. You can [change it](oc/README.md#changing-the-gates-settings).

## What you need

| | What I use | Notes |
|---|---|---|
| **System** | Arch with Omarchy | The installer installs packages on Arch and Omarchy. On other systems it lists what to get. x86_64 and systemd only. There's also a [test version for Windows](#windows-test-version). |
| **Graphics card** | RTX 4080 SUPER, 16 GB | NVIDIA. The shipped settings are for 16 GB. I haven't tried AMD or Intel cards. |
| **RAM** | 64 GB | About 52 GB is in use, everything included, with the default model loaded. With less than 48 GB, use a smaller model on llama.cpp. |
| **Programs** | **opencode 2.6 or newer**, llama-swap, Python 3, `gum` for `--pick`, `zenity` for `oc gui` and `oc tty` | Check `opencode --version` yourself: Arch's own package was still 2.4.3 in December 2026. The installer only checks that it's there. Newer ones are at [opencode.ai](https://opencode.ai). |
| **Engine** | Strata, llama.cpp or both | Plus the model files, which you download once. The default model takes about 52 GB on my disk. |

I've only tested it on this one PC.

## Install

### 1. Run the installer

Download `oc-local-opencode-0.4.0.run` from the [releases page](https://github.com/Somnius/oc-local-opencode/releases), then:

```sh
bash oc-local-opencode-0.4.0.run --check   # only looks: system, card, RAM, what you already have
bash oc-local-opencode-0.4.0.run           # shows a menu and a plan, and asks before it does anything
```

It asks for `sudo` only for packages and for the optional `oc tty`. llama-swap comes from its GitHub release with the checksum
checked, and Strata from its own signed installer. Strata is off in the menu by default, so tick it if you want the default
model and don't have it yet. `--list` shows the files inside, and `--extract DIR` unpacks them without installing.

Everything goes into `~/.local`. If `oc` isn't found afterwards, put `~/.local/bin` on your `PATH` and open a new terminal:

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
```

<details>
<summary>Install from a clone instead</summary>

```sh
git clone https://github.com/Somnius/oc-local-opencode
cd oc-local-opencode
oc/install.sh
```

This installs `oc`, and the widget files on Omarchy. You get opencode and your engine yourself. The `llama-swap` program has to be
at `~/.local/bin/llama-swap`, because that's the path the service runs. For the extras, run `cu/build-tools.sh` (computer use)
or `oc/tty/install-root.sh` (`oc tty`) once.
</details>

### 2. Get the default model

**No Strata?** Skip this step. Install llama.cpp, download a GGUF model, and set it up in step 3. On Arch that's
`sudo pacman -S llama-cpp ggml-cuda`; `ggml-cuda` is the part that uses the graphics card. I use LM Studio's builds myself, so I
haven't tried the Arch ones.

Start the model once with Strata. This downloads it and saves its settings:

```sh
strata launch --model gsq-rco-q3_k_xxs --family qwen4-35b-a3b --context 64k --vision off
```

When `strata launch --status` says "ready at", stop it and give `oc` a copy of those settings:

```sh
strata launch --stop
cp ~/.local/state/strata/launch/gsq-rco-q3_k_xxs-64k.json ~/.config/llama-swap/strata-qwen4.json
```

Then open the copy and set `"drafting"` to `"auto"`, if it isn't already. That's how I run it, and it's what my speed numbers use.

### 3. Fit the config to your PC

Open `~/.config/llama-swap/config.yaml`. It's my own config, so check these lines:

| Line | Change it to |
|---|---|
| `"cpu": "taskset -c 0-23 nice -n 10"` | The cores the model may use. Mine leaves 8 of 32 threads free. |
| `"models": ...` | The folder with your GGUF files. Each llama.cpp entry has a `-m` path inside it, so check that too. |
| `"llama273"`, `"llama286"`, `"llama289"` | The folders with `llama-server`. Mine come with LM Studio. |

With your own llama.cpp, find the entry of the model you want, for example `"qwen3.8-27b"`. Change `"${llama273}/llama-server"` to
the path `which llama-server` prints, remove the `export LD_LIBRARY_PATH=...;` part, and point `-m` at your GGUF file.

You can leave the models you don't have. Nothing happens until you ask for one. A reinstall never overwrites this file.

### 4. Tell opencode about it

opencode needs two things in `~/.config/opencode/opencode.json`: the `local` provider and the `"model"` line at the top. Both are
in [`examples/opencode.provider-example.json`](examples/opencode.provider-example.json). If you don't have a config yet, use the
example as it is:

```sh
mkdir -p ~/.config/opencode
cp -n ~/.local/share/oc-local-opencode/examples/opencode.provider-example.json ~/.config/opencode/opencode.json
```

If you already have one, `cp -n` leaves it alone, so copy the two parts in by hand. From a clone, use the file in `examples/`.
Without this step `oc` opens opencode on whatever model it used before.

**No Strata?** Change the top line to your model, for example `"model": "local/qwen3.8-27b"`. For `oc ask`, add
`export STRATA_ASK_MODEL=qwen3.8-27b` to your `~/.bashrc`.

### Windows (test version)

There's a setup for 64-bit Windows 10 and 11 on the [0.4.0-beta.1 page](https://github.com/Somnius/oc-local-opencode/releases/tag/v0.4.0-beta.1).
**I haven't run it on a PC with a real graphics card yet**, only in a Windows 11 virtual machine with a tiny model on the processor.
If you try it, please [tell me how it went](https://github.com/Somnius/oc-local-opencode/issues).

1. Get [opencode](https://opencode.ai) 2.6 or newer, a [llama.cpp build for Windows](https://github.com/ggml-org/llama.cpp/releases)
   and a model as a `.gguf` file. For an NVIDIA card, take the `win-cuda` zip and the matching `cudart` zip and unpack both into one folder.
2. Run the setup. It installs for you only and needs no administrator rights. It isn't signed, so Windows may warn about it.
3. Open a new terminal, type `oc model add` and give it `llama-server.exe` and the `.gguf`. After that it's `oc`, in any folder.

It has `oc`, `oc ask`, `oc model`, `oc status`, `oc unload`, `oc stop` and `oc log`. Pictures, video, `--pick`, computer use and the
bar widget are only in the Linux version for now.

## Your first session

```sh
cd my-project
oc
```

Type something like *"explain what this project does"*. The first message takes 15-30 seconds while the model loads. After
that you only wait for the answer. If you leave it alone for 5 minutes, the model unloads and the next message loads it again.

In a second terminal, `oc status` shows what's going on. Close opencode when you're done. Within about 50 seconds
`oc status` shows no model and your memory is back.

## Examples

**Ask something from the shell.** Only the answer goes to stdout, so it works in scripts:

```sh
oc ask "explain this error: Invalid cross-device link"
git diff | oc ask "review this"
oc ask -m strata-nemochonk "same question, other model"
```

**Start a session for a certain job**, then pick it up later with the same choices:

```sh
oc --pick        # kind of session, then tools, skills and MCP servers
oc --pick -c     # continue the last session; asks only if nothing was saved
```

In the chat, type `/oc` to change any of it. [Tools](#tools) shows what there is.

**Work with a smaller prompt.** On my setup, with 43 skills and a few MCP servers, this halves what opencode sends before your
first message. It's built around my own tools, so edit `~/.config/oc/profiles/lean.json` to fit yours:

```sh
oc --profile lean
```

**Make a picture or a clip.** These are optional. Run `oc setup image` (15 GB) or `oc setup video` (33 GB) first, then
`oc stop` once:

```sh
oc image "a lighthouse at dusk, film photo"
oc image --edit room.jpg "paint the wall dark blue"
oc video --draft "a paper boat drifts down a rainy street"   # upright; --aspect wide for a TV
```

Read the [licence note](docs/GUIDE.md#1-set-up) before you use them. The clip model's licence gives no permission in the EU, the
UK, South Korea or the US, and the picture model is for non-commercial use only.

**Free the card now**, for a game or anything else:

```sh
oc unload
```

**Let another AI agent use it.** Any agent that can run shell commands can ask the local model, give it a coding job or make
pictures. [This page](docs/AI-AGENTS.md) has a block to paste into its rules file, and what it should watch out for.

The [easy guide](docs/GUIDE.md) goes through all of this step by step.

## Tools

`oc` comes with seven tools. Each is on only in the chats where you want it, so it doesn't fill the prompt anywhere else.
`oc --pick` ticks the ones that fit the kind of session, and you can change that.

<p align="center"><img src="docs/img/oc-menu.png" width="760" alt="The /oc menu open in a chat, with office and rea switched on"></p>

| Tool | What it's for | What it needs |
|---|---|---|
| `code-review` | Reads a change and reports real bugs, without touching files. | nothing |
| `sources` | Web research with numbered sources and quotes checked against the page. | nothing |
| `context7` | Current docs of libraries, from [Context7](https://context7.com). Online, no account. | nothing |
| `web-browser` | Opens web pages, clicks, fills in, reads. | `playwright-cli`, which `oc tools add web-browser` gets with npm |
| `ci-fix` | Finds out why the GitHub checks of a pull request fail. | `gh`, signed in |
| `office` | Word, Excel and PDF files. | LibreOffice, poppler and about 110 MB: `oc tools add office` |
| `rea` | Reverse engineering of programs, apps, APKs and firmware, with [REA](https://github.com/morluto/rea). | npm with Node.js 22.23.4+, 24.22.1+ or 26.12.1+, and about 240 MB: `oc tools add rea` |

**Switch them on** with `/oc` in the chat: space switches, enter closes, and the model gets the change with your next message.
Or pick them at the start with `oc --pick`. The choice is saved with the chat, and `oc --pick -c` brings it back. In a plain
`oc` window, `/oc` first offers to reopen the same chat with the menu.

**Install what one needs** with `oc tools add NAME`. It asks before it installs a program. `oc tools` lists what's ready and what's
missing, and `oc tools remove NAME` deletes the tool's own files again.

I tried these with `strata-qwen4`:

- `office`: "make report.xlsx from sales.csv with a profit column and totals" took 56 seconds with loading. The formulas were real and the sums right.
- `rea`: it found the code hidden in a small Linux program in about 45 seconds, only by reading it.
- `web-browser`: it opened a small local page and clicked through it in 36 seconds with loading.
- `code-review`: it found both bugs I had planted in a small change, in 16 seconds.

That's one run each on small jobs, so it shows that they work, not how good they are. I haven't tried `context7`, `sources` or `ci-fix`
on a real job yet, or `rea` on Windows programs, APKs or firmware. Decompiling needs Ghidra or JADX, which you install yourself.

### REA asks first

With `rea` on, the model may read files as it likes. The shell, debuggers and anything that writes ask you first:

<p align="center"><img src="docs/img/oc-rea-asks.png" width="760" alt="opencode asking for permission before it runs the program"></p>

- With `--auto` these are refused instead of asked.
- "Always allow" holds until you close the window. One you gave for the shell earlier in the same project still counts.
- If a project's settings or one of your agents allow the shell without asking, `rea` isn't offered there.
- **It isn't a sandbox.** A program you allow to run can do anything you can. Open files you don't trust in a virtual machine.

Only take apart what you're allowed to. The full rules are in [`oc/README.md`](oc/README.md#choosing-skills-and-mcp-servers-per-session).

### Skills you want to keep private

`oc --pick` and `/oc` list every skill opencode finds on your PC. If there's one that no model should get, put its name in
`~/.config/oc/private-skills`, one per line. `oc --pick`, `/oc` and `oc --profile` then leave it out, even if a project asks for it.

For plain `oc` and `opencode`, also add this to your `~/.config/opencode/opencode.json`, then run `opencode service restart`:

```json
"permissions": [{ "action": "skill", "resource": "my-private-skill", "effect": "deny" }]
```

This hides the skill. It doesn't lock the files: a model that may use the shell can still open them if it knows where they are.

## Which model

Only one is loaded at a time. Switch with `/models` in opencode or `-m ID` in `oc ask`.

| If you want | Use | Coding test | Speed | Context |
|---|---|---|---|---|
| **The best all-rounder. Start here.** | `strata-qwen4` | 48/48 | 220-290 tok/s | 64k |
| A second opinion from a bigger model | `strata-nemochonk` | 48/48 | ~70 tok/s | 64k |
| llama.cpp instead of Strata | `qwen3.8-27b` | 48/48 | ~49 tok/s | 96k |
| The fastest one on llama.cpp | `muse15` | 47/48 | 100-142 tok/s | 32k |
| To ask about a picture | `strata-qwen4-vision` | | | 64k |
| To have it click through apps | `holo4` | | | 32k |

<details>
<summary>All the models in the shipped config</summary>

| ID | Model | Engine | Notes |
|---|---|---|---|
| `strata-qwen4` | Qwen4-35B-A3B GSQ-RCO-Q3_K_XXS | Strata | The default. |
| `strata-qwen4-vision` | the same, plus its picture reader on the CPU | Strata | 14/14 on my image test. |
| `strata-nemochonk` | Mistral 5 Nano (NemoChonk-Nano-95B-A7B) Compact | Strata | |
| `strata-nemochonk-vision` | the same, plus its picture reader | Strata | 14/14, but about 80-120 s per screenshot. Needs Strata 0.2.36 or newer. |
| `muse15` | Muse Glimmer 1.5 30B UD-IQ3_XXS + DFlash-2 drafter | llama.cpp | The drafter only fits with a 32k window and an 8-bit KV cache, and only if your desktop leaves enough VRAM free. Without it, ~46 tok/s. |
| `cascade3` | Nemotron-Labs Cascade-3 30B-A3B | llama.cpp | ~76 tok/s, 43/48. |
| `qwen3.8-27b` | Qwen3.8-27B IQ3_XXS | llama.cpp | |
| `qwen4-unsloth` | Qwen4-35B-A3B UD-Q3_K_XL | llama.cpp | ~60 tok/s, 48/48. The same model is much faster on Strata. |
| `holo4` | Holo4-35B-A3B Q4_K_M | llama.cpp | Computer use, multi-step jobs. Uses 15 GB of VRAM. |
| `holo31` | Holo-3.1-9B | llama.cpp | Computer use, single clicks. |
| `qwen-image` | Qwen-Image-2.1 Uncensored Omni v0.2 | stable-diffusion.cpp | For `oc image`. |
| `h3-video` | MiniMax-H3 Ref2VA | stable-diffusion.cpp | For `oc video`. |

For another Strata model, start it once with `strata launch` and copy its settings next to the first one, under the name the
config uses (`strata-nemochonk.json`, `strata-qwen4-vision.json`). For a `-vision` entry, launch it with `--vision cpu`. The
NemoChonk command is in [`oc/README.md`](oc/README.md#pieces).
</details>

I also compared most of these with their uncensored versions: [the results](docs/UNCENSORED-MODELS.md).

## Commands

| Command | What it does |
|---|---|
| `oc` | Opens opencode on the local model. Any opencode option works after it. |
| `oc --pick` | Asks what kind of session it is, then the tools, skills and MCP servers. `oc --pick -c` or `-s ID` brings them back. |
| `/oc` (in the chat) | Switches tools, skills, MCP servers and the role while you work. |
| `oc tools` | Lists the [tools](#tools). `add NAME` and `remove NAME` install and delete what one needs, `check` tests that nothing was changed. |
| `oc --profile lean` | A smaller fixed setup, with two extra agents (`desktop` and `ops`) on Tab. It fits my tools, so edit it for yours. |
| `oc --native` | Opens `opencode-native`, the Rust preview client, if you have it. |
| `oc ask "prompt"` | One question, answer on stdout. `strata-ask` is the same command. |
| `oc classify "question?" "text"` | A quick yes/no, or one of your own answers with `-o`, from Qwen4 if it's loaded. For scripts. |
| `oc image "prompt"` | Makes a picture, or changes one with `--edit FILE`. |
| `oc video "prompt"` | Makes a short clip with sound. `--cast NAME` keeps a person the same from clip to clip. |
| `oc setup` | Shows what pictures and clips still need. `oc setup image` or `oc setup video` gets it. |
| `oc status` | Sessions, the line, the loaded model, VRAM and RAM. |
| `oc monitor` | Strata's live monitor: speed, GPU, recent requests. |
| `oc unload` | Unloads the model now. Asks first if a session is open. |
| `oc stop` | Unloads and stops the services too. Asks first if a session is open. |
| `oc guard on [HOT [RESUME]]` | Pauses the model for a moment when the card reaches HOT °C. `oc guard on 71 60` keeps mine near 75 °C. Off by default; `oc guard off` turns it off again. |
| `oc log` | Follows the logs. |
| `oc gui` | A small window with the main actions, for desktops without the widget. |
| `oc tty` | Closes the desktop and runs `oc` on a text console. |

On Omarchy there's also a bar widget. It shows the loaded model, and a click opens a card with the main actions:

<p align="center"><img src="docs/img/widget-bar.png" width="300" alt="Omarchy bar widget showing strata-qwen4"></p>

### Roles

Each kind of session in `oc --pick` comes with a role, and `/oc` can change it. A role is a short prompt that replaces opencode's own base prompt for the build agent (the
default one). The plan agent keeps its own.

| Role | For |
|---|---|
| `coder` | Changes code and runs the tests after editing. |
| `reviewer` | Reads a diff and reports real bugs. It's told to change nothing. |
| `writer` | Drafts and edits text in your voice, without making up facts. |
| `translator` | Keeps formatting, code and terms consistent. |
| `researcher` | Searches first, cites its sources, says what it couldn't verify. |
| `opencode-default` | opencode's own prompt. |

They're Markdown files in `~/.config/oc/prompts/`. Edit them, or add `name.md` to get a new role. A reinstall keeps
your versions.

## Numbers from my PC

RTX 4080 SUPER 16 GB, Ryzen 9 5950X, 64 GB RAM. The coding test is 16 small tasks (10 easy, 6 harder), run 3 times each
through opencode, and scripts in [`eval/`](eval/) check the results. The raw logs stay on my PC.

<p align="center"><img src="docs/img/eval-score.svg" alt="Coding eval runs passed out of 48 per model"></p>
<p align="center"><img src="docs/img/write-speed.svg" alt="Writing speed per model"></p>
<p align="center"><img src="docs/img/task-time.svg" alt="Median seconds per easy coding task"></p>

**What this shows:** the setup works for coding on one consumer card, and Qwen4 on Strata is the fastest by far. The tasks are
small, so it doesn't show that a local model matches a big hosted one.

**A smaller prompt helps.** With all my skills and MCP servers, opencode sends about 14,000 tokens before my first message. The
lean profile cuts that to about 7,000. Qwen4 still passed
48 of 48, and the median task went from 6 to 4.5 seconds on the easy tasks and from 10.5 to 8 on the harder ones.
That's three runs each, so take it as a direction ([details](docs/OC-SKILLS-MCP.md)).

<p align="center"><img src="docs/img/prompt-tokens.svg" alt="Prompt tokens before the first message"></p>

**A bigger window works too.** Qwen4 found every fact I hid in a document of 248k tokens. In long chat
sessions, 64k was clean in 3 of 3 runs. At 128k, two runs had one mistake each and one was clean. That's too few to call 128k
worse, but I stay on 64k for now ([details](docs/STRATA-CONTEXT.md)).

<p align="center"><img src="docs/img/context-speed.svg" alt="Qwen4 writing speed after reading documents from 23k to 248k tokens"></p>

**It can read a screen.** Six buttons to point at and one line of text to read back, twice:

<p align="center"><img src="docs/img/vision.svg" alt="Image test scores"></p>

Those buttons are big. On smaller ones Holo-3.1 hit 60 of 60 and Qwen4 33 of 60, so use a Holo model for clicking.

## Computer use

A local model can also work through real apps by itself: click, scroll, type, use menus. It happens on a hidden display,
so nothing opens on your desktop and your mouse stays yours.

![Holo-3.1-9B ticking boxes, answering a modal dialog, typing and clicking in the sandbox](docs/img/holo-demo.gif)

*Holo-3.1-9B in real time, recorded from the hidden display ([MP4](docs/img/holo-demo.mp4)).*

Tick "Computer use sandbox" in the installer. You also need GTK 4 for Python (`python-gobject`) for the test window and the
`holo4` model files (22 GB), which you download yourself to the path in the config. From a clone, use its `cu/` folder. Then:

```sh
cd ~/.local/share/oc-local-opencode/cu
./sandbox.sh start x11
DISPLAY=:5 GDK_BACKEND=x11 python3 testapp.py tabs /tmp/tabs.json '{}' &
./cu_agent.py "Open the Display tab, tick Dark mode, then press Apply." --backend x11 --model holo4
cat /tmp/tabs.json        # what really got applied
./sandbox.sh stop all
```

On eight jobs in real Chromium and LibreOffice, three runs each on X11 and on Wayland:

<p align="center"><img src="docs/img/computer-use.svg" alt="Computer use on real apps: runs passed out of 48"></p>

Use Holo4 for real jobs and Holo-3.1 for single clicks. Every run is judged by what actually got saved, not by the model
saying it's done. [`docs/COMPUTER-USE.md`](docs/COMPUTER-USE.md) has every task, and [`cu/SKILL.md`](cu/SKILL.md) is a skill
file for your agent.

## oc tty: no desktop at all

For when you want every bit of VRAM. On my PC the desktop holds about 1.5 GB.

`oc tty` lists the apps it will close (Cancel is the default) and asks for your password. It checks that the console is
really running before it logs the desktop out. When you quit opencode, press `d` to get back to the login screen.

It's an optional step in the installer, Omarchy only for now. It installs two scripts that run as root. Without `kmscon` the
console can't draw the icons and box lines properly. I've tested going to
the console and back with the desktop still running. The full logout is new, so save your work before you try it.

## When something goes wrong

| What you see | What to do |
|---|---|
| Nothing happens for a while | Run `oc status`. The model is loading, or another session has the card and yours is waiting. |
| opencode opens on a different model | Do [step 4](#4-tell-opencode-about-it), or pick a `local` model with `/models`. |
| The model doesn't start | `oc log` shows why. Look for a wrong path in `~/.config/llama-swap/config.yaml` first. |
| `oc: command not found` | Add `~/.local/bin` to your `PATH` ([step 1](#1-run-the-installer)). |
| `oc` asks to stop another program | Something else is using the card, like LM Studio or Ollama. It never stops them without asking. |
| Out of memory | Close other programs that use the card, or pick a smaller model. |
| The card gets hot | `oc guard on 71 60` |
| `/oc` does nothing | You need opencode 2.6 or newer, and a window opened with `oc` or `oc --pick` after the update. It doesn't work with `oc --profile`. |
| A tool won't switch on | Read the note next to it in `/oc`. For "needs", run `oc tools add NAME`. "Not here" means the project or one of your agents has permissions of its own. |
| You want the memory back right now | `oc unload` |

Something else? [Open an issue](https://github.com/Somnius/oc-local-opencode/issues) with the output of `oc status` and the
last lines of `oc log` (Ctrl+C stops it). Read them first and take out anything private.

## Good to know

- One model at a time, on purpose. Two sessions never run side by side.
- If one tool run takes longer than 45 seconds while another window waits, the other window gets its turn first.
- When others are waiting, a session that has had the card for 30 minutes hands it over at its next pause.
- `oc/install.sh` and the installer restart the services, which unloads a loaded model.
- The services stay on in the background without a model. Together they use about 60 MB of RAM.

[`oc/README.md`](oc/README.md) has the full list and how each rule is kept.

## Updating from opencode-local-gate

Run the new installer and restart any open `oc` session. The `oc` command, your settings and the services keep their
names. The installer moves `~/.local/share/opencode-local-gate` (docs, examples, `cu/`) to `~/.local/share/oc-local-opencode`
and leaves a link at the old path. `oc/install.sh` from a clone doesn't touch that folder.

In an old clone, set the new address once:

```sh
git remote set-url origin https://github.com/Somnius/oc-local-opencode.git
```

## Docs

| Read this | For |
|---|---|
| [`docs/GUIDE.md`](docs/GUIDE.md) | The easy guide: coding, questions, pictures and clips. |
| [`docs/AI-AGENTS.md`](docs/AI-AGENTS.md) | Driving `oc` from another AI agent: commands, exit codes, HTTP, stopping a job safely. |
| [`oc/README.md`](oc/README.md) | How the line and the unloading work, settings, limits, tests. |
| [`oc/catalog/README.md`](oc/catalog/README.md) | How the tools are defined, if you want to add your own. |
| [`docs/OC-SKILLS-MCP.md`](docs/OC-SKILLS-MCP.md) | Skills and MCP servers per session, with measurements. |
| [`docs/STRATA-CONTEXT.md`](docs/STRATA-CONTEXT.md) | Bigger context windows: speed, RAM, and what went wrong. |
| [`docs/COMPUTER-USE.md`](docs/COMPUTER-USE.md) | Computer use: every result, and what didn't work. |
| [`docs/UNCENSORED-MODELS.md`](docs/UNCENSORED-MODELS.md) | Uncensored models against the originals. |
| [`docs/HARNESS-RESEARCH.md`](docs/HARNESS-RESEARCH.md) | How other coding agents handle prompts, tools and skills. |
| [`eval/`](eval/) | The coding tasks and the runner. |

To run the tests that need no graphics card, from a clone:

```sh
python3 -I oc/tests/test_gate.py
python3 -I oc/tests/test_gate_edge.py
python3 -I oc/tests/test_video.py
python3 -I oc/tests/test_menu.py       # /oc, oc --pick and the tools; needs opencode, tmux, unshare and gum
python3 -I oc/tests/test_classify.py
```

The charts come from `docs/img/make_charts.py`. The terminal pictures are real output from my PC.

## License

MIT, except the files that come from other projects. Each has its licence next to it in `oc/catalog/skills/`:

| Part | From | Licence |
|---|---|---|
| `code-review` | [openai/codex](https://github.com/openai/codex), changed a little | Apache-2.0 |
| the script in `ci-fix` | [openai/skills](https://github.com/openai/skills) | Apache-2.0 |
| the scripts in `office` | [anthropics/skills](https://github.com/anthropics/skills) | Apache-2.0 |
| the scripts in `sources` | [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) | MIT |

REA (MIT) and the Python packages for `office` aren't in this repo. `oc tools add` downloads them.
