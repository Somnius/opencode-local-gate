"""winsetup: what the installer and uninstaller of oc need Python for.
  path-add DIR | path-remove DIR   the user's PATH (NSIS would cut a long one)
  forget                           take oc's models out of opencode.json, then delete oc's own settings and logs"""
import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def same(a, b):
    def norm(p):
        return os.path.normcase(os.path.expandvars(p.strip().strip('"'))).rstrip("\\/")
    return norm(a) == norm(b)


def new_path(old, folder, add):
    """The PATH with folder added at the end, or without it. Everything else stays as it is, also empty entries."""
    parts = old.split(";") if old else []
    if not add:
        return ";".join(p for p in parts if not same(p, folder))
    if any(same(p, folder) for p in parts):
        return old
    return (old if not old or old.endswith(";") else old + ";") + folder


def edit_path(folder, add):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
        try:
            old, kind = winreg.QueryValueEx(k, "Path")
        except FileNotFoundError:
            old, kind = "", winreg.REG_EXPAND_SZ
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            raise SystemExit("the user's PATH has an unexpected type; it was not changed")
        new = new_path(old, folder, add)
        if new == old:
            return
        if new:
            winreg.SetValueEx(k, "Path", 0, kind, new)
        else:
            winreg.DeleteValue(k, "Path")       # it held nothing but ours
    # tell the desktop, so new windows see it without signing out
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, ctypes.c_wchar_p("Environment"), 2, 5000, None)


def forget():
    """0 when nothing of ours is left. opencode settings with comments are left to the user, that gives 1."""
    import oc
    left = 0
    for name in oc.model_names():
        left |= subprocess.call([sys.executable, "-I", str(oc.APP / "oc.py"), "model", "remove", name], stdin=subprocess.DEVNULL)
    for d in (oc.CONF, oc.STATE):
        shutil.rmtree(d, ignore_errors=True)
        left |= d.exists()
    return int(bool(left))


if __name__ == "__main__":
    if sys.argv[1:2] == ["forget"]:
        sys.exit(forget())
    if len(sys.argv) != 3 or sys.argv[1] not in ("path-add", "path-remove"):
        sys.exit(__doc__)
    edit_path(sys.argv[2], sys.argv[1] == "path-add")
