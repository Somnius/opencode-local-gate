#!/usr/bin/python3
"""Small GTK4 test window for the computer-use eval. Writes what was clicked/typed to a JSON file."""
import sys, json, gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib
mode, out, cfg = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
def done(d):
    json.dump(d, open(out, "w")); GLib.timeout_add(300, lambda: sys.exit(0))
app = Gtk.Application(application_id="local.cutest")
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
    else:
        box.append(Gtk.Label(label="Name:"))
        e = Gtk.Entry(); e.set_size_request(500, 60); box.append(e)
        s = Gtk.Button(label="Submit"); s.set_size_request(200, 70)
        s.connect("clicked", lambda _b: done({"text": e.get_text()})); box.append(s)
    w.present()
app.connect("activate", on_activate); app.run([])
