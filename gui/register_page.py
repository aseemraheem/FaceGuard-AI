"""Register a new authorised user: form + guided capture of several face samples."""
import threading
import time

import customtkinter as ctk

import config
from auth import AuthError, validate_full_name, validate_person_id
from database import DatabaseError
from face_engine import FaceEngineError, cosine_distance
from gui.theme import *
from gui.video_panel import VideoPanel, draw_face_boxes
from gui.widgets import button, card, entry, label, page_header

PROMPTS = ["Look straight at the camera", "Turn your head slightly LEFT", "Turn your head slightly RIGHT",
           "Tilt your head slightly UP", "Tilt your head slightly DOWN"]


class RegisterPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.capturing = False
        self.processing = False
        self.samples = []
        self.last_capture = 0.0
        self._outcome = None
        self.person_id = self.full_name = ""
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=0, minsize=340)
        self.rowconfigure(1, weight=1)
        page_header(self, "Register User", "Add a new authorised person (with their consent)").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        self.video = VideoPanel(self, self.on_frame)
        self.video.grid(row=1, column=0, sticky="nsew", padx=(0, 14))

        form = card(self)
        form.grid(row=1, column=1, sticky="nsew")
        label(form, "Full name", 12, color=MUTED).pack(anchor="w", padx=18, pady=(18, 2))
        self.name_e = entry(form, "e.g. Ayesha Khan", 300)
        self.name_e.pack(padx=18)
        label(form, "Unique user ID", 12, color=MUTED).pack(anchor="w", padx=18, pady=(12, 2))
        self.id_e = entry(form, "e.g. CS-2024-017", 300)
        self.id_e.pack(padx=18)
        self.start_btn = button(form, "Start face capture", self.start_capture, width=300)
        self.start_btn.pack(padx=18, pady=18)
        self.progress = ctk.CTkProgressBar(form, width=300, progress_color=GOLD, fg_color=SURFACE)
        self.progress.set(0)
        self.progress.pack(padx=18)
        self.prompt = label(form, "", 15, True, color=GOLD, wraplength=300, justify="left")
        self.prompt.pack(anchor="w", padx=18, pady=(14, 0))
        self.status = label(form, "Fill in the form, then start the capture.", 12, color=MUTED,
                            wraplength=300, justify="left")
        self.status.pack(anchor="w", padx=18, pady=6)

    def on_show(self):
        self.app.services.engine.load_model_async()
        self.video.start(self.app.services.camera_index())

    def on_hide(self):
        self.video.stop()
        self._cancel()

    def _cancel(self):
        self.capturing = self.processing = False
        self.samples = []
        self.progress.set(0)
        self.prompt.configure(text="")
        self.start_btn.configure(state="normal")

    def _say(self, text, color=MUTED):
        self.status.configure(text=text, text_color=color)

    def start_capture(self):
        s = self.app.services
        try:
            self.full_name = validate_full_name(self.name_e.get())
            self.person_id = validate_person_id(self.id_e.get())
            if s.db.person_id_exists(self.person_id):
                raise AuthError(f"User ID '{self.person_id}' is already registered.")
        except (AuthError, DatabaseError) as exc:
            self._say(str(exc), RED)
            return
        if not self.video.running:
            self._say("The camera is not running. Check Settings and reopen this page.", RED)
            return
        if s.engine.model_state == "error":
            self._say(s.engine.model_error, RED)
            return
        self.samples, self.capturing, self.processing = [], True, False
        self.last_capture = time.monotonic() + 1.0
        self.start_btn.configure(state="disabled")
        self._say("Capturing... keep one face in view.")

    def on_frame(self, frame):
        engine = self.app.services.engine
        faces = engine.detect_faces(frame)
        level = "info"
        if self._outcome:                                   # result from worker thread
            ok, msg = self._outcome
            self._outcome = None
            self._cancel()
            self._say(msg, GREEN if ok else RED)
            if ok:
                self.name_e.delete(0, "end")
                self.id_e.delete(0, "end")
        if self.capturing and not self.processing:
            level = "warn"
            if len(faces) == 0:
                self.prompt.configure(text="No face detected")
            elif len(faces) > 1:
                self.prompt.configure(text="Multiple faces - only one person please")
            else:
                ok, msg = engine.check_quality(frame, faces[0])
                if not ok:
                    self.prompt.configure(text=msg)
                else:
                    level = "ok"
                    i = len(self.samples)
                    self.prompt.configure(text=f"{PROMPTS[i % len(PROMPTS)]}  ({i}/{config.SAMPLES_REQUIRED})")
                    if time.monotonic() - self.last_capture >= 1.5:
                        self.samples.append((frame.copy(), faces[0]))
                        self.last_capture = time.monotonic()
                        self.progress.set(len(self.samples) / config.SAMPLES_REQUIRED)
                        if len(self.samples) >= config.SAMPLES_REQUIRED:
                            self.processing = True
                            self.prompt.configure(text="Processing face data...")
                            threading.Thread(target=self._process, daemon=True).start()
        elif len(faces) == 1:
            level = "ok"
        return draw_face_boxes(frame, faces, level)

    def _process(self):
        """Worker thread: embeddings -> consistency check -> duplicate check -> save."""
        s = self.app.services
        try:
            embs = [s.engine.embed(f, b) for f, b in self.samples]
            spread = max(cosine_distance(a, b) for a in embs for b in embs)
            if spread > config.REGISTRATION_MAX_SPREAD:
                self._outcome = (False, "The samples look inconsistent (poor lighting or different people). "
                                        "Please try again.")
                return
            for e in embs:
                match, _, _ = s.engine.match(e, s.db.get_active_embeddings(), s.threshold())
                if match:
                    self._outcome = (False, f"This face is already registered as {match['full_name']}.")
                    return
            s.db.add_user(self.person_id, self.full_name, embs)
            self._outcome = (True, f"{self.full_name} was registered successfully.")
        except (FaceEngineError, DatabaseError) as exc:
            self._outcome = (False, f"Registration failed: {exc}")
        except Exception as exc:
            self._outcome = (False, f"Unexpected error: {exc}")
