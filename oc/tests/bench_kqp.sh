#!/usr/bin/env bash
# Interleaved speed comparison through the oc chain: strata-qwen4 vs strata-qwen4-kqp (STRATA_KQP_CUDA_FAST=1).
# Short prompt (600 tokens out) and a ~16k-token prompt with a unique first line per request (no prefix cache).
set -uo pipefail
G=http://127.0.0.1:8090/v1/chat/completions
LONG=$(dirname "$0")/../../scratch/tools/long.json
for r in 1 2 3; do for m in strata-qwen4 strata-qwen4-kqp; do
  s=$(curl -s -m 900 $G -H 'content-type: application/json' -H "x-opencode-session: bench" -d "{\"model\":\"$m\",\"messages\":[{\"role\":\"user\",\"content\":\"Write a 300-word story about a lighthouse. ($r)\"}],\"max_tokens\":600}")
  l=$(python3 -I -c "import json,sys;d=json.load(open(sys.argv[1]));d['messages'][0]['content']='Run $m $r $RANDOM.\n'+d['messages'][0]['content'];d['max_tokens']=200;print(json.dumps(d|{'model':'$m'}))" "$LONG" \
      | curl -s -m 900 $G -H 'content-type: application/json' -H "x-opencode-session: bench" -d @-)
  for k in short long; do v=$([ $k = short ] && echo "$s" || echo "$l")
    echo "$v" | python3 -I -c "import sys,json;t=json.load(sys.stdin).get('timings',{});print('round $r $m $k: prompt %d tok @ %.0f tok/s, gen %d @ %.1f tok/s'%(t.get('prompt_n',0),t.get('prompt_per_second',0),t.get('predicted_n',0),t.get('predicted_per_second',0)))"; done
done; done
