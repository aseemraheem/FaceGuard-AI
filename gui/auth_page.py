"""Live face authentication screen."""
import customtkinter as ctk

from auth import FaceAuthenticator
from database import DatabaseError
from gui.theme import *
from gui.video_panel import VideoPanel, draw_face_boxes
from gui.widgets import ask_password, button, card, label, page_header


class AuthPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        s = app.services
        self.authenticator = FaceAuthenticator(s.db, s.engine, s.blink, s.threshold, s.cooldown)
        self._shown = None
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=0, minsize=330)
        self.rowconfigure(1, weight=1)
        page_header(self, "Face Authentication", "Look at the camera and follow the on-screen instruction").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        self.video = VideoPanel(self, self.on_frame)
        self.video.grid(row=1, column=0, sticky="nsew", padx=(0, 14))

        side = card(self)
        side.grid(row=1, column=1, sticky="nsew")
        self.banner = ctk.CTkLabel(side, text="READY", font=(FONT, 24, "bold"), fg_color=SURFACE,
                                   text_color=MUTED, corner_radius=12, height=80)
        self.banner.pack(fill="x", padx=16, pady=(16, 12))
        self.detect_lbl = self._row(side, "Face detection")
        self.status_lbl = self._row(side, "Status")
        label(side, "AUTHORIZED USER", 11, color=MUTED).pack(anchor="w", padx=18, pady=(14, 0))
        self.user_lbl = label(side, "—", 20, True, color=GOLD, wraplength=290, justify="left")
        self.user_lbl.pack(anchor="w", padx=18)
        self.detail_lbl = label(side, "", 12, color=MUTED, wraplength=290, justify="left")
        self.detail_lbl.pack(anchor="w", padx=18, pady=(2, 0))
        button(side, "Restart camera", self.restart, "ghost", width=290).pack(side="bottom", pady=(0, 16))
        button(side, "Manual backup unlock", self.manual, "gold", width=290).pack(side="bottom", pady=8)

    def _row(self, parent, title):
        label(parent, title.upper(), 11, color=MUTED).pack(anchor="w", padx=18, pady=(8, 0))
        lbl = label(parent, "—", 14, True, wraplength=290, justify="left")
        lbl.pack(anchor="w", padx=18)
        return lbl

    # ----- lifecycle -----
    def on_show(self):
        self.restart()

    def on_hide(self):
        self.video.stop()

    def restart(self):
        self.authenticator.reset()
        self.app.services.engine.load_model_async()
        self.video.start(self.app.services.camera_index())

    # ----- per-frame processing -----
    def on_frame(self, frame):
        try:
            status = self.authenticator.process_frame(frame)
        except DatabaseError as exc:                        # fail closed on any DB problem
            self._update("bad", "Database error", "—", str(exc), "ACCESS DENIED", RED, "bad")
            return frame
        draw_face_boxes(frame, status.faces, status.level)
        res = status.result
        if res and res.granted:
            banner, color = "ACCESS GRANTED", GREEN
            user = res.full_name or "—"
            detail = (f"ID: {res.person_id}\nMatch distance: {res.distance:.3f}" if res.person_id
                      else res.reason)
        elif res:
            banner, color, user = "ACCESS DENIED", RED, "Unknown / not authorised"
            detail = res.reason
        else:
            banner, color, user, detail = "SCANNING", ACCENT, "—", ""
        det = {0: "No face", 1: "1 face detected"}.get(len(status.faces), f"{len(status.faces)} faces")
        self._update(status.level, det, user, detail, banner, color, status.level, status.message)
        return frame

    def _update(self, level, detect, user, detail, banner, color, _lvl, message=""):
        key = (level, detect, user, detail, banner, message)
        if key == self._shown:
            return
        self._shown = key
        self.banner.configure(text=banner, text_color="white" if banner != "READY" else MUTED,
                              fg_color=color if banner != "READY" else SURFACE)
        self.detect_lbl.configure(text=detect, text_color=LEVEL_COLORS.get(level, TEXT))
        self.status_lbl.configure(text=message or detail)
        self.user_lbl.configure(text=user)
        self.detail_lbl.configure(text=detail)

    # ----- demonstration fallback -----
    def manual(self):
        pw = ask_password(self.winfo_toplevel(), "Manual backup unlock", "Enter the administrator password:")
        if pw is None:
            return
        ok = self.app.services.admin_auth.verify_current(pw)
        try:
            self.authenticator.manual_override(ok, self.app.services.admin_auth.current_admin)
        except DatabaseError as exc:
            self.app.error(str(exc))
