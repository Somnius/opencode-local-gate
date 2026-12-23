#!/bin/sh
# Headless sandbox displays for local computer use. Nothing opens on the real desktop.
#   sandbox.sh start x11|wayland     start Xvfb :5, or headless sway + a held virtual pointer
#   sandbox.sh stop  x11|wayland|all
#   sandbox.sh status
#   sandbox.sh view  x11|wayland     optional: a floating live view, pinned to workspace $CU_WORKSPACE (3)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
STATE=$HOME/.local/state/cu; mkdir -p "$STATE"
WS=${CU_WORKSPACE:-3}
RUN=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}

start_x11() {
  pgrep -f "^Xvfb :5 " >/dev/null && { echo "x11 sandbox already running (:5)"; return; }
  setsid -f Xvfb :5 -screen 0 1600x1000x24 -nolisten tcp >"$STATE/xvfb.log" 2>&1
  sleep 1; DISPLAY=:5 xdotool getdisplaygeometry >/dev/null && echo "x11 sandbox on :5 (1600x1000)"
}

start_wayland() {
  [ -f "$STATE/wayland" ] && pgrep -f "sway -c $here/sway-sandbox.conf" >/dev/null && { echo "wayland sandbox already running"; return; }
  before=$(ls "$RUN" | grep -E '^wayland-[0-9]+$' || true)
  env -u WAYLAND_DISPLAY -u DISPLAY -u HYPRLAND_INSTANCE_SIGNATURE -u SWAYSOCK \
    WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman \
    setsid -f sway -c "$here/sway-sandbox.conf" >"$STATE/sway.log" 2>&1
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    sleep 0.5
    wl=$(ls "$RUN" | grep -E '^wayland-[0-9]+$' | grep -vxF "$before" | head -n1 || true)
    sock=$(ls -t "$RUN"/sway-ipc.*.sock 2>/dev/null | head -n1 || true)
    [ -n "$wl" ] && [ -n "$sock" ] && break
  done
  [ -n "${wl:-}" ] && [ "$wl" != "${WAYLAND_DISPLAY:-}" ] || { echo "could not find the sandbox socket"; pkill -f "^sway -c $here/sway-sandbox.conf" || true; exit 1; }
  echo "$wl $sock" >"$STATE/wayland"
  WAYLAND_DISPLAY=$wl setsid -f cu-vptr-hold >"$STATE/vptr.log" 2>&1
  echo "wayland sandbox on $wl (1600x1000)"
}

stop() {
  case $1 in
    x11|all) pkill -f "^Xvfb :5 " || true ;;
  esac
  case $1 in
    wayland|all)
      if [ -f "$STATE/wayland" ]; then
        read -r wl sock <"$STATE/wayland"
        SWAYSOCK=$sock swaymsg -q exit 2>/dev/null || true
        rm -f "$STATE/wayland"
      fi
      pkill -f "^sway -c $here/sway-sandbox.conf" || true     # also one whose start timed out
      pkill -x cu-vptr-hold || true ;;
  esac
  pkill -f "imv .*$STATE/view-" 2>/dev/null || true
}

view() {
  img=$STATE/view-$1.png
  hyprctl eval "hl.window_rule({ name = \"cu-view\", match = { class = \"^imv$\", title = \".*view-.*\" }, workspace = \"$WS silent\", float = true, size = \"1200 750\" })" >/dev/null
  python3 "$here/cu.py" --backend "$1" shot "$img" >/dev/null
  hyprctl dispatch "hl.dsp.exec_cmd(\"imv $img\", { workspace = \"$WS silent\", float = true })" >/dev/null
  echo "live view of the $1 sandbox on workspace $WS (refreshes while cu-eval runs)"
}

case ${1:-} in
  start) [ "${2:-}" = wayland ] && start_wayland || start_x11 ;;
  stop) stop "${2:-all}" ;;
  view) view "${2:-x11}" ;;
  status)
    pgrep -f "^Xvfb :5 " >/dev/null && echo "x11: running on :5" || echo "x11: stopped"
    [ -f "$STATE/wayland" ] && pgrep -f "sway -c $here/sway-sandbox.conf" >/dev/null && echo "wayland: running on $(cut -d' ' -f1 "$STATE/wayland")" || echo "wayland: stopped" ;;
  *) sed -n '2,7p' "$0"; exit 1 ;;
esac
