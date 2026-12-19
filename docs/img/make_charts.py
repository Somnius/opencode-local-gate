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
     [("Qwen4-35B-A3B Q3_K_XXS, Strata", 220, True), ("NemoChonk-Nano-95B-A7B, Strata", 70, False),
      ("Qwen4-35B-A3B Q3_K_XL, llama.cpp", 60, False), ("Qwen3.8-27B IQ3_XXS, llama.cpp", 49, False),
      ("DeepSeek V4.1 Flash (223 GB), llama.cpp", 4, False)],
     "Short prompts, warm model. Strata with MTP drafting. DeepSeek streams from RAM and SSD.")
hbar("task-time.svg", "Median seconds per coding task (easy set, 10 tasks x 3)", "s",
     [("Qwen4-35B-A3B, Strata", 7, True), ("Qwen3.8-27B, llama.cpp", 30, False),
      ("NemoChonk-Nano-95B-A7B, Strata", 32, False), ("Qwen4-35B-A3B, llama.cpp", 34, False)],
     "All four passed 48/48 or 47/48 on the full 16-task set. Run through opencode.")
