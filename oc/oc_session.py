"""What an `oc --pick` session may use: role, skills, MCP servers and catalog tools.

The choice {role, skills, mcp, tools} is the only record. opencode's config overlay is always built from it, never edited, so
the file, the /oc menu and the saved choice cannot drift apart. Two files per window: OUT (the overlay opencode watches) and
OUT.choice. Saved per session: session-picks/<session>.json, the choice only, so no server settings or keys are kept there.

opencode 2.6.3 reads its config in this order, the last one wins: global, this overlay, the project's own, and the text in
OPENCODE_CONFIG_CONTENT. fixed_rules() goes into that last one, so a lost overlay cannot loosen it. The rules of a single agent
come after all of these; where some would loosen a tool's rules, the tool is not offered (loosened()).
"""
import fcntl, fnmatch, hashlib, json, os, re, shutil, subprocess, time
from contextlib import contextmanager
from pathlib import Path

LIB = Path(__file__).resolve().parent
HOME = Path.home()
CONF = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config"))
STATE = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state")) / "oc"
PICKS = STATE / "session-picks"
PROMPTS = CONF / "oc/prompts"
CATALOG = Path(os.environ.get("OC_CATALOG_DIR", LIB / "catalog"))
DATA = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share")) / "oc"
PLAIN = "opencode-default"                       # no role prompt: opencode's own
BUILTIN = ["opencode", "report"]
NAMES = ("opencode.json", "opencode.jsonc")
# An entry with only "disabled" is ignored (opencode 2.6.3), so a server that is off needs a whole definition. This one never
# runs, and it keeps the real one, which may hold a key, out of the overlay.
OFF = {"type": "local", "command": ["true"], "disabled": True}
KINDS = ("role", "tools", "skills", "mcp")


class Refused(Exception):
    """A change that was not made; the text says why."""


# ---------- config files

def jsonc(path):
    """A config file as a dict, or {}. .jsonc: // and /* */ comments and trailing commas are dropped."""
    try:
        t = Path(path).read_text()
    except OSError:
        return {}
    t = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m.group(1) or "", t, flags=re.S)
    t = re.sub(r'("(?:\\.|[^"\\])*")|,(?=\s*[}\]])', lambda m: m.group(1) or "", t)
    try:
        d = json.loads(t)
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def servers(cfg):
    """{name: definition} from both shapes: mcp.servers.NAME and the older mcp.NAME."""
    m = cfg.get("mcp") if isinstance(cfg.get("mcp"), dict) else {}
    new = m.get("servers") if isinstance(m.get("servers"), dict) and "type" not in m["servers"] else {}
    return {k: v for k, v in {**{k: v for k, v in m.items() if k != "servers"}, **new}.items()
            if isinstance(v, dict) and ("command" in v or "url" in v)}


def is_on(d):
    return d.get("enabled", True) is not False and not d.get("disabled")


def global_config():
    return [jsonc(CONF / "opencode" / n) for n in NAMES]


def global_servers():
    out = {}
    for c in global_config():
        out.update(servers(c))
    return out


def project_configs(cwd):
    """The project's own configs, in the order opencode reads them. They win over the overlay."""
    out, d = [], Path(cwd).resolve()
    for p in reversed([d, *d.parents]):
        if p == CONF / "opencode":
            continue
        for f in [p / n for n in NAMES] + [p / ".opencode" / n for n in NAMES]:
            if f.is_file():
                out.append(jsonc(f))
    return out


def project_servers(cwd):
    """Servers set by the project's own config: the menu can only show them."""
    out = {}
    for c in project_configs(cwd):
        out.update(servers(c))
    return out


# ---------- skills, roles, catalog

def private():
    """Your own list of skills that oc never offers, names or allows: ~/.config/oc/private-skills, one name per line. Lower case.
    A list that is there but cannot be read stops oc, rather than letting them through."""
    f = CONF / "oc/private-skills"
    try:
        t = f.read_text()
    except FileNotFoundError:
        return set()
    except (OSError, UnicodeDecodeError):
        raise SystemExit(f"oc: cannot read {f}, so it cannot keep your private skills out")
    return {s for s in (l.split("#")[0].strip().casefold() for l in t.splitlines()) if s}


def found_skills(cwd):
    """{id: SKILL.md or None}; the first folder that has an id wins."""
    roots = [CONF / "opencode/skills", HOME / ".claude/skills", HOME / ".agents/skills"]
    d = Path(cwd).resolve()
    for p in [d, *d.parents]:
        roots += [p / ".opencode/skills", p / ".claude/skills", p / ".agents/skills"]
    ids = dict.fromkeys(BUILTIN)
    for r in roots:
        if r.is_dir():  # skill folders are often symlinks, so follow them (rglob does not)
            for dp, dns, fns in os.walk(r, followlinks=True):
                if "SKILL.md" in fns:
                    ids[Path(dp).name] = ids.get(Path(dp).name) or Path(dp) / "SKILL.md"; dns.clear()
                elif dp.count(os.sep) - str(r).count(os.sep) >= 3:
                    dns.clear()
    return dict(sorted(ids.items()))


def names_of(sid, f):
    """A skill's folder name and the name in its header, which can differ."""
    m = re.search(r"^name:[ \t]*(.+?)[ \t]*$", f.read_text(errors="replace").split("\n---", 1)[0], re.M) if f else None
    return {sid} | ({m[1].strip("\"'")} if m else set())


def is_private(sid, f, listed):
    return any(n.casefold() in listed for n in names_of(sid, f)) if listed else False


def skill_files(cwd):
    """found_skills() without your private ones."""
    p = private()
    return {k: f for k, f in found_skills(cwd).items() if not is_private(k, f, p)}


def private_config(cwd):
    """What keeps the private skills off, for the config opencode reads last. Agents get it too: their own rules come after all others."""
    p = private()
    if not p:
        return {"permissions": []}
    deny = set(p).union(*[names_of(k, f) for k, f in found_skills(cwd).items() if is_private(k, f, p)])
    rules = [{"action": "skill", "resource": s, "effect": "deny"} for s in sorted(deny)]
    agents = {a for c in global_config() + project_configs(cwd) + [jsonc(os.environ.get("OPENCODE_CONFIG", ""))]
              for k in ("agents", "agent", "mode") if isinstance(c.get(k), dict) for a in c[k]}
    agents |= {f.stem for f in agent_files(cwd)}
    return {"permissions": rules, "agents": {a: {"permissions": rules} for a in sorted(agents)}}


def skill_ids(cwd):
    owned = {i.get("skill") for i in catalog().values()}
    return [s for s in skill_files(cwd) if s not in owned]


def roles():
    return (sorted(f.stem for f in PROMPTS.glob("*.md")) if PROMPTS.is_dir() else []) + [PLAIN]


def catalog():
    """{id: item}. See catalog/README.md for the fields."""
    d = jsonc(CATALOG / "catalog.json")
    return {i["id"]: i for i in d.get("items", []) if isinstance(i, dict) and "id" in i}


def fill(o):
    """@DATA@, @LIB@ and @HOME@ in a catalog entry."""
    if isinstance(o, str):
        return o.replace("@DATA@", str(DATA)).replace("@LIB@", str(LIB)).replace("@HOME@", str(HOME))
    if isinstance(o, list):
        return [fill(x) for x in o]
    return {k: fill(v) for k, v in o.items()} if isinstance(o, dict) else o


def folder_hash(d):
    h = hashlib.sha256()
    for f in sorted(p for p in Path(d).rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        h.update(f"{f.relative_to(d)}\0".encode() + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def missing(item):
    """What an item still needs: programs that are not installed, or its own files."""
    out = [n for n in item.get("needs", []) if not shutil.which(n["cmd"])]
    if item.get("installed") and not Path(fill(item["installed"])).exists():
        out.append({"cmd": item["id"], "size": item.get("size", "")})
    return out


def broken(item):
    """True if the item's skill is not the one oc shipped."""
    s = item.get("skill")
    return bool(s) and (not (CATALOG / "skills" / s / "SKILL.md").is_file() or folder_hash(CATALOG / "skills" / s) != jsonc(CATALOG / "sums.json").get(s))


def item_servers(item):
    m = dict(item.get("mcp") or {})
    if item.get("mcp_file"):
        m.update(servers(jsonc(fill(item["mcp_file"]))))
    return fill(m)


def rules_of(item):
    f = item.get("rules")
    r = jsonc(CATALOG / f).get("permissions", []) if f else []
    return [x for x in r if isinstance(x, dict)]


# ---------- the overlay

def rules_in(cfg):
    """The permission rules of a config (or of one agent in it) as a list, also from the older shapes
    {"bash": {"git *": "allow"}} and "tools": {"bash": true}."""
    out = [dict(r) for r in cfg.get("permissions") or [] if isinstance(r, dict)] if isinstance(cfg.get("permissions"), list) else []
    q, t = cfg.get("permission"), cfg.get("tools")
    for k, v in (t.items() if isinstance(t, dict) else []):
        out.append({"action": k, "resource": "*", "effect": "allow" if v else "deny"})
    for k, v in (q.items() if isinstance(q, dict) else [("*", q)] if isinstance(q, str) else []):
        for res, eff in (v.items() if isinstance(v, dict) else [("*", v)]):
            out.append({"action": k, "resource": res, "effect": eff})
    for r in out:
        r["action"] = "shell" if r.get("action") == "bash" else str(r.get("action"))
    return out


def project_rules(cwd):
    return [r for c in project_configs(cwd) for r in rules_in(c)]


def agent_rules(cwd):
    """Rules of single agents, global ones too: opencode reads them after everything else."""
    return [r for c in global_config() + project_configs(cwd) for k in ("agents", "agent", "mode") if isinstance(c.get(k), dict)
            for a in c[k].values() if isinstance(a, dict) for r in rules_in(a)]


def agent_files(cwd):
    """Agent files with permissions of their own. They are not read here, only noticed."""
    d = Path(cwd).resolve()
    for root in [CONF / "opencode"] + [p / ".opencode" for p in [d, *d.parents]]:
        for kind in ("agent", "agents", "mode", "modes"):
            for f in (root / kind).rglob("*.md"):
                t = f.read_text(errors="replace").lstrip("\ufeff")     # rather one too many: YAML can quote or escape a key
                if t.startswith("---") and re.search(r"\b(permissions?|tools)[\"']?\s*:|\\", t.split("\n---", 1)[0]):
                    yield f


def hits(rule, action):
    return fnmatch.fnmatchcase(action, rule["action"].replace("[", "[[]"))


def overlap(a, b):
    """Two rules can be about the same action: "rea_*" and "rea_gdb_console", whichever of them has the wildcard."""
    return hits(a, b["action"]) or hits(b, a["action"])


def loosened(item, cwd):
    """Why an item with safety rules cannot be used here, or "": something opencode reads later would undo them. For a project's
    own rules that is only the shell; fixed_rules() comes after them with the rest."""
    own = [r for r in rules_of(item) if r.get("effect") != "allow"]
    def undone(rules, mine):    # "ask" undoes a "deny", and with --auto every "ask" of ours is one
        return any(overlap(r, m) and (r.get("effect") == "allow" or r.get("effect") == "ask" and (m["effect"] == "deny" or auto()))
                   for r in rules for m in mine)
    if not own:
        return ""
    if undone(project_rules(cwd), [m for m in own if m["action"] == "shell"]) or undone(agent_rules(cwd), own):
        return "not here: this project or an agent allows the shell or its tools without asking"
    f = next(agent_files(cwd), None)
    return f"not here: {f.name} sets permissions of its own" if f else ""


def set_by_project(skill, cwd):
    """True or False if the project's own rules decide about this skill, else None."""
    got = [r.get("effect") for r in project_rules(cwd) if hits(r, "skill") and fnmatch.fnmatchcase(skill, str(r.get("resource", "*")))]
    return got[-1] != "deny" if got else None


def auto():
    """True if opencode says yes to everything by itself: started so (oc sets OC_AUTO), or set so in its settings."""
    return os.environ.get("OC_AUTO") == "1" or (jsonc(CONF / "opencode/cli.json").get("session") or {}).get("permissions") == "autoaccept"


def unattended(rules):
    """--auto says yes to every "ask", so nobody would be asked: those become "deny"."""
    return [{**r, "effect": "deny"} if r.get("effect") == "ask" else r for r in rules]


def fixed_rules(cwd):
    """Rules of all catalog tools for OPENCODE_CONFIG_CONTENT. They name only the tool's own actions, so they do nothing while it is off.
    Then the private skills, so that a project cannot switch one on."""
    out = [r for i in catalog().values() for r in rules_of(i) if r.get("action") != "shell"]
    c = private_config(cwd)
    return {**c, "permissions": (unattended(out) if auto() else out) + c["permissions"]}


def clean(choice, cwd):
    """The choice without what no longer exists, and the names that were dropped."""
    cat, sk, gs = catalog(), skill_files(cwd), global_servers()
    owned = {i.get("skill") for i in cat.values()}
    c, gone, hide = dict(choice), [], private()
    hide |= {k.casefold() for k in found_skills(cwd) if k not in sk}
    # a server that is a catalog tool (Context7) is switched there
    of = {n: i["id"] for i in cat.values() for n in (i.get("mcp") or {})}
    c["tools"] = list(choice.get("tools") or []) + [of[n] for n in choice.get("mcp") or [] if n in of]
    c["mcp"] = [n for n in choice.get("mcp") or [] if n not in of]
    c["auto"] = bool(choice.get("auto")) or auto()
    c["ruled"] = bool(choice.get("ruled")) or any(cat[t].get("rules") for t in c["tools"] if t in cat)   # stays, for forget()
    c["role"] = choice.get("role") if choice.get("role") in roles() else PLAIN
    if choice.get("role") and c["role"] != choice["role"]:
        gone.append(f"role {choice['role']}")
    ok = {"tools": lambda x: x in cat and not missing(cat[x]) and not broken(cat[x]) and not loosened(cat[x], cwd),
          "skills": lambda x: x in sk and x not in owned, "mcp": lambda x: x in gs}
    for k, good in ok.items():
        want = [x for x in dict.fromkeys(c.get(k) or []) if isinstance(x, str)]
        c[k] = [x for x in want if good(x)]
        gone += [x for x in want if x not in c[k] and not (k == "skills" and x.casefold() in hide)]
    return c, gone


def build(choice, cwd):
    """The opencode config for a (cleaned) choice."""
    cat, gs = catalog(), global_servers()
    on = [cat[t] for t in choice["tools"]]
    allow = choice["skills"] + [i["skill"] for i in on if i.get("skill")]
    rules = [{"action": "skill", "resource": "*", "effect": "deny"}]
    rules += [{"action": "skill", "resource": s, "effect": "allow"} for s in dict.fromkeys(allow)]
    shell = [r for i in on for r in rules_of(i) if r.get("action") == "shell"]
    if shell:   # then your own shell rules again, in their order: the last match wins, so "ask" must not loosen a "deny" of yours
        rules += shell + [{**r, "action": "shell", "effect": "deny" if r.get("effect") == "deny" else "ask"}
                          for g in global_config() for r in rules_in(g) if hits(r, "shell")]
    rules += [{"action": a, "resource": "*", "effect": "deny"} for a in ("generate_image", "generate_video", "classify")]
    mcp = {n: OFF for n, d in gs.items() if n not in choice["mcp"] and is_on(d)}
    # the global entry applies as it is, unless it is switched off there
    mcp.update({n: {k: v for k, v in gs[n].items() if k not in ("enabled", "disabled")} for n in choice["mcp"] if not is_on(gs[n])})
    for i in on:
        mcp.update(item_servers(i))
    o = {"$schema": "https://opencode.ai/config.json", "permissions": unattended(rules) if choice.get("auto") else rules,
         "mcp": {"servers": mcp}}
    if (CATALOG / "skills").is_dir():
        o["skills"] = [str(CATALOG / "skills")]
    f = PROMPTS / f"{choice['role']}.md"
    if f.is_file():  # the role's master prompt replaces opencode's base prompt for the build agent
        o["agents"] = {"build": {"system": f.read_text()}}
    return o


# ---------- the files of one window

def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(value, f, indent=1)
    os.replace(tmp, path)               # a reader never sees half a file


@contextmanager
def locked(name="pick.lock"):
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / name, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def choice_file(out):
    return Path(f"{out}.choice")


def saved_file(session):
    if not re.fullmatch(r"ses_[A-Za-z0-9_-]+", session or ""):
        raise Refused(f"not a session id: {session!r}")
    return PICKS / f"{session}.json"


def load_saved(session):
    d = jsonc(saved_file(session)).get("oc_pick")
    return d if isinstance(d, dict) else None


def save(session, choice):
    write(saved_file(session), {"oc_pick": {k: choice.get(k, []) for k in KINDS}})


def start(out, choice, cwd):
    """Write both files of a window. Returns the cleaned choice and what was dropped."""
    c, gone = clean({**choice, "cwd": str(cwd), "since": int(time.time() * 1000)}, cwd)
    write(choice_file(out), c)
    write(out, build(c, cwd))
    return c, gone


def current(out, session=None):
    """This window's choice; if its file is lost or broken, the saved one of the chat on screen."""
    c = jsonc(choice_file(out))
    if isinstance(c.get("skills"), list) and c.get("cwd"):
        return c
    s = load_saved(session) if session else None
    if not s:
        raise Refused("This window's choice is lost. Close it and run: oc --pick -c")
    return {**s, "cwd": os.getcwd()}


def repair(out, session=None):
    """Rebuild the overlay if it is not what the choice says. Returns a message, or ""."""
    if not (CATALOG / "catalog.json").is_file():
        return ""                       # oc is being installed this moment
    c = current(out, session)
    c, gone = clean(c, c["cwd"])
    want = build(c, c["cwd"])
    if jsonc(out) == want and jsonc(choice_file(out)) == c:
        return ""
    write(choice_file(out), c)
    write(out, want)
    return f"Switched off, no longer available here: {', '.join(gone)}" if gone else "This window's settings did not match your choice, so oc put your choice back."


def rows(choice, cwd):
    """What the menu shows, in order."""
    cat, gs, ps = catalog(), global_servers(), project_servers(cwd)
    owned = {i.get("skill") for i in cat.values()}
    taken = {n for i in cat.values() for n in (i.get("mcp") or {})}
    out = []
    for i in cat.values():
        need = missing(i)
        note = "changed on disk: reinstall oc" if broken(i) else "needs " + ", ".join(n["cmd"] for n in need) if need else loosened(i, cwd)
        out.append({"kind": "tools", "id": i["id"], "about": i.get("about", ""), "on": i["id"] in choice["tools"], "note": note})
    import oc_match
    for s, f in skill_files(cwd).items():
        if s not in owned:
            out.append({"kind": "skills", "id": s, "about": oc_match.describe(f) if f else "opencode's own", "on": s in choice["skills"] if (p := set_by_project(s, cwd)) is None else p,
                        "note": "" if p is None else "set by this project"})
    for n in gs:
        if n not in taken and n not in ps:
            out.append({"kind": "mcp", "id": n, "about": gs[n].get("url") or "local server", "on": n in choice["mcp"], "note": ""})
    for n, d in ps.items():
        out.append({"kind": "mcp", "id": n, "about": "", "on": is_on(d), "note": "set by this project"})
    own_role = any(isinstance((c.get("agents") or {}).get("build"), dict) and "system" in c["agents"]["build"] for c in project_configs(cwd))
    for r in roles():
        out.append({"kind": "role", "id": r, "about": "", "on": r == choice["role"] and not own_role, "note": "this project sets its own" if own_role else ""})
    return out


def change(out, kind, name, on, session=None):
    """Switch one item. Returns (choice, message)."""
    with locked():
        c = current(out, session)
        cwd = c["cwd"]
        c, _ = clean(c, cwd)
        row = next((r for r in rows(c, cwd) if r["kind"] == kind and r["id"] == name), None)
        if not row:
            raise Refused(f"no such entry: {kind} {name}")
        if on and row["note"].startswith("needs"):
            raise Refused(f"{name} {row['note']}. Run: oc tools add {name}")
        if row["note"] and not row["note"].startswith("needs"):
            raise Refused(f"{name}: {row['note']}")
        msg = ""
        if kind == "role":
            if name != c["role"]:
                msg = "Role changed. The model reads the whole chat again at your next message."
            c["role"] = name
        else:
            c[kind] = [x for x in c[kind] if x != name] + ([name] if on else [])
            cat = catalog()
            if not on and not c["skills"] and not any(cat[t].get("skill") for t in c["tools"]):
                raise Refused("Keep at least one skill on: with none, the model has to read the whole chat again.")
        c, _ = clean(c, cwd)
        write(choice_file(out), c)
        write(out, build(c, cwd))
        if session:
            save(session, c)
        return c, msg


def forget(out):
    """Remove the "Allow always" answers of a window that had a tool with rules (REA): the tool's own, and the shell's given since
    it opened. opencode keeps them for the whole project, so later chats there would not ask any more. Returns how many."""
    c = jsonc(choice_file(out))
    if not c.get("ruled") or not Path(c.get("cwd", "")).is_dir():
        return 0
    api = [os.environ.get("OC_OPENCODE", "opencode"), "api", "--standalone"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("OPENCODE_CONFIG")}
    run = lambda *a: subprocess.run([*api, *a], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, cwd=c["cwd"], env=env)
    own = tuple(f"{n}_" for i in catalog().values() if i.get("rules") for n in item_servers(i) or [i["id"]])
    n = 0
    r = run("permission.saved.list")
    if r.returncode:
        raise Refused("opencode did not list the answers")
    for e in json.loads(r.stdout)["data"]:
        if e["action"].startswith(own) or e["action"] == "shell" and e["time"]["created"] >= c.get("since", 0):
            if run("permission.saved.remove", "--param", f"id={e['id']}").returncode:
                raise Refused("opencode kept one of the answers")
            n += 1
    return n


def end(out):
    """A window closed: forget() and its files. They stay if forget() fails, so the next start tries again."""
    n = forget(out)
    for f in (Path(out), choice_file(out)):
        f.unlink(missing_ok=True)
    return n


def sweep():
    """end() for windows that were killed: their files are still there, their oc is not. False if one has to wait."""
    ok = True
    for f in STATE.glob("pick-*.json.choice"):
        pid = f.name[5:-12]
        if pid.isdigit() and not Path(f"/proc/{pid}").exists():
            try:
                end(str(f)[:-7])
            except Exception:           # the others still get their turn
                ok = False
    return ok
