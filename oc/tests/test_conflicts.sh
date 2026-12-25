#!/usr/bin/env bash
# oc's check for other model servers: it must find a Strata engine and leave the file manager called strata alone.
# No GPU, nothing real is stopped: the question is always answered with no. Usage: bash oc/tests/test_conflicts.sh
set -u
here=$(cd "$(dirname "$0")/.." && pwd); T=$(mktemp -d); FAIL=0
trap 'kill $FM $EN $EV 2>/dev/null; rm -rf "$T"' EXIT
chk() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; FAIL=1; fi; }
eval "$(sed -n '/^strata_cli()/,/^}/p; /^strata_engines()/,/^}/p; /^check_conflicts()/,/^}/p' "$here/oc")"
say() { echo "say: $*" >> "$T/said"; }; log() { :; }; ask() { echo "$1" >> "$T/asked"; return 1; }

E="$T/components/shapes"; mkdir -p "$T/fm" "$T/cli" "$T/user/.local/bin" "$E/q4_lite/engine/1" "$E/nemochonk/engine/1"
S=$(command -v sleep)
cp "$S" "$T/fm/strata"; cp "$S" "$E/q4_lite/engine/1/strata"; cp "$S" "$E/nemochonk/engine/1/strata-nemochonk"
printf '#!/bin/sh\necho stopped\n' > "$T/cli/strata"; chmod +x "$T/cli/strata"
"$T/fm/strata" 60 & FM=$!; "$E/q4_lite/engine/1/strata" 60 & EN=$!; "$E/nemochonk/engine/1/strata-nemochonk" 60 & EV=$!
sleep 0.5
HOME="$T/user"; P=$PATH

chk "C1 the file manager is running under the name strata" '[ "$(cat /proc/$FM/comm)" = strata ]'
found=" $(strata_engines | tr "\n" " ")"
chk "C2 the file manager is not taken for an engine" '[[ "$found" != *" $FM "* ]]'
chk "C3 both real engines are found" '[[ "$found" == *" $EN "* && "$found" == *" $EV "* ]]'
PATH="$T/fm:$T/cli:$P"; chk "C4 the engine command is found behind the file manager" '[ "$(strata_cli)" = "$T/cli/strata" ]'
PATH="$T/fm:/usr/bin:/bin"; chk "C5 with only the file manager there is no engine command" '! strata_cli >/dev/null'
PATH="$T/cli:/usr/bin:/bin"; check_conflicts
q=" $(grep "Other model servers" "$T/asked" | tr -c "0-9" " ")"
chk "C6 the question names the engines, not the file manager" '[[ "$q" == *" $EN "* && "$q" == *" $EV "* && "$q" != *" $FM "* ]]'
kill $EN $EV; wait $EN $EV 2>/dev/null; : > "$T/asked"; check_conflicts
chk "C7 with only the file manager open it is not asked about" '! grep -qw "$FM" "$T/asked"'
chk "C8 nothing was stopped" 'kill -0 $FM'
exit $FAIL
