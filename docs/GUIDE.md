# Using oc: the easy guide

`oc` is one command for everything local: coding, quick questions, pictures and short clips. It loads the right model
when you ask for something and unloads it when you're done. If the GPU is busy, your request waits its turn.

| I want to | Type |
|---|---|
| code with the local model | `oc` |
| ask one question | `oc ask "what does EXDEV mean?"` |
| make a picture | `oc image "a red fox in snow"` |
| change a picture | `oc image --edit mug.jpg "make the mug green"` |
| make a short clip with sound | `oc video "a paper boat drifts down a rainy street"` |
| keep the same person in every clip | save them once, then `oc video --cast anna "Anna pours coffee"` ([how](#keep-a-person-place-or-thing-the-same)) |
| see what is running | `oc status` |
| free the GPU now | `oc unload` |

Every command explains itself with `--help`, for example `oc video --help`.

## 1. Set up

Install `oc` and one chat model first: [Install](../README.md#install) has the steps. That is all you need for coding
and `oc ask`.

Pictures and clips are optional extras. Run only the ones you want:

```
oc setup            # shows what you have and what is missing, changes nothing
oc setup image      # pictures: 15.2 GB
oc setup video      # clips: 33.3 GB
oc stop             # once, after a setup, so the new model is found
```

`oc setup` builds [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp), downloads the model files,
checks each one, and adds the model to your llama-swap config (it saves a backup of the old one). It asks
before it downloads, and if you stop it, running it again carries on.

- **Time:** building the engine can take 10 to 20 minutes, plus the download.
- **Space:** have about 25 GB free for pictures and 45 GB for clips.
- **Where the files go:** the folder that `models` names at the top of `~/.config/llama-swap/config.yaml`.

You need an NVIDIA card, git, cmake, curl, a C++ compiler and the CUDA toolkit. On Arch:
`sudo pacman -S git cmake gcc cuda curl imagemagick`. If you already have
another version of stable-diffusion.cpp in `~/.local/src/sd.cpp`, setup asks you to move that folder away first.

Tested on a 16 GB card with 64 GB of RAM only.

> **Read the licences first.** They belong to the models, not to this repo.
>
> - **Clips (MiniMax-H3):** the licence gives **no permission in the EU, the UK, South Korea or the US**. That covers
>   the clips you make too. [Licence](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE)
> - **Pictures (Qwen-Image-2.1):** non-commercial use only.
>   [Licence](https://huggingface.co/Qwen/Qwen-Image-2.1/blob/main/LICENSE)

## 2. Code

```
cd my-project
oc
```

The first message takes 15-30 seconds while the model loads. To use another model, type `/models` inside opencode.

`oc --pick` first asks what kind of session it is (coding, research, office files, browser...) and which tools and skills it
gets. `oc --pick -c` continues the last session with the same choices. Type `/oc` in the window to change them at any time.

`oc tools` shows the tools you can switch on. Some need a download first: `oc tools add office`.

For example, a spreadsheet:

```
oc tools add office      # once
oc --pick                # choose "office files"
```

Then ask for it: *"make report.xlsx from sales.csv, with a profit column and totals"*. All the tools are in the
[README](../README.md#tools).

## 3. Ask one question

```
oc ask "explain this error: Invalid cross-device link"
git diff | oc ask "review this"
oc ask -m qwen3.8-27b "same question, other model"
```

Only the answer goes to stdout, so it works in scripts too.

## 4. Pictures

```
oc image "a lighthouse at dusk, film photo"
oc image --size 1152x768 "a wide mountain valley"
oc image --edit room.jpg "paint the wall dark blue"
```

Pictures are saved in `~/Pictures/oc`, and the command prints the path. Add `--open` to see the picture right away.

- **Same picture again:** use the same prompt with the same `--seed`. The seed is in the file name.
- **Edits** can come out with too much contrast.

## 5. Clips

```
oc video --draft "a paper boat drifts down a rainy street"
oc video "a paper boat drifts down a rainy street" --sound "rain, distant thunder"
```

Start with `--draft`: it's smaller and much faster, so you can fix the prompt before you wait for the full size. A
full-size clip takes several minutes, and other `oc` requests wait until it's done. Ctrl+C stops it.

Clips are saved in `~/Videos/oc`. They are 5 seconds long unless you say otherwise (`--seconds`, up to 10).

### Shape and size

Clips are upright, for phone screens. Change that with `--aspect`:

| `--aspect` | Shape | For |
|---|---|---|
| `phone` (default) | 9:16 | phones, stories, reels |
| `portrait` | 4:5 | upright posts |
| `square` | 1:1 | square posts |
| `wide` | 16:9 | TV, computer, YouTube |
| `cinema` | 21:9 | extra wide |

`3:4` and `4:3` work too. `--res` sets how large the clip is: `full` (the default, 768x1344 on a phone), `medium`
(640x1120) or `small` (480x864). Smaller is faster. `full` is the most the model is made for.

```
oc video --aspect wide "a train crosses a stone bridge"
oc video --aspect square --res medium "a cat asleep on a windowsill"
```

To make another shape your default, put `export OC_VIDEO_ASPECT=wide` in your `~/.bashrc`.

### Keep a person, place or thing the same

Save it once, with a name:

```
oc video --add anna --ref face.png --ref body.png "38 years old, auburn hair, yellow sweater"
oc video --add kitchen --kind place --ref kitchen.png "small white kitchen, window on the left"
```

Then use the names in your prompts:

```
oc video --cast anna --cast kitchen "Anna pours coffee in the kitchen and smiles"
oc video --cast anna "Anna walks down a rainy street at night"
```

`oc video --list` shows everyone you've saved.

What makes it work:

- **Good pictures.** For a person, give a large, sharp face picture first and a full-body one second, both on a plain
  background. `oc image` can make them.
- **A short, exact description:** age, hair, clothes, marks on the skin.
- **Simple, calm actions.** One clip is one shot.
- **Only people who agreed to it.** Don't put someone in a clip without asking them.

### Tell a story

Make one clip per shot with the same cast, look at each one, and join them at the end:

```
oc video --add boat --kind thing --ref boat.png "small red wooden toy sailboat"
oc video --cast anna --cast boat -o 1.mp4 "Anna paints the boat at a workbench"
oc video --cast anna --cast boat -o 2.mp4 "Anna carries the boat along a beach"
printf "file '%s'\n" "$PWD"/[1-9].mp4 > list.txt
ffmpeg -f concat -safe 0 -i list.txt -c copy story.mp4
```

Use the same `--aspect` and `--res` for every shot, or they won't join. Try each shot with `--draft` first.

## 6. When something goes wrong

| What you see | What to do |
|---|---|
| Nothing happens for a while | `oc status`. Another request probably has the GPU and yours is waiting. |
| The same person appears twice in a clip | Try another `--seed`. If it keeps happening, use `--full`, the slower model (`oc setup video --full`, 11.4 GB more). |
| `HTTP 404` or an unknown model | Run `oc setup` to see what is missing, then `oc setup image` or `oc setup video`, then `oc stop` once. |
| Out of memory | Close programs that use the GPU, then try `--draft`. |
| The GPU gets hot | `oc guard on 71 60` pauses the work for a moment whenever the card reaches 71 °C. |
| Anything else | `oc log` shows what the services are doing. |

How the queue and the unloading work is in [`oc/README.md`](../oc/README.md).
