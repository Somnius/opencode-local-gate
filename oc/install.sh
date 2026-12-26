#!/usr/bin/env bash
# Install oc: llama-swap config, oc-gate, systemd user units, oc and oc-gui. Run from this folder.
# Needs: llama-swap in ~/.local/bin, Strata installed with a run config, python3, curl, flock, systemd --user.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p ~/.local/bin ~/.local/lib/oc ~/.config/llama-swap ~/.config/systemd/user ~/.local/state/oc
# the services restart at the end, which would cut off an open chat
flock -xn ~/.local/state/oc/sessions.lock true || { echo "an oc window is open: close it, then run this again" >&2; exit 1; }
install -m 755 "$here/oc" "$here/oc-gui" ~/.local/bin/
install -m 644 "$here/oc-gate.py" ~/.local/lib/oc/oc-gate.py
install -m 755 "$here/strata-serve" ~/.local/lib/oc/strata-serve
install -m 755 "$here/oc-ask.py" ~/.local/lib/oc/oc-ask.py
install -m 755 "$here/oc-image.py" ~/.local/lib/oc/oc-image.py
install -m 755 "$here/oc-video.py" "$here/oc-video-serve.py" "$here/oc-setup.py" ~/.local/lib/oc/
install -m 644 "$here/llama-swap.yaml" ~/.local/lib/oc/llama-swap.yaml   # oc setup copies entries from it
install -m 755 "$here/oc-pick.py" "$here/oc-tools.py" "$here/oc-classify.py" ~/.local/lib/oc/
install -m 644 "$here/oc_match.py" "$here/oc_session.py" "$here/skill-aliases.json" ~/.local/lib/oc/   # own aliases: ~/.config/oc/skill-aliases.json
install -m 755 "$here/oc-guard" ~/.local/lib/oc/oc-guard   # oc guard on: GPU temperature guard (off by default)
install -m 755 "$here/tty/oc-tty" ~/.local/lib/oc/oc-tty   # oc tty; its root part: tty/install-root.sh (once)
# the /oc menu in opencode's window, and the tools it offers
mkdir -p ~/.config/opencode/plugins/oc-menu && install -m 644 "$here/opencode-plugin/oc-menu/tui.js" ~/.config/opencode/plugins/oc-menu/
rm -rf ~/.local/lib/oc/catalog && cp -r "$here/catalog" ~/.local/lib/oc/
# profiles are yours once installed: one you changed stays; NAME.json.shipped is what was shipped last, to tell the two apart
mkdir -p ~/.config/oc/profiles && for f in "$here"/profiles/*.json; do d=~/.config/oc/profiles/"$(basename "$f")"
  if [ -e "$d" ] && ! cmp -s "$f" "$d" && ! cmp -s "$d" "$d.shipped"; then echo "kept your $d (the shipped one is $d.shipped)"
  else install -m 644 "$f" "$d"; fi; install -m 644 "$f" "$d.shipped"; done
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
