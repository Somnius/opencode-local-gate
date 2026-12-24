#!/usr/bin/env python3
"""oc-image: make or edit one picture with the local image model through oc-gate, save it and print its path.

Run it through `oc image`, which starts the services and holds the oc session lock while it runs (so the model is
unloaded after the last user). It queues behind other oc sessions in the gate, like `oc ask`.

  oc image "a red fox in snow"                 new picture, 1024x1024, 8 steps
  oc image --edit photo.jpg "make the mug green"   change a picture (its shape is kept, scaled to about 1 megapixel)
  options: -o FILE.png  --size WxH (multiples of 32)  --seed N  --full (35 steps, slower)  --open (show it)
Pictures go to ~/Pictures/oc unless -o is given; an existing file is never overwritten.
"""
import argparse, base64, json, os, random, re, shutil, subprocess, sys, time, urllib.error, urllib.request

GATE = os.environ.get("OC_GATE", "http://127.0.0.1:6262")
MODEL = os.environ.get("OC_IMAGE_MODEL", "qwen-image")
LORA = os.environ.get("OC_IMAGE_LORA", "chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors")
# the 8-step file's own schedule: shift exp(0.69355), the value in its ComfyUI workflow
SIGMAS = [1.0, 0.933358, 0.857192, 0.769302, 0.666756, 0.545554, 0.400096, 0.222292, 0.0]


def die(msg, code=1):
    print(f"oc image: {msg}", file=sys.stderr)
    sys.exit(code)


def load_reference(path):
    """The picture to edit, turned upright and scaled to at most about 1 megapixel -> (png bytes, width, height)."""
    if not os.path.isfile(path):
        die(f"no such file: {path}", 2)
    if not shutil.which("magick"):
        die("--edit needs ImageMagick (magick)", 2)
    r = subprocess.run(["magick", os.path.abspath(path) + "[0]", "-auto-orient", "-resize", "1048576@>", "-strip", "png:-"],
                       capture_output=True)
    if r.returncode or r.stdout[:8] != b"\x89PNG\r\n\x1a\n":
        die(f"cannot read {path} as a picture: {r.stderr.decode(errors='replace').strip()[:200]}", 2)
    w, h = int.from_bytes(r.stdout[16:20], "big"), int.from_bytes(r.stdout[20:24], "big")
    return r.stdout, *(max(256, round(x / 32) * 32) for x in (w, h))


def main():
    p = argparse.ArgumentParser(prog="oc image", description="Make or edit a picture with the local image model.")
    p.add_argument("prompt", nargs="+")
    p.add_argument("-e", "--edit", metavar="FILE", help="change this picture instead of making a new one")
    p.add_argument("-o", "--output", metavar="FILE.png")
    p.add_argument("--size", metavar="WxH", help="default 1024x1024, or the edited picture's shape")
    p.add_argument("--seed", type=int)
    p.add_argument("--full", action="store_true", help="35 steps instead of 8")
    p.add_argument("--open", action="store_true", help="show the picture when it is done")
    p.add_argument("--timeout", type=float, default=7200, help="seconds, including the wait in the gate queue")
    a = p.parse_args()
    prompt = " ".join(a.prompt).strip()
    if not prompt:
        p.error("no prompt")
    if "sd_cpp_extra_args" in prompt:
        p.error("the prompt cannot contain sd_cpp_extra_args")
    w = h = 1024
    ref = None
    if a.edit:
        ref, w, h = load_reference(a.edit)
    if a.size:
        m = re.fullmatch(r"(\d+)[xX](\d+)", a.size)
        w, h = (int(m[1]), int(m[2])) if m else (0, 0)
        if not all(256 <= x <= 2048 and x % 32 == 0 for x in (w, h)):
            p.error("--size is WxH, each a multiple of 32 from 256 to 2048")
    seed = a.seed if a.seed is not None else random.randrange(2**31)
    out = os.path.abspath(os.path.expanduser(a.output or f"~/Pictures/oc/{time.strftime('%Y%m%d-%H%M%S')}-{seed}.png"))
    if not out.lower().endswith(".png"):
        p.error("-o must end in .png")
    if os.path.exists(out):
        die(f"{out} exists; not overwriting it", 2)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    if a.full:
        extra = {"negative_prompt": " ", "sample_params": {"sample_method": "euler", "sample_steps": 35, "guidance": {"txt_cfg": 5.0}}}
    else:
        extra = {"lora": [{"path": LORA, "multiplier": 1.0}],
                 "sample_params": {"sample_method": "euler", "sample_steps": 8, "custom_sigmas": SIGMAS, "guidance": {"txt_cfg": 1.0}}}
    extra["seed"] = seed
    if ref:
        extra["ref_images"] = [base64.b64encode(ref).decode()]
    body = {"model": MODEL, "n": 1, "size": f"{w}x{h}", "output_format": "png",
            "prompt": f"{prompt} <sd_cpp_extra_args>{json.dumps(extra)}</sd_cpp_extra_args>"}
    req = urllib.request.Request(f"{GATE}/v1/images/generations", data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", "x-opencode-session": f"oc-image-{os.getpid()}",
                                          "x-oc-oneshot": "1"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=a.timeout) as r:
            d = json.load(r)
        png = base64.b64decode(d["data"][0]["b64_json"])
    except urllib.error.HTTPError as e:
        die(f"HTTP {e.code}: {e.read().decode(errors='replace')[:500]}")
    except Exception as e:
        die(f"{type(e).__name__}: {e}")
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        die("the server did not send a PNG")
    with open(out, "xb") as f:
        f.write(png)
    print(out)
    print(f"[{MODEL}: {w}x{h}, seed {seed}, {time.time() - t0:.1f} s incl. load/queue]", file=sys.stderr)
    if a.open:
        subprocess.Popen(["xdg-open", out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
