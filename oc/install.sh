#!/usr/bin/env bash
# Install oc: llama-swap config, oc-gate, systemd user units, oc and oc-gui. Run from this folder.
# Needs: llama-swap in ~/.local/bin, Strata installed with a run config, python3, curl, flock, systemd --user.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p ~/.local/bin ~/.local/lib/oc ~/.config/llama-swap ~/.config/systemd/user ~/.local/state/oc
install -m 755 "$here/oc" "$here/oc-gui" ~/.local/bin/
install -m 644 "$here/oc-gate.py" ~/.local/lib/oc/oc-gate.py
install -m 755 "$here/strata-serve" ~/.local/lib/oc/strata-serve
install -m 755 "$here/oc-ask.py" ~/.local/lib/oc/oc-ask.py
install -m 755 "$here/oc-image.py" ~/.local/lib/oc/oc-image.py
install -m 755 "$here/oc-video.py" "$here/oc-video-serve.py" "$here/oc-setup.py" ~/.local/lib/oc/
install -m 644 "$here/llama-swap.yaml" ~/.local/lib/oc/llama-swap.yaml   # oc setup copies entries from it
install -m 755 "$here/oc-pick.py" ~/.local/lib/oc/oc-pick.py
install -m 755 "$here/oc-guard" ~/.local/lib/oc/oc-guard   # oc guard on: GPU temperature guard (off by default)
install -m 755 "$here/tty/oc-tty" ~/.local/lib/oc/oc-tty   # oc tty; its root part: tty/install-root.sh (once)
mkdir -p ~/.config/oc/profiles && install -m 644 "$here"/profiles/*.json ~/.config/oc/profiles/
# role prompts for oc --pick; existing ones are kept, so your edits survive a reinstall
mkdir -p ~/.config/oc/prompts && for f in "$here"/profiles/prompts/*.md; do [ -e ~/.config/oc/prompts/"$(basename "$f")" ] || install -m 644 "$f" ~/.config/oc/prompts/; done
printf '#!/bin/sh\nexec oc ask "$@"\n' > ~/.local/bin/strata-ask && chmod 755 ~/.local/bin/strata-ask
# the llama-swap config is yours once installed: a reinstall writes the shipped one next to it, never over it
if [ -f ~/.config/llama-swap/config.yaml ]; then install -m 644 "$here/llama-swap.yaml" ~/.config/llama-swap/config.yaml.shipped
  echo "kept your ~/.config/llama-swap/config.yaml (the shipped one is config.yaml.shipped)"
else install -m 644 "$here/llama-swap.yaml" ~/.config/llama-swap/config.yaml; fi
# units are replaced; one that differs (your edits, or an older version) is saved next to it first
for u in llama-swap.service oc-gate.service oc-guard.service; do d=~/.config/systemd/user/$u
  if [ -f "$d" ] && ! cmp -s "$here/systemd/$u" "$d"; then b="$d.bak-$(date +%F-%H%M%S)"; cp "$d" "$b"; echo "replaced $u, the old one is $b"; fi
done
install -m 644 "$here/systemd/llama-swap.service" "$here/systemd/oc-gate.service" "$here/systemd/oc-guard.service" ~/.config/systemd/user/
mkdir -p ~/.local/share/applications && install -m 644 "$here/oc-gui.desktop" ~/.local/share/applications/
systemctl --user daemon-reload
systemctl --user try-restart oc-gate.service llama-swap.service   # running ones pick up the new files
systemctl --user enable oc-gate.service llama-swap.service   # up at login; they hold no model (about 60 MB together)
[ -f ~/.config/llama-swap/strata-qwen4.json ] || echo "NOTE: copy your Strata run config to ~/.config/llama-swap/strata-qwen4.json (see README)"
echo "installed. Start with: oc"

# Omarchy only: a bar widget (Quickshell) for oc. Put it on the bar with: omarchy bar put local.oc --section right
if [ "${OC_NO_WIDGET:-}" != 1 ] && command -v omarchy >/dev/null && [ -d ~/.config/omarchy ]; then
  mkdir -p ~/.config/omarchy/plugins && rm -rf ~/.config/omarchy/plugins/local.oc
  cp -r "$here/omarchy-plugin/local.oc" ~/.config/omarchy/plugins/
fi
