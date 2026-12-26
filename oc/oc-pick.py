#!/usr/bin/env python3
"""oc --pick helper: choose a role, tools, skills and MCP servers for an opencode session, and remember the choice.

  oc-pick.py new OUT               ask (gum) and write the config overlay OUT
  oc-pick.py resume SESSION OUT    the saved choice of SESSION; exit 3 if none saved
  oc-pick.py asis OUT              what a plain session has: opencode's own prompt, every skill and server on
  oc-pick.py last DIR              print the id of the newest opencode session in DIR (for oc -c)
  oc-pick.py end OUT               the window closed: delete its files and, after REA, its "Allow always" answers
  oc-pick.py sweep                 the same for windows that were killed
  oc-pick.py fixed                 print the rules for OPENCODE_CONFIG_CONTENT
For the /oc menu, answers in JSON:
  oc-pick.py menu OUT [SESSION]    the rows
  oc-pick.py set OUT KIND ID on|off [SESSION]    switch one; KIND is tools, skills, mcp or role
  oc-pick.py check OUT [SESSION]   put OUT back if something else changed it; save it for SESSION

OC_AUTO=1 means the session runs with --auto, --yolo or the like: everything that would ask is refused instead. The rest is in oc_session.py.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oc_match, oc_session as S

ALIASES = [S.LIB / "skill-aliases.json", S.CONF / "oc/skill-aliases.json"]   # yours wins per skill
# What a new session starts from: (role, ticked). Skills and tools that are not installed are left out.
# opencode shows risk-kiss-plan with the name "plan", so models ask for either id: both start ticked.
CODER = {"code-smells", "risk-kiss-plan", "plan", "functional-design", "opencode"}
PRESETS = {"coding": ("coder", CODER), "code review": ("reviewer", {"code-smells", "code-review"}),
           "research": ("researcher", {"sources"}), "writing": ("writer", set()), "translation": ("translator", set()),
           "office files": (S.PLAIN, {"office"}), "browser": (S.PLAIN, {"web-browser"}),
           "reverse engineering": (S.PLAIN, {"rea"}), "plain opencode": (S.PLAIN, CODER)}


def suggest(text, files):
    """Up to 5 skill ids that match the request, best first. Keywords only, no model."""
    try:
        al = {}
        for a in ALIASES:
            al.update(oc_match.load_aliases(a))
        return [s for s, _ in oc_match.rank(text, {i: oc_match.describe(f) if f else "" for i, f in files.items()}, al)[:5]]
    except Exception as e:          # a hint only: it must never stop the session from starting
        print(f"no suggestions: {e!r}", file=sys.stderr)
        return []


def ask_goal():
    """One optional line; Enter alone or Esc skips it, Ctrl+C cancels."""
    r = subprocess.run(["gum", "input", "--header", "What is this session for? (optional, Enter skips)",
                        "--placeholder", "e.g. fix the login form and add a test for it", "--char-limit", "300"],
                       stdout=subprocess.PIPE, text=True)
    if r.returncode == 130:
        sys.exit("cancelled")
    return r.stdout.strip() if r.returncode == 0 else ""


def need_gum():
    if not shutil.which("gum"):
        sys.exit("oc --pick needs gum (https://github.com/charmbracelet/gum); install it or run oc without --pick")


def gum_one(header, items, selected):
    r = subprocess.run(["gum", "choose", "--header", header, "--selected", selected] + items,
                       stdout=subprocess.PIPE, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        sys.exit("cancelled")
    return r.stdout.strip()


def gum(header, items, selected):
    if not items:
        return []
    cmd = ["gum", "choose", "--no-limit", "--height", "20", "--header", header]
    if selected:
        cmd += ["--selected", ",".join(selected)]
    r = subprocess.run(cmd + items, stdout=subprocess.PIPE, text=True)
    if r.returncode != 0:
        sys.exit("cancelled")
    return [x for x in r.stdout.splitlines() if x]


def presets():
    """Presets whose role is installed, then your own role prompts."""
    have = S.roles()
    p = {n: v for n, v in PRESETS.items() if v[0] in have}
    used = {r for r, _ in PRESETS.values()}
    return {**p, **{r: (r, set()) for r in have if r not in used}}


def install(ids):
    """Offer to install what the ticked tools still need, here in the terminal."""
    exe = S.LIB / "oc-tools.py"
    cat = S.catalog()
    for i in [i for i in ids if S.missing(cat[i])]:
        subprocess.run([str(exe), "add", i])
    return [i for i in ids if not S.missing(cat[i])]


def new(out):
    cwd = Path.cwd()
    need_gum()
    pr = presets()
    first = next(iter(pr))
    role, on = pr[gum_one("What kind of session?", list(pr), first)]
    none = {"role": role, "skills": [], "mcp": [], "tools": []}
    rows = [r for r in S.rows(none, cwd) if r["kind"] != "role" and not r["note"].startswith(("changed", "set by"))]
    # gum splits --selected at commas, so a label has none
    tools = {f"{r['id']}  ({r['note'] or r['about']})".replace(",", " ·"): r["id"] for r in rows if r["kind"] == "tools"}
    goal = ask_goal()
    files = S.skill_files(cwd)
    top = suggest(goal, files) if goal else []
    ids = [r["id"] for r in rows if r["kind"] == "skills"]
    top = [s for s in top if s in ids]
    sk = top + [s for s in ids if s not in top]
    t = [tools[x] for x in gum("Tools for this session (x switches, enter goes on)", list(tools), [k for k, v in tools.items() if v in on])]
    head = f"Skills for this session{'; the first ' + str(len(top)) + ' match your line' if top else ''}"
    skills = gum(head, sk, [s for s in sk if s in on])
    servers = gum("MCP servers for this session", [r["id"] for r in rows if r["kind"] == "mcp"], [])
    return S.start(out, {"role": role, "skills": skills, "mcp": servers, "tools": install(t)}, cwd)


def told(what, res):
    c, gone = res
    print(f"{what}: role {c['role']} | " + " | ".join(f"{k} {', '.join(c[k]) or 'none'}" for k in ("tools", "skills", "mcp")), file=sys.stderr)
    if gone:
        print(f"not available any more, left out: {', '.join(gone)}", file=sys.stderr)


def sessions(cwd):
    r = subprocess.run(["opencode", "session", "list", "--format", "json", "-n", "500"], cwd=cwd,
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=60)
    try:
        rows = json.loads(r.stdout or "[]")
    except ValueError:
        return []
    here = str(Path(cwd).resolve())
    return [s for s in rows if s.get("directory") == here]


def answer(f):
    """Run f and print its answer as JSON; the menu shows "error"."""
    try:
        print(json.dumps(f()))
    except S.Refused as e:
        print(json.dumps({"error": str(e)}))
    except Exception as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
    return 0


def menu(out, session=None):
    with S.locked():
        msg = S.repair(out, session)
        c = S.current(out, session)
    return {"rows": S.rows(c, c["cwd"]), "message": msg}


def switch(out, kind, name, state, session=None):
    c, msg = S.change(out, kind, name, state == "on", session)
    return {"rows": S.rows(c, c["cwd"]), "message": msg}


def check(out, session=None):
    with S.locked():
        msg = S.repair(out, session)
        if session:                     # what this chat runs with now, also after a change of chat in the window
            S.save(session, S.current(out, session))
    return {"message": msg}


def main(a):
    n, cmd = len(a), a[0] if a else ""
    if cmd == "new" and n == 2:
        told("this session", new(a[1]))
    elif cmd == "resume" and n == 3:
        try:
            c = S.load_saved(a[1])
        except S.Refused as e:
            sys.exit(str(e))
        if not c:
            return 3
        told("restored", S.start(a[2], c, Path.cwd()))
    elif cmd == "asis" and n == 2:
        cwd = Path.cwd()
        S.start(a[1], {"role": S.PLAIN, "skills": S.skill_ids(cwd), "tools": [],
                       "mcp": [k for k, d in S.global_servers().items() if S.is_on(d)]}, cwd)
    elif cmd == "last" and n == 2:
        s = sessions(a[1])
        if not s:
            return 3
        print(max(s, key=lambda x: x.get("updated", 0))["id"])
    elif cmd == "end" and n == 2:
        k = S.end(a[1])
        if k:
            print(f"removed {k} \"Allow always\" answers of this session", file=sys.stderr)
    elif cmd == "sweep" and n == 1:
        return 0 if S.sweep() else 1
    elif cmd == "fixed" and n == 1:
        print(json.dumps(S.fixed_rules(Path.cwd())))
    elif cmd == "private" and n == 1:    # for oc --profile
        print(json.dumps(S.private_config(Path.cwd())))
    elif cmd == "menu" and n in (2, 3):
        return answer(lambda: menu(*a[1:]))
    elif cmd == "set" and n in (5, 6) and a[2] in S.KINDS and a[4] in ("on", "off"):
        return answer(lambda: switch(*a[1:]))
    elif cmd == "check" and n in (2, 3):
        return answer(lambda: check(*a[1:]))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
