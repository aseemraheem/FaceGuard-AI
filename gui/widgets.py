"""Reusable styled widgets."""
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from gui.theme import *


def card(parent, **kw):
    return ctk.CTkFrame(parent, fg_color=CARD, corner_radius=16, border_width=1, border_color=BORDER, **kw)


def label(parent, text="", size=13, bold=False, color=TEXT, **kw):
    return ctk.CTkLabel(parent, text=text, text_color=color,
                        font=(FONT, size, "bold" if bold else "normal"), **kw)


def page_header(parent, title, subtitle=""):
    box = ctk.CTkFrame(parent, fg_color="transparent")
    label(box, title, 28, True).pack(anchor="w")
    if subtitle:
        label(box, subtitle, 13, color=MUTED).pack(anchor="w")
    return box


def button(parent, text, command, kind="primary", width=140, **kw):
    colors = {"primary": (ACCENT, ACCENT_DARK), "danger": (RED, "#B91C1C"),
              "ghost": (BORDER, "#34406A"), "gold": (GOLD, "#A8892B")}[kind]
    return ctk.CTkButton(parent, text=text, command=command, width=width, height=38, corner_radius=10,
                         fg_color=colors[0], hover_color=colors[1],
                         text_color="#0A0E1A" if kind == "gold" else "white",
                         font=(FONT, 13, "bold"), **kw)


def entry(parent, placeholder="", width=300, show=None):
    return ctk.CTkEntry(parent, placeholder_text=placeholder, width=width, height=40, corner_radius=10,
                        fg_color=SURFACE, border_color=BORDER, text_color=TEXT, show=show or "",
                        font=(FONT, 13))


def stat_card(parent, title, color):
    """Returns (frame, value_label)."""
    frame = card(parent)
    label(frame, title, 12, color=MUTED).pack(anchor="w", padx=18, pady=(16, 0))
    value = label(frame, "0", 36, True, color=color)
    value.pack(anchor="w", padx=18, pady=(0, 14))
    return frame, value


def make_table(parent, columns):
    """columns: list of (key, title, width). Returns a styled ttk.Treeview inside a frame."""
    style = ttk.Style()
    style.theme_use("clam")
    style.configure("FG.Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                    rowheight=32, borderwidth=0, font=(FONT, 10))
    style.configure("FG.Treeview.Heading", background=SURFACE, foreground=GOLD,
                    font=(FONT, 10, "bold"), relief="flat")
    style.map("FG.Treeview", background=[("selected", ACCENT_DARK)], foreground=[("selected", "white")])
    frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", style="FG.Treeview")
    for key, title, width in columns:
        tree.heading(key, text=title)
        tree.column(key, width=width, anchor="w")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
    scroll.pack(side="right", fill="y", pady=8, padx=(0, 4))
    tree.tag_configure("granted", foreground=GREEN)
    tree.tag_configure("denied", foreground=RED)
    tree.tag_configure("inactive", foreground=MUTED)
    return frame, tree


def ask_password(parent, title="Admin password", prompt="Enter your administrator password:"):
    """Modal dialog with a masked entry. Returns the text or None."""
    result = {"value": None}
    top = ctk.CTkToplevel(parent)
    top.title(title)
    top.geometry("380x220")
    top.configure(fg_color=BG)
    top.resizable(False, False)
    top.transient(parent)
    label(top, prompt, 13).pack(pady=(24, 10), padx=20)
    box = entry(top, "Password", 300, show="•")
    box.pack()

    def ok(_e=None):
        result["value"] = box.get()
        top.destroy()

    box.bind("<Return>", ok)
    row = ctk.CTkFrame(top, fg_color="transparent")
    row.pack(pady=20)
    button(row, "OK", ok, width=100).pack(side="left", padx=6)
    button(row, "Cancel", top.destroy, "ghost", width=100).pack(side="left", padx=6)
    top.after(150, lambda: (top.grab_set(), box.focus_set()))
    parent.wait_window(top)
    return result["value"]
