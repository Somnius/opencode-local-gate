#!/usr/bin/env bash
# Print every line that looks private in the given files or folders, and exit 1 if there is any.
# Used by handoff/make_handoff.sh and release/build.sh. It reads all files as text, but does not open zip/ods content.
# Usage: release/privacy-sweep.sh [--handoff] PATH...   (--handoff: the author's and site names count as private too)
set -euo pipefail
export LC_ALL=C   # bytes, so odd encodings and NUL bytes cannot hide a match
pat='/home/|GPU-[0-9a-f]{8}|BEGIN [A-Z ]*PRIVATE KEY'
# private words: regex lines in private-words.txt (never published), "handoff:" lines only with --handoff
mode=''; if [ "${1:-}" = --handoff ]; then mode=handoff; shift; fi
words="$(dirname "$0")/private-words.txt"
if [ -f "$words" ]; then
  while IFS= read -r w; do case "$w" in ''|'#'*) ;; handoff:*) if [ -n "$mode" ]; then pat+="|${w#handoff:}"; fi ;; *) pat+="|$w" ;; esac; done < "$words"
else [ -z "$mode" ] || { echo "$0: --handoff needs $words" >&2; exit 2; }
fi
[ $# -gt 0 ] || { echo "usage: $0 [--handoff] PATH..." >&2; exit 2; }
for p in "$@"; do [ -e "$p" ] || { echo "$0: no such path: $p" >&2; exit 2; }; done
# keys and tokens
pat+='|TOKEN=|CHAT_ID|API_KEY=|api[_-]?key["'\'']?[[:space:]]*[:=][[:space:]]*["'\'']?[a-z0-9]|(^|[^a-z0-9])sk-[a-z0-9_-]{20}|hf_[a-z0-9]{20}'
pat+='|gh[pousr]_[a-z0-9]{20}|github_pat_[a-z0-9_]{20}|Bearer [a-z0-9._~+/=-]{20}|[0-9]{8,10}:[a-z0-9_-]{35}'
# private IPs: 192.168/16, 10/8, 172.16/12, 100.64/10
o='(25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])'
pat+="|192\.168\.|(^|[^0-9.])(10\.$o|172\.(1[6-9]|2[0-9]|3[01])|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7]))\.$o\.$o([^0-9.]|\.([^0-9]|\$)|\$)"
# harmless text, removed before matching so the rest of its line is still checked: llama.cpp log timestamps
# (they look like IPs) and the placeholder key strata-local
harmless='s/^[0-9]{2}\.[0-9]{2}\.[0-9]{3}\.[0-9]{3} ([IWEDT]) /\1 /; s/(TOKEN=|apiKey": ")strata-local([^A-Za-z0-9_-]|$)/\2/g'
found=0
# your private skills (~/.config/oc/private-skills): say where, never print the name
list="${XDG_CONFIG_HOME:-$HOME/.config}/oc/private-skills"
if [ -e "$list" ]; then
  names="$(sed 's/#.*//; s/^[[:space:]]*//; s/[[:space:]]*$//' "$list")" || { echo "$0: cannot read $list" >&2; exit 2; }
  names="$(grep . <<< "$names" || true)"
  if [ -n "$names" ]; then
    n="$(find "$@" -printf '%P -> %l\n' | { grep -caiFf <(printf '%s\n' "$names") || [ $? = 1 ]; })"   # file, folder and link names
    if [ "$n" != 0 ]; then echo "$n file or folder names hold the name of a private skill"; exit 1; fi
    n="$({ grep -raniFf <(printf '%s\n' "$names") -- "$@" /dev/null || [ $? = 1 ]; } | tr -d '\0' | cut -d: -f1,2)"
    if [ -n "$n" ]; then found=1; while IFS= read -r l; do printf '%s: a private skill is named here\n' "$l"; done <<< "$n"; fi
  fi
fi
while IFS= read -r -d '' f; do
  hits="$(sed -E "$harmless" "$f" | { grep -anEi "$pat" || [ $? = 1 ]; } | tr -d '\0')"   # 1 = no match; an error stops the script
  if [ -n "$hits" ]; then found=1; while IFS= read -r l; do printf '%s:%s\n' "$f" "$l"; done <<< "$hits"; fi
done < <(find "$@" -type f -print0)
exit $found
