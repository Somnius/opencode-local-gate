oc: opencode on a local model, for Windows (test version)

This version has not been tried on a PC with a real graphics card yet. If you try it, please tell me how it went:
https://github.com/Somnius/oc-local-opencode/issues

You need
  1. opencode 2.6 or newer          https://opencode.ai
  2. llama.cpp for Windows          https://github.com/ggml-org/llama.cpp/releases
     For an NVIDIA card take llama-...-bin-win-cuda-...-x64.zip and the matching cudart-...zip,
     and unpack both into the same folder.
  3. a model as a .gguf file, for example from https://huggingface.co

Start
  Open a new window of Terminal or Command Prompt (from the Start menu) and type
     oc model add                   asks for llama-server.exe and the .gguf file
     oc ask "Say hello"             the first answer takes longer, because the model has to load
     oc                             opens opencode in the current folder

Every day
  oc status                         what is running, and how much memory is used
  oc unload                         free the graphics card now (it also happens after 5 minutes without a question)
  oc stop                           stop everything
  oc help                           all commands

Good to know
  - Nothing starts with Windows, and nothing listens outside your PC.
  - oc changes opencode's settings file only when you add or remove a model or choose the default one, and keeps
    a backup next to it. The uninstaller changes it only if you tick the box.
  - Pictures, video, --pick and the monitor are only in the Linux version for now.
  - Windows may warn about the setup, because it is not signed. To check your download, compare the result of
       certutil -hashfile oc-local-opencode-...-setup.exe SHA256
    with the .sha256 file next to it on the download page.
  - Uninstall it under Settings > Apps. Your model files are never deleted.
