from tkinter import messagebox

import customtkinter as ctk

from database import DatabaseError
from gui.theme import *
from gui.widgets import button, entry, make_table, page_header


class UsersPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.rowconfigure(2, weight=1)
        self.columnconfigure(0, weight=1)
        page_header(self, "Manage Users", "Activate, deactivate or delete authorised users").grid(
            row=0, column=0, sticky="w", pady=(0, 12))
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.search = entry(bar, "Search by name or ID...", 280)
        self.search.pack(side="left")
        self.search.bind("<KeyRelease>", lambda _e: self.refresh())
        button(bar, "Delete", self.delete, "danger", width=100).pack(side="right")
        button(bar, "Activate", lambda: self.set_active(True), "ghost", width=110).pack(side="right", padx=8)
        button(bar, "Deactivate", lambda: self.set_active(False), "ghost", width=110).pack(side="right")
        frame, self.tree = make_table(self, [("id", "User ID", 140), ("name", "Full name", 260),
                                              ("status", "Status", 110), ("created", "Registered", 180)])
        frame.grid(row=2, column=0, sticky="nsew")

    def on_show(self):
        self.refresh()

    def on_hide(self):
        pass

    def refresh(self):
        try:
            users = self.app.services.db.list_users(self.search.get())
        except DatabaseError as exc:
            self.app.error(str(exc))
            return
        self.tree.delete(*self.tree.get_children())
        for u in users:
            self.tree.insert("", "end", iid=str(u["id"]), tags=("" if u["is_active"] else "inactive",),
                             values=(u["person_id"], u["full_name"], "Active" if u["is_active"] else "Deactivated",
                                     u["created_at"]))

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select a user", "Please select a user in the table first.")
            return None
        return int(sel[0])

    def set_active(self, active: bool):
        uid = self._selected()
        if uid is None:
            return
        try:
            self.app.services.db.set_user_active(uid, active)
        except DatabaseError as exc:
            self.app.error(str(exc))
        self.refresh()

    def delete(self):
        uid = self._selected()
        if uid is None:
            return
        name = self.tree.item(str(uid), "values")[1]
        if messagebox.askyesno("Delete user", f"Permanently delete '{name}' and their face data?\n"
                                              "Access history entries are kept."):
            try:
                self.app.services.db.delete_user(uid)
            except DatabaseError as exc:
                self.app.error(str(exc))
            self.refresh()
