#!/usr/bin/env bash
# Build the self-extracting installer: release/build.sh VERSION SRC_DIR  -> dist/opencode-local-gate-VERSION.run
set -euo pipefail
v="${1:?version}"; src="${2:?source dir with oc/ docs/ examples/ README.md}"
here="$(cd "$(dirname "$0")" && pwd)"; out="${OUT:-$here/../dist}"; mkdir -p "$out"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
mkdir "$t/opencode-local-gate"
cp -r "$src/oc" "$src/cu" "$src/docs" "$src/examples" "$src/README.md" "$src/LICENSE" "$t/opencode-local-gate/"
find "$t" -name __pycache__ -prune -exec rm -rf {} +
f="$out/opencode-local-gate-$v.run"
sed "s/@VERSION@/$v/" "$here/installer-head.sh" > "$f"
tar -C "$t" --owner=0 --group=0 -czf - opencode-local-gate | base64 -w 76 >> "$f"
chmod 755 "$f"; (cd "$out" && sha256sum "$(basename "$f")" > "$(basename "$f").sha256")
echo "$f ($(stat -c %s "$f") bytes)"
