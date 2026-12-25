#!/usr/bin/env python3
"""Rebuild the README charts (stdlib only): python3 docs/img/make_charts.py"""
from pathlib import Path

OUT = Path(__file__).parent
BAR, HI, TXT, GRID = "#7c8aa0", "#e07a2f", "#8b949e", "#8b949e"


def hbar(name, title, unit, rows, note, total=None):
    w, left, right, top, rowh = 800, 300, 90, 56, 34
    h = top + rowh * len(rows) + 46
    m = max(v for _, v, _ in rows)
    step = next(s for s in (1, 2, 2.5, 5, 10, 20, 25, 50, 75, 100, 200, 250, 500, 1000, 2000, 2500, 5000) if s * 4 >= m)
    vmax = total or step * 4   # "of 48" charts end at 48
    ticks = 2 if vmax % 4 else 4
    span = w - left - right
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
         f'font-family="ui-sans-serif,-apple-system,Segoe UI,Helvetica,Arial,sans-serif">',
         f'<text x="16" y="28" font-size="17" font-weight="600" fill="{TXT}">{title}</text>']
    for i in range(ticks + 1):
        x = left + span * i / ticks
        o.append(f'<line x1="{x:.1f}" y1="{top - 8}" x2="{x:.1f}" y2="{top + rowh * len(rows)}" stroke="{GRID}" stroke-opacity="0.25"/>')
        o.append(f'<text x="{x:.1f}" y="{top + rowh * len(rows) + 18}" font-size="11" fill="{TXT}" '
                 f'text-anchor="middle">{vmax * i / ticks:,.0f}</text>')
    for i, (label, v, hi) in enumerate(rows):
        y = top + rowh * i
        bw = span * v / vmax
        o.append(f'<text x="{left - 10}" y="{y + 21}" font-size="13" fill="{TXT}" text-anchor="end">{label}</text>')
        o.append(f'<rect x="{left}" y="{y + 6}" width="{bw:.1f}" height="{rowh - 12}" rx="3" fill="{HI if hi else BAR}"/>')
        o.append(f'<text x="{left + bw + 8:.1f}" y="{y + 21}" font-size="12" fill="{TXT}">{v:,} {unit}</text>')
    o.append(f'<text x="16" y="{h - 10}" font-size="11" fill="{TXT}">{note}</text></svg>')
    (OUT / name).write_text("\n".join(o) + "\n")


hbar("prompt-tokens.svg", "Prompt tokens opencode sends before your first message", "tokens",
     [("normal opencode config", 14007, False), ("lean profile", 7039, True),
      ("lean + desktop agent", 8146, False), ("lean + ops agent", 7159, False)],
     "Measured by replaying the captured request to the model with max_tokens 1. 64k context window.")
hbar("write-speed.svg", "Writing speed on one RTX 4080 SUPER (16 GB)", "tok/s",
     [("Qwen4-35B-A3B Q3_K_XXS, Strata", 220, True), ("Muse Glimmer 1.5 30B + DFlash-2, llama.cpp", 100, False),
      ("Nemotron Cascade-3 30B-A3B, llama.cpp", 76, False), ("NemoChonk-Nano-95B-A7B, Strata", 70, False),
      ("Qwen4-35B-A3B Q3_K_XL, llama.cpp", 60, False), ("Qwen3.8-27B IQ3_XXS, llama.cpp", 49, False)],
     "Short prompts, warm model. Strata with MTP drafting. Low end of what I measured: Qwen4 220-294, Muse 100-142.")
hbar("task-time.svg", "Median seconds per coding task (easy set, 10 tasks x 3)", "s",
     [("Qwen4-35B-A3B, Strata", 6, True), ("Muse Glimmer 1.5, llama.cpp", 18, False),
      ("Qwen3.8-27B, llama.cpp", 29, False), ("Qwen4-35B-A3B, llama.cpp", 29.5, False),
      ("NemoChonk-Nano-95B-A7B, Strata", 33, False), ("Cascade-3 30B-A3B, llama.cpp", 57.5, False)],
     "Lower is better. All 30 runs count, failed ones too. Run through opencode, 300-900 s cap per run.")
hbar("eval-score.svg", "Coding eval: runs passed out of 48 (16 tasks x 3)", "of 48",
     [("Qwen4-35B-A3B, Strata", 48, True), ("NemoChonk-Nano-95B-A7B, Strata", 48, False),
      ("Qwen4-35B-A3B, llama.cpp", 48, False), ("Qwen3.8-27B, llama.cpp", 48, False),
      ("Muse Glimmer 1.5, llama.cpp", 47, False), ("Cascade-3 30B-A3B, llama.cpp", 43, False)],
     "Every failure was a run hitting the time cap except one Cascade-3 run.", 48)
hbar("vision.svg", "Image tests: click points and text reading (14 per model)", "of 14",
     [("Qwen4-35B-A3B + picture reader, Strata", 14, True), ("Holo-3.1-9B, llama.cpp", 13, False),
      ("NemoChonk + picture reader, Strata 0.2.36+", 14, False)],
     "6 buttons on a 1600x1000 screen + one line of text, 2 runs. NemoChonk takes 81-121 s per picture; Strata 0.2.35 failed them all.", 14)
hbar("computer-use.svg", "Computer use on real apps: runs passed out of 48 (8 tasks x 3, X11 + Wayland)", "of 48",
     [("Holo4-35B-A3B, llama.cpp", 46, True), ("Holo-3.1-9B, llama.cpp", 32, False)],
     "Chromium pages and LibreOffice Calc in a headless sandbox, judged by end state. Median per task: Holo4 ~72 s, Holo-3.1 ~39 s.", 48)
hbar("context-speed.svg", "Qwen4 on Strata: writing speed after reading a long document", "tok/s",
     [("23k tokens (64k window)", 223, True), ("54k tokens (64k window)", 210, True), ("88k tokens (128k window)", 204, False),
      ("121k tokens (128k window)", 203, False), ("248k tokens (256k window)", 156, False)],
     "Orange: the 64k window I use. One run per size, thinking off. It found all six hidden facts at every size. Reading took 4 s at 23k and 44 s at 248k.")


def timeline(name):
    """How two windows share one card. A drawing, not a measurement: the times in the labels are the real ones."""
    w, h, x0 = 860, 300, 130
    lanes = [("Window 1", 62), ("Window 2", 112), ("Model", 162)]
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
         f'font-family="ui-sans-serif,-apple-system,Segoe UI,Helvetica,Arial,sans-serif">',
         f'<text x="16" y="28" font-size="17" font-weight="600" fill="{TXT}">Two opencode windows, one graphics card</text>']
    for label, y in lanes:
        lane_end = 735 if label == "Model" else w - 16
        o.append(f'<text x="16" y="{y + 21}" font-size="13" fill="{TXT}">{label}</text>')
        o.append(f'<line x1="{x0}" y1="{y + 16}" x2="{lane_end}" y2="{y + 16}" stroke="{GRID}" stroke-opacity="0.3"/>')
    def box(a, b, y, text, fill, op=1, col="#ffffff", dash="", tx=None):
        o.append(f'<rect x="{a}" y="{y}" width="{b - a}" height="32" rx="5" fill="{fill}" fill-opacity="{op}" stroke="{fill}"{dash}/>')
        o.append(f'<text x="{tx or (a + b) / 2}" y="{y + 21}" font-size="12" fill="{col}" text-anchor="middle">{text}</text>')
    dash = ' stroke-dasharray="4 3"'
    box(150, 235, 62, "waits", BAR, .12, TXT, dash)
    box(235, 430, 62, "task 1", "#b85a1a")
    box(300, 505, 112, "waits its turn", BAR, .12, TXT, dash, 365)
    box(505, 660, 112, "task 2", "#b85a1a")
    box(150, 235, 162, "loading", "#5b6980")
    box(235, 735, 162, "loaded", "#5b6980")
    for n, (x, a, b) in enumerate([(150, "first message", "loads in 15-30 s"), (430, "task 1 is done", "45 s of quiet"),
                                   (660, "both windows close", "unloads within about 50 s")]):
        o.append(f'<line x1="{x}" y1="56" x2="{x}" y2="214" stroke="{TXT}" stroke-dasharray="2 4"/>')
        o.append(f'<text x="{x}" y="232" font-size="12" font-weight="600" fill="{TXT}">{a}</text>')
        o.append(f'<text x="{x}" y="249" font-size="12" fill="{TXT}">{b}</text>')
    o.append(f'<text x="744" y="183" font-size="12" fill="{TXT}">memory is free</text>')
    o.append(f'<text x="16" y="{h - 12}" font-size="11" fill="{TXT}">Not to scale. The second window gets the card when the first one\'s whole task is done, not in the middle of it.</text></svg>')
    (OUT / name).write_text("\n".join(o) + "\n")


timeline("timeline.svg")
