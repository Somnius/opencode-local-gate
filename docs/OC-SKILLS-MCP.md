# Attaching and detaching skills and MCP servers in oc

How to give the local model (opencode + Strata) only the skills and MCP tools a task needs, the way Claude Code,
Roo Code and goose do it (see `docs/HARNESS-RESEARCH.md`). Everything here is opt-in: the live opencode config is
unchanged, and plain `oc` behaves as before.

## Why

The live setup sends **14,007 prompt tokens** before the first message (43 skills, every MCP namespace, image and
video tools). That is 22% of a 64k window, and every new session pays it in prompt reading. The lean profile sends
**7,039** [measured, `scratch/logs/capture/token_counts.txt`].

## How opencode 2.6.3 lets us do it

- **Permissions decide what the model sees.** Rules `{action, resource, effect}`, last match wins, agent rules after
  global ones. A deny over every resource removes the tool or namespace from the request.
- **Skills:** action `skill`, resource = skill id. Denied skills are not listed and cannot be loaded.
- **MCP servers:** their tools are named `<server>_<tool>`; deny `<server>_*` to hide the whole server. Servers
  still connect; only what the model sees changes.
- **Agents carry their own permissions.** A primary agent (switched with Tab in the TUI, or `opencode run --agent`)
  appends its rules after the profile's, so it can allow back what the profile hides. That is the attach/detach
  switch.
- **A config overlay:** `OPENCODE_CONFIG=file.json` merges over the live config. The background opencode service
  keeps the config it started with, so an overlay only applies with `--standalone` (a private server).

## The lean profile (`oc/profiles/lean.json`)

Installed to `~/.config/oc/profiles/lean.json` by `oc/install.sh`.

- **Skills:** deny all, then allow code-smells, risk-kiss-plan, plan, functional-design, omarchy, orca-computer-use
  and the built-in `opencode` skill. `plan` is there because opencode lists risk-kiss-plan with the name `plan`, and
  the model asks for either one. It only loads if a skill folder called `plan` exists.
- **Code Mode extras:** deny generate_image, generate_video and classify.
- **MCP:** deny `opencode-spinner_*` and `jev_*`.
- **Agents:**
  - `desktop` (primary): adds every `omarchy*` skill (desktop, plugin, theme and app work). +1,107 tokens.
  - `ops` (primary): adds the opencode-spinner MCP namespace and its skill. +120 tokens.
- **build / plan** (the default agents) keep the lean set.

## Use

```
oc --profile lean                 # TUI with the lean profile (private server, so the overlay applies)
OC_PROFILE=lean oc                # same
oc --profile lean run --agent desktop "add a clock to the bar"
oc --profile lean run --agent ops "status of my spinner instances"
```

Inside the TUI, Tab switches between build, plan, desktop and ops; the skill list and MCP tools change with it.
`oc --profile` works with the queue, auto-load and auto-unload exactly like plain `oc`. `oc --native --profile` prints
a note, because the native client uses the background service and may not apply the overlay.

To add your own profile: copy `lean.json` to `~/.config/oc/profiles/NAME.json`, edit the allow rules, and run
`oc --profile NAME`. To attach a new MCP server to one task type only: add it to your opencode config as usual,
deny `server_*` in the profile, and allow it in one agent's `permissions`.

## Pick per session: `oc --pick`

```
oc --pick                 # new session: a checklist of skills, then of MCP servers (gum); enter confirms
oc --pick -c              # continue the last session in this folder with the skills/MCP it had; no question
oc --pick -s ses_...      # same for a given session id
OC_PICK=1 oc              # same as --pick
```

- **Role first.** The first question picks a role: `coder`, `reviewer`, `writer`, `translator`, `researcher`, or
  `opencode-default`. A role is a master prompt in `~/.config/oc/prompts/<role>.md`; it replaces opencode's base
  prompt for the build agent (opencode's agent `system` setting), while the skills list, AGENTS.md and the
  environment block are still added. `opencode-default` keeps opencode's own prompt. Each role also sets which skills
  start ticked (coder: code-smells, risk-kiss-plan, plan, functional-design, opencode; reviewer: code-smells; others:
  none). Add a role by dropping a `.md` file into that folder; `oc/install.sh` never overwrites edited ones.
- The checklist lists every skill opencode would find for this folder (global and project skill folders, symlinks
  followed; id = folder name) plus the built-in `opencode` and `report`, and every MCP server in
  `~/.config/opencode/opencode.json`. code-smells, risk-kiss-plan, plan, functional-design and opencode start ticked.
- The choice becomes an overlay: deny every skill, allow the ticked ones, deny `<server>_*` for unticked servers, and
  deny image/video/classify. It is saved as `~/.local/state/oc/session-picks/<session id>.json` when opencode exits
  (the new session is found with `opencode session list`, created after the start time, same folder).
- A resumed session whose choice is not saved (made before `--pick`, or in plain `oc`) gets the checklist again.
- Skills that come from opencode plugins (the 6 Ponytail skills) are not on disk, so they are not in the checklist
  and stay hidden in a picked session.

Tested 2026-12-19: choosing `translator` gave "Καλημέρα, φίλοι. Το build πέτυχε." for "Good morning, friends. The
build passed." (code word kept), and a capture of that session's request starts with the translator prompt and no
longer contains opencode's base prompt (11.0k characters of system text). Earlier: a new session with the default ticks answered through Strata and was saved; `oc --pick run -c`
then printed "restored: ..." and ran without asking. A capture of a picked session showed exactly the 4 ticked
skills and no MCP namespaces (14.0k characters of system text, against 43k live).

## Measured

| Setup | Prompt tokens |
|---|---|
| live | 14,007 |
| lean | 7,039 |
| lean + desktop | 8,146 |
| lean + ops | 7,159 |

Behaviour on Strata Qwen4 (night of 2026-12-19/20, 3 runs each, `scratch/logs/`):

| Test | live | lean | lean + `coder` role prompt |
|---|---|---|---|
| Skill choice (4 prompts x 3; skill loaded, `plan` counted as `risk-kiss-plan`) | 10/12 | 11/12 | 10/12 |
| Coding eval (16 tasks x 3) | 48/48 | 48/48 | 48/48 |
| Median s per task, t1-t10 / t11-t16 | 6 / 10.5 | 4.5 / 8 | 5 / 7 |

The only skill-choice misses were on the planning prompt (s2). In the live and lean setups the model loaded no skill
in those runs. With the `coder` prompt (which says to load a matching skill before starting) all 3 runs asked for a
planning skill, but 2 of them asked for `plan`, which the profile denied. The profile allows `plan` now; I have not
rerun the test or the token counts since.
Three runs per prompt is small; this shows a direction, not a settled difference. Some `--pick` tests ran on the GPU
during the lean and coder runs, which may have added a few seconds to a few tasks.

## Limits

- The 12 tool definitions (14.2k characters) are the same in every profile; only the system text shrinks.
- The skills list still contains 16 Claude-app skills synced into `~/.claude/skills/synced/` in the live setup; the
  lean profile hides them. Setting `OPENCODE_DISABLE_CLAUDE_CODE=1` would hide all `.claude` skills instead.
- Remote OAuth MCP servers (firecrawl, context7) in the live config did not appear in any capture; why is unknown.
- Whether the 35B model writes correct Code Mode JavaScript for MCP tools is untested.
- Switching agents changes the start of the prompt, so the server's prompt cache cannot be reused across the switch;
  the cost of that was not measured.
