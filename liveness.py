"""Basic liveness (anti-spoofing) challenges.

IMPORTANT LIMITATIONS (also stated in the README):
  * A random BLINK or HEAD-MOVEMENT challenge stops a *static printed photo* and
    a *static photo on a screen*. It does NOT stop a replayed video, a deepfake,
    a 3D mask, or a photo with cut-out eyes. Do not rely on it for high-security
    use; commercial systems add depth/IR sensors and dedicated anti-spoof models.
  * Blink detection needs MediaPipe. If MediaPipe is missing, only the head-
    movement challenge is used.

Liveness is deliberately separate from recognition: this module never looks at
*who* the person is, and face_engine.py never looks at *whether* they are live.
"""
import logging
import random
from statistics import median

import config

logger = logging.getLogger(__name__)

# MediaPipe FaceMesh landmark indexes around each eye (p1..p6 for the EAR formula)
LEFT_EYE = [362, 385, 387, 263, 373, 380]
RIGHT_EYE = [33, 160, 158, 133, 153, 144]


def eye_aspect_ratio(p) -> float:
    """Eye Aspect Ratio from 6 (x, y) points. Small value = closed eye."""
    def dist(a, b):
        return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
    horizontal = dist(p[0], p[3])
    return 0.0 if horizontal == 0 else (dist(p[1], p[5]) + dist(p[2], p[4])) / (2.0 * horizontal)


class BlinkDetector:
    """Wraps MediaPipe FaceMesh and returns the average EAR of both eyes."""

    def __init__(self):
        self.available = False
        self._mesh = None
        try:
            import mediapipe as mp
            self._mesh = mp.solutions.face_mesh.FaceMesh(
                max_num_faces=1, refine_landmarks=False,
                min_detection_confidence=0.5, min_tracking_confidence=0.5)
            self.available = True
        except Exception as exc:   # ImportError, or incompatible MediaPipe version
            logger.warning("MediaPipe unavailable (%s). Blink challenge disabled.", exc)

    def ear(self, frame_bgr):
        if not self.available:
            return None
        import cv2
        h, w = frame_bgr.shape[:2]
        res = self._mesh.process(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
        if not res.multi_face_landmarks:
            return None
        lm = res.multi_face_landmarks[0].landmark
        pts = lambda idx: [(lm[i].x * w, lm[i].y * h) for i in idx]
        return (eye_aspect_ratio(pts(LEFT_EYE)) + eye_aspect_ratio(pts(RIGHT_EYE))) / 2.0

    def close(self):
        if self._mesh:
            self._mesh.close()


class LivenessChallenge:
    """One challenge: either 'blink' or 'move' (head movement)."""

    BLINK_DROP = 0.72          # EAR below 72 % of the open-eye baseline = closed
    BASELINE_FRAMES = 8
    MOVE_FRACTION = 0.25       # face centre must shift by 25 % of face width
    MOVE_BASELINE_FRAMES = 5

    def __init__(self, blink_detector, now: float, kind: str | None = None,
                 timeout: float = config.LIVENESS_TIMEOUT_SECONDS):
        can_blink = blink_detector is not None and blink_detector.available
        self.detector = blink_detector
        self.kind = kind or (random.choice(["blink", "move"]) if can_blink else "move")
        if self.kind == "blink" and not can_blink:
            self.kind = "move"
        self.deadline = now + timeout
        self.fail_reason = ""
        self._ear_baseline: list[float] = []
        self._closed_frames = 0
        self._centres: list[float] = []
        self._base_cx = None
        self._base_w = None

    @property
    def instruction(self) -> str:
        return ("Liveness check: please BLINK now" if self.kind == "blink"
                else "Liveness check: slowly MOVE your head to one side")

    def update(self, frame, box, now: float) -> str:
        """Feed one frame. Returns 'pending', 'passed' or 'failed'."""
        if now > self.deadline:
            self.fail_reason = "Liveness failed: no blink detected in time" if self.kind == "blink" \
                else "Liveness failed: no head movement detected in time"
            return "failed"
        return self._blink(frame) if self.kind == "blink" else self._move(box)

    def _blink(self, frame) -> str:
        ear = self.detector.ear(frame)
        if ear is None:
            return "pending"
        if len(self._ear_baseline) < self.BASELINE_FRAMES:
            self._ear_baseline.append(ear)          # learn this person's open-eye EAR
            return "pending"
        if ear < median(self._ear_baseline) * self.BLINK_DROP:
            self._closed_frames += 1
        else:
            if self._closed_frames >= 1:            # eye closed, now open again = blink
                return "passed"
            self._closed_frames = 0
        return "pending"

    def _move(self, box) -> str:
        x, y, w, h = box
        cx = x + w / 2
        if self._base_cx is None:
            self._centres.append(cx)
            if len(self._centres) >= self.MOVE_BASELINE_FRAMES:
                self._base_cx = sum(self._centres) / len(self._centres)
                self._base_w = w
            return "pending"
        if abs(cx - self._base_cx) >= self.MOVE_FRACTION * self._base_w:
            return "passed"
        return "pending"
