#!/usr/bin/env bash
# Real-GPU tests for the oc stack (oc-gate :6262 -> llama-swap :6263 -> Strata / llama-server).
# Needs the services installed (oc/install.sh) and the GPU free. Takes 15-30 minutes. Log: $OUT
set -uo pipefail
OUT=${OUT:-/tmp/oc-test-$(date +%s)}; mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
GATE=http://127.0.0.1:6262; SWAP=http://127.0.0.1:6263
PASS=0; FAIL=0
cpu_idle() { top -bn2 -d 1 | awk '/^%Cpu/{v=$8} END{print int(v)}'; }
load_note() { echo "   [load $(cut -d' ' -f1-3 /proc/loadavg), CPU idle $(cpu_idle)%, docker $(docker ps -q 2>/dev/null | wc -l)]" | tee -a "$OUT/results.txt"; }
wait_quiet() {  # wait up to 10 min for CPU idle >= 60% (other sessions' builds share this machine)
  local t0=$SECONDS; while [ $(cpu_idle) -lt 60 ] && [ $((SECONDS-t0)) -lt 600 ]; do sleep 15; done; load_note; }
ok()   { echo "PASS $*" | tee -a "$OUT/results.txt"; PASS=$((PASS+1)); }
bad()  { echo "FAIL $*" | tee -a "$OUT/results.txt"; FAIL=$((FAIL+1)); }
chk()  { if eval "$2"; then ok "$1 ${3:-}"; else bad "$1 ${3:-}"; fi; }
nstrata() { ps -eo args= | grep -cE '^[^ ]*/components/shapes/[^ ]*/engine/'; }  # by folder: a file manager is also called strata
nllama()  { pgrep -x llama-server | wc -l; }
vram()  { nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1; }
ramused() { free -g | awk '/Mem:/{print $3}'; }
running() { local o; o=$(curl -sf -m 5 $SWAP/running) || { echo DOWN; return; }
  echo "$o" | python3 -I -c 'import sys,json;print(" ".join(m["model"] for m in json.load(sys.stdin).get("running",[])))'; }
wait_unloaded() {  # wait up to $1 s for no running model; prints seconds taken
  local t0=$SECONDS; while [ $((SECONDS-t0)) -lt $1 ]; do [ -z "$(running)" ] && [ $(nstrata) = 0 ] && [ $(nllama) = 0 ] && break; sleep 1; done; echo $((SECONDS-t0)); }
chat() {  # chat <session> <model> <max_tokens> <prompt> -> prints "start end status"
  local s0 s1 code
  s0=$(date +%s.%N)
  code=$(curl -s -m 900 -o "$OUT/resp-$1-$RANDOM.json" -w '%{http_code}' $GATE/v1/chat/completions \
    -H 'content-type: application/json' -H "x-opencode-session: $1" \
    -d "{\"model\":\"$2\",\"messages\":[{\"role\":\"user\",\"content\":\"$4\"}],\"max_tokens\":$3}")
  s1=$(date +%s.%N); echo "$s0 $s1 $code"
}

echo "== baseline"; systemctl --user start oc-gate.service; sleep 1; oc unload >/dev/null; sleep 3
BASE_VRAM=$(vram); BASE_RAM=$(ramused); echo "baseline VRAM ${BASE_VRAM} MiB, RAM ${BASE_RAM} GB" | tee -a "$OUT/results.txt"

echo "== S1 on demand: nothing loaded before the first request"
load_note
chk "S1 no model before a request" '[ -z "$(running)" ] && [ $(nstrata) = 0 ]'

echo "== S2 two first requests at once while the model is cold: one load, both answered"
load_note
chat S2a strata-qwen4 50 "Say one word." > "$OUT/s2a" & chat S2b strata-qwen4 50 "Say one word." > "$OUT/s2b" & wait
chk "S2 both requests 200" '[ "$(cut -d" " -f3 $OUT/s2a)" = 200 ] && [ "$(cut -d" " -f3 $OUT/s2b)" = 200 ]' "$(cat $OUT/s2a $OUT/s2b | tr '\n' ' ')"
chk "S2 exactly one Strata engine" '[ $(nstrata) = 1 ]' "($(nstrata))"

echo "== S3 two sessions with long answers: no overlap, B waits for A + idle release"
load_note
chat S3a strata-qwen4 1500 "Write a detailed 900-word essay about lighthouses." > "$OUT/s3a" & sleep 1
chat S3b strata-qwen4 300 "Write a 150-word poem about the sea." > "$OUT/s3b" & wait
read a0 a1 ac < "$OUT/s3a"; read b0 b1 bc < "$OUT/s3b"
chk "S3 both 200" '[ "$ac" = 200 ] && [ "$bc" = 200 ]'
gap=$(python3 -c "print(round($b1-$a1,1))")
# B can only start after A ended plus the idle release (20 s); B's own generation adds a few seconds
chk "S3 B finished after A + idle release" 'python3 -c "import sys;sys.exit(0 if $b1-$a1>=45 else 1)"' "(B ended ${gap}s after A)"

echo "== S4 swap: ask for the 27B while Strata is loaded; never both on the GPU"
load_note
( for i in $(seq 1 900); do echo "$(date +%s) $(vram) $(nstrata) $(nllama)"; sleep 0.5; done ) > "$OUT/s4-samples" & SAMP=$!
r=$(chat S4 qwen3.8-27b 30 "Say one word."); kill $SAMP 2>/dev/null
chk "S4 27B answered" '[ "$(echo $r | cut -d" " -f3)" = 200 ]' "($r)"
chk "S4 Strata stopped, llama-server running" '[ $(nstrata) = 0 ] && [ $(nllama) = 1 ] && [ "$(running)" = qwen3.8-27b ]' "($(running))"
chk "S4 never Strata and llama-server at the same time" '! awk "\$3>0 && \$4>0" "$OUT/s4-samples" | grep -q .'
maxv=$(awk 'BEGIN{m=0}{if($2>m)m=$2}END{print m}' "$OUT/s4-samples")
chk "S4 VRAM stayed under the card size during the swap" '[ "$maxv" -lt 16300 ]' "(max ${maxv} MiB)"

echo "== S5 unload frees RAM and VRAM, nothing left behind"
load_note
oc unload >/dev/null; sleep 3
chk "S5 no model processes after unload" '[ $(nstrata) = 0 ] && [ $(nllama) = 0 ]'
chk "S5 VRAM back to baseline (+300 MiB)" '[ $(vram) -le $((BASE_VRAM+300)) ]' "($(vram) MiB)"
t0=$SECONDS; while [ $(ramused) -gt $((BASE_RAM+3)) ] && [ $((SECONDS-t0)) -lt 60 ]; do sleep 2; done
chk "S5 RAM back to baseline (+3 GB) within 60 s" '[ $(ramused) -le $((BASE_RAM+3)) ]' "($(ramused) GB after $((SECONDS-t0+3)) s)"

echo "== S6 oc sessions: two at once share one Strata; the last one out unloads"
load_note
cd "$OUT"; mkdir -p w1 w2
( cd w1 && oc run -m local/strata-qwen4 "Create a file hello.txt containing the word ALPHA. Then stop." < /dev/null > "$OUT/s6a.txt" 2>&1 ) &
P1=$!; sleep 5
( cd w2 && oc run -m local/strata-qwen4 "Create a file hello.txt containing the word BRAVO. Then stop." < /dev/null > "$OUT/s6b.txt" 2>&1 ) &
P2=$!
( while kill -0 $P1 2>/dev/null || kill -0 $P2 2>/dev/null; do nstrata; sleep 1; done ) > "$OUT/s6-engines" &
wait $P1 $P2; sleep 1
mx=$(sort -n "$OUT/s6-engines" | tail -1)
chk "S6 exactly one Strata engine while two oc sessions ran" '[ "$mx" = 1 ]' "(max ${mx} over $(wc -l < "$OUT/s6-engines") samples)"
chk "S6 both sessions did their task" 'grep -q ALPHA "$OUT/w1/hello.txt" && grep -q BRAVO "$OUT/w2/hello.txt"'
w=$(wait_unloaded 90)   # idle release (20 s), then the reaper unloads
chk "S6 model unloaded after the last oc exited" '[ -z "$(running)" ] && [ $(nstrata) = 0 ]' "(after ${w}s; $(running))"

echo "== S7 kill -9 of an oc session releases its lock; the next last exit still unloads"
load_note
( cd w1 && exec oc run -m local/strata-qwen4 "Write a 400-word story." < /dev/null > /dev/null 2>&1 ) & K=$!
sleep 30; kill -9 $K 2>/dev/null; sleep 1
chk "S7 no oc holds the lock after kill -9" '[ -z "$(lsof -t $HOME/.local/state/oc/sessions.lock 2>/dev/null | xargs -r ps -o comm= -p | grep -x oc)" ]'
( cd w2 && oc run -m local/strata-qwen4 "Say OK." < /dev/null > /dev/null 2>&1 )
w=$(wait_unloaded 90)
chk "S7 later last exit unloaded the model" '[ -z "$(running)" ]' "(after ${w}s; $(running))"

echo "== S9 speed through the full chain (waits for a quiet CPU first)"
wait_quiet
chat S9warm strata-qwen4 20 "Say one word." >/dev/null
r=$(curl -s -m 600 $GATE/v1/chat/completions -H 'content-type: application/json' -H 'x-opencode-session: S9' \
  -d '{"model":"strata-qwen4","messages":[{"role":"user","content":"Write a 300-word story about a lighthouse."}],"max_tokens":600}' \
  | python3 -I -c 'import sys,json;t=json.load(sys.stdin).get("timings",{});print(round(t.get("predicted_per_second",0)))')
echo "   S9 generation speed via oc-gate -> llama-swap -> Strata: ${r} tok/s (direct Strata earlier: 217-253)" | tee -a "$OUT/results.txt"
chk "S9 speed through the chain at least 150 tok/s" '[ "${r:-0}" -ge 150 ]' "(${r} tok/s)"
oc unload >/dev/null

echo "== S8 no ask possible (no terminal): a standalone conflict is reported, oc does not kill it"
load_note
echo "(covered by code review; not run: would need a second model on the GPU)" | tee -a "$OUT/results.txt"

echo; echo "$PASS passed, $FAIL failed. Log: $OUT" | tee -a "$OUT/results.txt"
[ $FAIL = 0 ]
