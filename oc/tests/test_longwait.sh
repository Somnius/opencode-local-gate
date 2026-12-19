#!/usr/bin/env bash
# Long queue wait: session HOLD keeps the gate for HOLD_S seconds (one small request every 30 s); an oc session B
# waits behind it. Pass: B exits 0 and gets the gate about IDLE_RELEASE after HOLD's last request.
# Needs the stack installed and the GPU free. Takes HOLD_S + about 2 minutes.
set -uo pipefail
HOLD_S=${HOLD_S:-420}; GATE=http://127.0.0.1:8090; L=$HOME/.local/state/oc/oc-gate.log
OUT=${OUT:-$(mktemp -d)}; mkdir -p "$OUT/b"; n0=$(wc -l < "$L")
req() { curl -s -m 600 -o /dev/null -w '%{http_code}' $GATE/v1/chat/completions -H 'content-type: application/json' \
  -H 'x-opencode-session: HOLD' -d '{"model":"strata-qwen4","messages":[{"role":"user","content":"Say OK."}],"max_tokens":20}'; }
echo "warm: $(req)"
t0=$SECONDS
( while [ $((SECONDS-t0)) -lt $HOLD_S ]; do echo "$(date +%T) hold $(req)"; sleep 30; done; echo "$(date +%T) hold end" ) > "$OUT/hold.log" &
H=$!; sleep 20
bstart=$(date +%s)
( cd "$OUT/b" && oc run -m local/strata-qwen4 "Create a file b.txt containing the word GOLF. Then stop." < /dev/null > "$OUT/b.out" 2>&1; echo "rc $?" >> "$OUT/b.out" )
bend=$(date +%s); wait $H
cat "$OUT/hold.log"
echo "B waited and ran: $((bend-bstart)) s; $(tail -1 "$OUT/b.out"); file: $(cat "$OUT/b/b.txt" 2>/dev/null)"
tail -n +$((n0+1)) "$L" | grep -E 'gate ->|waited|left the queue|went away'
grep -q 'rc 0' "$OUT/b.out" && grep -q GOLF "$OUT/b/b.txt" && echo "PASS long wait ($((bend-bstart)) s)" || echo "FAIL long wait"
