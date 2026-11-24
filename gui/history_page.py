import csv
from tkinter import filedialog, messagebox

import customtkinter as ctk

from database import DatabaseError
from gui.theme import *
from gui.widgets import button, entry, make_table, page_header


class HistoryPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.rows = []
        self.rowconfigure(2, weight=1)
        self.columnconfigure(0, weight=1)
        page_header(self, "Access History", "Every authentication attempt is recorded").grid(
            row=0, column=0, sticky="w", pady=(0, 12))
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.search = entry(bar, "Search name, ID or reason", 240)
        self.search.pack(side="left")
        self.result = ctk.CTkOptionMenu(bar, values=["ALL", "GRANTED", "DENIED"], width=110, height=40,
                                        fg_color=SURFACE, button_color=BORDER, command=lambda _v: self.refresh())
        self.result.pack(side="left", padx=8)
        self.d_from = entry(bar, "From YYYY-MM-DD", 150)
        self.d_from.pack(side="left")
        self.d_to = entry(bar, "To YYYY-MM-DD", 150)
        self.d_to.pack(side="left", padx=8)
        button(bar, "Apply", self.refresh, width=80).pack(side="left")
        button(bar, "Reset", self.reset, "ghost", width=80).pack(side="left", padx=6)
        button(bar, "Export CSV", self.export, "gold", width=110).pack(side="right")
        frame, self.tree = make_table(self, [("time", "Time", 150), ("name", "User", 170), ("id", "User ID", 100),
                                              ("result", "Result", 90), ("method", "Method", 120),
                                              ("reason", "Reason", 330), ("dist", "Distance", 80)])
        frame.grid(row=2, column=0, sticky="nsew")

    def on_show(self):
        self.refresh()

    def on_hide(self):
        pass

    def reset(self):
        for e in (self.search, self.d_from, self.d_to):
            e.delete(0, "end")
        self.result.set("ALL")
        self.refresh()

    def refresh(self):
        try:
            self.rows = self.app.services.db.query_logs(self.search.get(), self.result.get(),
                                                        self.d_from.get().strip(), self.d_to.get().strip())
        except DatabaseError as exc:
            self.app.error(str(exc))
            return
        self.tree.delete(*self.tree.get_children())
        for r in self.rows:
            d = f"{r['distance']:.3f}" if r["distance"] is not None else ""
            self.tree.insert("", "end", tags=(r["result"].lower(),), values=(
                r["timestamp"], r["full_name"] or "—", r["person_id"] or "—", r["result"], r["method"],
                r["reason"] or "", d))

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            initialfile="access_history.csv")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["timestamp", "name", "user_id", "result", "method", "reason", "distance"])
                for r in self.rows:
                    w.writerow([r["timestamp"], r["full_name"], r["person_id"], r["result"], r["method"],
                                r["reason"], r["distance"]])
            messagebox.showinfo("Export", f"Exported {len(self.rows)} rows.\nThe file contains personal data - store it safely.")
        except OSError as exc:
            self.app.error(f"Could not write the file: {exc}")
