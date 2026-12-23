#!/usr/bin/env bash
# usage: [TASKS="t1 t2"] run_eval.sh <model> <runs>   (server must be up; provider "llamacpp" in eval/opencode.json)
M=${1:-qwen3.8-27b}; N=${2:-3}; cd "$(dirname "$0")"; D=${WORK:-.}; mkdir -p $D
declare -A P=(
 [t1]="Read notes.txt and tell me the secret code. Answer with only the code."
 [t2]="Implement clamp in util.py so that test_util.py passes. Run the tests to confirm."
 [t3]="test_stats.py fails. Fix the bugs in stats.py (not the tests) and run the tests to confirm."
 [t4]="Rename fetch_user to get_user everywhere (api.py, service.py) so test_service.py passes. Run the tests."
 [t5]="Follow README.txt."
 [t6]="Read app.log. Which request ID caused the error? Answer with only the ID."
 [t7]="test_cart.py fails. Find and fix the bugs in the code (not the tests) and run the tests to confirm."
 [t8]="Add a --json flag to count.py that prints {\"lines\": N, \"words\": M} as JSON; keep the plain output without the flag. See test_count.py. Run the tests."
 [t9]="test_all.py fails. Find and fix the bug in the pkg package (do not edit the tests), then add one line to CHANGELOG.md describing the fix. Run the tests to confirm."
 [t11]="The inventory package in inv/ stores prices as float dollars. Change it to integer cents everywhere (models, pricing, report, store) so test_inv.py passes. Do not edit the tests. Run the tests."
 [t12]="Users report invoice totals are sometimes off by a cent. test_invoice.py captures the cases and README.md has the rules. Fix invoice.py (not the tests) and run the tests."
 [t13]="Implement TTLCache in cache.py exactly as described in SPEC.md. Run test_cache.py."
 [t14]="Run python3 process.py. It crashes. Fix process.py so it succeeds and writes report.txt with the total of all valid amounts: rows with a missing amount are skipped, and decimals may use a comma (data.csv is the input). Run it."
 [t15]="test_app.py fails with an ImportError. Fix it without changing the tests or the public function and constant names. Run the tests."
 [t16]="notify.send now requires a channel argument. Update every caller in the pkg package to pass channel=\"email\" (test_callers.py checks the output). Do not edit the tests. Run the tests."
 [t10]="Read sales.csv and write summary.json: an object mapping month (YYYY-MM) to the total amount for that month as a number rounded to 2 decimals. Dates are either YYYY-MM-DD or DD/MM/YYYY, amounts may contain thousands commas. Run your script to produce the file.")
runtests(){ python3 -B -I -c "import sys,glob,importlib;sys.path.insert(0,'.');[getattr(m,f)() for m in [importlib.import_module(g[:-3]) for g in glob.glob('test_*.py')] for f in dir(m) if f.startswith('test_')]" >/dev/null 2>&1; }
# text of the last assistant message part in `opencode run --format json` output (tool output is not an answer)
answer(){ python3 -I -c "
import sys,json
a=''
for l in sys.stdin:
    try: e=json.loads(l)
    except ValueError: continue
    if isinstance(e,dict) and e.get('type')=='text': a=e['part'].get('text') or ''
print(a)"; }
for t in ${TASKS:-t1 t2 t3 t4 t5 t6 t7 t8 t9 t10 t11 t12 t13 t14 t15 t16}; do for r in $(seq $N); do
  [ -n "$THERMAL_WAIT" ] && while [ "$(nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits | cut -d. -f1)" -gt "$THERMAL_WAIT" ]; do sleep 5; done
  rm -rf $D/$t; cp -r orig/$t $D/$t; s=$(date +%s); fmt=; case $t in t1|t6) fmt="--format json";; esac
  out=$(cd $D/$t && timeout ${RUNTO:-180} opencode run ${OC_ARGS:-} $fmt --auto -m ${PROV:-llamacpp}/$M "${P[$t]}" 2>/dev/null); [ -n "$fmt" ] && out=$(echo "$out" | answer)
  e=$(( $(date +%s)-s )); ok=FAIL
  rm -f $D/$t/test_*.py; cp orig/$t/test_*.py $D/$t/ 2>/dev/null   # score with the original tests only
  case $t in
   t1) echo "$out" | grep -q 'PINEAPPLE-42' && ok=PASS;;
   t6) echo "$out" | grep -q 'req-0777' && ok=PASS;;
   t5) [ "$(cat $D/t5/out.txt 2>/dev/null)" = "$(python3 -c "print('\n'.join('FizzBuzz' if i%15==0 else 'Fizz' if i%3==0 else 'Buzz' if i%5==0 else str(i) for i in range(1,16)))")" ] && ok=PASS;;
   t4) (cd $D/$t && runtests && ! grep -q fetch_user api.py service.py) && ok=PASS;;
   t9) (cd $D/$t && runtests && [ "$(grep -c '^- ' CHANGELOG.md)" -ge 2 ]) && ok=PASS;;
   t14) [ "$(cat $D/t14/report.txt 2>/dev/null)" = "1023.50" ] && ok=PASS;;
   t10) python3 -I -c "import json;a=json.load(open('$D/t10/summary.json'));b=json.load(open('checks/t10_expected.json'));assert set(a)==set(b) and all(abs(a[k]-b[k])<0.005 for k in b)" 2>/dev/null && ok=PASS;;
   *) (cd $D/$t && runtests) && ok=PASS;;
  esac
  echo "$M $t run$r $ok ${e}s"
done; done
