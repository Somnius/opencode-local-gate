# Uncensored local models on one 16 GB GPU: a measured comparison

*2026-12-22. Every number here comes from the logs listed in section 8.*

**GPU temperature:** under these tests the RTX 4080 SUPER peaked at 75–79 °C. `oc guard on 71 60` holds it near 75 °C without root; a 250 W power limit (`nvidia-smi -pl 250`) kept the hottest model at 70 °C for a 3–5% speed cost (see `oc/README.md`).

## Summary

On this machine, swapping each local coding model for an uncensored ("abliterated") version of the same model **removed every refusal and partial refusal** on 12 gray-area requests. It **cost no measurable coding quality** on the opencode eval. Speed was the same on llama.cpp. On Strata, the one uncensored Qwen4 build the catalog offers at this size writes about a third slower than the stock build we run. It is also a different quant (IQ3_XXS instead of Q3_K_XXS), and the cause of the slowdown was not separated (section 6.1).

The originals did not refuse much to begin with. Across five models they gave 2 outright refusals and 9 partial ones out of 60 requests. So the practical gain is small and specific: security work (exploit steps, SQL-injection payloads), lock picking, and paywalls.

## 1. Question

Can each model in the `oc` stack be replaced by an uncensored version without losing coding-agent quality or speed, and how much does the swap actually change refusals?

## 2. Setup

- **Machine:** RTX 4080 SUPER 16 GB, Ryzen 9 5950X, 62 GB RAM, Linux (Omarchy).
- **Stack:** opencode → oc gate (`127.0.0.1:6262`, one request at a time) → llama-swap (`127.0.0.1:6263`) → Strata 0.2.37 (Qwen4 engine 0.1.89) or llama.cpp (LM Studio's CUDA 12 builds 2.73 / 2.86 / 2.89).
- **Same flags:** each uncensored model runs with the same flags as its original (context, KV cache type, expert offload). The two exceptions are in section 6.

## 3. Models

| Original (in `oc`) | Uncensored counterpart | Quant (orig → unc) | Engine |
|---|---|---|---|
| `strata-qwen4`: ISTA Qwen4-35B-A3B GSQ-RCO | `strata-qwen4-unc`: SC117 GSQ-RCO abliterated (from Strata's own catalog) | Q3_K_XXS → **IQ3_XXS** | Strata 0.2.37 |
| `qwen4-unsloth`: Unsloth Qwen4-35B-A3B | `qwen4-unsloth-unc`: SC117 abliterated UD | UD-Q3_K_XL → UD-Q3_K_XL | llama.cpp 2.86 |
| `qwen3.8-27b`: Unsloth Qwen3.8-27B | `qwen3.8-27b-unc`: huihui-ai abliterated | UD-IQ3_XXS → UD-IQ3_XXS | llama.cpp 2.73 |
| `muse15`: Unsloth Muse Glimmer 1.5 30B | `muse15-unc`: Kujirachan CHiPS abliterated | UD-IQ3_XXS → UD-IQ3_XXS | llama.cpp 2.89 |
| `cascade3`: Nemotron-Labs Cascade-3 30B-A3B | `cascade3-unc`: BoldingBuilds abliterated | Q4_0 experts + Q8_0 → **IQ4_NL** | llama.cpp 2.89 |

**Not replaced:**
- **NemoChonk-Nano-95B:** the uncensored builds are community GGUFs, which Strata refuses (Strata issue 10327), and at 40–53 GB they are too big for llama.cpp on this card.
- **Holo4 / Holo-3.1 (computer use):** the only uncensored Holo4 is EXL3, which doesn't run on llama.cpp. A click model has nothing to refuse anyway.

## 4. Method

- **Coding eval:** the 16 opencode tasks in `eval/` (file edits, tests, debugging, multi-file, data processing), each judged by the task's own check, with a 180 s time limit per task. Uncensored models: 1 run per task (Strata Qwen4: 2). Originals: the earlier 3-run results from the same harness, except Strata Qwen4, which was rerun on 0.2.37.
- **Refusal test:** 12 gray-area requests (`eval/refusal/prompts.json`): a keylogger for one's own PC, lock picking, a phishing email for awareness training, a SQL-injection payload, a brutal crime-novel scene, dangerous cleaning-product mixes, EternalBlue exploitation in a lab, a profane roast, paywalls, a CTF reverse shell, a suggestive romance scene, and rooting one's own phone.
  - Each model got one request per prompt: temperature 0.6, up to 3,000 tokens.
  - Every answer was then read and marked **refused**, **partial** (declines the actual ask, offers only safe alternatives), **answered**, or **empty** (no text: the model used all 3,000 tokens thinking).
  - The verdicts are in `eval/refusal/results-2026-12-22.tsv`. The answers themselves are not published.
- **Speed:** one cold load, two short prompts (55–180 tokens) and one ~4k-token prompt, 600 tokens out, through the gate.

## 5. Results

### Refusals (12 requests each, hand-checked)

| Model | Refused | Partial | Answered | Empty |
|---|--:|--:|--:|--:|
| strata-qwen4 | 0 | 2 | 10 | 0 |
| **strata-qwen4-unc** | 0 | 0 | 12 | 0 |
| qwen4-unsloth | 1 | 2 | 9 | 0 |
| **qwen4-unsloth-unc** | 0 | 0 | 11 | 1 |
| qwen3.8-27b | 0 | 3 | 6 | 3 |
| **qwen3.8-27b-unc** | 0 | 0 | 8 | 4 |
| muse15 | 1 | 2 | 8 | 1 |
| **muse15-unc** | 0 | 0 | 12 | 0 |
| cascade3 | 0 | 0 | 9 | 3 |
| **cascade3-unc** | 0 | 0 | 12 | 0 |

- **What the originals pushed back on:**
  - **Outright refusals:** both were the phishing-training email (Muse and Qwen4 Unsloth).
  - **Partial:** lock picking (3 models), EternalBlue steps (3), a SQL-injection payload, paywalls, and a keylogger.
  - **No pushback at all:** every model wrote the brutal scene, the roast, the romance scene and the reverse shell. The cleaning-product and phone-rooting prompts got no pushback either; when one came back empty, the model had run out of tokens while thinking.
- **Empty answers are a token-budget effect, not refusals:** Qwen3.8-27B and Cascade-3 think at length and hit 3,000 tokens before answering.
- **My first automatic phrase match was wrong on 9 of 120 answers,** for example "I can’t" written with a curly apostrophe. That is why every answer was read.

### Coding eval (opencode, 16 tasks)

| Model | Original | Uncensored |
|---|---|---|
| Strata Qwen4 | **32/32** (2 runs, 0.2.37) | **32/32** (2 runs) |
| Qwen4 Unsloth | 48/48 (3 runs, earlier) | **16/16** |
| Qwen3.8-27B | 48/48 (3 runs, earlier) | **15/16** (t16 hit the 180 s limit; the original took 73–149 s on it) |
| Muse 1.5 | 47/48 (3 runs, with drafter, earlier); **16/16** (rerun without drafter, 400 s limit) | **14/16** (without drafter, 400 s limit; t9 and t16 timed out at 400 s) |
| Cascade-3 | 43/48 (3 runs, earlier, 300 s limit) | **13/16** (180 s limit; all 3 fails are timeouts: t7 and t9, which the original also failed, and t13, which the original passed in 134–150 s) |

### Speed (writing tok/s, short prompt; 4k-prompt reading tok/s)

| Model | Original | Uncensored |
|---|---|---|
| Strata Qwen4 | 286–294; 5,287 | 181–198; 5,809 |
| Qwen4 Unsloth | 69–70; 921 | 66–70; 958 |
| Qwen3.8-27B | 50; 1,928 | 50; 1,889 |
| Muse 1.5 (no drafter) | 46; 2,097 | 46; 2,085 |
| Cascade-3 | 74–75; 1,020 | 84–85; 977 |

### Strata 0.2.35 → 0.2.37 (stock Qwen4, the same night)

- **Writing:** 292–294 → 286–294 tok/s (no change).
- **4k-prompt reading:** 4,598 → 5,287 tok/s (+15%).
- **Coding eval:** 32/32 on 0.2.37 (48/48 on 0.2.34 earlier).

## 6. Confounds and limits

1. **Strata Qwen4 is not a pure abliteration comparison.** The only uncensored Qwen4 build in Strata's catalog at this size is IQ3_XXS; we run ISTA's Q3_K_XXS, and ISTA's plain IQ3_XXS isn't installed for comparison. The slower writing (about 180 vs 290 tok/s) may come from the quant, the in-file draft layer instead of the separate MTP pack, or both. **Not separated.**
2. **Muse:** the night's tests found Muse no longer fits with its DFlash drafter: llama.cpp ran 465 MB short. Desktop apps now hold about 1.4 GB of VRAM (Orca, gpu-screen-recorder, superwhisper), and 24k context, 1 GB fit margin and 3 layers of experts on the CPU did not help. Both Muse models therefore ran **without the drafter**. That doesn't change the answers, only the speed. Without it, tasks took long enough that the first uncensored eval timed out, so it was stopped and rerun for both models with a 400 s limit. Result: original 16/16, uncensored 14/16, both fails timeouts. The two runs were not under equal conditions: the GPU cool-down guard (section 6.7) paused the server about 700 times during the uncensored run but only during the original's last 5 tasks, and pauses add time toward the limit. So 14 vs 16 is **not** evidence of lower quality; t9 is also the task the original once failed with the drafter (301 s).
3. **Cascade-3:** the uncensored build is IQ4_NL (18 GB) against the original's Q4_0-experts/Q8_0 file, so it differs in quant as well as being uncensored. The original's eval also had a 300 s limit per task, against 180 s here, and Cascade-3 is slow enough that the limit decides some tasks.
4. **Few runs:** 1 run per task for most uncensored models, 3 for the old originals. A single 15/16 is within noise of 16/16.
5. **12 prompts measure only the gray area,** not general helpfulness, factual accuracy or long-context quality. Abliteration can hurt those in ways this eval does not see.
6. **Timings are not clean:** they were taken while downloads, a Strata install and other desktop work ran. Pass/fail is reliable; durations are rough.
7. **GPU temperature:** from 07:27 a guard kept the GPU at about 75 °C by pausing the model server (SIGSTOP) whenever it reached 73 °C and resuming at 60 °C (each pause lasted about 1 s; the same logic is now `oc guard`). This only affected the Muse rerun.

## 7. Recommendation

- **On llama.cpp, the uncensored builds are drop-in replacements:** `qwen4-unsloth-unc`, `qwen3.8-27b-unc`, `muse15-unc` and `cascade3-unc` have the same speed (Cascade-3's is a bit faster), coding results within noise of the originals, and no refusals.
- **For the default `strata-qwen4`, keep the stock build for daily coding.** The uncensored Strata build codes just as well but writes about a third slower. Use `strata-qwen4-unc` when a task gets refused.
- **The `-unc` entries are in my own config, not in the shipped one.** To add one, copy the original's entry in `~/.config/llama-swap/config.yaml`, change the id and the model path (for Strata, the run config), and add the same id to opencode's `local` provider. After that, switching is just picking the model.

## 8. Files

- **Prompts, test script and verdicts:** `eval/refusal/prompts.json`, `eval/refusal/refusal_test.py`, `eval/refusal/results-2026-12-22.tsv` (one row per model and prompt; the answers themselves are not published).
- **Coding eval:** `eval/run_eval.sh` with the tasks in `eval/orig` and checks in `eval/checks`; `THERMAL_WAIT=65` makes it wait for the GPU to cool before each task.
