# oc

I wanted opencode on a local model without the model sitting in my RAM all day, and without two sessions fighting
over one GPU. So I wrapped it. `oc` starts the model when opencode first asks for it, unloads it a bit after the last
session closes, and makes every opencode window queue behind one gate, so only one task runs on the GPU at a time.

My box: one RTX 4080 SUPER (16 GB), Ryzen 9 5950X, 64 GB RAM, Arch/Omarchy. Only one model fits at a time.

```
opencode ──> oc-gate :8090 ──> llama-swap :8091 ──> Strata (Qwen4-35B-A3B Q3_K_XXS)   default
             one task           one model, loads     Strata (NemoChonk-Nano-95B-A7B)
             at a time          and unloads on       llama-server (any GGUF you add)
                                demand
```

## What it does

- `oc` opens opencode. First message loads the model (~15-30 s), then it runs at full speed.
- Open as many `oc` windows as you want. They share the model and take turns per task, not per request.
- Close the last one and the model is gone ~50 s later. RAM and VRAM back to idle.
- Pick another model in opencode and llama-swap swaps it, never two engines on the GPU.
- `strata-ask "prompt"` / `oc ask` sends one prompt to the local model from the shell. Handy as a second opinion
  from any other tool (`git diff | strata-ask "review this"`). It waits its turn like everything else.
- `oc --pick` asks which skills and MCP servers the session gets, and `oc --pick -c` brings the same set back when
  you resume. `oc --profile lean` is the fixed version of that.
- `oc status`, `oc unload`, `oc stop`, `oc log`. On Omarchy there's a bar widget too.

## Numbers from my machine

All measured here, details in `docs/`.

| | |
|---|---|
| Qwen4-35B-A3B Q3_K_XXS on Strata, coding eval (16 tasks x 3) | 48/48, median ~7-9 s per task |
| writing speed | ~200-250 tok/s with MTP drafting |
| RAM while loaded | ~52 of 62 GB |
| NemoChonk-Nano-95B-A7B Compact on Strata | 48/48, ~70 tok/s, slower but stronger |
| what opencode sends before you type anything | 14,007 tokens with my normal config, 7,039 with the lean profile |

The eval tasks are small and fairly easy. They show the setup works for agent coding, not that a local model is as
good as a hosted one.

## Install

Needs opencode, llama-swap, and Strata and/or llama.cpp. Read `oc/README.md` first, then:

```
oc/install.sh
```

It puts `oc`, the gate and helpers in `~/.local`, two systemd user units, and the Omarchy widget if you have
Omarchy. No root. `oc/llama-swap.yaml` has my model entries, edit the paths for yours. `examples/` has an opencode
provider config pointing at the gate.

Tests: `oc/tests/test_gate.py` (no GPU, 21 checks) and `oc/tests/test_stack.sh` (real GPU, 18 checks).

## Docs

- `oc/README.md`: how the gate, queue and unloading work, and the limits.
- `docs/OC-SKILLS-MCP.md`: attaching skills and MCP servers per session or per agent, with measurements.
- `docs/HARNESS-RESEARCH.md`: notes on how other coding agents build prompts and handle tools, skills and MCP, and
  which computer-use and browser tools work with a local model.
- `eval/`: the coding tasks and the runner I used.

MIT licensed.
