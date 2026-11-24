"""Central configuration for FaceGuard AI.

Everything that a student might want to tune lives here. Values that the
administrator can change at runtime (camera, threshold, cooldown) are stored
in the SQLite `settings` table; DEFAULT_SETTINGS below are the starting values.
"""
from pathlib import Path

# ---------- Paths ----------
BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
DB_PATH = DATABASE_DIR / "faceguard.db"
ASSETS_DIR = BASE_DIR / "assets"
LOG_DIR = BASE_DIR / "logs"
BACKUP_DIR = BASE_DIR / "backups"
SECRETS_DIR = BASE_DIR / "secrets"
KEY_PATH = SECRETS_DIR / "biometric.key"   # encryption key for face embeddings

# ---------- Application ----------
APP_NAME = "FaceGuard AI"
APP_VERSION = "1.0.0"

# ---------- Face recognition ----------
MODEL_NAME = "Facenet"            # DeepFace model (128-d embeddings, ~90 MB download)
SAMPLES_REQUIRED = 5              # face samples captured per user
MIN_FACE_SIZE = 110               # smallest accepted face (pixels)
MIN_BLUR_SCORE = 40.0             # Laplacian variance; lower = too blurry
BRIGHTNESS_RANGE = (50, 210)      # acceptable mean gray level of the face
AMBIGUITY_MARGIN = 0.03           # deny if two users match almost equally well
REGISTRATION_MAX_SPREAD = 0.55    # max distance between samples of one person

# ---------- Liveness ----------
LIVENESS_TIMEOUT_SECONDS = 10.0

# ---------- Admin security ----------
MAX_LOGIN_ATTEMPTS = 5
LOGIN_LOCK_SECONDS = 30

# Runtime-editable settings (stored in the database as text).
DEFAULT_SETTINGS = {
    "camera_index": "0",
    "threshold": "0.35",          # cosine distance; LOWER = stricter
    "cooldown_seconds": "8",
}


def ensure_directories() -> None:
    """Create all folders the application writes into."""
    for folder in (DATABASE_DIR, LOG_DIR, BACKUP_DIR, SECRETS_DIR):
        folder.mkdir(parents=True, exist_ok=True)
