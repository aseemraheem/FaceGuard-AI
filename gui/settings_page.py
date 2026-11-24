from tkinter import messagebox

import customtkinter as ctk

import config
from camera import list_cameras
from database import DatabaseError
from gui.theme import *
from gui.widgets import button, card, label, page_header

PRIVACY = (
    "Biometric privacy notice\n"
    "• Face data is personal, sensitive data. Register only people who gave informed, voluntary consent, "
    "and delete their data when they withdraw it or no longer need access.\n"
    "• This app stores face EMBEDDINGS (numbers), encrypted with the key in secrets/biometric.key, not photos. "
    "Embeddings can still identify a person - protect the database, the key and the backups.\n"
    "• Face recognition is probabilistic: it can wrongly accept or reject people. Basic liveness checks do not "
    "stop video replays, deepfakes or masks. Do not use this software alone to protect valuable assets.\n"
    "• Laws (GDPR, local data-protection laws) may apply to your use. This is a student project, not legal advice."
)


class SettingsPage(ctk.CTkScrollableFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        page_header(self, "Settings", "Camera, recognition and data management").pack(anchor="w", pady=(0, 12))

        box = card(self)
        box.pack(fill="x", pady=6)
        label(box, "Camera", 16, True).pack(anchor="w", padx=18, pady=(14, 4))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(anchor="w", padx=18, pady=(0, 14))
        self.cam_menu = ctk.CTkOptionMenu(row, values=["Camera 0"], width=160, height=38, fg_color=SURFACE,
                                          button_color=BORDER)
        self.cam_menu.pack(side="left")
        button(row, "Scan cameras", self.scan, "ghost", width=130).pack(side="left", padx=10)

        box = card(self)
        box.pack(fill="x", pady=6)
        label(box, "Recognition threshold (cosine distance)", 16, True).pack(anchor="w", padx=18, pady=(14, 0))
        label(box, f"Model: {config.MODEL_NAME}. LOWER = stricter (fewer false accepts, more false rejects). "
                   "Recommended 0.30 - 0.40.", 12, color=MUTED, wraplength=700, justify="left").pack(anchor="w", padx=18)
        self.thr_val = label(box, "", 14, True, color=GOLD)
        self.thr_val.pack(anchor="w", padx=18, pady=(8, 0))
        self.thr = ctk.CTkSlider(box, from_=0.20, to=0.60, number_of_steps=40, width=400,
                                 command=lambda v: self.thr_val.configure(text=f"{v:.2f}"))
        self.thr.pack(anchor="w", padx=18, pady=(0, 14))

        box = card(self)
        box.pack(fill="x", pady=6)
        label(box, "Authentication cooldown (seconds)", 16, True).pack(anchor="w", padx=18, pady=(14, 0))
        self.cd_val = label(box, "", 14, True, color=GOLD)
        self.cd_val.pack(anchor="w", padx=18, pady=(6, 0))
        self.cd = ctk.CTkSlider(box, from_=2, to=30, number_of_steps=28, width=400,
                                command=lambda v: self.cd_val.configure(text=f"{int(v)} s"))
        self.cd.pack(anchor="w", padx=18, pady=(0, 14))

        button(self, "Save settings", self.save, "primary", width=180).pack(anchor="w", pady=10)

        box = card(self)
        box.pack(fill="x", pady=6)
        label(box, "Database backup", 16, True).pack(anchor="w", padx=18, pady=(14, 0))
        label(box, "Copies the database to the backups/ folder. Also back up secrets/biometric.key - "
                   "without it the face data cannot be decrypted.", 12, color=MUTED, wraplength=700,
              justify="left").pack(anchor="w", padx=18, pady=4)
        button(box, "Backup now", self.backup, "gold", width=160).pack(anchor="w", padx=18, pady=(4, 14))

        box = card(self)
        box.pack(fill="x", pady=6)
        label(box, PRIVACY, 12, color=MUTED, wraplength=800, justify="left").pack(padx=18, pady=14, anchor="w")

    def on_show(self):
        s = self.app.services
        self.cam_menu.configure(values=[f"Camera {s.camera_index()}"])
        self.cam_menu.set(f"Camera {s.camera_index()}")
        self.thr.set(s.threshold())
        self.thr_val.configure(text=f"{s.threshold():.2f}")
        self.cd.set(s.cooldown())
        self.cd_val.configure(text=f"{int(s.cooldown())} s")

    def on_hide(self):
        pass

    def scan(self):
        self.configure(cursor="watch")
        self.update_idletasks()
        cams = list_cameras()
        self.configure(cursor="")
        if not cams:
            self.app.error("No camera found. Connect a webcam and check Windows camera privacy settings.")
            return
        values = [f"Camera {i}" for i in cams]
        self.cam_menu.configure(values=values)
        if self.cam_menu.get() not in values:
            self.cam_menu.set(values[0])

    def save(self):
        try:
            db = self.app.services.db
            db.set_setting("camera_index", int(self.cam_menu.get().split()[-1]))
            db.set_setting("threshold", f"{self.thr.get():.2f}")
            db.set_setting("cooldown_seconds", int(self.cd.get()))
            messagebox.showinfo("Settings", "Settings saved.")
        except (DatabaseError, ValueError) as exc:
            self.app.error(str(exc))

    def backup(self):
        try:
            path = self.app.services.db.backup()
            messagebox.showinfo("Backup", f"Backup created:\n{path}")
        except DatabaseError as exc:
            self.app.error(str(exc))
