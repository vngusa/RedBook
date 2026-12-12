
import sys
import traceback
from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon, QPalette
from PyQt6.QtWidgets import QApplication, QMessageBox, QStackedWidget

from config import APP_DIR, LOG_PATH, load_db_config
from database import Database, DbError
from dialogs import DbConnectionDialog
from repo import Repo
from schema import ROLE_ADMIN, ensure_schema
from screens_admin import ApiSettingsScreen, AuditLogScreen, ReferencesScreen, UsersScreen
from screens_auth import ConfirmCodeScreen, LoginScreen, NewPasswordScreen, RegisterScreen, ResetPasswordScreen
from screens_species import SpeciesAddScreen, SpeciesCardScreen, SpeciesListScreen
from ui_base import UI_DIR


SCREENS = {
    "login": (LoginScreen, "guest"),
    "register": (RegisterScreen, "guest"),
    "confirm_code": (ConfirmCodeScreen, "guest"),
    "reset_password": (ResetPasswordScreen, "guest"),
    "new_password": (NewPasswordScreen, "guest"),
    "species_list": (SpeciesListScreen, "user"),
    "species_card": (SpeciesCardScreen, "user"),
    "species_add": (SpeciesAddScreen, "admin"),
    "references": (ReferencesScreen, "admin"),
    "users": (UsersScreen, "admin"),
    "audit_log": (AuditLogScreen, "admin"),
    "api_settings": (ApiSettingsScreen, "admin"),
}


class App(QStackedWidget):
    """Главное окно: стопка экранов, текущий пользователь, навигация с проверкой прав."""

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.repo = Repo(db)
        self.user = None            # вошедший пользователь (словарь) или None для гостя
        self.pending = None         # процедура с кодом подтверждения (регистрация / сброс пароля)
        self._nav = 0
        self.setWindowTitle("Красная книга Коми")
        self.setWindowIcon(QIcon(str(APP_DIR / "assets" / "app_icon.png")))
        self.resize(1280, 760)
        self.setMinimumSize(1100, 680)
        self.access = {}
        self.screens = {}
        for name, (cls, level) in SCREENS.items():
            self.screens[name] = cls(self)
            self.access[name] = level
            self.addWidget(self.screens[name])

    @property
    def is_admin(self):
        return bool(self.user and self.user["id_role"] == ROLE_ADMIN)

    # ---------- навигация ----------
    def go(self, name, **kwargs):
        level = self.access[name]
        if level != "guest" and not self.user:
            name, kwargs = "login", {}
        elif level == "admin" and not self.is_admin:
            name, kwargs = "species_list", {}
        screen = self.screens[name]
        self._nav += 1
        token = self._nav
        screen.on_open(**kwargs)
        if token != self._nav:      # экран во время открытия перенаправил на другой
            return
        self.setCurrentWidget(screen)
        screen.refresh_header()
        screen.sync_nav(name)

    # ---------- сеанс ----------
    def login_user(self, user):
        self.user = user
        try:
            self.repo.log(user, "Вход в систему")
        except DbError:
            pass
        self.go("species_list")

    def logout(self):
        if self.user:
            try:
                self.repo.log(self.user, "Выход из системы")
            except DbError:
                pass
        self.user = None
        self.pending = None
        self.go("login")

    def closeEvent(self, event):
        for screen in self.screens.values():
            shutdown = getattr(screen, "shutdown", None)
            if shutdown:
                shutdown()
        self.db.close()
        super().closeEvent(event)


# ======================================================================
def apply_theme(app):
    app.setStyle("Fusion")
    try:                                    # Qt 6.8+: не следовать тёмной теме Windows
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    except AttributeError:
        pass
    palette = QPalette()
    R = QPalette.ColorRole
    for role, color in [(R.Window, "#f4f6f1"), (R.WindowText, "#26302b"), (R.Base, "#ffffff"),
                        (R.AlternateBase, "#f8faf6"), (R.Text, "#26302b"), (R.Button, "#ffffff"),
                        (R.ButtonText, "#26302b"), (R.ToolTipBase, "#26302b"), (R.ToolTipText, "#ffffff"),
                        (R.PlaceholderText, "#8a948d"), (R.Highlight, "#1f4d3a"),
                        (R.HighlightedText, "#ffffff"), (R.Link, "#1f4d3a")]:
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    qss = (UI_DIR / "style.qss").read_text(encoding="utf-8")
    app.setStyleSheet(qss.replace("@ASSETS@", (APP_DIR / "assets").as_posix()))


def install_excepthook():
    """Непредвиденная ошибка не закрывает программу: пишется в журнал и показывается окном."""
    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as fh:
                fh.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}")
        except OSError:
            pass
        if sys.stderr:
            sys.stderr.write(text)
        try:
            box = QMessageBox(QMessageBox.Icon.Critical, "Непредвиденная ошибка",
                              f"{exc}\n\nПодробности записаны в файл {LOG_PATH.name}")
            box.exec()
        except Exception:  # noqa: BLE001
            pass
    sys.excepthook = hook


def ask_db_problem(message):
    box = QMessageBox(QMessageBox.Icon.Warning, "База данных недоступна", message)
    settings = box.addButton("Настроить подключение", QMessageBox.ButtonRole.AcceptRole)
    retry = box.addButton("Повторить", QMessageBox.ButtonRole.ActionRole)
    quit_btn = box.addButton("Выход", QMessageBox.ButtonRole.RejectRole)
    settings.setProperty("variant", "primary")
    retry.setProperty("variant", "secondary")
    quit_btn.setProperty("variant", "secondary")
    box.setDefaultButton(settings)
    box.exec()
    clicked = box.clickedButton()
    if clicked is settings:
        return "settings"
    if clicked is retry:
        return "retry"
    return "exit"


def connect_database():
    """Подключается к MySQL и проверяет схему; при проблемах предлагает исправить настройки."""
    cfg = load_db_config()
    while True:
        db = Database(cfg)
        try:
            db.connect()
            problem = ensure_schema(db, cfg["auto_migrate"].strip().lower() in ("yes", "true", "1", "on"))
            if problem is None:
                return db
            db.close()
            message = problem
        except DbError as exc:
            db.close()
            message = str(exc)
        choice = ask_db_problem(message)
        if choice == "exit":
            return None
        if choice == "settings":
            if DbConnectionDialog(cfg).exec():
                cfg = load_db_config()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Красная книга Коми")
    app.setWindowIcon(QIcon(str(APP_DIR / "assets" / "app_icon.png")))
    apply_theme(app)
    install_excepthook()
    db = connect_database()
    if db is None:
        return 1
    window = App(db)
    window.show()
    window.go("login")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
