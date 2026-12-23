#!/usr/bin/env python3
"""oc --pick helper: choose which skills and MCP servers an opencode session gets, and remember it per session.

  oc-pick.py new OUT.json              ask role (master prompt), skills, MCP (gum); write an opencode config overlay to OUT.json
  oc-pick.py resume SESSION OUT.json   copy the saved choice of SESSION to OUT.json; exit 3 if none saved
  oc-pick.py save SESSION OUT.json     remember OUT.json as the choice of SESSION
  oc-pick.py last DIR                  print the id of the newest opencode session in DIR (for oc -c)
  oc-pick.py since DIR EPOCH_MS        print the id of the earliest session in DIR created at or after EPOCH_MS that has
                                       no saved choice yet (two oc --pick in one folder each get their own)

Skills are found where opencode finds them (global and project .opencode/.claude/.agents skill folders); the id is
the folder name. MCP servers come from ~/.config/opencode/opencode.json. Nothing chosen = nothing extra visible.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

HOME = Path.home()
STATE = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state")) / "oc" / "session-picks"
CONFS = [HOME / ".config/opencode/opencode.json", HOME / ".config/opencode/opencode.jsonc"]
PROMPTS = HOME / ".config/oc/prompts"
DEFAULT_ROLE = "coder"
# skills ticked by default per role; a role not listed here starts with none ticked. opencode shows risk-kiss-plan
# with the name "plan", so models ask for either id: both start ticked (only the ones installed are listed)
ROLE_SKILLS = {"coder": {"code-smells", "risk-kiss-plan", "plan", "functional-design", "opencode"},
               "reviewer": {"code-smells"}, "opencode-default": {"code-smells", "risk-kiss-plan", "plan", "opencode"}}
BUILTIN = ["opencode", "report"]


def skill_ids(cwd: Path):
    roots = [HOME / ".config/opencode/skills", HOME / ".claude/skills", HOME / ".agents/skills"]
    d = cwd.resolve()
    for p in [d, *d.parents]:
        roots += [p / ".opencode/skills", p / ".claude/skills", p / ".agents/skills"]
    ids = set(BUILTIN)
    for r in roots:
        if r.is_dir():  # skill folders are often symlinks, so follow them (rglob does not)
            for dp, dns, fns in os.walk(r, followlinks=True):
                if "SKILL.md" in fns:
                    ids.add(Path(dp).name); dns.clear()
                elif dp.count(os.sep) - str(r).count(os.sep) >= 3:
                    dns.clear()
    return sorted(ids)


def mcp_servers():
    import re
    d = None
    for c in CONFS:
        try:  # .jsonc: drop // and /* */ comments and trailing commas (good enough for opencode configs)
            t = c.read_text()
            t = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m.group(1) or "", t, flags=re.S)
            d = json.loads(re.sub(r",(\s*[}\]])", r"\1", t)); break
        except (OSError, ValueError):
            continue
    if not isinstance(d, dict):
        return []
    m = d.get("mcp") or {}
    return sorted((m.get("servers") or m).keys())


def roles():
    names = sorted(f.stem for f in PROMPTS.glob("*.md")) if PROMPTS.is_dir() else []
    return names + ["opencode-default"]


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


def overlay(role, skills, servers, all_servers):
    perms = [{"action": "skill", "resource": "*", "effect": "deny"}]
    perms += [{"action": "skill", "resource": s, "effect": "allow"} for s in skills]
    perms += [{"action": f"{s}_*", "resource": "*", "effect": "deny"} for s in all_servers if s not in servers]
    perms += [{"action": a, "resource": "*", "effect": "deny"} for a in ("generate_image", "generate_video", "classify")]
    o = {"$schema": "https://opencode.ai/config.json", "permissions": perms,
         "oc_pick": {"role": role, "skills": skills, "mcp": servers}}
    f = PROMPTS / f"{role}.md"
    if f.is_file():  # the role's master prompt replaces opencode's base prompt for the build agent
        o["agents"] = {"build": {"system": f.read_text()}}
    return o


def sessions(cwd):
    r = subprocess.run(["opencode", "session", "list", "--format", "json", "-n", "500"], cwd=cwd,
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=60)
    try:
        rows = json.loads(r.stdout or "[]")
    except ValueError:
        return []
    here = str(Path(cwd).resolve())
    return [s for s in rows if s.get("directory") == here]


def main(a):
    if a[:1] == ["new"] and len(a) == 2:
        cwd = Path.cwd()
        need_gum()
        sk, sv, rl = skill_ids(cwd), mcp_servers(), roles()
        role = gum_one("Role (master prompt) for this session", rl, DEFAULT_ROLE if DEFAULT_ROLE in rl else rl[-1])
        on = ROLE_SKILLS.get(role, set())
        skills = gum("Skills for this session (space toggles, enter confirms)", sk, [s for s in sk if s in on])
        servers = gum("MCP servers for this session", sv, [])
        Path(a[1]).write_text(json.dumps(overlay(role, skills, servers, sv), indent=1))
        print(f"role: {role} | skills: {', '.join(skills) or 'none'} | mcp: {', '.join(servers) or 'none'}", file=sys.stderr)
    elif a[:1] == ["resume"] and len(a) == 3:
        f = STATE / f"{a[1]}.json"
        if not f.is_file():
            return 3
        Path(a[2]).write_text(f.read_text())
        p = json.loads(f.read_text()).get("oc_pick", {})
        print(f"restored: role {p.get('role', '?')} | skills {', '.join(p.get('skills', [])) or 'none'} | mcp {', '.join(p.get('mcp', [])) or 'none'}",
              file=sys.stderr)
    elif a[:1] == ["save"] and len(a) == 3:
        STATE.mkdir(parents=True, exist_ok=True)
        (STATE / f"{a[1]}.json").write_text(Path(a[2]).read_text())
    elif a[:1] == ["last"] and len(a) == 2:
        s = sessions(a[1])
        if not s:
            return 3
        print(max(s, key=lambda x: x.get("updated", 0))["id"])
    elif a[:1] == ["since"] and len(a) == 3:
        new = [s for s in sessions(a[1]) if s.get("created", 0) >= int(a[2]) and not (STATE / f"{s['id']}.json").exists()]
        if new:
            print(min(new, key=lambda x: x.get("created", 0))["id"])
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
