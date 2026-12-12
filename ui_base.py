# -*- coding: utf-8 -*-
"""Общие помощники интерфейса: загрузка .ui, подсветка ошибок, сообщения, таблицы."""
from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QMessageBox, QPushButton,
                             QTableWidgetItem, QWidget, QListWidgetItem)

from database import DbError
from repo import BusinessError

UI_DIR = Path(__file__).resolve().parent / "ui"
ROLE_ID = Qt.ItemDataRole.UserRole.value          # 256 — идентификатор записи в ячейке
ROLE_SORT = ROLE_ID + 1                           # ключ сортировки

STRETCH = QHeaderView.ResizeMode.Stretch
CONTENTS = QHeaderView.ResizeMode.ResizeToContents


def load_ui(widget, name):
    uic.loadUi(str(UI_DIR / name), widget)


# ---------------------------------------------------------------- подсветка
def repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def set_error(widget, on=True, tip=None):
    """Красная рамка поля (свойство error) и подсказка с причиной."""
    if widget.property("_tip0") is None:
        widget.setProperty("_tip0", widget.toolTip() or "")
    widget.setProperty("error", "true" if on else "false")
    widget.setToolTip(tip if (on and tip) else widget.property("_tip0"))
    repolish(widget)


def clear_errors(*widgets):
    for w in widgets:
        if w.property("error") == "true":
            set_error(w, False)


def set_role(label, role):
    label.setProperty("role", role)
    repolish(label)


def show_banner(label, text, role=None):
    if role:
        set_role(label, role)
    label.setText(text)
    label.setVisible(True)


def hide_banner(label):
    label.setVisible(False)


# ---------------------------------------------------------------- сообщения
def _box(parent, icon, title, text):
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    return box


def info(parent, title, text):
    box = _box(parent, QMessageBox.Icon.Information, title, text)
    ok = box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(ok)
    box.exec()


def warn(parent, title, text):
    box = _box(parent, QMessageBox.Icon.Warning, title, text)
    ok = box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(ok)
    box.exec()


def error(parent, title, text):
    box = _box(parent, QMessageBox.Icon.Critical, title, text)
    ok = box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(ok)
    box.exec()


def ask(parent, title, text, yes="Да", no="Отмена", danger=False):
    box = _box(parent, QMessageBox.Icon.Warning if danger else QMessageBox.Icon.Question, title, text)
    yes_btn = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
    no_btn = box.addButton(no, QMessageBox.ButtonRole.RejectRole)
    if danger:
        yes_btn.setProperty("variant", "danger")
    else:
        yes_btn.setProperty("variant", "primary")
    no_btn.setProperty("variant", "secondary")
    box.setDefaultButton(no_btn)
    box.exec()
    return box.clickedButton() is yes_btn


def guarded(fn):
    """Декоратор слота: ошибки БД и бизнес-правил показываются окном, а не роняют программу.
    Лишние аргументы сигнала (например, checked) отбрасываются."""
    n = fn.__code__.co_argcount - 1

    def wrapper(self, *args, **kwargs):
        try:
            return fn(self, *args[:n], **kwargs)
        except (DbError, BusinessError) as exc:
            error(self.window(), "Ошибка", str(exc))
        return None

    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


# ---------------------------------------------------------------- таблицы
class SortItem(QTableWidgetItem):
    """Ячейка с отдельным ключом сортировки (числа, даты)."""

    def __init__(self, text, key=None, record_id=None):
        super().__init__(text)
        self.setData(ROLE_SORT, key if key is not None else text.lower())
        if record_id is not None:
            self.setData(ROLE_ID, record_id)
        self.setFlags(self.flags() & ~Qt.ItemFlag.ItemIsEditable)

    def __lt__(self, other):
        a, b = self.data(ROLE_SORT), other.data(ROLE_SORT)
        try:
            return a < b
        except TypeError:
            return str(a) < str(b)


def make_item(text, record_id=None, key=None):
    return SortItem(str(text), key, record_id)


def setup_columns(table, modes):
    """modes — список режимов ширины по столбцам (STRETCH / CONTENTS)."""
    header = table.horizontalHeader()
    header.setStretchLastSection(False)
    for i, mode in enumerate(modes):
        header.setSectionResizeMode(i, mode)


def fill_table(table, rows):
    """rows — списки QTableWidgetItem или строк. Сохраняет порядок сортировки."""
    header = table.horizontalHeader()
    sorting = table.isSortingEnabled()
    col, order = header.sortIndicatorSection(), header.sortIndicatorOrder()
    table.setSortingEnabled(False)
    table.setRowCount(0)                # заодно удаляет виджеты в ячейках
    table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            item = value if isinstance(value, QTableWidgetItem) else make_item(value)
            table.setItem(r, c, item)
    if sorting:
        table.setSortingEnabled(True)
        table.sortByColumn(col, order)


def selected_id(table):
    row = table.currentRow()
    if row < 0 or table.item(row, 0) is None:
        return None
    return table.item(row, 0).data(ROLE_ID)


def actions_widget(buttons):
    """Ячейка «Действия»: buttons = [(текст, вариант, функция, включена, подсказка)]."""
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(8, 3, 8, 3)
    lay.setSpacing(8)
    for text, variant, callback, enabled, tip in buttons:
        btn = QPushButton(text)
        btn.setProperty("variant", variant)
        btn.setEnabled(enabled)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if tip:
            btn.setToolTip(tip)
        btn.clicked.connect(lambda _=False, cb=callback: QTimer.singleShot(0, cb))
        lay.addWidget(btn)
    lay.addStretch(1)
    return box


# ---------------------------------------------------------------- списки с галочками
def fill_checklist(list_widget, options, checked_ids, empty_text="Справочник пуст"):
    list_widget.clear()
    checked = set(checked_ids or [])
    if not options:
        item = QListWidgetItem(empty_text)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        list_widget.addItem(item)
        return
    for rid, label in options:
        item = QListWidgetItem(label)
        item.setData(ROLE_ID, rid)
        item.setCheckState(Qt.CheckState.Checked if rid in checked else Qt.CheckState.Unchecked)
        list_widget.addItem(item)


def toggle_item(item):
    if item.data(ROLE_ID) is None:
        return
    item.setCheckState(Qt.CheckState.Unchecked if item.checkState() == Qt.CheckState.Checked
                       else Qt.CheckState.Checked)


def checked_ids(list_widget):
    out = []
    for i in range(list_widget.count()):
        it = list_widget.item(i)
        if it.data(ROLE_ID) is not None and it.checkState() == Qt.CheckState.Checked:
            out.append(it.data(ROLE_ID))
    return out


# ---------------------------------------------------------------- базовые классы
class UiDialog(QDialog):
    """Диалог из .ui: Enter = основная кнопка, Esc = отмена."""

    def __init__(self, ui_file, parent=None, primary=None):
        super().__init__(parent)
        load_ui(self, ui_file)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        for name in ("cancelButton", "closeButton"):
            btn = getattr(self, name, None)
            if btn is not None:
                btn.setAutoDefault(False)
                btn.clicked.connect(self.reject)
        if primary:
            btn = getattr(self, primary)
            btn.setAutoDefault(True)
            btn.setDefault(True)


NAV_ROUTES = {
    "navSpeciesButton": "species_list",
    "navReferencesButton": "references",
    "navUsersButton": "users",
    "navAuditButton": "audit_log",
    "navSettingsButton": "api_settings",
}
NAV_HIGHLIGHT = {"species_add": "species_list", "species_card": "species_list"}


class Screen(QWidget):
    """Страница приложения: шапка с пользователем, боковое меню, Esc = назад."""
    back_to = None

    def __init__(self, ui_file, app):
        super().__init__()
        load_ui(self, ui_file)
        # без этого стиль фона не применяется к подклассам QWidget (страница оставалась тёмной)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.app = app
        for name, target in NAV_ROUTES.items():
            btn = getattr(self, name, None)
            if btn is not None:
                btn.clicked.connect(lambda _=False, t=target: self.app.go(t))
        logout = getattr(self, "logoutButton", None)
        if logout is not None:
            logout.clicked.connect(lambda _=False: self.app.logout())

    # --- удобные ссылки
    @property
    def repo(self):
        return self.app.repo

    @property
    def user(self):
        return self.app.user

    def on_open(self, **kwargs):
        """Вызывается при каждом показе экрана (обновление данных)."""

    def refresh_header(self):
        label = getattr(self, "userLabel", None)
        if label is None:
            return
        if self.user:
            label.setText(f"{self.user['login']} · {self.user['role_name']}")
        else:
            label.setText("Гость")
        logout = getattr(self, "logoutButton", None)
        if logout is not None:
            logout.setVisible(self.user is not None)

    def sync_nav(self, current):
        sidebar = getattr(self, "sidebarFrame", None)
        if sidebar is not None:
            sidebar.setVisible(self.app.is_admin)
        target = NAV_HIGHLIGHT.get(current, current)
        for name, route in NAV_ROUTES.items():
            btn = getattr(self, name, None)
            if btn is not None:
                btn.setChecked(route == target)

    def go_back(self):
        if self.back_to:
            self.app.go(self.back_to)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.back_to:
            self.go_back()
        else:
            super().keyPressEvent(event)
