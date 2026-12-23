#!/usr/bin/env bash
# Build the self-extracting installer: release/build.sh VERSION SRC_DIR  -> dist/opencode-local-gate-VERSION.run
set -euo pipefail
v="${1:?version}"; src="${2:?source dir with oc/ docs/ examples/ README.md}"
here="$(cd "$(dirname "$0")" && pwd)"; out="${OUT:-$here/../dist}"; mkdir -p "$out"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
mkdir "$t/opencode-local-gate"
# only git-tracked files, as committed: a stray log or env file in the source folder is not shipped
parts=(oc cu docs examples README.md LICENSE)
git -C "$src" ls-files --error-unmatch -- "${parts[@]}" >/dev/null || { echo "BUILD STOPPED: a part is not tracked in $src" >&2; exit 1; }
git -C "$src" diff --stat --exit-code HEAD -- "${parts[@]}" >&2 || { echo "BUILD STOPPED: uncommitted changes above in $src; commit them first" >&2; exit 1; }
git -C "$src" ls-files -z -- "${parts[@]}" | tar -C "$src" --null -T - -cf - | tar -x -C "$t/opencode-local-gate"
"$here/privacy-sweep.sh" "$t" "$here/installer-head.sh" || { echo "SWEEP FAILED: private-looking data above; nothing built" >&2; exit 1; }
f="$out/opencode-local-gate-$v.run"
sed "s/@VERSION@/$v/" "$here/installer-head.sh" > "$f"
tar -C "$t" --owner=0 --group=0 -czf - opencode-local-gate | base64 -w 76 >> "$f"
chmod 755 "$f"; (cd "$out" && sha256sum "$(basename "$f")" > "$(basename "$f").sha256")
echo "$f ($(stat -c %s "$f") bytes)"
