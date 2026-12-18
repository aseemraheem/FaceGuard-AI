# FaceGuard-AI 🔐

**AI-Powered Facial Recognition and Biometric Access Control System**

FaceGuard-AI is a Python-based biometric security application designed to control access through facial recognition and liveness detection. It identifies registered users, checks whether a face belongs to an authorized person, and helps prevent unauthorized access.

## ✨ Key Features

- **Face Registration:** Register users through a camera.
- **Facial Recognition:** Identify registered individuals.
- **Liveness Detection:** Perform blink-based and other supported liveness checks.
- **Access Control:** Allow authorized users and reject unauthorized users.
- **Biometric Security:** Includes a biometric encryption key mechanism.
- **Database Management:** Store and manage application records.
- **Activity Logging:** Record security and authentication events.
- **Camera Integration:** Capture live camera input.

## 🛠️ Technologies Used

- Python
- OpenCV
- MediaPipe
- DeepFace (if used in the configured recognition pipeline)
- SQLite (if used by the configured database)
- Tkinter (if used by the GUI)
- Matplotlib

## 📁 Project Structure

```text
FaceGuard-AI/
├── assets/
├── backups/
├── database/
├── gui/
├── logs/
├── secrets/
├── tests/
├── app.py
├── auth.py
├── camera.py
├── config.py
├── database.py
├── face_engine.py
├── liveness.py
├── logger.py
├── security.py
├── services.py
├── requirements.txt
├── README.md
└── .gitignore
```

## ⚙️ Installation

### 1. Clone the repository

```bash
git clone https://github.com/aseemraheem/FaceGuard-AI.git
cd FaceGuard-AI
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

### 3. Activate the environment

Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Run the application

```bash
python app.py
```

## 🧪 Testing

The application can be tested using these scenarios:

1. Register a new authorized user.
2. Verify recognition of the registered user.
3. Test access using an unregistered face.
4. Test liveness detection.
5. Verify authentication activity logs.

## 🔒 Security and Privacy

FaceGuard-AI is an educational biometric security project. Biometric information and encryption keys should be stored securely. Never upload actual biometric records, credentials, or private encryption keys to a public repository.

## 🎓 Project Information

**Project Name:** FaceGuard-AI  
**Category:** Artificial Intelligence / Computer Vision / Information Security  
**Language:** Python  
**Purpose:** Educational and academic project

## 👨‍💻 Developer

**Aseem Raheem**

Computer Science Student

GitHub: https://github.com/aseemraheem

---

*Built as an educational project exploring AI-powered facial recognition and biometric access control.*


## Latest Update

This project demonstrates AI-powered face recognition,
authorized user verification, and security monitoring.

## Future Improvements

- Improve face recognition accuracy.
- Enhance liveness detection.
- Add multi-user access management.
- Improve biometric data protection.
- Develop a more user-friendly dashboard.

## Recent Updates

- Improved face recognition functionality.
- Added liveness detection support.
- Enhanced the authentication workflow.

