#!/usr/bin/env bash
# oc-local-opencode installer (self-extracting). Run: bash oc-local-opencode-VERSION.run [--help]
# It checks the system, shows what it found and what it can do, and only does what you pick.
set -uo pipefail
OLG_VERSION="@VERSION@"   # not VERSION: /etc/os-release sets that
LLAMA_SWAP_TAG="v284"; LLAMA_SWAP_VER="284"
LOG="${XDG_STATE_HOME:-$HOME/.local/state}/oc/installer.log"
BOLD=$'\e[1m'; DIM=$'\e[2m'; RED=$'\e[31m'; GRN=$'\e[32m'; YEL=$'\e[33m'; RST=$'\e[0m'
[ -t 1 ] || { BOLD=; DIM=; RED=; GRN=; YEL=; RST=; }

usage() { cat <<EOF
oc-local-opencode $OLG_VERSION installer

  bash $0            interactive: check the system, pick what to install, confirm
  bash $0 --check    only show what was found, change nothing
  bash $0 --yes      install the recommended set without questions
  bash $0 --extract DIR   unpack the files to DIR and stop
  bash $0 --list     list the files inside
EOF
}

payload() { sed '1,/^__PAYLOAD_BELOW__$/d' "$0" | base64 -d; }
say() { printf '%s\n' "$*"; printf '%s %s\n' "$(date -Is)" "$*" >> "$LOG" 2>/dev/null || true; }
ok() { printf '  %s✓%s %s\n' "$GRN" "$RST" "$*"; }
no() { printf '  %s✗%s %s\n' "$RED" "$RST" "$*"; }
note() { printf '  %s-%s %s\n' "$YEL" "$RST" "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }

case "${1:-}" in
  -h|--help) usage; exit 0 ;;
  --list) payload | tar -tz; exit ;;
  --extract) [ -n "${2:-}" ] || { usage; exit 2; }; mkdir -p "$2" && payload | tar -xz -C "$2" && echo "extracted to $2"; exit ;;
esac
[ "$(id -u)" = 0 ] && { echo "Run this as your normal user, not root. It asks for sudo only to install packages."; exit 1; }
mkdir -p "$(dirname "$LOG")"

# ---- 1. what is this system -------------------------------------------------------------------------------
. /etc/os-release 2>/dev/null || true
OS_ID="${ID:-unknown}"; OS_LIKE="${ID_LIKE:-}"; OS_NAME="${PRETTY_NAME:-unknown}"
IS_ARCH=0; case " $OS_ID $OS_LIKE " in *" arch "*) IS_ARCH=1 ;; esac
IS_OMARCHY=0; { have omarchy && [ -d "$HOME/.config/omarchy" ]; } && IS_OMARCHY=1
ARCH="$(uname -m)"
GPU="none found"; VRAM=""
if have nvidia-smi; then GPU="$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1)"
  VRAM="$(nvidia-smi --query-gpu=memory.total --format=csv,noheader 2>/dev/null | head -1)"; fi
RAM_GB="$(awk '/MemTotal/ {printf "%d", $2/1048576}' /proc/meminfo)"

echo
echo "${BOLD}oc-local-opencode $OLG_VERSION${RST}"
echo
echo "${BOLD}System${RST}"
note "OS: $OS_NAME ($ARCH)$([ $IS_OMARCHY = 1 ] && [[ "$OS_NAME" != *Omarchy* ]] && echo ', Omarchy')"
note "GPU: $GPU${VRAM:+, $VRAM}"
note "RAM: ${RAM_GB} GB"
[ "$ARCH" = x86_64 ] || { no "only x86_64 is supported for now"; exit 1; }
[ "$RAM_GB" -lt 48 ] && note "${YEL}Strata with Qwen4-35B-A3B uses about 52 GB of RAM; smaller models still work through llama.cpp${RST}"

# up to 0.2.9 this project was called opencode-local-gate
OLD="$HOME/.local/share/opencode-local-gate"; NEW="$HOME/.local/share/oc-local-opencode"; MOVE_OLD=0
if [ -d "$OLD" ] && [ ! -L "$OLD" ]; then
  if [ -e "$NEW" ]; then note "both $OLD (old name) and $NEW exist; the old one is not used any more, delete it when you like"
  else MOVE_OLD=1; note "found $OLD from before the rename; an install moves it to $NEW"; fi
fi

echo
echo "${BOLD}Tools${RST}"
MISSING_PKGS=()
chk() { # name, command, arch package
  if have "$2"; then ok "$1"; else no "$1 (missing)"; [ -n "$3" ] && MISSING_PKGS+=("$3"); fi; }
chk "python 3" python3 python
chk "curl" curl curl
chk "flock" flock util-linux
chk "gum (menus, oc --pick)" gum gum
chk "opencode" opencode opencode
if have systemctl && systemctl --user show-environment >/dev/null 2>&1; then ok "systemd user session"; else no "systemd user session (required)"; fi
HAVE_SWAP=0; [ -x "$HOME/.local/bin/llama-swap" ] && HAVE_SWAP=1   # the path the systemd unit runs, not just any on PATH
[ $HAVE_SWAP = 1 ] && ok "llama-swap" || no "llama-swap (missing)"
HAVE_STRATA=0   # a file manager is also called strata: the engine's command is a script, the file manager a binary
while read -r p; do [ "$(head -c 2 "$p" 2>/dev/null | tr -d '\0')" = '#!' ] && HAVE_STRATA=1; done < <(type -aP strata; echo "$HOME/.local/bin/strata")
[ $HAVE_STRATA = 1 ] && ok "Strata" || note "Strata not installed (optional: the fast engine; llama.cpp works too)"
have llama-server && ok "llama-server (llama.cpp)" || note "llama-server not on PATH (optional)"
[ -f "$HOME/.local/bin/oc" ] && note "oc is already installed: this will update it (your role prompts are kept)"

[ "${1:-}" = --check ] && exit 0

# ---- 2. what to do ----------------------------------------------------------------------------------------
declare -A DESC
STEPS=()
if [ ${#MISSING_PKGS[@]} -gt 0 ]; then
  if [ $IS_ARCH = 1 ]; then STEPS+=(pkgs); DESC[pkgs]="Install packages with pacman: ${MISSING_PKGS[*]} (asks for sudo)"
  else STEPS+=(pkghint); DESC[pkghint]="Show which packages to install for ${MISSING_PKGS[*]} (this system: no automatic install yet)"; fi
fi
[ $HAVE_SWAP = 0 ] && { STEPS+=(swap); DESC[swap]="Install llama-swap $LLAMA_SWAP_TAG to ~/.local/bin (GitHub release, checksum verified)"; }
[ $HAVE_STRATA = 0 ] && { STEPS+=(strata); DESC[strata]="Install Strata with its official signed installer (models are downloaded later)"; }
STEPS+=(core); DESC[core]="Install oc (gate · llama-swap config · systemd user units · strata-ask · profiles · role prompts)"
STEPS+=(cu); DESC[cu]="Computer use sandbox (cu/): headless X11/Wayland, builds Xvfb + cu-vptr-hold without root, adds the local-computer-use skill"
if [ $IS_OMARCHY = 1 ]; then
  STEPS+=(tty); DESC[tty]="oc tty: run oc on a text console with the desktop logged out (installs 2 root-owned scripts; asks for sudo)"
  STEPS+=(widget); DESC[widget]="Omarchy bar widget (local.oc)"
  grep -q '"local.oc"' "$HOME/.config/omarchy/shell.json" 2>/dev/null || { STEPS+=(bar); DESC[bar]="Put the widget on the bar (right side)"; }
fi

DEFAULT=(); for s in "${STEPS[@]}"; do case "$s" in strata|tty|cu) ;; *) DEFAULT+=("$s") ;; esac; done
echo
if [ "${1:-}" = --yes ]; then CHOSEN=("${DEFAULT[@]}")
else
  echo "${BOLD}What should I do?${RST}"
  if have gum; then
    labels=(); sel=(); for s in "${STEPS[@]}"; do DESC[$s]="${DESC[$s]//,/ }"; labels+=("${DESC[$s]}"); done
    for s in "${DEFAULT[@]}"; do sel+=("${DESC[$s]//,/ }"); done   # gum splits --selected on commas
    IFS=$'\n' picked=($(gum choose --no-limit --height 12 --header "space toggles, enter confirms" \
      --selected "$(IFS=,; echo "${sel[*]}")" "${labels[@]}")) || { echo "cancelled"; exit 1; }
    CHOSEN=(); for s in "${STEPS[@]}"; do for p in "${picked[@]}"; do [ "$p" = "${DESC[$s]}" ] && CHOSEN+=("$s"); done; done
  else
    CHOSEN=(); i=1
    for s in "${STEPS[@]}"; do
      d=n; for x in "${DEFAULT[@]}"; do [ "$x" = "$s" ] && d=y; done
      read -r -p "  $i) ${DESC[$s]}? [$( [ $d = y ] && echo Y/n || echo y/N )] " a; a="${a:-$d}"
      case "$a" in [Yy]*) CHOSEN+=("$s") ;; esac; i=$((i+1))
    done
  fi
fi
[ ${#CHOSEN[@]} -eq 0 ] && { echo "nothing chosen, nothing changed"; exit 0; }

echo; echo "${BOLD}Plan${RST}"; for s in "${CHOSEN[@]}"; do note "${DESC[$s]}"; done
[ $MOVE_OLD = 1 ] && note "Move $OLD to $NEW (new project name; a link stays at the old path)"
if [ "${1:-}" != --yes ]; then
  if have gum; then gum confirm "Go ahead?" || { echo "cancelled, nothing changed"; exit 1; }
  else read -r -p "Go ahead? [y/N] " a; case "$a" in [Yy]*) ;; *) echo "cancelled, nothing changed"; exit 1 ;; esac; fi
fi

# ---- 3. do it ---------------------------------------------------------------------------------------------
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
payload | tar -xz -C "$WORK" || { no "could not unpack the payload"; exit 1; }
SRC="$WORK/oc-local-opencode"
fail() { no "$*"; echo "log: $LOG"; exit 1; }

# the old project folder: bring it along (a link stays at the old path) and point the computer-use skill at the new one
if [ $MOVE_OLD = 1 ]; then
  if mv "$OLD" "$NEW" && ln -s "$NEW" "$OLD"; then say "  moved $OLD to $NEW"; else note "could not move $OLD; it stays where it is"; fi
fi
k="$HOME/.config/opencode/skills/local-computer-use/SKILL.md"
if [ -f "$k" ] && [ -d "$NEW/cu" ]; then sed -i 's|/share/opencode-local-gate/|/share/oc-local-opencode/|g' "$k"; fi

for s in "${CHOSEN[@]}"; do
  echo; say "${BOLD}== ${DESC[$s]}${RST}"
  case "$s" in
    pkgs) nc=(); [ "${1:-}" = --yes ] && nc=(--noconfirm)
          sudo pacman -S --needed "${nc[@]}" "${MISSING_PKGS[@]}" || fail "pacman failed" ;;
    pkghint) note "install these with your package manager: ${MISSING_PKGS[*]}"
             note "opencode: see https://opencode.ai/docs  gum: https://github.com/charmbracelet/gum" ;;
    swap)
      t="llama-swap_${LLAMA_SWAP_VER}_linux_amd64.tar.gz"; u="https://github.com/mostlygeek/llama-swap/releases/download/$LLAMA_SWAP_TAG"
      curl -fsSL -o "$WORK/$t" "$u/$t" && curl -fsSL -o "$WORK/sums" "$u/llama-swap_${LLAMA_SWAP_VER}_checksums.txt" || fail "download failed"
      (cd "$WORK" && grep " $t\$" sums | sha256sum -c -) || fail "checksum mismatch"
      mkdir -p "$WORK/ls" "$HOME/.local/bin" && tar -xzf "$WORK/$t" -C "$WORK/ls" && install -m 755 "$WORK/ls/llama-swap" "$HOME/.local/bin/llama-swap" || fail "install failed"
      ok "llama-swap $("$HOME/.local/bin/llama-swap" --version 2>/dev/null | head -1)" ;;
    strata)
      curl -fsSL -o "$WORK/strata-install.sh" https://github.com/Niko1221/Strata/releases/latest/download/install.sh || fail "download failed"
      note "running Strata's installer (it verifies its own signature)"
      sh "$WORK/strata-install.sh" || fail "Strata installer failed"
      note "then get the default model: step 2 of the README" ;;
    core) OC_NO_WIDGET=1 bash "$SRC/oc/install.sh" || fail "oc install failed"
          # 0.2.1 moved the gate 8090 -> 6262 and llama-swap 8091 -> 6263: fix opencode configs from older installs
          for f in "$HOME/.config/opencode/opencode.json" "$HOME/.config/opencode/opencode.jsonc"; do
            [ -f "$f" ] && grep -qE '127\.0\.0\.1:809[01]' "$f" && cp "$f" "$f.bak-ports" \
              && sed -i -E 's/127\.0\.0\.1:8090/127.0.0.1:6262/g; s/127\.0\.0\.1:8091/127.0.0.1:6263/g' "$f" \
              && ok "moved $f to the new ports (backup: $f.bak-ports)"
          done
          D="$HOME/.local/share/oc-local-opencode"; mkdir -p "$D" && rm -rf "$D/examples" "$D/docs" "$D/README.md" && cp -r "$SRC/examples" "$SRC/docs" "$SRC/README.md" "$D/" \
            && ok "examples and docs in $D" ;;
    cu) D="$HOME/.local/share/oc-local-opencode"; mkdir -p "$D" && rm -rf "$D/cu" && cp -r "$SRC/cu" "$D/" || fail "cu copy failed"
        miss=(); for c in xdotool sway grim wtype import gcc wayland-scanner pkg-config curl gpg; do command -v "$c" >/dev/null || miss+=("$c"); done
        [ ${#miss[@]} -gt 0 ] && note "cu needs these too: ${miss[*]} (on Arch: xdotool sway grim wtype imagemagick gcc wayland)"
        opt=(); for c in chromium soffice dbus-run-session; do command -v "$c" >/dev/null || opt+=("$c"); done
        [ ${#opt[@]} -gt 0 ] && note "the real-app eval (cu_hard_eval.py) also needs: ${opt[*]} (on Arch: chromium libreoffice-fresh dbus)"
        bash "$D/cu/build-tools.sh" && ok "Xvfb, cu-vptr-hold and cu-vptr-scroll in ~/.local/bin" || note "cu/build-tools.sh failed: see its output; the X11 sandbox needs Xvfb, the Wayland one cu-vptr-hold and cu-vptr-scroll"
        k="$HOME/.config/opencode/skills/local-computer-use"; mkdir -p "$k" && sed "s|\"\$CU_DIR\"|$D/cu|g; s|\$CU_DIR|$D/cu|g" "$D/cu/SKILL.md" > "$k/SKILL.md" \
          && ok "cu in $D/cu, skill in $k" ;;
    tty) command -v kmscon >/dev/null || note "kmscon is not installed: oc tty will use the plain console (sudo pacman -S kmscon for proper fonts)"
         sudo /usr/bin/install -D -o root -g root -m 755 -t /usr/local/libexec "$SRC/oc/tty/oc-tty-root" "$SRC/oc/tty/oc-tty-session" \
           && ok "oc tty ready: run it from a terminal on the desktop" || fail "could not install the oc tty root scripts" ;;
    widget) mkdir -p "$HOME/.config/omarchy/plugins" && rm -rf "$HOME/.config/omarchy/plugins/local.oc" \
              && cp -r "$SRC/oc/omarchy-plugin/local.oc" "$HOME/.config/omarchy/plugins/" && ok "widget installed" || fail "widget copy failed" ;;
    bar) omarchy bar put local.oc --section right && ok "on the bar" || note "could not put it on the bar; run: omarchy bar put local.oc --section right" ;;
  esac
done

echo
echo "${BOLD}Done.${RST}"
note "edit ~/.config/llama-swap/config.yaml so the model entries point at your files"
note "add the provider from ~/.local/share/oc-local-opencode/examples/opencode.provider-example.json to your opencode config"
note "pictures and clips are optional: oc setup image, oc setup video (guide: ~/.local/share/oc-local-opencode/docs/GUIDE.md)"
note "then run: oc   (oc --pick asks what kind of session it is; /oc in the chat switches tools)"
note "tools for Office files, reverse engineering and more: oc tools"
note "log: $LOG"
exit 0
__PAYLOAD_BELOW__
