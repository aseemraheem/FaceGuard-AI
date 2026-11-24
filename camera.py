"""Webcam access. Frames are read in a background thread so the GUI stays smooth."""
import logging
import os
import threading
import time

import cv2

logger = logging.getLogger(__name__)


class CameraError(Exception):
    """Camera problem with a user-friendly message."""


def _backend() -> int:
    # DirectShow is the most reliable backend on Windows.
    return cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY


def list_cameras(max_devices: int = 5) -> list[int]:
    """Return the indexes of cameras that can be opened."""
    found = []
    for index in range(max_devices):
        cap = cv2.VideoCapture(index, _backend())
        if cap.isOpened():
            found.append(index)
        cap.release()
    return found


class Camera:
    def __init__(self, index: int = 0, mirror: bool = True):
        self.index = index
        self.mirror = mirror
        self._cap = None
        self._thread = None
        self._lock = threading.Lock()
        self._frame = None
        self._error = None
        self._running = False

    def open(self) -> None:
        cap = cv2.VideoCapture(self.index, _backend())
        if not cap.isOpened():
            cap.release()
            raise CameraError(
                f"Camera {self.index} could not be opened. It may be unplugged, blocked by Windows "
                "privacy settings (Settings > Privacy > Camera) or already used by another program. "
                "Choose another camera in Settings."
            )
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        ok, _ = cap.read()
        if not ok:
            cap.release()
            raise CameraError(
                "The camera opened but sends no images. Close other programs that use the camera "
                "(Zoom, Teams, browser tabs) and try again."
            )
        self._cap = cap
        self._running = True
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()
        logger.info("Camera %s opened.", self.index)

    def _reader(self) -> None:
        failures = 0
        while self._running:
            ok, frame = self._cap.read()
            if ok:
                failures = 0
                with self._lock:
                    self._frame = frame
            else:
                failures += 1
                if failures > 50:
                    self._error = "The camera stopped sending images (was it unplugged?)."
                    break
                time.sleep(0.02)

    def read(self):
        """Return the newest unseen frame, or None if there is no new frame yet."""
        if self._error:
            raise CameraError(self._error)
        with self._lock:
            frame, self._frame = self._frame, None
        if frame is not None and self.mirror:
            frame = cv2.flip(frame, 1)   # mirror view feels natural, like a selfie camera
        return frame

    def release(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=1.0)
        if self._cap:
            self._cap.release()
        self._cap = self._thread = None
