#!/usr/bin/env python3
"""oc-video: make one short clip with sound with the local video model through oc-gate, save it and print its path.

Run it through `oc video`, which starts the services and holds the oc session lock while it runs. It queues behind
other oc sessions in the gate, and they queue behind it: a full-size 5 s clip keeps the GPU busy for minutes.

  oc video --cast anna "Anna pours coffee in a bright kitchen"      a clip with a saved character, upright for phones
  oc video --aspect wide "a train crosses a bridge"                 for a TV or a computer screen
  oc video --ref mug.png "the mug slides across a table"            a clip with any picture as reference
  options: --seconds N (default 5, up to 10)  --draft (small and fast)  --full (slower model)
           --aspect phone|wide|square|portrait|3:4|4:3|cinema  --res small|medium|full  --size WxH  --seed N  -o FILE.mp4  --open
           --sound "rain, distant cars"  --prompt-file FILE (send this text as it is; pictures are <Picture 1>, ...)

The cast keeps people, places and things the same from clip to clip. Save each one once, then use it by name:
  oc video --add anna --kind person --ref face.png --ref body.png "38 years old, narrow face, auburn hair, yellow sweater"
  oc video --add kitchen --kind place --ref kitchen.png "small white kitchen, wooden counter, window on the left"
  oc video --list
A person needs a large, sharp face picture first, then a full-body one, both on a plain background.
Clips go to ~/Videos/oc unless -o is given; an existing file is never overwritten. The cast is in ~/Pictures/oc/cast.
"""
import argparse, base64, json, os, random, re, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request

GATE = os.environ.get("OC_GATE", "http://127.0.0.1:6262")
MODEL = os.environ.get("OC_VIDEO_MODEL", "h3-video")
CAST = os.path.expanduser(os.environ.get("OC_VIDEO_CAST", "~/Pictures/oc/cast"))
# width x height for each shape: full (the most the model is made for), medium, small. All sides are multiples of 32.
SHAPES = {"9:16": ((768, 1344), (640, 1120), (480, 864)), "16:9": ((1344, 768), (1120, 640), (864, 480)),
          "1:1": ((992, 992), (832, 832), (640, 640)), "4:5": ((896, 1120), (768, 960), (512, 640)),
          "3:4": ((864, 1152), (768, 1024), (576, 768)), "4:3": ((1152, 864), (1024, 768), (768, 576)),
          "21:9": ((1344, 576), (1120, 480), (896, 384))}
NAMES = {"phone": "9:16", "wide": "16:9", "square": "1:1", "portrait": "4:5", "cinema": "21:9"}
RES = ("full", "medium", "small")
PNG = b"\x89PNG\r\n\x1a\n"


def die(msg, code=1):
    print(f"oc video: {msg}", file=sys.stderr)
    sys.exit(code)


def picture(paths):
    """One upright PNG at most 1024 high; several pictures are joined side by side into one sheet."""
    if not shutil.which("magick"):
        die("pictures need ImageMagick (magick)", 2)
    for p in paths:
        if not os.path.isfile(p):
            die(f"no such file: {p}", 2)
    cmd = ["magick"]
    for p in paths:
        cmd += ["(", os.path.abspath(p) + "[0]", "-auto-orient", "-resize", "x1024" if len(paths) > 1 else "1344x1024>", ")"]
    r = subprocess.run(cmd + ["+append", "-strip", "png:-"], capture_output=True)
    if r.returncode or r.stdout[:8] != PNG:
        die(f"cannot read {', '.join(paths)}: {r.stderr.decode(errors='replace').strip()[:200]}", 2)
    return r.stdout


def named(name):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}", name):
        die("a cast name is one word: letters, digits, - and _", 2)


def add(name, kind, refs, look):
    named(name)
    d = os.path.join(CAST, name.lower())
    if not refs or not look:
        die('--add needs --ref FILE and a description, e.g. "38 years old, auburn hair, yellow sweater"', 2)
    if os.path.exists(d):
        die(f"{name} is already in the cast ({d}); choose another name, or move that folder away first", 2)
    png = picture(refs)
    os.makedirs(CAST, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".new-", dir=CAST)   # renamed when it is complete
    with open(os.path.join(tmp, "sheet.png"), "wb") as f:
        f.write(png)
    with open(os.path.join(tmp, "cast.json"), "w") as f:
        json.dump({"name": name, "kind": kind, "look": look, "pictures": len(refs)}, f, indent=1)
    os.chmod(tmp, 0o755)
    os.rename(tmp, d)
    print(d)


def saved():
    return sorted(n for n in (os.listdir(CAST) if os.path.isdir(CAST) else []) if re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", n) and os.path.isfile(os.path.join(CAST, n, "cast.json")))


def member(name):
    named(name)
    d = os.path.join(CAST, name.lower())
    try:
        c = json.load(open(os.path.join(d, "cast.json")))
        c["png"] = open(os.path.join(d, "sheet.png"), "rb").read()
        return c
    except (OSError, ValueError):
        die(f"no cast member {name!r} (saved: {', '.join(saved()) or 'none'})", 2)


def build(text, cast, sound):
    """The six-section reference prompt MiniMax-H3 is trained on."""
    defs, keep, looks, people = [], [], [], 0
    for i, c in enumerate(cast, 1):
        if c["kind"] == "person":
            people += 1
            sheet = ", a character sheet that shows the same single person twice, as a close portrait on the left and as a full figure on the right" if c["pictures"] > 1 else ""
            defs.append(f"<Subject {i}> is the one person in <Picture {i}>{sheet}: {c['look']}.")
            keep.append(f"<Subject {i}> (appears in [Shot 1]): fully_preserved - the facial identity, skin marks, eye colour, hair and clothing stay the same as in the reference picture for the whole shot.")
        else:
            what = "place" if c["kind"] == "place" else "object"
            defs.append(f"<Subject {i}> is the {what} in <Picture {i}>" + (f": {c['look']}." if c["look"] else "."))
            keep.append(f"<Subject {i}> (appears in [Shot 1]): fully_preserved - the shapes, colours, materials and details stay the same as in the reference picture.")
        if c["name"]:
            text, n = re.subn(rf"\b{re.escape(c['name'])}\b", f"<Subject {i}>", text, flags=re.I)
        else:
            n = 0
        if not n and c["kind"] != "person":
            text += f" The {'scene is' if c['kind'] == 'place' else 'video shows'} <Subject {i}>."
        elif not n:
            text = f"<Subject {i}>: {text}"
        if c["look"]:
            looks.append(f"<Subject {i}>: {c['look']}.")
    if text[-1] not in ".!?":
        text += "."
    count = "" if not people else (" Exactly one person is visible in the whole video." if people == 1 else f" Exactly {people} people are visible in the whole video, each only once.")
    face = " Faces stay large, sharp and clearly lit, and movements are calm and natural." if people else ""
    kind = "[reference generation] " if cast else ""
    return "\n\n".join([
        "subject_definitions:\n" + ("\n".join(defs) or "N/A"),
        f"summary:\n{kind}The target video is one continuous shot. {text}",
        "retention_analysis:\n" + ("\n".join(keep) or "N/A"),
        "detailed_description:\nThe target video is a realistic live-action film scene with natural skin texture and natural colours.\n"
        f"[Shot 1] {text} {' '.join(looks)}{count}{face}",
        "overall_soundscape:\n" + (sound or "Natural ambient sound that fits the scene and the actions in it."),
        "non_diegetic_music:\nN/A"]) + "\n"


def main():
    p = argparse.ArgumentParser(prog="oc video", formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__.split("\n\n", 1)[1])
    p.add_argument("prompt", nargs="*")
    p.add_argument("-c", "--cast", action="append", default=[], metavar="NAME")
    p.add_argument("-r", "--ref", action="append", default=[], metavar="FILE")
    p.add_argument("--add", metavar="NAME", help="save the --ref pictures as this cast member; the text describes it")
    p.add_argument("--kind", choices=("person", "place", "thing"), default="person")
    p.add_argument("--list", action="store_true", help="show the saved cast")
    p.add_argument("--seconds", type=float, default=5)
    p.add_argument("-a", "--aspect", default=os.environ.get("OC_VIDEO_ASPECT", "phone"), choices=(*NAMES, *SHAPES), metavar="SHAPE",
                   help="phone = 9:16 (default), wide = 16:9, square = 1:1, portrait = 4:5, 3:4, 4:3, cinema = 21:9")
    p.add_argument("--res", choices=RES, help="full (default; 768x1344 for a phone), medium (640x1120) or small (480x864)")
    p.add_argument("--size", metavar="WxH", help="an exact size instead of --aspect and --res")
    p.add_argument("--draft", action="store_true", help="small, in 6 steps: quick, for trying a prompt")
    p.add_argument("--full", action="store_true", help="the full model in 20 steps: over twice as slow; try it when a person comes out twice")
    p.add_argument("--seed", type=int)
    p.add_argument("--sound", default="", help="what is heard in the clip")
    p.add_argument("--prompt-file", metavar="FILE")
    p.add_argument("-o", "--output", metavar="FILE.mp4")
    p.add_argument("--open", action="store_true", help="play the clip when it is done")
    p.add_argument("--timeout", type=float, default=10800, help="seconds, including the wait in the gate queue")
    a = p.parse_args()
    text = " ".join(a.prompt).strip()
    if a.list:
        for n in saved():
            c = member(n)
            print(f"{c['name']:16} {c['kind']:7} {c['look']}")
        return 0
    if a.add:
        add(a.add, a.kind, a.ref, text)
        return 0
    if not text and not a.prompt_file:
        p.error("no prompt")
    if a.draft and a.full:
        p.error("--draft and --full do not go together")
    if not 1 <= a.seconds <= 10:
        p.error("--seconds is 1 to 10")
    frames = max(22, -(-(round(a.seconds * 24) - 5) // 17) * 17 + 5)
    if a.aspect not in NAMES and a.aspect not in SHAPES:   # argparse does not check a default from OC_VIDEO_ASPECT
        p.error(f"OC_VIDEO_ASPECT is one of {', '.join((*NAMES, *SHAPES))}")
    w, h = SHAPES[NAMES.get(a.aspect, a.aspect)][RES.index(a.res or ("small" if a.draft else "full"))]
    if a.size:
        if a.res:
            p.error("--size and --res do not go together")
        m = re.fullmatch(r"(\d+)[xX](\d+)", a.size)
        w, h = (int(m[1]), int(m[2])) if m else (0, 0)
        if not all(256 <= x <= 1344 and x % 32 == 0 for x in (w, h)) or w * h > 1344 * 768:
            p.error("--size is WxH, multiples of 32 from 256, at most 1344 a side and 768x1344 in all")
    cast = [member(n) for n in a.cast] + [{"name": "", "kind": "thing", "look": "", "pictures": 1, "png": picture([r])} for r in a.ref]
    if len(cast) > 9:
        p.error("at most 9 reference pictures")
    if a.prompt_file:
        try:
            prompt = open(a.prompt_file, encoding="utf-8").read()
        except OSError as e:
            die(str(e), 2)
    else:
        prompt = build(text, cast, a.sound)
    seed = a.seed if a.seed is not None else random.randrange(2**31)
    out = os.path.abspath(os.path.expanduser(a.output or f"~/Videos/oc/{time.strftime('%Y%m%d-%H%M%S')}-{seed}.mp4"))
    if not out.lower().endswith(".mp4"):
        p.error("-o must end in .mp4")
    if os.path.exists(out):
        die(f"{out} exists; not overwriting it", 2)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    body = {"prompt": prompt, "width": w, "height": h, "frames": frames, "steps": 6 if a.draft else 20 if a.full else 8, "seed": seed,
            "references": [base64.b64encode(c["png"]).decode() for c in cast]}
    req = urllib.request.Request(f"{GATE}/upstream/{MODEL}/v1/videos/generations", data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", "x-opencode-session": f"oc-video-{os.getpid()}",
                                          "x-oc-oneshot": "1"})
    print(f"[{w}x{h}, {frames / 24:.1f} s of video, seed {seed}; this takes minutes, Ctrl+C stops it]", file=sys.stderr)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=a.timeout) as r:
            mp4 = r.read()
    except urllib.error.HTTPError as e:
        die(f"HTTP {e.code}: {e.read().decode(errors='replace')[:700]}")
    except KeyboardInterrupt:
        die("stopped", 130)
    except Exception as e:
        die(f"{type(e).__name__}: {e}")
    if mp4[4:8] != b"ftyp":
        die("the server did not send an MP4")
    while True:
        try:
            with open(out, "xb") as f:
                f.write(mp4)
            break
        except FileExistsError:   # someone wrote it while the clip was made: keep both
            out = f"{out[:-4]}-new.mp4"
        except OSError as e:   # no space or no permission: do not throw minutes of work away
            print(f"oc video: cannot write {out} ({e.strerror}); saving it in the temporary folder", file=sys.stderr)
            fd, out = tempfile.mkstemp(prefix="oc-video-", suffix=".mp4")
            with open(fd, "wb") as f:
                f.write(mp4)
            break
    print(out)
    print(f"[{MODEL}: done in {(time.time() - t0) / 60:.1f} min incl. load/queue]", file=sys.stderr)
    if a.open:
        subprocess.Popen(["xdg-open", out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
