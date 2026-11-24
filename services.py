"""Creates and holds the shared objects (database, engine, ...) used by the GUI."""
import config
from auth import AdminAuth
from database import Database
from face_engine import FaceEngine
from liveness import BlinkDetector
from security import BiometricVault


class Services:
    def __init__(self):
        config.ensure_directories()
        self.vault = BiometricVault(config.KEY_PATH)
        self.db = Database(config.DB_PATH, self.vault, config.BACKUP_DIR)
        self.engine = FaceEngine()
        self.blink = BlinkDetector()
        self.admin_auth = AdminAuth(self.db)

    # typed accessors for runtime settings
    def threshold(self) -> float:
        return float(self.db.get_setting("threshold"))

    def cooldown(self) -> float:
        return float(self.db.get_setting("cooldown_seconds"))

    def camera_index(self) -> int:
        return int(self.db.get_setting("camera_index"))

    def shutdown(self) -> None:
        self.blink.close()
