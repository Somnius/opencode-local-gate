# How coding harnesses build their prompts and handle tools, skills and MCP

Research date: 2026-12-19 (measurements 2026-12-19/20). Every claim carries a label: **[doc]** official documentation, **[src]** source code,
**[local]** a file or command output on this machine, **[measured]** measured here, **[community]** unofficial, or
**[unknown]**. Quotes are short; full sources are listed at the end of each section. Leaked or proprietary prompts are
not copied here. Sources are listed in section 5.

## 1. Patterns that matter for a local 35B model at 64k context

1. **Small starting tool set.** OpenAI: "Aim for fewer than 20 functions available at the start of a turn" [doc].
   Anthropic: "More tools don't always lead to better outcomes" and overlapping tools confuse agents [doc].
2. **Lazy loading in layers.** Name + description up front (goose cuts it to the first line, 240 characters), the full body or schema only when used:
   Claude Code skills and MCP tool search [doc], Codex's BM25 `tool_search` for connectors [src], goose's
   `list_functions` / `get_function_details` [src], opencode's Code Mode and `skill` tool [doc][src].
   Anthropic reports code execution with MCP cutting one example "from 150,000 tokens to 2,000 tokens" [doc].
3. **Caps.** Claude Code truncates each skill listing at 1,536 characters [doc], spills MCP results over 50,000
   characters to a file (`MAX_MCP_OUTPUT_TOKENS` sets the limit) [doc], and caps tool responses at 25,000 tokens by
   default ("Writing tools for agents" post) [doc]; goose cuts function descriptions to 240 characters [src];
   Codex enforces a byte budget on AGENTS.md (`project_doc_max_bytes`) [src]. At 64k context, Claude Code's 10%
   tool-search threshold would be about 6.4k tokens of tool schemas; lower caps are probably needed at 64k (a
   suggestion, not measured).
4. **Scope by mode or agent.** Roo Code adds MCP and skills only in modes that have them [src]; Claude Code subagents
   get their own context and a `tools` allowlist [doc]; opencode agents get their own `permissions` [doc].
5. **Rules files in a fixed order with a budget.** Codex: AGENTS.md from repo root down to the working folder, deeper
   files win [src]; Claude Code: CLAUDE.md above the working folder at launch, below it on demand, "target under 200
   lines" [doc]; opencode: global AGENTS.md, then each AGENTS.md toward home, falling back to CLAUDE.md [doc].
6. **Edit format.** Codex uses a freeform `apply_patch` diff, "do not wrap the patch in JSON" [src]; Aider uses text
   SEARCH/REPLACE blocks with few-shot examples and no tool calls [src]; Gemini CLI allows one edit per file per turn
   [src]; opencode gives GPT-5+ `patch` and every other model `edit`/`write` [src]. Which format suits the local model
   best has not been measured.
7. **A fallback for weak tool callers.** goose's tiny-model prompt drops tool calling: "To run a shell command, start a
   new line with $:" [src]. Aider works without tool calls [src].
8. **Say when the loop ends.** Cline: a reply "without tool calls will [be] considered as completed with final answer"
   [src]. Gemini CLI's prompt also has explicit rules for what to do after a `functionResponse` [src].
9. **Common prompt layout.** Persona, environment block (OS, cwd, date, git), rules, tool guidelines, workflow, output
   style, injected rules files last. Codex keeps one prompt file per model family [src].

## 2. Harness by harness

### Claude Code (Anthropic)
- Skills: "skill descriptions are loaded into context ... full skill content only loads when invoked"; listing capped
  at 1,536 characters [doc].
- MCP tool search: "Only tool names and server instructions load at session start"; with `ENABLE_TOOL_SEARCH=auto`
  tools load upfront while their definitions stay "under 10% of the context window", then search turns on [doc].
- Subagents: own context window, own system prompt, `tools` / `disallowedTools` [doc].
- CLAUDE.md loading and the 200-line target [doc]. Main system prompt text: not published [unknown].
- Sources: code.claude.com/docs/en/skills, /mcp, /sub-agents, /memory.

### OpenAI Codex CLI
- One prompt per model family (`codex-rs/core/gpt_5_2_prompt.md` and others) with sections: how you work,
  personality, AGENTS.md spec, autonomy, planning, task execution, validation, presenting work, tool guidelines;
  sandbox/approval text in separate templates [src].
- AGENTS.md from root to cwd, joined with `--- project-doc ---`, byte budget, `AGENTS.override.md` [src].
- `apply_patch` freeform edits; native function calling; BM25 `tool_search` for apps/connectors [src]. Whether plain
  MCP servers are deferred: [unknown].
- Sources: github.com/openai/codex (codex-rs/core/gpt_5_2_prompt.md, codex-rs/core/src/agents_md.rs, codex-rs/core/templates/search_tool/).

### Gemini CLI (Google)
- Prompt assembled from functions in `packages/core/src/prompts/snippets.ts`: preamble, core mandates (security,
  context efficiency, engineering standards), sub-agents, agent skills, workflows, operational guidelines, sandbox,
  git, user memory (GEMINI.md) [src]. Sources: github.com/google-gemini/gemini-cli `packages/core/src/prompts/snippets.ts`.
- "Unnecessary turns are generally more expensive than other types of wasted context." [src]
- Native function calls, parallel by default; one edit per file per turn [src]. Extension/MCP loading: [unknown].

### Aider
- One prompt class per edit format (`aider/coders/*_prompts.py`); "ONLY EVER RETURN CODE IN A *SEARCH/REPLACE BLOCK*!"
  with few-shot examples; files must be added to the chat first [src]. Function-call variants exist
  (`editblock_func`, `wholefile_func`), but the main formats parse plain text; no MCP [src]. Sources:
  github.com/Aider-AI/aider `aider/coders/editblock_prompts.py`, `base_coder.py`.

### Cline
- Current prompt (`sdk/packages/shared/src/prompt/system/act.ts`): short persona, `<env>` block, a "Remember:" rules
  list, rules injected through `{{CLINE_RULES}}`, and the end condition quoted above [src].

### Roo Code
- `src/core/prompts/system.ts` orders sections: formatting, tool use + catalog, guidelines, capabilities (MCP only if
  the mode has the `mcp` group), modes, skills per mode, rules, system info, objective, custom instructions [src].
- "Tool calling is native-only" [src]; tools are filtered per mode in `tools/filter-tools-for-mode.ts` (file named,
  not read) [unknown]. Sources: github.com/RooCodeInc/Roo-Code `src/core/prompts/system.ts`.

### goose (Block)
- `crates/goose/src/prompts/system.md`: lists only active extensions; "You can dynamically enable or disable
  extensions as needed" [src].
- `tiny_model_system.md`: no tool calling, `$ command` lines [src].
- Code-execution mode: `list_functions` (first line, 240 characters) and `get_function_details`, then JavaScript that
  calls the tools; the extension list is left out of the prompt [src].

### Cursor
- `cursor.com/docs/context/mcp` redirected to a Grok Build page on 2026-12-19 with no tool limit stated [doc, redirect
  observed]. The often-quoted 40-tool MCP cap and leaked Cursor prompts: not checked [unknown].

### opencode 2.6.3 (what oc runs)
- **Base prompt:** `packages/core/src/session/runner/prompt/system.txt`; per-model prompts for gpt, claude, kimi,
  muse, trinity; a local model id (Qwen, NemoChonk) matches none of them, so it gets the base prompt only [src,
  inferred from `plugin/optimize.ts`].
- **Model ids matter:** prompt selection is a substring match on the model id (`gpt`, `claude`, `trinity`, `muse`,
  `kimi`), and `gpt-` ids other than gpt-4/oss get `patch` instead of `edit`/`write` [src]. Name local models so they
  match none of these.
- **Two system parts:** (1) base prompt, or the agent's own `system`, which replaces it and turns off the per-model
  rules; (2) instructions: date, `<env>`, AGENTS.md (CLAUDE.md where none), skills list, MCP server instructions,
  config `instructions` [src][doc]. `${OPENCODE_TOOL_GUIDANCE}` gets lines only for tools that are present [src].
- **Rules files:** global AGENTS.md, then each AGENTS.md toward home; files below the workspace load lazily; 512 KiB
  cap per file; without `~/.config/opencode/AGENTS.md` it reads `~/.claude/CLAUDE.md`;
  `OPENCODE_DISABLE_CLAUDE_CODE_PROMPT=1` skips every CLAUDE.md [doc][src]. Measured here: with a temporary config
  folder (no AGENTS.md) the whole `~/.claude/CLAUDE.md` (8.5k characters) went to the local model [measured].
- **Tools are hidden by permissions:** V2 has no `tools` on/off map; rules `{action, resource, effect}`, last match
  wins, agent rules after global ones [doc]. A deny on resource `*` removes the tool from the request [src].
- **Code Mode:** catalog tools, including MCP tools, sit behind one `execute` tool, where the model writes JavaScript
  that calls them and finds them with a `search` function; denying `execute` lists them all directly instead [doc][src].
  Measured here: the 11 core built-ins (read, edit, write, glob, grep, shell, skill, subagent, question, webfetch,
  websearch) stay direct tools; MCP servers and extras (generate_image, generate_video, classify, automation, the
  `opencode` namespace) appear only in the Code Mode text, 8.5k characters in total [measured]. A server can opt out
  with `codemode: false` [doc]. Whether the 35B model writes correct Code Mode JavaScript is untested.
- **MCP:** V2 format is `mcp.servers.<name>` with `disabled`; tools are named `<server>_<tool>` [doc]. Servers connect
  for every agent; a request waits at most 2 s for a server and goes on without its tools if slow [doc]. Per-agent
  use: deny `server_*` globally, allow it in the agent's `permissions`; the docs say a server's instructions are
  omitted when an agent denies all its tools [doc]; the combination is inferred from docs and source and was verified
  here only for the tool namespaces (section 4) [measured]. The live config on this machine still uses the V1 form
  (`mcp.<name>`); its two local servers (jev, opencode-spinner) appear, its two remote OAuth servers (firecrawl,
  context7) did not appear in any capture; why is [unknown].
- **Skills:** discovered from `~/.config/opencode/skills`, `~/.claude/skills`, `~/.agents/skills` and the project
  equivalents; only id, name and description are listed; the body loads through the `skill` tool; `skill` permission
  rules hide skills per agent [doc][src]. Skills with no `description`, or with `autoinvoke: false` /
  `disable-model-invocation: true`, are not listed; a later source wins on an id clash (built-in, .claude, .agents,
  ~/.config/opencode, project, config) [doc][src]. `OPENCODE_DISABLE_CLAUDE_CODE=1` skips `.claude` skills [doc].
- **Agents:** `agents` config key or `agents/*.md`; fields include mode, model, system, permissions, steps;
  `opencode run --agent X` [doc][local help]; the TUI has no `--agent` flag in 2.6.3, primary agents are switched
  inside it [local help]. An agent file is read as V2 only if it uses `permissions`, `request`, `system` or
  `disabled`; V1 fields such as `tools` are then ignored [doc]. Todos are off by default in V2 [doc].
- **Compaction:** `compaction.buffer` default 15%, at least 16k tokens, `keep.tokens` 15,000; the window comes from
  the provider's `limit.input` / `limit.context` [doc, compaction page at v2.6.3, via review]. At 64k that starts
  compaction around 48k.
- **Request inspection:** `GET /api/experimental/session/:id/context/raw` (ordered breakdown, estimated tokens) and
  `/context/usage` exist at tag v2.6.3 (`packages/protocol/src/groups/session.ts`) [src]; not run here. This project
  uses a capture server instead (section 4).

## 3. Skills and computer-use tooling, by harness and use

### Desktop computer use
| Tool | Harness / vendor | Interface | Linux / Wayland | Local model via oc |
|---|---|---|---|---|
| Computer use tool (`computer_toolset_20260801`, 17 actions) | Anthropic API | API tool | executor's choice | no (Claude-trained) [doc] |
| Claude Code computer use | Claude Code | built-in MCP | macOS 14+ CLI, macOS/Windows app; not Linux [doc] | no |
| `computer` tool (Responses API) | OpenAI | API tool | executor's choice | no [doc] |
| `computer_use` (browser/mobile/desktop, 1000x1000 grid) | Google Gemini | API tool | executor's choice | no [doc] |
| `orca computer` (`orca-computer-use-linux` 1.0.0) | Orca IDE | CLI + skill | background accessibility actions; synthetic pointer/key input refused on Wayland; no drag/hotkey [local] | yes in principle (bash CLI, JSON tree), not tested |
| Holo-3.1-9B (grounding model) | H Company | model + own executor | grounding works; click delivery under Hyprland unreliable [local, REPORT.md] | yes (already local) |
| UI-TARS-desktop | ByteDance | desktop app | not listed; repo archived (GitHub API `archived: true`) [src] | model only |
| Holo4-27B / Holo4-35B-A3B | H Company | model | weights CC BY-NC 4.0 (non-commercial) [doc] | model only; Holo-3.1 licence [unknown] |
| Open Interpreter OS mode | open source | app | docs redirected, not read [unknown] | [unknown] |

### Browser use
| Tool | Vendor | Interface | Local model via oc |
|---|---|---|---|
| Claude in Chrome (`claude --chrome`) | Anthropic | extension | no (claude.ai login) [doc] |
| agent-browser | Vercel | Rust CLI over Chrome DevTools Protocol, Linux binaries, ships a skill | yes (bash CLI) [src] |
| AI SDK computer-use guide | Vercel | wraps Anthropic's tool | no [doc] |
| Vercel Sandbox | Vercel | Linux microVMs, no GUI | not computer use [doc] |
| Playwright MCP | Microsoft | MCP server, accessibility tree, vision optional | yes (best fit for a text model) [src] |
| browser-use | open source | Python library, OpenAI-compatible `base_url` | yes [src] |
| Stagehand | Browserbase | library | custom `base_url` [unknown] |

"Vercel computer use" on this machine: Orca's own Linux provider does not wrap a Vercel tool; the only related string
is a usage counter `agent-browser-use` in Orca's data file [local]. Vercel's real product in this space is
`agent-browser` [src].

### Skill formats and stores
- **Agent Skills (Anthropic):** `SKILL.md` with `name` (max 64) and `description` (max 1,024 characters); metadata
  always loaded (~100 tokens), body on use (under 5k tokens), resources as needed [doc]. opencode reads the same format.
- **Plugin marketplaces (Claude Code):** `.claude-plugin/marketplace.json` [doc].
- **Version-matched stubs:** Orca and agent-browser ship a tiny SKILL.md that loads the real guide from the binary
  (`orca-ide skills get computer-use`, `agent-browser skills get core`) [local][src].
- **Codex skills:** docs page redirected, not read [unknown].

### Skills on this machine, by use
- **Coding / review:** code-smells, functional-design, sicp, risk-kiss-plan. The same file is also in
  `~/.agents/skills/plan`, so opencode lists it twice (ids `plan` and `risk-kiss-plan`); `~/.agents/skills` repeats 17
  of the `~/.claude/skills` entries [measured]. Claude Code plugins floorplan, typesafe-ai and i-have-adhd live in the
  plugin cache and are not seen by opencode [measured]. opencode adds built-in `opencode` and `report` skills [measured].
- **Desktop (Omarchy):** omarchy, omarchy-contribute, omarchy-diagnose-crash, omarchy-make-app, omarchy-make-game,
  omarchy-make-plugin, omarchy-make-theme, superwhisper.
- **Computer use / orchestration:** orca-computer-use, orchestration (Orca workers).
- **Ops:** opencode-spinner (also an MCP server), pinokio, gepeto.
- **Notifications:** tg-notif.
- **Claude-app skills synced by Claude Code into `~/.claude/skills/synced/`** (16: docs, docx, pdf, pptx, xlsx,
  chrome-browser, built-in-browser, computer-use, android-widget-builder, iphone-widget-builder, google-workspace, deep-research,
  morning, import-memory, skill-creator, semantic-be). They target Claude's own tools and connectors; opencode lists
  them to the local model anyway [measured].
- **opencode plugin Ponytail:** 6 `ponytail*` skills plus a 2.8k-character prompt section that the lean profile
  still includes [measured]. In total opencode lists 43 skills to the local model in the live setup [measured].

## 4. Measured here: what opencode sends to the local model

Method: a fake OpenAI-compatible server (`scratch/tools/capture_server.py`) saves each request body; opencode runs
with `--standalone` against it (`scratch/tools/capture_config.sh`). Exact prompt tokens come from replaying the
captured request to Strata Qwen4 with `max_tokens: 1` [measured].

| Setup | System prompt | Tools JSON | Prompt tokens |
|---|---|---|---|
| live config (`~/.config/opencode`) | 43.1k chars | 14.2k chars, 12 tools | **14,007** |
| bare (temp config folder; reads `~/.claude/CLAUDE.md`) | 43.6k | 14.2k | 14,478 |
| lean profile (`oc/profiles/lean.json`) | 15.7k | 14.2k | **7,039** |
| lean + `desktop` agent | +6 omarchy skills | same | 8,146 |
| lean + `ops` agent | +opencode-spinner MCP namespace and skill | same | 7,159 |
| lean + compact system prompt (`oc/profiles/prompts/local-coder.md`) | 14.6k | 14.2k | not yet counted |

Where the live 43k characters go: skills list 26.1k (43 skills), Code Mode text 8.5k (image and video generation
alone about 4.2k), AGENTS.md rules 2.9k, Ponytail plugin 2.8k, base prompt and env the rest. At 64k context the live
setup uses about 22% of the window before the first user message; the lean profile about 11%.

The tool definitions (14.2k characters) are the same in every setup: denying a skill or an MCP namespace changes the
system text, not the 12 tool definitions.

## 5. Sources
- Claude Code: code.claude.com/docs/en/skills, /mcp, /sub-agents, /memory, /computer-use, /chrome, /plugin-marketplaces
- Anthropic: anthropic.com/engineering/code-execution-with-mcp, /writing-tools-for-agents;
  platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool, /agent-skills/overview
- OpenAI: developers.openai.com/api/docs/guides/function-calling, /tools-computer-use
- Google: aistudio.google.com/docs/computer-use
- Codex: github.com/openai/codex `codex-rs/core/gpt_5_2_prompt.md`, `codex-rs/core/src/agents_md.rs`,
  `codex-rs/core/templates/search_tool/tool_description.md`
- Gemini CLI: github.com/google-gemini/gemini-cli `packages/core/src/prompts/snippets.ts`
- Aider: github.com/Aider-AI/aider `aider/coders/editblock_prompts.py`, `base_coder.py`
- Cline: github.com/cline/cline `sdk/packages/shared/src/prompt/system/act.ts`
- Roo Code: github.com/RooCodeInc/Roo-Code `src/core/prompts/system.ts`, `sections/capabilities.ts`
- goose: github.com/block/goose `crates/goose/src/prompts/system.md`, `tiny_model_system.md`,
  `crates/goose/src/agents/platform_extensions/code_execution.rs`
- Cursor / Grok Build: docs.grok.com/build/agents-window/mcp
- opencode v2.6.3 (tag af61279c): github.com/anomalyco/opencode `packages/core/src/session/runner/prompt/system.txt`,
  `plugin/optimize.ts`, `session/model-request.ts`, `tool.ts`, `permission/policy.ts`, `skill/instructions.ts`,
  `tool/model-policy.ts`, `packages/protocol/src/groups/session.ts`; docs at opencode.ai/docs (tools, permissions,
  mcp-servers, skills, agents, instructions, migrate-v1, compaction, troubleshooting)
- Tools: github.com/vercel-labs/agent-browser, microsoft/playwright-mcp, browser-use/browser-use,
  browserbase/stagehand, bytedance/UI-TARS-desktop; huggingface.co/Hcompany/Holo4-27B; ai-sdk.dev/cookbook/guides/computer-use;
  vercel.com/docs/vercel-sandbox
- Local: `~/.claude/skills/*/SKILL.md`, `orca-ide computer capabilities --json`, `orca-ide skills get computer-use`
