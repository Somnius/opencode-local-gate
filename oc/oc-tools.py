#!/usr/bin/env python3
"""oc tools: the tools you can switch on in /oc and oc --pick.

  oc tools                 list them, and what each still needs
  oc tools add NAME        install what NAME needs: its own files in ~/.local/share/oc, programs with your package manager (asks first)
  oc tools remove NAME     delete the files that add put in ~/.local/share/oc; programs stay
  oc tools check           are the shipped files unchanged and the installed ones the right version?

There is no separate update: the versions come with oc. After a newer oc, "add" replaces an older copy.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oc_session as S

MANAGERS = (("pacman", "arch", ["sudo", "pacman", "-S", "--needed"]), ("apt-get", "apt", ["sudo", "apt-get", "install"]), ("dnf", "dnf", ["sudo", "dnf", "install"]))


def say(*a):
    print("oc tools:", *a, file=sys.stderr)


def old(item):
    """The installed version if it is not the one this oc ships."""
    f = item.get("version_file")
    have = S.jsonc(S.fill(f)).get("version") if f else None
    return have if have and have != item["version"] else None


def programs(item):
    """Install missing programs. True if all are there afterwards."""
    need = [n for n in item.get("needs", []) if not shutil.which(n["cmd"])]
    if not need:
        return True
    names = ", ".join(n["cmd"] for n in need)
    first = {n["how"].split()[0] for n in need if "how" in n and not shutil.which(n["how"].split()[0])}
    if first:
        say(f"{item['id']} needs {names}, which is installed with {', '.join(first)}. Install that first, then run this again.")
        return False
    pm = next((m for m in MANAGERS if shutil.which(m[0])), None)
    cmds = [n["how"].split() for n in need if "how" in n]
    pkgs = [n[pm[1]] for n in need if pm and pm[1] in n]
    if pkgs:
        cmds.insert(0, pm[2] + pkgs)
    if len(pkgs) + sum("how" in n for n in need) < len(need):
        say(f"{item['id']} needs {names}. Install them with your package manager, then run this again.")
        return False
    say(f"{item['id']} needs {names}. This installs them:")
    for c in cmds:
        print("   ", " ".join(c), file=sys.stderr)
    if not sys.stdin.isatty():
        say("run that yourself, then run this again")
        return False
    if input("Run it now? [y/N] ").strip().lower() not in ("y", "yes"):
        return False
    for c in cmds:
        if subprocess.run(c).returncode:
            say("that failed:", " ".join(c))
            return False
    left = [n["cmd"] for n in need if not shutil.which(n["cmd"])]
    if left:
        say("still not found:", ", ".join(left))
    return not left


def files(item):
    """Run the item's install script. A copy of another version is kept until the new one works."""
    d, keep = S.DATA / item["id"], S.DATA / f"{item['id']}.old"
    if not item.get("install"):
        return True
    done = Path(S.fill(item["installed"]))
    if keep.exists() and not done.exists():
        shutil.rmtree(d, ignore_errors=True)    # an update that was cut off: the old copy is the good one
        keep.rename(d)
    if done.exists() and not old(item):
        return True
    S.DATA.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(keep, ignore_errors=True)
    if d.exists():
        d.rename(keep)
    say(f"installing {item['id']} ({item.get('size', '')}) in {d}")
    ok = subprocess.run([str(S.CATALOG / item["install"]), str(d)], stdin=subprocess.DEVNULL).returncode == 0
    if ok and done.exists():
        shutil.rmtree(keep, ignore_errors=True)
        return True
    shutil.rmtree(d, ignore_errors=True)
    if keep.exists():
        keep.rename(d)
    say(f"{item['id']} was not installed" + ("; the old copy is back" if d.exists() else ""))
    return False


def add(item):
    if S.broken(item):
        say(f"the files of {item['id']} are not the ones oc shipped: reinstall oc")
        return 1
    with S.locked("tools.lock"):
        if not (programs(item) and files(item)):
            return 1
    say(f"{item['id']} is ready. Switch it on with /oc in an opencode window, or at the start with: oc --pick")
    return 0


def remove(item):
    d = S.DATA / item["id"]
    if not item.get("install") or not d.is_dir():
        say(f"{item['id']} has no files of its own to remove")
        return 0
    with S.locked("tools.lock"):
        shutil.rmtree(d)
    say(f"removed {d}")
    return 0


def state(item):
    if S.broken(item):
        return "changed on disk: reinstall oc"
    if old(item):
        return f"version {old(item)}, oc ships {item['version']}: oc tools add {item['id']}"
    need = [n["cmd"] for n in item.get("needs", []) if not shutil.which(n["cmd"])]
    if item.get("installed") and not Path(S.fill(item["installed"])).exists():
        need.append(f"its files, {item.get('size', '')}")
    return f"needs {', '.join(need)}: oc tools add {item['id']}" if need else "ready"


def main(a):
    cat = S.catalog()
    if a and a[0] == "sums" and len(a) == 1:      # for whoever changes the catalog
        sums = {i["skill"]: S.folder_hash(S.CATALOG / "skills" / i["skill"]) for i in cat.values() if i.get("skill")}
        (S.CATALOG / "sums.json").write_text(json.dumps(sums, indent=1) + "\n")
    elif not a or a == ["list"]:
        for i in cat.values():
            print(f"{i['id']:<13}{i.get('about', '')}\n{'':<13}{state(i)}")
    elif a == ["check"]:
        bad = [i for i in cat.values() if S.broken(i) or old(i)]
        for i in bad:
            print(f"{i['id']}: {state(i)}")
        print(f"{len(cat) - len(bad)} of {len(cat)} are as shipped")
        return bool(bad)
    elif len(a) == 2 and a[0] in ("add", "remove"):
        if a[1] not in cat:
            say(f"no tool {a[1]!r}; there are: {', '.join(cat)}")
            return 2
        return (add if a[0] == "add" else remove)(cat[a[1]])
    else:
        print(__doc__, file=sys.stderr)
        return 0 if a and a[0] in ("-h", "--help") else 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
