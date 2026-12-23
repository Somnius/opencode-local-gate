#!/bin/sh
# Build the two no-root helpers the sandbox needs, into ~/.local/bin.
#   Xvfb          from the signed Arch package xorg-server-xvfb (extracted, not installed with pacman)
#   cu-vptr-hold  keeps one virtual pointer attached to the headless sway seat (source: vptr-hold.c)
#   cu-vptr-scroll  sends wheel events on Wayland, where sway's seat cursor buttons 4/5 don't scroll (source: vptr-scroll.c)
# Needs: gcc, wayland-scanner, pkg-config, wayland-client headers, gpg, curl, the Arch keyring.
set -eu
here=$(cd "$(dirname "$0")" && pwd); tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mkdir -p "$HOME/.local/bin"
if ! command -v Xvfb >/dev/null; then
  v=$(pacman -Si xorg-server-xvfb | awk '/^Version/{print $3}')
  mirror=$(awk -F' = ' '/^Server/{print $2; exit}' /etc/pacman.d/mirrorlist | sed 's|\$repo|extra|; s|\$arch|x86_64|')
  f=xorg-server-xvfb-$v-x86_64.pkg.tar.zst
  curl -sfL -o "$tmp/$f" "$mirror/$f"; curl -sfL -o "$tmp/$f.sig" "$mirror/$f.sig"
  LC_ALL=C gpg --homedir /etc/pacman.d/gnupg --verify "$tmp/$f.sig" "$tmp/$f" 2>&1 | grep -q "Good signature" || { echo "bad signature"; exit 1; }
  mkdir "$tmp/x"; tar -xf "$tmp/$f" -C "$tmp/x"; install -m755 "$tmp/x/usr/bin/Xvfb" "$HOME/.local/bin/Xvfb"
fi
x=/usr/share/wlr-protocols/unstable/wlr-virtual-pointer-unstable-v1.xml
[ -f "$x" ] || { curl -sfL -o "$tmp/vp.xml" https://gitlab.freedesktop.org/wlroots/wlr-protocols/-/raw/master/unstable/wlr-virtual-pointer-unstable-v1.xml; x=$tmp/vp.xml; }
wayland-scanner client-header "$x" "$tmp/wlr-virtual-pointer-unstable-v1-client-protocol.h"
wayland-scanner private-code "$x" "$tmp/vp.c"
gcc -std=c11 -I"$tmp" "$here/vptr-hold.c" "$tmp/vp.c" $(pkg-config --cflags --libs wayland-client) -o "$HOME/.local/bin/cu-vptr-hold"
gcc -std=gnu11 -I"$tmp" "$here/vptr-scroll.c" "$tmp/vp.c" $(pkg-config --cflags --libs wayland-client) -o "$HOME/.local/bin/cu-vptr-scroll"
echo "ok: Xvfb, cu-vptr-hold and cu-vptr-scroll in ~/.local/bin"
