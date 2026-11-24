"""FaceGuard AI - entry point.   Run with:  python app.py"""
import sys
import tkinter as tk
from tkinter import messagebox

from logger import setup_logging


def check_dependencies() -> None:
    required = {"cv2": "opencv-python", "numpy": "numpy", "PIL": "Pillow",
                "customtkinter": "customtkinter", "cryptography": "cryptography"}
    missing = []
    for module, package in required.items():
        try:
            __import__(module)
        except ImportError:
            missing.append(package)
    if missing:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("FaceGuard AI - missing packages",
                             "Please install: " + ", ".join(missing) + "\n\nRun:  pip install -r requirements.txt")
        sys.exit(1)


def main() -> None:
    setup_logging()
    check_dependencies()
    try:
        from services import Services
        services = Services()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).exception("Startup failed")
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("FaceGuard AI - startup error", f"The application could not start:\n\n{exc}")
        sys.exit(1)
    from gui.main_window import MainWindow
    MainWindow(services).mainloop()


if __name__ == "__main__":
    main()
