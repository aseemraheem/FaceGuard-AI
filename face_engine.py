"""Face detection (OpenCV) and face recognition (DeepFace embeddings).

Detection  : OpenCV Haar cascade - fast enough for real-time video.
Recognition: DeepFace "Facenet" turns a face into a 128-number embedding. Two
             faces of the same person have a small *cosine distance*.
"""
import logging
import threading
from pathlib import Path

import cv2
import numpy as np

import config

logger = logging.getLogger(__name__)

CASCADE_NAME = "haarcascade_frontalface_default.xml"


class FaceEngineError(Exception):
    pass


class ModelUnavailableError(FaceEngineError):
    """DeepFace / the model weights are missing or failed to load."""


def cosine_distance(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom == 0:
        return 1.0
    return float(1.0 - np.dot(a, b) / denom)


class FaceEngine:
    def __init__(self, model_name: str = config.MODEL_NAME):
        self.model_name = model_name
        # Use OpenCV's bundled cascade; fall back to the copy shipped in assets/.
        self._detector = None
        for path in (Path(cv2.data.haarcascades) / CASCADE_NAME, config.ASSETS_DIR / CASCADE_NAME):
            if path.exists():
                detector = cv2.CascadeClassifier(str(path))
                if not detector.empty():
                    self._detector = detector
                    break
        if self._detector is None:
            raise FaceEngineError("OpenCV face detector file could not be loaded.")
        self.model_state = "not_loaded"      # not_loaded | loading | ready | error
        self.model_error = ""
        self._deepface = None
        self._lock = threading.Lock()

    # ---------- detection ----------
    def detect_faces(self, frame) -> list[tuple[int, int, int, int]]:
        """Return a list of (x, y, w, h) boxes, largest first."""
        scale = 480 / frame.shape[1] if frame.shape[1] > 480 else 1.0
        small = cv2.resize(frame, None, fx=scale, fy=scale) if scale != 1.0 else frame
        gray = cv2.equalizeHist(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
        min_side = int(config.MIN_FACE_SIZE * 0.6 * scale)
        boxes = self._detector.detectMultiScale(gray, 1.2, 5, minSize=(min_side, min_side))
        result = [tuple(int(v / scale) for v in b) for b in boxes]
        return sorted(result, key=lambda b: b[2] * b[3], reverse=True)

    def check_quality(self, frame, box) -> tuple[bool, str]:
        """Is this face good enough for recognition?"""
        x, y, w, h = box
        fh, fw = frame.shape[:2]
        if w < config.MIN_FACE_SIZE or h < config.MIN_FACE_SIZE:
            return False, "Move closer to the camera"
        if x < 0 or y < 0 or x + w > fw or y + h > fh:
            return False, "Keep your whole face inside the frame"
        gray = cv2.cvtColor(cv2.resize(frame[y:y + h, x:x + w], (160, 160)), cv2.COLOR_BGR2GRAY)
        if cv2.Laplacian(gray, cv2.CV_64F).var() < config.MIN_BLUR_SCORE:
            return False, "Image is blurry - hold still"
        low, high = config.BRIGHTNESS_RANGE
        if not low <= gray.mean() <= high:
            return False, "Lighting is too dark or too bright"
        return True, "OK"

    # ---------- model ----------
    @property
    def model_ready(self) -> bool:
        return self.model_state == "ready"

    def load_model(self) -> None:
        with self._lock:
            if self.model_state == "ready":
                return
            self.model_state = "loading"
            try:
                from deepface import DeepFace   # imported late: TensorFlow is slow to import
                # A dummy call downloads (first run only) and builds the model.
                DeepFace.represent(img_path=np.zeros((160, 160, 3), np.uint8), model_name=self.model_name,
                                   detector_backend="skip", enforce_detection=False)
                self._deepface = DeepFace
                self.model_state, self.model_error = "ready", ""
                logger.info("Recognition model '%s' loaded.", self.model_name)
            except ImportError as exc:
                self.model_state = "error"
                self.model_error = "DeepFace/TensorFlow is not installed. Run: pip install -r requirements.txt"
                raise ModelUnavailableError(self.model_error) from exc
            except Exception as exc:  # download failures, corrupt weights, ...
                self.model_state = "error"
                self.model_error = (f"Recognition model could not be loaded ({exc}). The first start needs "
                                    "an internet connection to download the model weights once.")
                logger.exception("Model load failed")
                raise ModelUnavailableError(self.model_error) from exc

    def load_model_async(self) -> None:
        if self.model_state in ("not_loaded", "error"):
            def _run():
                try:
                    self.load_model()
                except ModelUnavailableError:
                    pass   # state/message already stored for the GUI
            threading.Thread(target=_run, daemon=True).start()

    # ---------- embeddings & matching ----------
    def embed(self, frame, box) -> list[float]:
        if not self.model_ready:
            self.load_model()
        x, y, w, h = box
        m = int(0.15 * w)                                   # a little margin around the face
        crop = frame[max(0, y - m):y + h + m, max(0, x - m):x + w + m]
        if crop.size == 0:
            raise FaceEngineError("Face region is empty.")
        crop = cv2.resize(crop, (160, 160))
        try:
            result = self._deepface.represent(img_path=crop, model_name=self.model_name,
                                              detector_backend="skip", enforce_detection=False, align=False)
        except Exception as exc:
            raise ModelUnavailableError(f"Embedding failed: {exc}") from exc
        return [float(v) for v in result[0]["embedding"]]

    @staticmethod
    def match(embedding, candidates: list[dict], threshold: float):
        """Compare one embedding with all registered users.

        Returns (best_candidate_or_None, best_distance, reason).
        A user's distance is the smallest distance to any of his samples.
        """
        if not candidates:
            return None, 1.0, "No registered users"
        scored = sorted(
            ((min(cosine_distance(embedding, s) for s in c["embeddings"]), c) for c in candidates),
            key=lambda item: item[0],
        )
        best_dist, best = scored[0]
        if best_dist > threshold:
            return None, best_dist, "Unknown face"
        if len(scored) > 1 and scored[1][0] - best_dist < config.AMBIGUITY_MARGIN and scored[1][0] <= threshold:
            return None, best_dist, "Ambiguous match between two users"
        return best, best_dist, "Match"
