"""Main window: login -> sidebar + pages."""
import logging
from tkinter import messagebox

import customtkinter as ctk

import config
from gui.auth_page import AuthPage
from gui.dashboard_page import DashboardPage
from gui.history_page import HistoryPage
from gui.login_page import LoginPage
from gui.register_page import RegisterPage
from gui.settings_page import SettingsPage
from gui.theme import *
from gui.users_page import UsersPage
from gui.widgets import label

logger = logging.getLogger(__name__)

NAV = [("dashboard", "⌂   Dashboard", DashboardPage),
       ("auth", "◉   Face Authentication", AuthPage),
       ("register", "＋   Register User", RegisterPage),
       ("users", "☰   Manage Users", UsersPage),
       ("history", "◷   Access History", HistoryPage),
       ("settings", "⚙   Settings", SettingsPage)]


class MainWindow(ctk.CTk):
    def __init__(self, services):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=BG)
        self.services = services
        self.title(f"{config.APP_NAME} {config.APP_VERSION}")
        self.geometry("1320x820")
        self.minsize(1100, 700)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root_frame = None
        self.pages, self.nav_buttons, self.current = {}, {}, None
        self.show_login()

    def error(self, message: str) -> None:
        logger.error(message)
        messagebox.showerror(config.APP_NAME, message)

    def _clear(self):
        if self.root_frame:
            self.root_frame.destroy()
        self.root_frame = None
        self.pages, self.nav_buttons, self.current = {}, {}, None

    def show_login(self):
        self._clear()
        self.root_frame = LoginPage(self, self)
        self.root_frame.pack(fill="both", expand=True)

    def show_main(self):
        self._clear()
        shell = ctk.CTkFrame(self, fg_color=BG)
        shell.pack(fill="both", expand=True)
        self.root_frame = shell
        shell.columnconfigure(1, weight=1)
        shell.rowconfigure(0, weight=1)

        side = ctk.CTkFrame(shell, fg_color=SURFACE, corner_radius=0, width=250)
        side.grid(row=0, column=0, sticky="ns")
        side.pack_propagate(False)
        label(side, "◉  FaceGuard AI", 20, True, color=GOLD).pack(anchor="w", padx=22, pady=(26, 2))
        label(side, f"Signed in as {self.services.admin_auth.current_admin}", 11, color=MUTED).pack(
            anchor="w", padx=22, pady=(0, 24))
        for key, text, _cls in NAV:
            b = ctk.CTkButton(side, text=text, anchor="w", height=44, corner_radius=10, fg_color="transparent",
                              hover_color=BORDER, text_color=TEXT, font=(FONT, 14),
                              command=lambda k=key: self.navigate(k))
            b.pack(fill="x", padx=14, pady=3)
            self.nav_buttons[key] = b
        ctk.CTkButton(side, text="⏻   Logout", anchor="w", height=44, corner_radius=10, fg_color="transparent",
                      hover_color="#4A1D24", text_color=RED, font=(FONT, 14), command=self.logout).pack(
            side="bottom", fill="x", padx=14, pady=20)

        content = ctk.CTkFrame(shell, fg_color="transparent")
        content.grid(row=0, column=1, sticky="nsew", padx=28, pady=24)
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)
        for key, _t, cls in NAV:
            page = cls(content, self)
            page.grid(row=0, column=0, sticky="nsew")
            page.grid_remove()
            self.pages[key] = page
        self.navigate("dashboard")

    def navigate(self, key: str):
        if self.current:
            self.pages[self.current].on_hide()
            self.pages[self.current].grid_remove()
            self.nav_buttons[self.current].configure(fg_color="transparent")
        self.current = key
        self.pages[key].grid()
        self.nav_buttons[key].configure(fg_color=ACCENT_DARK)
        self.pages[key].on_show()

    def logout(self):
        if self.current:
            self.pages[self.current].on_hide()
        self.services.admin_auth.logout()
        self.show_login()

    def on_close(self):
        if self.current:
            self.pages[self.current].on_hide()
        self.services.shutdown()
        self.destroy()
