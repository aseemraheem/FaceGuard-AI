"""Admin login (or first-run administrator creation)."""
import customtkinter as ctk

import config
from auth import AuthError
from database import DatabaseError
from gui.theme import *
from gui.widgets import button, card, entry, label


class LoginPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=BG)
        self.app = app
        self.setup_mode = app.services.admin_auth.needs_setup()

        wrap = ctk.CTkFrame(self, fg_color="transparent")
        wrap.place(relx=0.5, rely=0.5, anchor="center")
        label(wrap, "◉", 60, color=GOLD).pack()
        label(wrap, config.APP_NAME, 34, True).pack()
        label(wrap, "Intelligent Face Recognition Access Control", 13, color=MUTED).pack(pady=(0, 18))

        box = card(wrap)
        box.pack(ipadx=24, ipady=14)
        title = "Create administrator account" if self.setup_mode else "Administrator sign in"
        label(box, title, 17, True).pack(pady=(14, 10))
        self.user = entry(box, "Username")
        self.user.pack(pady=5)
        self.pw = entry(box, "Password", show="•")
        self.pw.pack(pady=5)
        self.pw2 = self.consent = None
        if self.setup_mode:
            self.pw2 = entry(box, "Confirm password", show="•")
            self.pw2.pack(pady=5)
            label(box, "Min. 8 characters, letters and digits.", 11, color=MUTED).pack()
            self.consent = ctk.CTkCheckBox(
                box, text="I will only register people who gave\nconsent to biometric processing.",
                font=(FONT, 12), text_color=MUTED, fg_color=ACCENT)
            self.consent.pack(pady=10, padx=20, anchor="w")
        self.error = label(box, "", 12, color=RED, wraplength=300)
        self.error.pack(pady=(4, 0))
        button(box, "Create account" if self.setup_mode else "Sign in", self.submit, width=300).pack(pady=14)
        for w in (self.user, self.pw, self.pw2):
            if w:
                w.bind("<Return>", self.submit)
        self.user.focus_set()

    def submit(self, _event=None):
        auth = self.app.services.admin_auth
        try:
            if self.setup_mode:
                if self.pw.get() != self.pw2.get():
                    raise AuthError("Passwords do not match.")
                if not self.consent.get():
                    raise AuthError("Please confirm the biometric consent statement.")
                auth.create_admin(self.user.get().strip(), self.pw.get())
            auth.login(self.user.get(), self.pw.get())
        except (AuthError, DatabaseError) as exc:
            self.error.configure(text=str(exc))
            return
        self.app.show_main()
