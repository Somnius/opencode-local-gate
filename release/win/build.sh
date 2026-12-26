#!/usr/bin/env bash
# Build the Windows setup: release/win/build.sh VERSION [stage]  -> dist/oc-local-opencode-VERSION-x64-setup.exe + .sha256
# The files are put together here; makensis runs in the Windows VM (ssh winvm, NSIS from winget), which must be up.
# "stage" stops after putting the files together, without the VM.
set -euo pipefail
v="${1:?version, for example 0.4.0-beta.1}"; num="${v%%-*}"
[[ $v =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9.]+)?$ ]] || { echo "bad version: $v" >&2; exit 2; }
here="$(cd "$(dirname "$0")" && pwd)"; repo="$(cd "$here/../.." && pwd)"; dl="${DL:-${XDG_CACHE_HOME:-$HOME/.cache}/oc-win-build}"
share="${WINVM_SHARE:-/var/lib/omarchy/windows/mounts/users/1000/shared}"; name="oc-local-opencode-$v-x64-setup.exe"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT; st="$work/stage"; mkdir -p "$st"/{bin,py,app,llama-swap,licenses} "$dl"

[ -z "$(git -C "$repo" status --porcelain -- oc/win oc/oc-gate.py oc/oc-ask.py release/win LICENSE)" ] || [ "${2:-}" = stage ] || { echo "BUILD STOPPED: commit the changes in oc/ and release/win first" >&2; exit 1; }
while read -r f sum url || [ -n "$f" ]; do
  case "$f" in ''|'#'*) continue ;; esac
  echo "$sum  $dl/$f" | sha256sum -c --status 2>/dev/null || curl -fsSL -o "$dl/$f" "$url"
  echo "$sum  $dl/$f" | sha256sum -c --quiet || { echo "BUILD STOPPED: wrong checksum of $f" >&2; exit 1; }
done < "$here/pins.txt"

unzip -q "$dl/python.zip" -d "$st/py"
unzip -q "$dl/llama-swap.zip" llama-swap.exe LICENSE.md -d "$st/llama-swap"
unzip -q "$dl/distlib.whl" 'distlib/t64.exe' '*/licenses/LICENSE.txt' -d "$work/distlib"
cp "$repo"/oc/win/{oc.py,winsys.py,winsetup.py} "$repo"/oc/{oc-gate.py,oc-ask.py} "$st/app/"
echo "$v" > "$st/app/version.txt"
sed 's/$/\r/' "$repo/oc/win/README.txt" > "$st/README.txt"
sed 's/$/\r/' "$repo/LICENSE" > "$st/LICENSE.txt"
cp "$here/oc.ico" "$st/"
cp "$st/py/LICENSE.txt" "$st/licenses/Python.txt"; mv "$st/llama-swap/LICENSE.md" "$st/licenses/llama-swap.txt"
cp "$work"/distlib/*/licenses/LICENSE.txt "$st/licenses/distlib (starter in oc.exe).txt"
python3 -I - "$work/distlib/distlib/t64.exe" "$repo/oc/win/starter.py" "$st/bin/oc.exe" <<'PY'
import io, sys, zipfile
stub, main, out = sys.argv[1:]
z = io.BytesIO()
with zipfile.ZipFile(z, "w") as f:
    f.writestr(zipfile.ZipInfo("__main__.py"), open(main, "rb").read())
open(out, "wb").write(open(stub, "rb").read() + b"#!<launcher_dir>\\..\\py\\python.exe -I\r\n" + z.getvalue())
PY
"$repo/release/privacy-sweep.sh" "$st/app" "$st/README.txt" "$st/LICENSE.txt" "$here/installer.nsi" || { echo "SWEEP FAILED: private-looking data above; nothing built" >&2; exit 1; }
if [ "${2:-}" = stage ]; then out="${OUT:?OUT=folder for the files}"; mkdir -p "$out"; cp -r "$st/." "$out/"; echo "$out"; exit; fi

# a new name every time: Windows cannot read a shared folder that was deleted and made again under the same name
b="$(mktemp -d "$share/oc-build-XXXXXX")"; n="${b##*/}"; trap 'rm -rf "$work" "$b"' EXIT; chmod 755 "$b"; cp -r "$st" "$b/stage"; cp "$here"/{installer.nsi,oc.ico,side.bmp} "$b/"
cat > "$b/make.ps1" <<PS
\$ErrorActionPreference='Stop'; \$w="\$env:TEMP\\oc-build"; if(Test-Path \$w){Remove-Item -Recurse -Force \$w}
Copy-Item -Recurse '\\\\host.lan\\Data\\$n' \$w; Set-Location \$w
& 'C:\\Program Files (x86)\\NSIS\\makensis.exe' /V2 /WX /DVERSION=$v /DVERSION_NUM=$num "/DSTAGE=\$w\\stage" "/DOUT=\$w\\$name" installer.nsi
if(\$LASTEXITCODE -ne 0){ exit \$LASTEXITCODE }
Copy-Item "\$w\\$name" '\\\\host.lan\\Data\\$n\\'; Set-Location \$env:TEMP; Remove-Item -Recurse -Force \$w
PS
timeout 300 ssh -o BatchMode=yes -o ConnectTimeout=5 winvm 'powershell -NoProfile -ExecutionPolicy Bypass -File \\host.lan\Data\'"$n"'\make.ps1' </dev/null
mkdir -p "$repo/dist"; cp "$b/$name" "$repo/dist/"; (cd "$repo/dist" && sha256sum "$name" > "$name.sha256" && cat "$name.sha256" && stat -c '%s bytes' "$name")
