"""Launch real apps (Chromium, LibreOffice) inside a cu sandbox, isolated from the live desktop:
fresh profile per launch, private D-Bus session, no portals, ozone platform matching the backend."""
import os, subprocess, tempfile
import cu

def _env(backend):
    e = cu.env_for(backend)
    e["GTK_USE_PORTAL"] = "0"; e["NO_AT_BRIDGE"] = "1"
    e.pop("DBUS_SESSION_BUS_ADDRESS", None)
    e["GDK_BACKEND"] = "x11" if backend == "x11" else "wayland"
    return e

def _prefix():
    # nice always; pin to CPUs only when asked (CU_CPUS="0-23"), since the right set depends on the machine
    cpus = os.environ.get("CU_CPUS")
    return (["taskset", "-c", cpus] if cpus else []) + ["nice", "-n", "10", "dbus-run-session", "--"]

def _spawn(backend, argv, env=None, prof=None):
    p = subprocess.Popen(_prefix() + argv, env=env or _env(backend), stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    p.cu_profile = prof
    return p

def chromium(backend, url):
    prof = tempfile.mkdtemp(prefix="cu-chromium-")
    oz = "x11" if backend == "x11" else "wayland"
    return _spawn(backend, ["chromium", f"--user-data-dir={prof}", f"--ozone-platform={oz}", "--no-first-run",
                            "--no-default-browser-check", "--disable-gpu", "--disable-features=Translate,MediaRouter",
                            "--password-store=basic", "--window-position=0,0", "--window-size=1600,1000",
                            "--force-device-scale-factor=1", f"--app={url}"], prof=prof)

LO_XCU = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="ShowTipOfTheDay" oor:op="fuse"><value>false</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="UseSystemFileDialog" oor:op="fuse"><value>false</value></prop></item>
<item oor:path="/org.openoffice.Setup/Product"><prop oor:name="ooSetupLastVersion" oor:op="fuse"><value>99.0</value></prop></item>
<item oor:path="/org.openoffice.Setup/Office"><prop oor:name="FirstStartWizardCompleted" oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Save/Document"><prop oor:name="WarnAlienFormat" oor:op="fuse"><value>false</value></prop></item>
<item oor:path="/org.openoffice.Office.Recovery/RecoveryInfo"><prop oor:name="Enabled" oor:op="fuse"><value>false</value></prop></item>
</oor:items>"""

def calc(backend, path):
    prof = tempfile.mkdtemp(prefix="cu-lo-")
    os.makedirs(os.path.join(prof, "user"), exist_ok=True)
    open(os.path.join(prof, "user", "registrymodifications.xcu"), "w").write(LO_XCU)
    e = _env(backend); e["SAL_USE_VCLPLUGIN"] = "gtk3"
    argv = ["soffice", f"-env:UserInstallation=file://{prof}", "--norestore", "--nologo", "--nofirststartwizard", "--calc", path]
    return _spawn(backend, argv, env=e, prof=prof)

def stop(p):
    import shutil, signal
    try: os.killpg(p.pid, signal.SIGTERM)
    except ProcessLookupError: pass
    try: p.wait(5)
    except subprocess.TimeoutExpired:
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass
    if getattr(p, "cu_profile", None):
        shutil.rmtree(p.cu_profile, ignore_errors=True)
