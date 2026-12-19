#!/usr/bin/env bash
# Install the root parts of oc tty (asks for your password once): two scripts, root-owned, in /usr/local/libexec.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
pkexec /usr/bin/install -D -o root -g root -m 755 -t /usr/local/libexec "$here/oc-tty-root" "$here/oc-tty-session"
for f in oc-tty-root oc-tty-session; do
  [ "$(stat -c '%u %a' "/usr/local/libexec/$f")" = "0 755" ] || { echo "install check failed for $f" >&2; exit 1; }
done
echo "installed /usr/local/libexec/oc-tty-root and oc-tty-session (root-owned)"
