"""Administrator authentication, input validation and the face-access decision.

Flow of one face authentication (see FaceAuthenticator):
    detect face -> quality check -> LIVENESS challenge -> RECOGNITION -> decision -> log -> cooldown
Any error at any step results in ACCESS DENIED (fail closed).
"""
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

import config
from database import Database, DatabaseError, DuplicateError
from face_engine import FaceEngine
from liveness import LivenessChallenge
from security import hash_password, verify_password

logger = logging.getLogger(__name__)


class AuthError(Exception):
    """Message is safe to show in the GUI."""


# ---------------- input validation ----------------
def validate_full_name(name: str) -> str:
    name = " ".join(name.split())
    if not 2 <= len(name) <= 60:
        raise AuthError("Full name must be 2-60 characters long.")
    if not all(ch.isalpha() or ch in " .'-" for ch in name) or not any(ch.isalpha() for ch in name):
        raise AuthError("Full name may only contain letters, spaces, dots, apostrophes and hyphens.")
    return name


def validate_person_id(person_id: str) -> str:
    person_id = person_id.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,20}", person_id):
        raise AuthError("User ID must be 3-20 characters: letters, digits, '_' or '-'.")
    return person_id


def validate_password_strength(password: str) -> None:
    if len(password) < 8 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise AuthError("Password must be at least 8 characters and contain letters and digits.")


# ---------------- administrator ----------------
class AdminAuth:
    def __init__(self, db: Database, clock=time.monotonic):
        self.db = db
        self._clock = clock
        self.current_admin: Optional[str] = None
        self._failures = 0
        self._locked_until = 0.0

    def needs_setup(self) -> bool:
        return self.db.admin_count() == 0

    def create_admin(self, username: str, password: str) -> None:
        if not self.needs_setup():
            raise AuthError("An administrator already exists.")
        if not re.fullmatch(r"[A-Za-z0-9_]{3,32}", username):
            raise AuthError("Username must be 3-32 characters: letters, digits or '_'.")
        validate_password_strength(password)
        salt, pw_hash = hash_password(password)
        try:
            self.db.create_admin(username, salt, pw_hash)
        except DuplicateError as exc:
            raise AuthError("That username already exists.") from exc

    def login(self, username: str, password: str) -> None:
        now = self._clock()
        if now < self._locked_until:
            raise AuthError(f"Too many failed attempts. Try again in {int(self._locked_until - now) + 1} s.")
        admin = self.db.get_admin(username.strip())
        ok = admin is not None and verify_password(password, admin["salt"], admin["password_hash"])
        if not ok:
            self._failures += 1
            logger.warning("Failed admin login attempt.")
            if self._failures >= config.MAX_LOGIN_ATTEMPTS:
                self._locked_until = now + config.LOGIN_LOCK_SECONDS
                self._failures = 0
            raise AuthError("Invalid username or password.")      # same message for both cases
        self._failures = 0
        self.current_admin = admin["username"]

    def verify_current(self, password: str) -> bool:
        """Re-check the logged-in admin's password (used by manual backup unlock)."""
        if not self.current_admin:
            return False
        admin = self.db.get_admin(self.current_admin)
        return bool(admin) and verify_password(password, admin["salt"], admin["password_hash"])

    def logout(self) -> None:
        self.current_admin = None

    @property
    def is_logged_in(self) -> bool:
        return self.current_admin is not None


# ---------------- face access decision ----------------
@dataclass
class AuthResult:
    granted: bool
    reason: str
    user_id: Optional[int] = None
    person_id: Optional[str] = None
    full_name: Optional[str] = None
    distance: Optional[float] = None
    method: str = "FACE"


@dataclass
class AuthStatus:
    state: str                      # IDLE | LIVENESS | RECOGNIZING | COOLDOWN
    message: str
    faces: list = field(default_factory=list)
    level: str = "info"             # info | ok | warn | bad  (GUI picks colours)
    result: Optional[AuthResult] = None


class FaceAuthenticator:
    STABLE_FRAMES = 8               # consecutive good frames before liveness starts
    FACE_LOST_GRACE = 1.0           # seconds the face may vanish during the challenge

    def __init__(self, db: Database, engine: FaceEngine, blink_detector, get_threshold, get_cooldown,
                 clock=time.monotonic):
        self.db, self.engine, self.blink_detector = db, engine, blink_detector
        self.get_threshold, self.get_cooldown = get_threshold, get_cooldown
        self._clock = clock
        self.last_result: Optional[AuthResult] = None
        self.reset()

    def reset(self) -> None:
        self.state = "IDLE"
        self._stable = 0
        self._challenge: Optional[LivenessChallenge] = None
        self._last_face_time = 0.0
        self._cooldown_until = 0.0
        self._pending: Optional[AuthResult] = None

    # ----- main entry point: call once per camera frame -----
    def process_frame(self, frame) -> AuthStatus:
        now = self._clock()
        faces = self.engine.detect_faces(frame)

        if self.state == "COOLDOWN":
            if now < self._cooldown_until:
                res = self.last_result
                return AuthStatus("COOLDOWN", f"Next scan in {int(self._cooldown_until - now) + 1} s",
                                  faces, "ok" if res and res.granted else "bad", res)
            self.reset()

        if self.state == "RECOGNIZING":
            if self._pending is not None:
                return self._finish(self._pending)
            return AuthStatus("RECOGNIZING", "Verifying identity...", faces, "info")

        if self.state == "LIVENESS":
            return self._liveness_step(frame, faces, now)

        return self._idle_step(frame, faces, now)

    def _idle_step(self, frame, faces, now) -> AuthStatus:
        if self.engine.model_state == "error":      # fail closed
            return AuthStatus("IDLE", "Recognition model unavailable: " + self.engine.model_error, faces, "bad")
        if not self.engine.model_ready:
            return AuthStatus("IDLE", "Loading recognition model...", faces, "warn")
        if len(faces) == 0:
            self._stable = 0
            return AuthStatus("IDLE", "No face detected", faces, "warn")
        if len(faces) > 1:
            self._stable = 0
            return AuthStatus("IDLE", "Multiple faces detected - one person at a time", faces, "warn")
        ok, message = self.engine.check_quality(frame, faces[0])
        if not ok:
            self._stable = 0
            return AuthStatus("IDLE", message, faces, "warn")
        self._stable += 1
        if self._stable < self.STABLE_FRAMES:
            return AuthStatus("IDLE", "Face detected - hold still...", faces, "info")
        self._challenge = LivenessChallenge(self.blink_detector, now)
        self._last_face_time = now
        self.state = "LIVENESS"
        return AuthStatus("LIVENESS", self._challenge.instruction, faces, "info")

    def _liveness_step(self, frame, faces, now) -> AuthStatus:
        if len(faces) != 1:
            if now - self._last_face_time > self.FACE_LOST_GRACE:
                return self._finish(AuthResult(False, "Liveness failed: face lost or several faces present"))
            return AuthStatus("LIVENESS", self._challenge.instruction, faces, "warn")
        self._last_face_time = now
        outcome = self._challenge.update(frame, faces[0], now)
        if outcome == "failed":
            return self._finish(AuthResult(False, self._challenge.fail_reason))
        if outcome == "passed":
            self.state = "RECOGNIZING"                  # liveness done -> now recognition
            self._pending = None
            threading.Thread(target=self._recognize_worker, args=(frame.copy(), faces[0]), daemon=True).start()
            return AuthStatus("RECOGNIZING", "Liveness OK - verifying identity...", faces, "info")
        return AuthStatus("LIVENESS", self._challenge.instruction, faces, "info")

    # ----- recognition runs in a worker thread so the video never freezes -----
    def _recognize_worker(self, frame, box) -> None:
        try:
            result = self._recognize(frame, box)
        except Exception as exc:                        # any failure = deny
            logger.exception("Recognition error")
            result = AuthResult(False, f"Recognition system error: {exc}")
        self._pending = result

    def _recognize(self, frame, box) -> AuthResult:
        embedding = self.engine.embed(frame, box)
        candidates = self.db.get_active_embeddings()
        user, distance, reason = self.engine.match(embedding, candidates, float(self.get_threshold()))
        if user is None:
            return AuthResult(False, reason, distance=distance)
        return AuthResult(True, "Face recognised", user["user_id"], user["person_id"], user["full_name"], distance)

    # ----- decision, logging, cooldown -----
    def _finish(self, result: AuthResult) -> AuthStatus:
        try:
            self.db.add_log("GRANTED" if result.granted else "DENIED", result.method, result.reason,
                            result.user_id, result.person_id, result.full_name, result.distance)
        except DatabaseError as exc:
            logger.error("Could not write access log: %s", exc)
            if result.granted:                          # no audit trail -> no access
                result = AuthResult(False, "Access log unavailable - access denied for safety")
        self.last_result = result
        self.state = "COOLDOWN"
        self._cooldown_until = self._clock() + float(self.get_cooldown())
        self._pending = None
        return AuthStatus("COOLDOWN", result.reason, [], "ok" if result.granted else "bad", result)

    def manual_override(self, granted: bool, admin_name: str) -> AuthStatus:
        """Backup authentication (admin password) for demonstrations."""
        reason = "Manual backup authentication (admin password)" if granted else "Wrong backup password"
        return self._finish(AuthResult(granted, reason, full_name=admin_name if granted else None,
                                       method="BACKUP_PASSWORD"))
