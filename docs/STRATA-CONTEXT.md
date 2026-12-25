# Bigger context for the Strata models

Measured on 25 December 2026 on my PC: RTX 4080 SUPER 16 GB, 62 GB RAM, Strata 0.2.37.

Can the two Strata models work with more than 64k tokens of context on a 16 GB card, and is it worth it?

## Short answer

- **Yes, and no extra offloading is needed.** Strata already keeps Qwen4's conversation memory in RAM and only 32k tokens of it on the card.
- **Qwen4 stays on 64k for everyday work.** 128k and 256k run well and find facts in long texts, but my long chat sessions at 128k had two mistakes, both in the runs that summarised at 70k. The ones at 64k had none.
- **For one big file, 128k or 256k works.** Its conversation memory takes 0.65 GiB (128k) or 1.94 GiB (256k) more RAM than today.
- **NemoChonk: 128k works too**, but it takes room from the model itself on the card, and it is slow to read long texts.
- **NVMe can't extend a live conversation in Strata.** It only stores parked ones. It isn't needed at these sizes.
- **RAM is the limit to watch, not the card.** It stopped one of the test runs.

**I didn't switch.** I would have moved Qwen4 to 128k if every test had passed, and the long session didn't.

## What I measured

Six short facts were hidden at different depths of one long document, then the model was asked for all six. "Follow-up" is the wait before the next answer in the same chat.

### Qwen4-35B-A3B

| Window | Document | Facts | Reading | Writing | Follow-up |
|---|---|---|---|---|---|
| 64k (current) | 23k | 6/6 | 3.7 s | 223 tok/s | 0.07 s |
| 64k (current) | 54k | 6/6 | 8.3 s | 210 tok/s | 0.08 s |
| 128k | 54k | 6/6 | 7.7 s | 225 tok/s | 0.08 s |
| 128k | 88k | 6/6 | 12.9 s | 204 tok/s | 0.09 s |
| 128k | 121k | 6/6 | 18.2 s | 203 tok/s | 0.11 s |
| 256k | 54k | 6/6 | 7.9 s | 208 tok/s | 0.08 s |
| 256k | 120k | 6/6 | 20.4 s | 208 tok/s | 0.10 s |
| 256k | 248k | 6/6 | 43.8 s | 156 tok/s | 0.16 s |

### NemoChonk-Nano-95B-A7B

| Window | Document | Facts | Reading | Writing | Follow-up |
|---|---|---|---|---|---|
| 128k | 42k | 6/6 | 12.7 s | 75 tok/s | 0.8 s |
| 128k | 78k | 6/6 | 22.8 s | 73 tok/s | 1.3 s |
| 128k | 100k | 6/6 | 29.9 s | 74 tok/s | 0.9 s |
| 128k | 119k | 6/6 | 36.3 s | 73 tok/s | 0.8 s |
| 256k | 55k | 6/6 | 16.2 s | 78 tok/s | 0.9 s |
| 256k | 119k | 1/6, then 6/6 when repeated | 36.4 s | 71 to 74 tok/s | 0.9 s |
| 256k | 246k | 6/6 | 100.3 s | 57 tok/s | 4.0 s |

The 1/6 is unexplained. That run did not save the answer. The exact same case passed the second time.

### Qwen4 in real work

- **Coding tests at 128k:** 48 of 48 passed (16 tasks, 3 times each), the same as at 64k.
- **Long session:** 24 steps in one chat: 14 documents to read, 7 coding tasks, a start message and two memory questions.

| Window | opencode summarises at | Clean runs | Steps passed |
|---|---|---|---|
| 64k (current) | 45k | 3 of 3 | 72 of 72 |
| 128k | 70k | 0 of 2 | 46 of 48 |
| 128k | 108k | 1 of 1 | 24 of 24 |

- **Mistake 1:** right after a summary, it opened document 13 instead of 11 and gave that file's tag.
- **Mistake 2:** it forgot the project's codename and currency, which it was told at the start. The second summary had left them out.
- A third 128k run at 70k was stopped after 17 clean steps, because swap on this PC was nearly full. It doesn't count either way.
- **What this does and doesn't show:** these are few runs, so it could be chance. The mistakes came with the summaries, not from the window filling up. It is enough not to switch, but not enough to say 128k is worse.

## What it costs

- **Conversation memory in RAM (Qwen4):** 0.64 GiB at 64k, 1.29 GiB at 128k, 2.58 GiB at 256k. The engine prints these at start.
- **Card (Qwen4):** it always fills the card, so the cost shows as fewer model parts kept there: 9,334 at 64k, 9,270 to 9,284 at 128k, 9,034 at 256k, out of 10,240.
- **Card (NemoChonk):** its conversation memory lives only on the card and grows with the chat. With a 256k window it pushed out 447 of 3,416 model parts at 119k tokens and 996 at 246k.
- **Parked chats** also get bigger. Strata keeps up to four in RAM (5 to 8 GiB), then moves them to NVMe (up to 32 GiB).
- **Whole engine, in the long sessions:** Qwen4 peaked at 35 to 39 GiB of RAM at 64k and 38 to 39 GiB at 128k. NemoChonk peaked at 32.5 GiB in the fact tests. That is the engine alone; the "about 52 of 62 GB" in the README is everything running on the PC.
- **RAM on this PC:** other programs had 60 to 66 of 70.7 GiB of swap in use during the tests, and 7 to 12 GiB of RAM was free while NemoChonk ran.

## How it works

- Only 10 of Qwen4's 40 layers keep a memory that grows with the chat, and those look at a small selection of it for each word. So reading from RAM costs little up to about 120k (about 10% slower writing). At 248k writing is about 25% slower.
- Models that look at the whole memory for every word can't do this. Qwen3.8-27B at 128k from RAM would write under 11 tok/s by calculation, and about 3 tok/s from NVMe.
- Both Strata models are made for up to 1,048,576 tokens, so no stretching tricks are needed.

## Limits of these tests

- Finding facts is easier than reasoning over a whole text, and the model's thinking was off in these runs.
- One run per size, except the repeated NemoChonk case.
- Other people report trouble in very long Qwen4 sessions. Loops: at about 112k to 215k tokens, on a modified Strata ([#10001](https://github.com/Niko1221/Strata/issues/10001)). Empty "no context" replies: at 77k to 152k, in 4 of 302 cases where the model used up its thinking budget ([#10589](https://github.com/Niko1221/Strata/issues/10589)).
- The long session used one fixed set of documents and tasks.

## The settings, if I switch later

For Qwen4 at 128k:

1. In `~/.config/llama-swap/strata-qwen4.json`, set `--max-context` to `131072` in `args`, `args_written` and `args_derived`. Leave `--kv int8` and `--kv-resident 32768`. If Strata plans the model again, check that the value is still there.
2. In opencode, for `strata-qwen4`: `"limit": {"context": 131072, "input": 86000}`. opencode keeps 16,000 tokens free below `input`, so it summarises at 70,000. Today it does so at 45,440. Without a lower `input` it would wait until about 107,900. Setting it per model leaves the other models alone.
3. The vision and uncensored versions have their own copies of both settings. Vision is untested above 64k.

## Not advised

- **`--kv q4_0`:** saves RAM but is less exact, and more so in long texts, in Strata's own test. Not needed here.
- **8-bit memory for NemoChonk on 0.2.37:** it can crash when a chat grows ([#10619](https://github.com/Niko1221/Strata/issues/10619), fixed in 0.2.39). The default I use is not that setting, and it ran to 246k without an error, but only with short answers. The reported crash came during a long one.
- **256k as the everyday size:** a full read takes 44 s, and very long sessions are where people report trouble. Fine for a one-off big file.

## Worth trying later

- **Keep parked chats on NVMe after the model unloads.** Strata 0.2.37 has the switch (`--conversation-spill-persist`), but it can delete saved chats on a restart. The fix came in 0.2.42, so not before then.
- **Shorter fixed prompt.** opencode's own prompt took 18.8k tokens in the long test. The `lean` profile about halves the part I measured before (14.0k to 7.0k).
- **NemoChonk: keep parked chats in RAM** (`--conversation-cache-mib 2560`). Off today, and it takes up to 2.5 GiB more RAM, which is short here.

## Other models (calculated, not tested)

- **Muse 1.5:** 128k should fit at about 14.3 GB, without its speed-up helper.
- **Cascade-3:** 128k needs about one more layer in RAM.
- **Holo4:** 64k needs one more layer in RAM, 128k about three.
- **Qwen3.8-27B:** 128k is tight (14.9 to 15.1 GB). More does not fit.

## How the test worked

The test scripts are not in this repo. They start a second copy of the model with other settings, hide six facts at different depths of one long document, ask for all six, and stop by themselves at 75°C or when RAM or swap runs low.
