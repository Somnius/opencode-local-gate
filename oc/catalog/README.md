# The tools oc offers in `/oc` and `oc --pick`

`catalog.json` has one entry per tool. Nothing here runs until a tool is switched on.

| Field | Meaning |
|---|---|
| `id`, `about` | what the menu shows |
| `skill` | a folder in `skills/`; its checksum is in `sums.json`. A skill whose files changed is not offered |
| `mcp`, `mcp_file` | MCP servers in opencode's format, here or in a file that `install` writes |
| `rules` | permission rules. Where the project or an agent has a rule that would loosen them, the tool is not offered |
| `needs` | programs it needs, with the package's name for pacman, apt and dnf, or `how` to install it |
| `install`, `installed` | a script that gets one folder to create in `~/.local/share/oc/ID`, and a file that exists only when it is complete |

`@DATA@` is `~/.local/share/oc`, `@LIB@` is `~/.local/lib/oc`.

After a change to a skill: `oc-tools.py sums` writes the new checksums. `SOURCE` in a skill's folder says where it comes from.
