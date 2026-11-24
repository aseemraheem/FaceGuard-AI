"""A widget that shows live camera frames and calls `on_frame` for each one."""
import logging
import tkinter as tk

import cv2
from PIL import Image, ImageTk

from camera import Camera, CameraError
from gui.theme import *

logger = logging.getLogger(__name__)


class VideoPanel(tk.Frame):
    def __init__(self, master, on_frame, on_error=None):
        super().__init__(master, bg=SURFACE, highlightthickness=1, highlightbackground=BORDER)
        self.on_frame, self.on_error = on_frame, on_error
        self.label = tk.Label(self, bg=SURFACE, fg=MUTED, font=(FONT, 13), justify="center", wraplength=520)
        self.label.place(relx=0.5, rely=0.5, anchor="center")
        self.camera = None
        self._job = None
        self._photo = None
        self.show_message("Camera is off")

    @property
    def running(self) -> bool:
        return self.camera is not None

    def show_message(self, text: str) -> None:
        self._photo = None
        self.label.configure(image="", text=text)

    def start(self, index: int) -> bool:
        self.stop()
        cam = Camera(index)
        try:
            cam.open()
        except CameraError as exc:
            self.show_message(str(exc))
            if self.on_error:
                self.on_error(str(exc))
            return False
        self.camera = cam
        self._tick()
        return True

    def stop(self) -> None:
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        if self.camera:
            self.camera.release()
            self.camera = None
        self.show_message("Camera is off")

    def _tick(self) -> None:
        if not self.camera:
            return
        try:
            frame = self.camera.read()
        except CameraError as exc:
            self.stop()
            self.show_message(str(exc))
            if self.on_error:
                self.on_error(str(exc))
            return
        if frame is not None:
            try:
                frame = self.on_frame(frame) or frame
            except Exception:                  # a bug in one frame must never kill the video
                logger.exception("Frame handler failed")
            self._render(frame)
        self._job = self.after(30, self._tick)

    def _render(self, frame) -> None:
        h, w = frame.shape[:2]
        scale = min(max(self.winfo_width(), 50) / w, max(self.winfo_height(), 50) / h)
        size = (max(int(w * scale), 1), max(int(h * scale), 1))
        rgb = cv2.cvtColor(cv2.resize(frame, size), cv2.COLOR_BGR2RGB)
        self._photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.label.configure(image=self._photo, text="")


def draw_face_boxes(frame, boxes, level):
    """Draw corner-bracket style boxes in the colour of `level`."""
    color = LEVEL_BGR[level]
    for (x, y, w, h) in boxes:
        L = max(w // 5, 12)
        for (cx, cy, dx, dy) in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
            cv2.line(frame, (cx, cy), (cx + dx * L, cy), color, 3)
            cv2.line(frame, (cx, cy), (cx, cy + dy * L), color, 3)
    return frame
