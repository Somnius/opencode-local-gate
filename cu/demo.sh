#!/bin/bash
# Holo-3.1-9B driving GUI apps in the headless Xvfb sandbox, filmed with ffmpeg.
set -u
CU="${CU_DIR:-$(cd "$(dirname "$0")" && pwd)}"; D="${CU_DEMO_DIR:-$HOME/.local/state/cu/demo}"; mkdir -p "$D"; P=/usr/bin/python3
rm -f "$D/r1.json" "$D/r3.json" "$D/r4.json"
export DISPLAY=:5 GDK_BACKEND=x11 CU_BACKEND=x11 CU_MODEL=holo31
cap(){ echo "$1" > $D/cap.tmp; mv $D/cap.tmp $D/cap.txt; echo "== $1"; }
cu(){ $P $CU/cu.py "$@"; }
$CU/sandbox.sh start x11; sleep 2
xsetroot -solid '#1e1e2e' 2>/dev/null
cap "Warming up holo31 (local, 4080)..."; cu locate "the centre of the screen" >/dev/null
taskset -c 24-27 ffmpeg -loglevel error -y -f x11grab -framerate 15 -video_size 1600x1000 -i :5 \
  -vf "drawtext=textfile=$D/cap.txt:reload=1:fontcolor=white:fontsize=30:box=1:boxcolor=black@0.7:boxborderw=12:x=(w-tw)/2:y=h-th-30" \
  -c:v libx264 -preset veryfast -crf 26 -pix_fmt yuv420p $D/raw.mp4 & FF=$!
sleep 2
cap "Task 1: tick Tea and Milk, then Submit"
$P $CU/testapp.py checkbox $D/r1.json '{"labels":["Coffee","Tea","Sugar","Milk"]}' & A=$!; sleep 3
cu click "the checkbox labelled Tea"; sleep 1; cu click "the checkbox labelled Milk"; sleep 1; cu click "the Submit button"; sleep 2
cap "Result: $(cat $D/r1.json 2>/dev/null)"; sleep 3; kill $A 2>/dev/null
cap "Task 2: a modal dialog asks to save, choose Save"
zenity --question --timeout 60 --title "Unsaved changes" --text "Save changes to report.txt before closing?" --ok-label Save --cancel-label "Don't Save" --width 420 & Z=$!; sleep 3
cu click "the Save button in the dialog"; wait $Z; R=$?; sleep 1
cap "Result: dialog answered $(case $R in 0) echo Save;; 5) echo "nothing (timed out)";; *) echo "Don't Save";; esac)"; sleep 3
cap "Task 3: type a name into the field and Submit"
$P $CU/testapp.py type $D/r3.json '{}' & A=$!; sleep 3
cu click "the text input field under Name"; sleep 0.5; cu type "Holo was here"; sleep 1; cu click "the Submit button"; sleep 2
cap "Result: $(cat $D/r3.json 2>/dev/null)"; sleep 3; kill $A 2>/dev/null
cap "Task 4: press the Share button"
$P $CU/testapp.py button $D/r4.json '{"labels":["Open","Delete","Share","Rename","Print","Archive"]}' & sleep 3
cu click "the button labelled Share"; sleep 2
cap "Result: $(cat $D/r4.json 2>/dev/null)   -  all local, nothing on the real desktop"; sleep 4
kill -INT $FF; wait $FF
$CU/sandbox.sh stop x11
echo DEMODONE
