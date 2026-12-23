#!/usr/bin/env python3
"""Rebuild the README charts (stdlib only): python3 docs/img/make_charts.py"""
from pathlib import Path

OUT = Path(__file__).parent
BAR, HI, TXT, GRID = "#7c8aa0", "#e07a2f", "#8b949e", "#8b949e"


def hbar(name, title, unit, rows, note):
    w, left, right, top, rowh = 800, 300, 90, 56, 34
    h = top + rowh * len(rows) + 46
    m = max(v for _, v, _ in rows)
    step = next(s for s in (1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000) if s * 4 >= m)
    vmax = step * 4
    span = w - left - right
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
         f'font-family="ui-sans-serif,-apple-system,Segoe UI,Helvetica,Arial,sans-serif">',
         f'<text x="16" y="28" font-size="17" font-weight="600" fill="{TXT}">{title}</text>']
    for i in range(5):
        x = left + span * i / 4
        o.append(f'<line x1="{x:.1f}" y1="{top - 8}" x2="{x:.1f}" y2="{top + rowh * len(rows)}" stroke="{GRID}" stroke-opacity="0.25"/>')
        o.append(f'<text x="{x:.1f}" y="{top + rowh * len(rows) + 18}" font-size="11" fill="{TXT}" '
                 f'text-anchor="middle">{vmax * i / 4:,.0f}</text>')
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
      ("Qwen4-35B-A3B Q3_K_XL, llama.cpp", 60, False), ("Qwen3.8-27B IQ3_XXS, llama.cpp", 49, False),
      ("DeepSeek V4.1 Flash (223 GB), llama.cpp", 4, False)],
     "Short prompts, warm model. Strata with MTP drafting. Muse: low end of 100-142 tok/s. DeepSeek streams from RAM and SSD.")
hbar("task-time.svg", "Median seconds per coding task (easy set, 10 tasks x 3)", "s",
     [("Qwen4-35B-A3B, Strata", 7, True), ("Muse Glimmer 1.5, llama.cpp", 18, False),
      ("Qwen3.8-27B, llama.cpp", 29, False), ("Qwen4-35B-A3B, llama.cpp", 29.5, False),
      ("NemoChonk-Nano-95B-A7B, Strata", 33, False), ("Cascade-3 30B-A3B, llama.cpp", 57.5, False)],
     "Lower is better. All 30 runs count, failed ones too. Run through opencode, 300-900 s cap per run.")
hbar("eval-score.svg", "Coding eval: runs passed out of 48 (16 tasks x 3)", "of 48",
     [("Qwen4-35B-A3B, Strata", 48, True), ("NemoChonk-Nano-95B-A7B, Strata", 48, False),
      ("Qwen4-35B-A3B, llama.cpp", 48, False), ("Qwen3.8-27B, llama.cpp", 48, False),
      ("Muse Glimmer 1.5, llama.cpp", 47, False), ("Cascade-3 30B-A3B, llama.cpp", 43, False)],
     "Every failure was a run hitting the time cap except one Cascade-3 run.")
hbar("vision.svg", "Image tests: click points and text reading (14 per model)", "of 14",
     [("Qwen4-35B-A3B + picture reader, Strata", 14, True), ("Holo-3.1-9B, llama.cpp", 13, False),
      ("NemoChonk + picture reader, Strata 0.2.35", 0, False)],
     "6 buttons on a 1600x1000 screen + one line of text, 2 runs. NemoChonk: a bug in 0.2.35, fixed in 0.2.36.")
hbar("computer-use.svg", "Computer use on real apps: runs passed out of 48 (8 tasks x 3, X11 + Wayland)", "of 48",
     [("Holo4-35B-A3B, llama.cpp", 46, True), ("Holo-3.1-9B, llama.cpp", 32, False)],
     "Chromium pages and LibreOffice Calc in a headless sandbox, judged by end state. Median per task: Holo4 ~72 s, Holo-3.1 ~39 s.")
