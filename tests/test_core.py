"""Run with:  python -m unittest discover -s tests -v   (from the project folder)"""
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from auth import (AdminAuth, AuthError, FaceAuthenticator, validate_full_name, validate_person_id)
from database import Database, DuplicateError
from face_engine import FaceEngine, cosine_distance
from liveness import LivenessChallenge, eye_aspect_ratio
from security import BiometricVault, VaultError, hash_password, verify_password


def make_db(tmp):
    return Database(Path(tmp) / "t.db", BiometricVault(Path(tmp) / "k.key"), Path(tmp) / "bk")


class SecurityTests(unittest.TestCase):
    def test_password_hash(self):
        salt, h = hash_password("Secret123")
        self.assertNotIn("Secret123", h)
        self.assertTrue(verify_password("Secret123", salt, h))
        self.assertFalse(verify_password("secret123", salt, h))

    def test_vault_roundtrip_and_wrong_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            v1 = BiometricVault(Path(tmp) / "a.key")
            blob = v1.encrypt_embeddings([[0.1, 0.2], [0.3, 0.4]])
            self.assertEqual(v1.decrypt_embeddings(blob), [[0.1, 0.2], [0.3, 0.4]])
            with self.assertRaises(VaultError):
                BiometricVault(Path(tmp) / "b.key").decrypt_embeddings(blob)


class DatabaseTests(unittest.TestCase):
    def test_users_logs_stats_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = make_db(tmp)
            uid = db.add_user("S001", "Ali Khan", [[1.0, 0.0]])
            with self.assertRaises(DuplicateError):
                db.add_user("S001", "Someone Else", [[0.0, 1.0]])
            self.assertEqual(len(db.get_active_embeddings()), 1)
            db.set_user_active(uid, False)
            self.assertEqual(db.get_active_embeddings(), [])        # deactivated users never match
            db.set_user_active(uid, True)

            db.add_log("GRANTED", "FACE", "ok", uid, "S001", "Ali Khan", 0.1)
            db.add_log("DENIED", "FACE", "Unknown face")
            s = db.get_stats()
            self.assertEqual((s["total_users"], s["granted"], s["denied"]), (1, 1, 1))
            self.assertEqual(len(db.query_logs(result="DENIED")), 1)
            self.assertEqual(len(db.query_logs(search="ali")), 1)
            self.assertEqual(len(db.query_logs(date_from="2999-01-01")), 0)

            db.delete_user(uid)                                     # logs survive, link is cleared
            self.assertEqual(len(db.query_logs()), 2)
            self.assertTrue(db.backup().exists())

    def test_embeddings_are_encrypted_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = make_db(tmp)
            db.add_user("S002", "Sara", [[0.123456, 0.654321]])
            self.assertNotIn(b"0.123456", (Path(tmp) / "t.db").read_bytes())


class AdminTests(unittest.TestCase):
    def test_setup_login_lockout(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = [0.0]
            auth = AdminAuth(make_db(tmp), clock=lambda: t[0])
            self.assertTrue(auth.needs_setup())
            with self.assertRaises(AuthError):
                auth.create_admin("admin", "weak")
            auth.create_admin("admin", "Strong123")
            auth.login("admin", "Strong123")
            self.assertTrue(auth.verify_current("Strong123"))
            self.assertFalse(auth.verify_current("nope"))
            auth.logout()
            for _ in range(config.MAX_LOGIN_ATTEMPTS):
                with self.assertRaises(AuthError):
                    auth.login("admin", "wrong")
            with self.assertRaises(AuthError) as cm:                # locked, even for the right password
                auth.login("admin", "Strong123")
            self.assertIn("Too many", str(cm.exception))
            t[0] += config.LOGIN_LOCK_SECONDS + 1
            auth.login("admin", "Strong123")

    def test_validators(self):
        self.assertEqual(validate_full_name("  Ali   Khan "), "Ali Khan")
        for bad in ("", "A", "Ali123", "<script>"):
            with self.assertRaises(AuthError):
                validate_full_name(bad)
        self.assertEqual(validate_person_id("S-001"), "S-001")
        for bad in ("ab", "has space", "x" * 21, "a;drop"):
            with self.assertRaises(AuthError):
                validate_person_id(bad)


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = FaceEngine()

    def test_cosine(self):
        self.assertAlmostEqual(cosine_distance([1, 0], [1, 0]), 0.0)
        self.assertAlmostEqual(cosine_distance([1, 0], [0, 1]), 1.0)

    def test_match_logic(self):
        users = [{"user_id": 1, "person_id": "A", "full_name": "A", "embeddings": [[1, 0, 0]]},
                 {"user_id": 2, "person_id": "B", "full_name": "B", "embeddings": [[0, 1, 0]]}]
        user, d, _ = self.engine.match([0.99, 0.05, 0], users, 0.35)
        self.assertEqual(user["person_id"], "A")
        user, d, reason = self.engine.match([0, 0, 1], users, 0.35)          # unknown
        self.assertIsNone(user)
        self.assertEqual(reason, "Unknown face")
        user, _, _ = self.engine.match([1, 0, 0], [], 0.35)                  # nobody registered
        self.assertIsNone(user)
        twins = users + [{"user_id": 3, "person_id": "C", "full_name": "C", "embeddings": [[1, 0.01, 0]]}]
        user, _, reason = self.engine.match([1, 0.005, 0], twins, 0.35)      # ambiguous -> deny
        self.assertIsNone(user)

    def test_detector_runs_and_quality(self):
        blank = np.zeros((480, 640, 3), np.uint8)
        self.assertEqual(self.engine.detect_faces(blank), [])
        ok, msg = self.engine.check_quality(blank, (100, 100, 50, 50))
        self.assertFalse(ok)


class FakeDetector:
    available = True
    def __init__(self, values): self.values = list(values)
    def ear(self, frame): return self.values.pop(0) if self.values else 0.3


class LivenessTests(unittest.TestCase):
    def test_ear(self):
        open_eye = [(0, 0), (1, 1), (2, 1), (3, 0), (2, -1), (1, -1)]
        closed = [(0, 0), (1, .1), (2, .1), (3, 0), (2, -.1), (1, -.1)]
        self.assertGreater(eye_aspect_ratio(open_eye), 0.5)
        self.assertLess(eye_aspect_ratio(closed), 0.1)

    def test_blink_passes_static_fails(self):
        box = (100, 100, 200, 200)
        blink = LivenessChallenge(FakeDetector([0.3] * 8 + [0.1, 0.1, 0.3]), 0, kind="blink")
        results = [blink.update(None, box, 1) for _ in range(11)]
        self.assertEqual(results[-1], "passed")
        photo = LivenessChallenge(FakeDetector([0.3] * 200), 0, kind="blink", timeout=5)
        self.assertEqual({photo.update(None, box, 1) for _ in range(50)}, {"pending"})
        self.assertEqual(photo.update(None, box, 6), "failed")              # timeout

    def test_movement(self):
        c = LivenessChallenge(None, 0)                                        # no MediaPipe -> 'move'
        self.assertEqual(c.kind, "move")
        for _ in range(5):
            self.assertEqual(c.update(None, (100, 100, 200, 200), 1), "pending")
        self.assertEqual(c.update(None, (170, 100, 200, 200), 1), "passed")


class FakeEngine(FaceEngine):
    """Real matching logic, scripted detection/embedding."""
    def __init__(self, embedding):
        super().__init__()
        self.model_state = "ready"
        self.emb = embedding
        self.n_faces = 1
    def detect_faces(self, frame): return [(100, 100, 200, 200)] * self.n_faces
    def check_quality(self, frame, box): return True, "OK"
    def embed(self, frame, box): return self.emb


class AuthenticatorTests(unittest.TestCase):
    def run_flow(self, tmp, embedding, register=True, active=True):
        db = make_db(tmp)
        if register:
            uid = db.add_user("S001", "Ali Khan", [[1.0, 0.0, 0.0]])
            db.set_user_active(uid, active)
        t = [0.0]
        engine = FakeEngine(embedding)
        auth = FaceAuthenticator(db, engine, None, lambda: 0.35, lambda: 5, clock=lambda: t[0])
        frame = np.zeros((480, 640, 3), np.uint8)
        status = None
        for step in range(40):                                  # ~ simulate frames
            t[0] += 0.05
            if auth.state == "LIVENESS":
                engine.detect_faces = lambda f, s=step: [(100 + 20 * (s % 40), 100, 200, 200)]  # head moves
            status = auth.process_frame(frame)
            if auth.state == "RECOGNIZING":
                time.sleep(0.05)
            if status.result:
                break
        return db, auth, status, t

    def test_granted_and_cooldown_single_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            db, auth, status, t = self.run_flow(tmp, [0.98, 0.05, 0.0])
            self.assertTrue(status.result.granted)
            self.assertEqual(status.result.full_name, "Ali Khan")
            for _ in range(30):                                  # face stays in front of the camera
                t[0] += 0.05
                auth.process_frame(np.zeros((480, 640, 3), np.uint8))
            self.assertEqual(len(db.query_logs()), 1)            # cooldown prevents duplicate records

    def test_unknown_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            db, auth, status, _ = self.run_flow(tmp, [0.0, 0.0, 1.0])
            self.assertFalse(status.result.granted)
            self.assertEqual(db.query_logs()[0]["result"], "DENIED")

    def test_deactivated_user_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, status, _ = self.run_flow(tmp, [1.0, 0.0, 0.0], active=False)
            self.assertFalse(status.result.granted)

    def test_static_face_fails_liveness(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = make_db(tmp)
            db.add_user("S001", "Ali Khan", [[1.0, 0.0, 0.0]])
            t = [0.0]
            auth = FaceAuthenticator(db, FakeEngine([1.0, 0, 0]), None, lambda: 0.35, lambda: 5, clock=lambda: t[0])
            status = None
            for _ in range(400):                                 # a photo: face never moves
                t[0] += 0.05
                status = auth.process_frame(np.zeros((480, 640, 3), np.uint8))
                if status.result:
                    break
            self.assertFalse(status.result.granted)
            self.assertIn("Liveness", status.result.reason)

    def test_model_error_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine = FakeEngine([1, 0, 0])
            engine.model_state, engine.model_error = "error", "boom"
            auth = FaceAuthenticator(make_db(tmp), engine, None, lambda: 0.35, lambda: 5)
            status = auth.process_frame(np.zeros((480, 640, 3), np.uint8))
            self.assertEqual(status.level, "bad")
            self.assertIsNone(status.result)

    def test_manual_override_logged(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = make_db(tmp)
            auth = FaceAuthenticator(db, FakeEngine([1, 0, 0]), None, lambda: 0.35, lambda: 5)
            auth.manual_override(True, "admin")
            self.assertEqual(db.query_logs()[0]["method"], "BACKUP_PASSWORD")


if __name__ == "__main__":
    unittest.main()
