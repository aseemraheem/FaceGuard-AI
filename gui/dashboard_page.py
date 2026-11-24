import customtkinter as ctk

from database import DatabaseError
from gui.theme import *
from gui.widgets import card, label, make_table, page_header, stat_card


class DashboardPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.columnconfigure((0, 1, 2), weight=1, uniform="s")
        self.rowconfigure(2, weight=1)
        page_header(self, "Dashboard", "Overview of your access control system").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 16))
        c1, self.v_users = stat_card(self, "REGISTERED USERS", GOLD)
        c2, self.v_granted = stat_card(self, "ACCESS GRANTED", GREEN)
        c3, self.v_denied = stat_card(self, "ACCESS DENIED", RED)
        for i, c in enumerate((c1, c2, c3)):
            c.grid(row=1, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0 if i == 2 else 8), pady=(0, 16))
        box = card(self)
        box.grid(row=2, column=0, columnspan=3, sticky="nsew")
        label(box, "Recent activity", 16, True).pack(anchor="w", padx=18, pady=(14, 6))
        frame, self.tree = make_table(box, [("time", "Time", 150), ("name", "User", 180), ("result", "Result", 90),
                                            ("method", "Method", 120), ("reason", "Details", 400)])
        frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    def on_show(self):
        try:
            s = self.app.services.db.get_stats()
            self.v_users.configure(text=f"{s['total_users']}")
            self.v_granted.configure(text=str(s["granted"]))
            self.v_denied.configure(text=str(s["denied"]))
            self.tree.delete(*self.tree.get_children())
            for r in self.app.services.db.query_logs(limit=15):
                self.tree.insert("", "end", tags=(r["result"].lower(),), values=(
                    r["timestamp"], r["full_name"] or "—", r["result"], r["method"], r["reason"] or ""))
        except DatabaseError as exc:
            self.app.error(str(exc))

    def on_hide(self):
        pass
