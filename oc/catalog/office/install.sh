#!/usr/bin/env bash
# install.sh TARGET: a Python environment with the pinned packages for the office skill (checked against their checksums).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); target=${1:?usage: install.sh TARGET}
[ ! -e "$target" ] || { echo "$target already exists" >&2; exit 1; }
trap 'rc=$?; [ $rc = 0 ] || rm -rf "$target"' EXIT
/usr/bin/python3 -m venv "$target"
nice -n 10 "$target/bin/pip" install --quiet --disable-pip-version-check --only-binary :all: --require-hashes -r "$here/requirements.txt"
"$target/bin/python" -c 'import docx, openpyxl, pypdf, pdfplumber, reportlab'
touch "$target/.ready-1"   # last, so a cut-off install does not look ready. Count up here and in catalog.json when requirements.txt changes
