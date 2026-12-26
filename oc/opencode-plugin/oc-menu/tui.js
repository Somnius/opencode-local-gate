// /oc: change the skills, tools and role of a running `oc --pick` window. In a plain oc window it offers to reopen the chat.
// Only the screen part is here. oc-pick.py keeps the choice and writes the config file; opencode watches that file and uses
// the change from the next request on.
// Set by oc: OC_PICK_BIN (oc-pick.py), OC_PICK_FILE (this window's config file) or, in a plain window, OC_REOPEN.
import { execFile } from "node:child_process"
import fs from "node:fs"

const { OC_PICK_BIN: bin, OC_PICK_FILE: file, OC_REOPEN: reopen } = process.env
const GROUPS = { tools: "Tools", skills: "Skills", mcp: "MCP servers", role: "Role" }

const call = (...args) =>
  new Promise((resolve) =>
    execFile(bin, args.filter(Boolean), { timeout: 15000, maxBuffer: 1 << 24 }, (error, stdout) => {
      try { resolve(JSON.parse(stdout)) } catch { resolve({ error: error?.message ?? "oc gave no answer" }) }
    }),
  )

function setup(context) {
  const toast = (variant, message) => context.ui.toast.show({ title: "oc", variant, message })
  const [view, setView] = context.storage.memory("menu", { initial: { rows: [] } })
  const session = () => {
    const route = context.ui.router.current()
    return route.type === "session" ? context.data.session.root(route.sessionID) : undefined
  }
  const take = (answer) => {
    if (answer.rows) setView((draft) => { draft.rows = answer.rows })
    if (answer.error) toast("warning", answer.error)
    else if (answer.message) toast("info", answer.message)
    return !answer.error
  }

  let queue = Promise.resolve() // quick presses run one after the other
  const toggle = (value) => {
    queue = queue.then(async () => {
      const row = view.rows.find((r) => `${r.kind}:${r.id}` === value)
      if (row) take(await call("set", file, row.kind, row.id, row.on && row.kind !== "role" ? "off" : "on", session()))
    })
  }

  async function plain() {
    const id = session()
    if (!bin || !reopen) return toast("info", "This menu works in a window started with oc or oc --pick, not with --profile.")
    if (!id) return toast("info", "Send a first message, or start with: oc --pick")
    const yes = await context.ui.dialog.confirm({
      title: "Reopen this chat with the menu?",
      message: "This window can't change its skills and tools. oc can close it and open the same chat again in a window that can. A reply that is still being written stops.",
    })
    if (!yes) return
    fs.writeFileSync(reopen, id, { mode: 0o600 })
    context.keymap.dispatch("app.exit")
  }

  async function menu() {
    if (!file || !bin) return plain()
    if (!take(await call("menu", file, session()))) return
    await context.ui.dialog.select({
      title: "This window: space switches, enter closes",
      // A getter: opencode reads it again when `view` changes, so the marks update while the menu stays open.
      get options() {
        return view.rows.map((r) => ({
          value: `${r.kind}:${r.id}`, category: GROUPS[r.kind], title: `${r.on ? "[x]" : "[ ]"} ${r.id}`, description: r.note || r.about.slice(0, 90),
        }))
      },
      actions: [{ bind: "space", title: "on/off", onTrigger: toggle }],
    })
  }

  context.keymap.layer(() => ({
    mode: "global",
    commands: [{ id: "oc.menu", title: "Skills and tools (oc)", group: "oc", palette: true, slash: { name: "oc" }, run: () => void menu() }],
  }))
  if (!file || !bin) return
  // At the start of every answer: save a new chat's choice, and put the config file back if something else changed it.
  return context.data.on("session.execution.started", (event) => {
    queue = queue.then(async () => take(await call("check", file, context.data.session.root(event.data.sessionID))))
  })
}

export default { id: "oc.menu", setup }
