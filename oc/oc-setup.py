#!/usr/bin/env python3
"""oc-setup: get everything `oc image` and `oc video` need. Run it as `oc setup`.

  oc setup                 what is installed and what is missing (changes nothing)
  oc setup image           pictures: the engine, 15.2 GB of model files and the llama-swap entry
  oc setup video           clips: the engine, 33.3 GB of model files and the llama-swap entry
  oc setup video --full    also the full video model (11.4 GB more), for `oc video --full`
  options: --yes (do not ask; the licence question still needs --accept-licence)  --engine-only

The engine is stable-diffusion.cpp, built with CUDA from a fixed commit in ~/.local/src/sd.cpp. Every model file is
checked against a fixed sha256. A stopped download carries on where it was. Files that are already there are kept.
Needs git, cmake, a C++ compiler, the CUDA toolkit (nvcc) and curl. No root.
"""
import argparse, hashlib, os, re, shutil, subprocess, sys, time

HOME = os.path.expanduser("~")
# the llama-swap entries expect this folder; the variables are for the tests
SRC = os.environ.get("OC_SD_SRC", f"{HOME}/.local/src/sd.cpp")
CONFIG = os.environ.get("OC_SWAP_CONFIG", f"{HOME}/.config/llama-swap/config.yaml")
SHIPPED = os.environ.get("OC_SWAP_SHIPPED", os.path.join(os.path.dirname(os.path.abspath(__file__)), "llama-swap.yaml"))
REPO, COMMIT = "https://github.com/leejet/stable-diffusion.cpp", "d38b39e93e556918208dbebd7c749d957ade1ed8"
OMNI, H3 = "chatrlabs/Qwen-Image-2.1-Uncensored-Omni", "MiniMaxAI/MiniMax-H3-Ref2VA"   # folders under the models folder
Q, V = "chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized", "Qwen/Qwen3-VL-8B-Instruct-GGUF"
FILES = {   # (Hugging Face repo, path in it, bytes, sha256)
    "image": [(Q, "omni_v0.2/qwen-image-2.1-omni-v0.2-Q8_0.gguf", 7687183136, "c69516ebaacf40eb93c42befd1066e8890aab1e86305110824865a5869dd3163"),
              (Q, "omni_v0.2/chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors", 671150696, "cc3ede9ea9c73f37c599a1de3f19406c5a243ea0646a5efe7123d5ae8e8c2aa4"),
              ("Comfy-Org/Qwen-Image-2.1", "vae/qwen_image_2.1_vae_bf16.safetensors", 675509688, "bb21f7473051e1ac368515dd3f2e15cd44d7a11748ee8823e1ddca3e4876b7c9"),
              (V, "Qwen3VL-8B-Instruct-Q4_K_M.gguf", 5027784800, "67d1659bfe71b89d50b45a4ad1a9e5b997e5bb16ce5da66a6a6167abd569e9e2"),
              (V, "mmproj-Qwen3VL-8B-Instruct-F16.gguf", 1159029824, "ca524100ebf825c9a870db1c580d03879e0da0ab2541697e2458e64891cf9d38")],
    "video": [("VideoRebirthAI/hyperflow-h3-flash", "ref2va_gguf/minimax_h3_ref2va_hyperflow_flash_14b-Q4_K_M.gguf", 9220352512, "a6b3018230cfcc35c552d7c2b2c5533fe37067f03f413ce7f9ddf7fcdea6ec2d"),
              ("leejet/MiniMax-H3-GGUF", "qwen3vl_32b_minimax_h3-Q4_K_M.gguf", 18218065024, "11e6efe70a57ce7f4838c47bdbd1a1c4b8ce10e2b7747f1b065990b70f4b05fc"),
              ("Comfy-Org/MiniMax-H3", "vae/minimax_h3_video_vae_fp16.safetensors", 5207808496, "7c1f131492e7eddacaac9069a61b81bdd39de5cc96561e677c5eab1cdce5e522"),
              ("Comfy-Org/MiniMax-H3", "vae/minimax_h3_audio_vae_fp32.safetensors", 605254808, "8e505d95dd1561d47abd43d4238fd40d9bb1ae9e147ed0a4cba778d76ae4db48")],
    "full": [("leejet/MiniMax-H3-GGUF", "minimax_h3_ref2va_pruned-Q4_K_M.gguf", 11420663904, "9ca1aef9f4609a56c2c751484013e1b20fe352f892122e5ab0a428fb95a7956e")]}
ENTRY = {"image": "qwen-image", "video": "h3-video"}
LICENCE = {
    "image": "Qwen-Image-2.1 is under the Qwen Research licence: non-commercial use only.\n  https://huggingface.co/Qwen/Qwen-Image-2.1/blob/main/LICENSE",
    "video": "MiniMax-H3's licence gives NO permission in the European Union, the United Kingdom, South Korea or the United States,\n"
             "  and it covers the clips too: they may not be used or shown there. Elsewhere it has its own conditions.\n"
             "  https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE"}


def die(msg):
    sys.exit(f"oc setup: {msg}")


def run(cmd, **k):
    if subprocess.run(cmd, **k).returncode:
        die(f"failed: {' '.join(cmd)}")


def models_dir():
    """The `models` macro of the llama-swap config, so files land where the entries look for them."""
    if not os.path.isfile(CONFIG):
        die(f"no {CONFIG}; install oc first (oc/install.sh)")
    m = re.search(r'^\s+"?models"?:\s*"?([^"\n#]+)', open(CONFIG).read().split("\nmodels:")[0], re.M)
    if not m:
        die(f'{CONFIG} has no "models" macro (see config.yaml.shipped)')
    d = m[1].strip().replace("${env.HOME}", HOME)
    if "${" in d or not os.path.isabs(d):
        die(f'cannot work out the models folder from "models": "{d}" in {CONFIG}; write it there as a full path')
    return d


def folder(kind):
    return os.path.join(models_dir(), OMNI if kind == "image" else H3)


def missing(kind):
    return [f for f in FILES[kind] if not (os.path.isfile(p := os.path.join(folder(kind), os.path.basename(f[1]))) and os.path.getsize(p) == f[2])]


def built():
    return all(os.access(f"{SRC}/build/bin/{b}", os.X_OK) for b in ("sd-cli", "sd-server"))


def commit():
    return subprocess.run(["git", "-C", SRC, "rev-parse", "-q", "--verify", "HEAD"], capture_output=True, text=True).stdout.strip() if os.path.isdir(f"{SRC}/.git") else ""


def has_engine():
    return built() and commit() == COMMIT


def has_entry(kind):
    return bool(re.search(rf'^  "?{ENTRY[kind]}"?:', open(CONFIG).read(), re.M))


def status():
    print(f"engine (stable-diffusion.cpp): {'ready' if has_engine() else 'another version than the tested one, in ' + SRC if built() else 'missing'}")
    for k, name in (("image", "oc image"), ("video", "oc video"), ("full", "oc video --full")):
        m = missing(k)
        s = "files ready" if not m else f"{len(m)} of {len(FILES[k])} files missing ({sum(f[2] for f in m) / 1e9:.1f} GB)"
        if k in ENTRY:
            s += ", llama-swap entry " + ("ready" if has_entry(k) else "missing")
        print(f"{name}: {s}")


def engine():
    if has_engine():
        return print("engine: already built")
    nvcc = shutil.which("nvcc") or next((p for p in ("/opt/cuda/bin/nvcc", "/usr/local/cuda/bin/nvcc") if os.access(p, os.X_OK)), None)
    need = [t for t in ("git", "cmake", "c++", "curl") if not shutil.which(t)] + ([] if nvcc else ["nvcc (the CUDA toolkit)"])
    if need:
        die(f"install these first: {', '.join(need)}   (Arch: sudo pacman -S git cmake gcc cuda curl)")
    if commit() not in ("", COMMIT):   # someone's own clone: never switch it to another commit
        die(f"{SRC} has another version of stable-diffusion.cpp than the one tested here. Move that folder away and run this again.")
    if not os.path.isdir(f"{SRC}/.git"):
        if os.path.exists(SRC) and os.listdir(SRC):
            die(f"{SRC} exists and is not a git clone; move it away first")
        run(["git", "init", "-q", SRC])
        run(["git", "-C", SRC, "remote", "add", "origin", REPO])
    if commit() != COMMIT:
        run(["git", "-C", SRC, "fetch", "-q", "--depth", "1", "origin", COMMIT])
        run(["git", "-C", SRC, "checkout", "-q", COMMIT])
    run(["git", "-C", SRC, "submodule", "update", "-q", "--init", "--recursive", "--depth", "1"])
    log = f"{SRC}/oc-build.log"
    print(f"engine: building, this can take 10 to 20 minutes (log: {log})", flush=True)
    jobs = str(max(1, (os.cpu_count() or 4) * 3 // 4))
    steps = [["nice", "-n", "10", "cmake", "-S", SRC, "-B", f"{SRC}/build", "-DCMAKE_BUILD_TYPE=Release", "-DSD_CUDA=ON", "-DSD_SERVER_BUILD_FRONTEND=OFF",
         f"-DCMAKE_CUDA_COMPILER={nvcc}", "-DCMAKE_CUDA_ARCHITECTURES=native"],
             ["nice", "-n", "10", "cmake", "--build", f"{SRC}/build", "-j", jobs, "--target", "sd-cli", "sd-server"]]
    with open(log, "wb") as f:
        for s in steps:
            if subprocess.run(s, stdout=f, stderr=subprocess.STDOUT).returncode:
                die(f"the build failed; the end of {log}:\n" + "".join(open(log, errors="replace").readlines()[-15:]))
    if not has_engine():
        die(f"the build finished without sd-cli and sd-server in {SRC}/build/bin")
    print("engine: built")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 24):
            h.update(b)
    return h.hexdigest()


def fetch(kind):
    d = folder(kind); os.makedirs(d, exist_ok=True)
    new = missing(kind)
    for f in FILES[kind]:
        if f not in new:
            p = os.path.join(d, os.path.basename(f[1]))
            print(f"check {os.path.basename(p)}", flush=True)
            if sha256(p) != f[3]:
                die(f"{p} is not the expected file (wrong sha256); move it away and run this again")
    for repo, path, size, sha in new:
        out = os.path.join(d, os.path.basename(path)); part = out + ".part"
        if os.path.exists(out):
            die(f"{out} is there but has another size than expected; move it away and run this again")
        if os.path.exists(part) and os.path.getsize(part) > size:
            die(f"{part} is larger than the real file; delete it and run this again")
        print(f"get {os.path.basename(path)} ({size / 1e9:.1f} GB)", flush=True)
        if not (os.path.isfile(part) and os.path.getsize(part) == size):
            run(["curl", "-fL", "--progress-bar", "--retry", "5", "-C", "-", "-o", part, f"https://huggingface.co/{repo}/resolve/main/{path}"])
        if sha256(part) != sha:
            die(f"{part} has the wrong sha256: it was changed upstream or damaged on the way. Delete it to try again.")
        os.rename(part, out)


def entry(kind):
    """Copy this model's block from the shipped config to the top of the user's `models:` list, after a backup."""
    if has_entry(kind):
        return print(f"llama-swap: {ENTRY[kind]} is already in {CONFIG}")
    m = re.search(rf'^  "{ENTRY[kind]}":.*\n(?:(?:    .*)?\n)+', open(SHIPPED).read(), re.M)
    text = open(CONFIG).read()
    if not m or not re.search(r'^models:[ \t]*\n(?:[ \t]*(?:#.*)?\n)*  "?[^\s#]', text, re.M):   # the models must be indented by 2 spaces, like the block
        die(f"could not add {ENTRY[kind]} to {CONFIG}; copy its block from {SHIPPED} by hand")
    lacking = [x for x in set(re.findall(r"\$\{(\w+)\}", m[0])) - {"PORT"} if not re.search(rf'^\s+"?{x}"?:', text.split("\nmodels:")[0], re.M)]
    if lacking:
        die(f"{CONFIG} has no macro {', '.join(lacking)}; copy it from {SHIPPED} first")
    backup = f"{CONFIG}.bak-{time.strftime('%Y%m%d-%H%M%S')}-{kind}"
    shutil.copy2(CONFIG, backup)
    with open(CONFIG + ".new", "w") as f:
        f.write(re.sub(r"^models:[ \t]*\n", lambda x: x[0] + m[0], text, count=1, flags=re.M))
    os.replace(CONFIG + ".new", CONFIG)
    print(f"llama-swap: added {ENTRY[kind]} (old config: {backup})")
    return True


def main():
    p = argparse.ArgumentParser(prog="oc setup", formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__.split("\n\n", 1)[1])
    p.add_argument("what", nargs="?", choices=("image", "video"))
    p.add_argument("--full", action="store_true")
    p.add_argument("--engine-only", action="store_true")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--accept-licence", action="store_true")
    a = p.parse_args()
    if a.engine_only:
        return engine()
    if not a.what:
        if a.full:
            p.error("--full goes with video")
        return status()
    if a.full and a.what != "video":
        p.error("--full goes with video")
    kinds = [a.what] + (["full"] if a.full else [])
    todo = sum(f[2] - (os.path.getsize(p) if os.path.isfile(p := os.path.join(folder(k), os.path.basename(f[1])) + ".part") else 0) for k in kinds for f in missing(k))
    where = folder(a.what)
    probe = where
    while not os.path.isdir(probe):
        probe = os.path.dirname(probe)
    free = shutil.disk_usage(probe).free
    if not shutil.which("nvidia-smi") or subprocess.run(["nvidia-smi", "-L"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        die("no NVIDIA graphics card found (nvidia-smi); pictures and clips need one")
    if any(missing(k) for k in kinds):
        print(f"Licence:\n  {LICENCE[a.what]}")
        if not a.accept_licence and input("Does it allow your use, and do you accept it? Type yes: ").strip().lower() != "yes":
            die("stopped, nothing changed")
        if free < todo + 5e9:
            die(f"needs {todo / 1e9:.1f} GB plus some room in {where}; {free / 1e9:.1f} GB free")
        if not a.yes and input(f"Download {todo / 1e9:.1f} GB to {where}? [y/N] ").strip().lower() not in ("y", "yes"):
            die("stopped, nothing changed")
    engine()
    for k in kinds:
        fetch(k)
    if entry(a.what):
        print("run `oc stop` once so llama-swap reads the new config" )
    if not shutil.which("magick"):
        print("note: reference pictures and picture edits also need ImageMagick (magick)")
    print(f'done. Try: oc {a.what} "a red fox in snow"')


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        die("stopped; run it again to carry on")
