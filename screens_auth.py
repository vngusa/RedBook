# -*- coding: utf-8 -*-
"""Экраны гостя: вход, регистрация, подтверждение кода, восстановление пароля."""
from datetime import datetime, timedelta

from PyQt6.QtCore import QEvent, QRegularExpression, Qt
from PyQt6.QtGui import QGuiApplication, QKeySequence, QRegularExpressionValidator
from PyQt6.QtWidgets import QLineEdit

from repo import AuthError
from security import generate_code
from ui_base import (Screen, clear_errors, guarded, hide_banner, info, set_error, show_banner)
from validators import check_login, check_password

CODE_LIFETIME = timedelta(minutes=10)
MAX_CODE_ATTEMPTS = 5


def deliver_code(parent, code):
    """Почтового сервера в учебном проекте нет, поэтому код показывается на экране."""
    info(parent, "Код подтверждения",
         "Почтовый сервер не настроен, поэтому код показан здесь (демонстрационный режим).\n\n"
         f"Ваш код: {code}\n\nКод действует 10 минут.")


def toggle_echo(edit, visible):
    edit.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)


# ======================================================================
class LoginScreen(Screen):
    def __init__(self, app):
        super().__init__("login.ui", app)
        self.loginButton.clicked.connect(self.on_login)
        self.loginEdit.returnPressed.connect(self.passwordEdit.setFocus)
        self.passwordEdit.returnPressed.connect(self.on_login)
        self.showPasswordCheck.toggled.connect(lambda v: toggle_echo(self.passwordEdit, v))
        self.registerButton.clicked.connect(lambda _=False: self.app.go("register"))
        self.forgotPasswordButton.clicked.connect(lambda _=False: self.app.go("reset_password"))

    def on_open(self, login="", **kw):
        clear_errors(self.loginEdit, self.passwordEdit)
        hide_banner(self.errorLabel)
        self.loginEdit.setText(login)
        self.passwordEdit.clear()
        self.showPasswordCheck.setChecked(False)
        (self.passwordEdit if login else self.loginEdit).setFocus()

    def fail(self, text):
        show_banner(self.errorLabel, text)
        set_error(self.loginEdit, True)
        set_error(self.passwordEdit, True)

    @guarded
    def on_login(self):
        clear_errors(self.loginEdit, self.passwordEdit)
        hide_banner(self.errorLabel)
        login = self.loginEdit.text().strip()
        password = self.passwordEdit.text()
        if not login or not password:
            self.fail("Введите логин и пароль")
            return
        try:
            user = self.repo.authenticate(login, password)
        except AuthError as exc:
            self.repo.log_login_attempt(login, "Неудачная попытка входа")
            self.fail(str(exc))
            return
        self.app.login_user(user)


# ======================================================================
class RegisterScreen(Screen):
    back_to = "login"

    def __init__(self, app):
        super().__init__("register.ui", app)
        self.backButton.clicked.connect(lambda _=False: self.app.go("login"))
        self.registerButton.clicked.connect(self.on_register)
        self.loginEdit.returnPressed.connect(self.passwordEdit.setFocus)
        self.passwordEdit.returnPressed.connect(self.confirmEdit.setFocus)
        self.confirmEdit.returnPressed.connect(self.on_register)

    def on_open(self, **kw):
        for e in (self.loginEdit, self.passwordEdit, self.confirmEdit):
            e.clear()
            clear_errors(e)
        hide_banner(self.errorLabel)
        self.loginEdit.setFocus()

    @guarded
    def on_register(self):
        for e in (self.loginEdit, self.passwordEdit, self.confirmEdit):
            clear_errors(e)
        hide_banner(self.errorLabel)
        login = self.loginEdit.text().strip()
        pw, confirm = self.passwordEdit.text(), self.confirmEdit.text()
        problems = []
        msg = check_login(login)
        if msg:
            problems.append(msg)
            set_error(self.loginEdit, True)
        msg = check_password(pw)
        if msg:
            problems.append(msg)
            set_error(self.passwordEdit, True)
        elif pw != confirm:
            problems.append("Пароли не совпадают")
            set_error(self.confirmEdit, True)
        if not problems and self.repo.login_exists(login):
            problems.append("Пользователь с таким логином уже существует")
            set_error(self.loginEdit, True)
        if problems:
            show_banner(self.errorLabel, "\n".join(problems))
            return
        code = generate_code()
        self.app.pending = dict(mode="register", login=login, password=pw, code=code,
                                expires=datetime.now() + CODE_LIFETIME, attempts=0)
        deliver_code(self, code)
        self.app.go("confirm_code")


# ======================================================================
class ConfirmCodeScreen(Screen):
    def __init__(self, app):
        super().__init__("confirm_code.ui", app)
        self.codeEdits = [getattr(self, f"codeEdit{i}") for i in range(1, 7)]
        digit = QRegularExpressionValidator(QRegularExpression("[0-9]"))
        for i, edit in enumerate(self.codeEdits):
            edit.setValidator(digit)
            edit.installEventFilter(self)
            if i < len(self.codeEdits) - 1:
                edit.textChanged.connect(lambda text, nxt=self.codeEdits[i + 1]: nxt.setFocus() if text else None)
            else:
                edit.textChanged.connect(lambda text: self.on_confirm() if text else None)
        self.confirmButton.clicked.connect(self.on_confirm)
        self.resendButton.clicked.connect(self.on_resend)
        self.backButton.clicked.connect(self.on_back)

    # --- ввод кода
    def eventFilter(self, obj, event):
        if obj in self.codeEdits and event.type() == QEvent.Type.KeyPress:
            idx = self.codeEdits.index(obj)
            if event.key() == Qt.Key.Key_Backspace and not obj.text() and idx > 0:
                prev = self.codeEdits[idx - 1]
                prev.setFocus()
                prev.clear()
                return True
            if event.matches(QKeySequence.StandardKey.Paste):
                digits = "".join(ch for ch in QGuiApplication.clipboard().text() if ch.isdigit())[:6]
                if digits:
                    for e in self.codeEdits:
                        e.blockSignals(True)
                        e.clear()
                    for e, ch in zip(self.codeEdits, digits):
                        e.setText(ch)
                    for e in self.codeEdits:
                        e.blockSignals(False)
                    self.codeEdits[min(len(digits), 6) - 1].setFocus()
                    return True
        return super().eventFilter(obj, event)

    def on_open(self, **kw):
        pending = self.app.pending
        if not pending:
            self.app.go("login")
            return
        self.clear_boxes()
        hide_banner(self.errorLabel)
        self.hintLabel.setText(f"Введите 6-значный код для учётной записи «{pending['login']}»")
        self.codeEdits[0].setFocus()

    def clear_boxes(self):
        for e in self.codeEdits:
            e.blockSignals(True)
            e.clear()
            set_error(e, False)
            e.blockSignals(False)

    def fail(self, text):
        show_banner(self.errorLabel, text)
        for e in self.codeEdits:
            set_error(e, True)

    @guarded
    def on_confirm(self):
        pending = self.app.pending
        if not pending:
            self.app.go("login")
            return
        hide_banner(self.errorLabel)
        code = "".join(e.text() for e in self.codeEdits)
        if len(code) != 6:
            self.fail("Введите все 6 цифр кода")
            return
        if datetime.now() > pending["expires"]:
            self.fail("Срок действия кода истёк. Нажмите «Отправить код повторно»")
            return
        if code != pending["code"]:
            pending["attempts"] += 1
            if pending["attempts"] >= MAX_CODE_ATTEMPTS:
                self.app.pending = None
                info(self, "Подтверждение", "Слишком много неверных попыток. Начните процедуру заново.")
                self.app.go("login")
                return
            self.fail(f"Неверный код. Осталось попыток: {MAX_CODE_ATTEMPTS - pending['attempts']}")
            self.clear_boxes()
            self.codeEdits[0].setFocus()
            return
        if pending["mode"] == "register":
            self.repo.register_user(pending["login"], pending["password"])
            user = self.repo.get_user(pending["login"])
            self.repo.log(user, "Регистрация", pending["login"])
            login = pending["login"]
            self.app.pending = None
            info(self, "Регистрация", "Учётная запись создана. Теперь войдите в систему.")
            self.app.go("login", login=login)
        else:
            pending["verified"] = True
            self.app.go("new_password")

    @guarded
    def on_resend(self):
        pending = self.app.pending
        if not pending:
            return
        pending.update(code=generate_code(), expires=datetime.now() + CODE_LIFETIME, attempts=0)
        self.clear_boxes()
        hide_banner(self.errorLabel)
        deliver_code(self, pending["code"])
        self.codeEdits[0].setFocus()

    def on_back(self):
        pending = self.app.pending
        self.app.go("reset_password" if pending and pending["mode"] == "reset" else "register")


# ======================================================================
class ResetPasswordScreen(Screen):
    back_to = "login"

    def __init__(self, app):
        super().__init__("reset_password.ui", app)
        self.backButton.clicked.connect(lambda _=False: self.app.go("login"))
        self.getCodeButton.clicked.connect(self.on_get_code)
        self.loginEdit.returnPressed.connect(self.on_get_code)

    def on_open(self, **kw):
        self.loginEdit.clear()
        clear_errors(self.loginEdit)
        hide_banner(self.errorLabel)
        self.loginEdit.setFocus()

    @guarded
    def on_get_code(self):
        clear_errors(self.loginEdit)
        hide_banner(self.errorLabel)
        login = self.loginEdit.text().strip()
        if not login:
            show_banner(self.errorLabel, "Введите логин")
            set_error(self.loginEdit, True)
            return
        user = self.repo.get_user(login)
        if not user:
            show_banner(self.errorLabel, "Пользователь с таким логином не найден")
            set_error(self.loginEdit, True)
            return
        code = generate_code()
        self.app.pending = dict(mode="reset", login=user["login"], user_id=user["user_id"], code=code,
                                expires=datetime.now() + CODE_LIFETIME, attempts=0, verified=False)
        deliver_code(self, code)
        self.app.go("confirm_code")


class NewPasswordScreen(Screen):
    back_to = "login"

    def __init__(self, app):
        super().__init__("new_password.ui", app)
        self.backButton.clicked.connect(self.on_cancel)
        self.saveButton.clicked.connect(self.on_save)
        self.passwordEdit.returnPressed.connect(self.confirmEdit.setFocus)
        self.confirmEdit.returnPressed.connect(self.on_save)

    def on_open(self, **kw):
        pending = self.app.pending
        if not pending or pending.get("mode") != "reset" or not pending.get("verified"):
            self.app.pending = None
            self.app.go("login")
            return
        for e in (self.passwordEdit, self.confirmEdit):
            e.clear()
            clear_errors(e)
        hide_banner(self.errorLabel)
        self.passwordEdit.setFocus()

    def on_cancel(self):
        self.app.pending = None
        self.app.go("login")

    @guarded
    def on_save(self):
        pending = self.app.pending
        if not pending or not pending.get("verified"):
            self.app.go("login")
            return
        clear_errors(self.passwordEdit, self.confirmEdit)
        hide_banner(self.errorLabel)
        pw, confirm = self.passwordEdit.text(), self.confirmEdit.text()
        msg = check_password(pw)
        if msg:
            show_banner(self.errorLabel, msg)
            set_error(self.passwordEdit, True)
            return
        if pw != confirm:
            show_banner(self.errorLabel, "Пароли не совпадают")
            set_error(self.confirmEdit, True)
            return
        self.repo.set_password(pending["user_id"], pw)
        user = self.repo.get_user(pending["login"])
        self.repo.log(user, "Восстановление пароля", pending["login"])
        login = pending["login"]
        self.app.pending = None
        info(self, "Новый пароль", "Пароль изменён. Войдите с новым паролем.")
        self.app.go("login", login=login)
