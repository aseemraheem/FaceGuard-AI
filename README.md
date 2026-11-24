# FaceGuard AI

A desktop **face-unlock style access control** application for Windows, written in Python.
Only registered and authorised people are granted access; everybody else is denied.
Everything runs locally - no cloud services, no paid APIs.

> Software-only project: it does **not** control any physical lock or door.

## Features
- Admin account (first run creates it), PBKDF2-SHA256 salted password hashing, login lock-out after 5 failed attempts
- Dashboard: registered users, granted / denied counts, recent activity
- User registration with guided capture of 5 quality-checked face samples (size, blur, lighting, one face only)
- Face embeddings (not photos) stored **encrypted** in SQLite
- Live face authentication: detection -> liveness challenge -> recognition -> decision
- Green **ACCESS GRANTED** / red **ACCESS DENIED** screen, recognised user's name, cooldown between attempts
- Liveness: random blink or head-movement challenge (see limitations)
- Access history with search, result/date filters and CSV export
- Manage users (activate / deactivate / delete), settings (camera, threshold, cooldown), database backup
- Manual backup authentication (admin password) for demonstrations
- Fails closed: camera, model or database errors never grant access

## Technologies
Python 3.10/3.11, OpenCV, DeepFace (Facenet) + TensorFlow, MediaPipe (blinks), NumPy, SQLite,
CustomTkinter, Pillow, `cryptography` (Fernet), `logging`.

## Installation (Windows 10/11, PowerShell)
1. Install **Python 3.11 (64-bit)** from python.org (tick "Add Python to PATH").
2. In VS Code: *File > Open Folder...* and choose the `FaceGuard-AI` folder, then open a terminal (`Ctrl+``).
```powershell
py -3.11 --version
py -3.11 -m venv venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```
The install is large (TensorFlow, ~600 MB). If `mediapipe` fails, remove its line from `requirements.txt` and run again.

## Run
```powershell
python app.py
```
- **First start:** create the administrator account.
- **First face authentication / registration:** DeepFace downloads the Facenet weights (~90 MB) once - internet needed once, then it works offline.
- Run the automated tests (no webcam needed): `python -m unittest discover -s tests -v`

## How authentication works
1. OpenCV detects exactly one good-quality face.
2. A random **liveness challenge** (blink or head movement) must be passed within 10 s.
3. Only then DeepFace creates an embedding which is compared (cosine distance) with every *active* user.
4. Access is granted only if the best distance is below the threshold (default 0.35) and no other user matches almost equally well.
5. The attempt is logged once; a cooldown (default 8 s) prevents repeated records.

Tuning: lower threshold = stricter. If real users get rejected, raise it slowly (max ~0.45); improve lighting first.

## Project structure
```
FaceGuard-AI/
├── app.py            entry point
├── config.py         paths and constants
├── services.py       creates shared objects
├── database.py       SQLite (users, logs, settings, backup)
├── security.py       password hashing + embedding encryption
├── auth.py           admin login, validation, face access decision
├── face_engine.py    detection, quality checks, DeepFace embeddings, matching
├── liveness.py       blink / head-movement challenges
├── camera.py         threaded webcam access
├── logger.py         logging setup
├── gui/              CustomTkinter pages (login, dashboard, auth, register, users, history, settings)
├── tests/            unit tests
├── assets/ database/ logs/ backups/ secrets/
└── requirements.txt, .gitignore, README.md
```
Differences to the suggested layout: no `registered_faces/` folder (photos are intentionally **not** stored), plus `secrets/` for the encryption key.

## Screenshots
Add your own screenshots here after running the app (`docs/dashboard.png`, `docs/authentication.png`, ...).

## Security and privacy notes
- Passwords: salted PBKDF2-SHA256 (240 000 iterations). Never stored in plain text.
- Face embeddings are encrypted (Fernet). The key is in `secrets/biometric.key`. **Back it up and never commit it** - losing it makes stored faces unreadable; leaking it together with the database exposes them.
- Embeddings are still biometric data. Obtain **informed consent**, tell people why the data is processed, allow deletion (Manage Users > Delete), and follow laws that apply to you (e.g. GDPR).
- The CSV export and backups contain personal data - store them securely.
- Registration and management are available only after admin login.
- Windows file permissions on the key file are not hardened by this project; use a user account protected by a password and disk encryption (BitLocker).

## Known limitations (please read)
- **Liveness is basic.** Blink/head-movement challenges defeat a static photo (printed or on a screen) but **not** video replay, deepfakes, 3D masks, or a moving photo held by hand. Real products use depth/IR cameras and trained anti-spoofing models.
- Identity and liveness are checked on the same continuous face track but not cryptographically linked; someone could in theory swap in front of the camera mid-challenge.
- Haar-cascade detection needs a roughly frontal, well-lit face. Facenet accuracy drops with poor light, strong angles, glasses glare.
- Face recognition can produce false accepts/rejects; it is not suitable as the only protection for valuable assets.
- Single administrator, single camera, no network features.

## Troubleshooting
- *Camera could not be opened*: close Zoom/Teams/browser tabs using the camera; Windows Settings > Privacy > Camera must allow desktop apps; pick another camera in Settings > Scan cameras.
- *Model could not be loaded*: connect to the internet for the first run; check the message in `logs/faceguard.log`.
- *pip dependency conflicts*: use a fresh virtual environment and Python 3.10/3.11 (TensorFlow 2.15 does not support 3.12+).
- Forgot the admin password: close the app, delete `database/faceguard.db` **and** accept that registered users are lost (restore from a backup if you have one - but then you also remember the password in it).

## Future improvements
Trained anti-spoofing model, depth/IR camera support, multiple admins/roles, password change screen, DeepFace RetinaFace/MTCNN detectors, hardware (relay/Arduino) integration, automatic data-retention policy, installer (.exe) via PyInstaller.
