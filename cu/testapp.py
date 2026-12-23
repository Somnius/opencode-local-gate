#!/usr/bin/python3
"""Small GTK4 test window for the computer-use eval. Writes what was clicked/typed to a JSON file."""
import sys, json, gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Gio, GLib
mode, out, cfg = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
def done(d):
    json.dump(d, open(out, "w")); GLib.timeout_add(300, lambda: sys.exit(0))
app = Gtk.Application(application_id="local.cutest", flags=Gio.ApplicationFlags.NON_UNIQUE)
def on_activate(a):
    w = Gtk.ApplicationWindow(application=a, title="CU test")
    w.set_default_size(1500, 900)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=30, margin_top=50, margin_start=50, margin_end=50)
    w.set_child(box)
    if mode == "button":
        g = Gtk.Grid(column_spacing=40, row_spacing=40)
        for i, lab in enumerate(cfg["labels"]):
            b = Gtk.Button(label=lab); b.set_size_request(220, 80)
            b.connect("clicked", lambda _b, l=lab: done({"clicked": l}))
            g.attach(b, i % 3, i // 3, 1, 1)
        box.append(g)
    elif mode == "checkbox":
        st = {}
        for lab in cfg["labels"]:
            c = Gtk.CheckButton(label=lab); st[lab] = False
            c.connect("toggled", lambda cb, l=lab: st.__setitem__(l, cb.get_active())); box.append(c)
        s = Gtk.Button(label="Submit"); s.set_size_request(200, 70)
        s.connect("clicked", lambda _b: done({"state": st})); box.append(s)
    elif mode == "form":
        # multi-step: name + checkboxes + Submit, then a modal confirm window (Save / Cancel)
        box.append(Gtk.Label(label="Name:"))
        e = Gtk.Entry(); e.set_size_request(500, 60); box.append(e)
        st = {}
        for lab in cfg["labels"]:
            c = Gtk.CheckButton(label=lab); st[lab] = False
            c.connect("toggled", lambda cb, l=lab: st.__setitem__(l, cb.get_active())); box.append(c)
        s = Gtk.Button(label="Submit"); s.set_size_request(200, 70); box.append(s)
        def confirm(_b):
            d = Gtk.Window(title="Confirm", transient_for=w, modal=True); d.set_default_size(500, 220)
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20, margin_top=30, margin_start=30, margin_end=30)
            v.append(Gtk.Label(label="Save this entry?"))
            hb = Gtk.Box(spacing=20)
            for lab in ("Cancel", "Save"):
                b2 = Gtk.Button(label=lab); b2.set_size_request(180, 60)
                b2.connect("clicked", lambda _x, l=lab: (done({"text": e.get_text(), "state": st, "dialog": l}) if l == "Save" else d.close()))
                hb.append(b2)
            v.append(hb); d.set_child(v); d.present()
        s.connect("clicked", confirm)
    elif mode == "tabs":
        # multi-step: switch tab, toggle a switch-like checkbox, press Apply
        nb = Gtk.Notebook(); st = {}
        for tab, items in (("General", ["Autosave", "Show hints"]), ("Display", ["Dark mode", "Large text"]), ("Network", ["Use proxy", "Offline mode"])):
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20, margin_top=30, margin_start=30)
            for lab in items:
                c = Gtk.CheckButton(label=lab); st[lab] = False
                c.connect("toggled", lambda cb, l=lab: st.__setitem__(l, cb.get_active())); v.append(c)
            nb.append_page(v, Gtk.Label(label=tab))
        nb.set_size_request(1000, 400); box.append(nb)
        a2 = Gtk.Button(label="Apply"); a2.set_size_request(200, 70)
        a2.connect("clicked", lambda _b: done({"state": st})); box.append(a2)
    else:
        box.append(Gtk.Label(label="Name:"))
        e = Gtk.Entry(); e.set_size_request(500, 60); box.append(e)
        s = Gtk.Button(label="Submit"); s.set_size_request(200, 70)
        s.connect("clicked", lambda _b: done({"text": e.get_text()})); box.append(s)
    w.present()
app.connect("activate", on_activate); app.run([])
