# -*- coding: utf-8 -*-
"""Диалоговые окна приложения."""
from datetime import date
from pathlib import Path

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
                             QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout)

import io_files
from config import save_db_config
from database import Database, DbError
from refs import fmt_date, validate_values
from repo import BusinessError
from ui_base import (CONTENTS, STRETCH, UiDialog, clear_errors, fill_table, hide_banner, make_item,
                     repolish, set_error, setup_columns, show_banner)
from validators import check_coords, check_login, check_password


# ======================================================================
class DbConnectionDialog(UiDialog):
    """Настройка подключения к MySQL (сохраняется в config.ini)."""

    def __init__(self, cfg, parent=None, message=None):
        super().__init__("db_connection.ui", parent, primary="saveButton")
        self.cfg = dict(cfg)
        self.hostEdit.setText(cfg["host"])
        self.portEdit.setText(str(cfg["port"]))
        self.userEdit.setText(cfg["user"])
        self.passwordEdit.setText(cfg["password"])
        self.databaseEdit.setText(cfg["database"])
        self.testButton.setAutoDefault(False)
        self.testButton.clicked.connect(self.on_test)
        self.saveButton.clicked.connect(self.on_save)
        if message:
            show_banner(self.statusLabel, message, "error")

    def _collect(self):
        port = self.portEdit.text().strip() or "3306"
        if not port.isdigit() or not 0 < int(port) < 65536:
            show_banner(self.statusLabel, "Порт — число от 1 до 65535", "error")
            return None
        cfg = dict(self.cfg)
        cfg.update(host=self.hostEdit.text().strip() or "127.0.0.1", port=port,
                   user=self.userEdit.text().strip() or "root", password=self.passwordEdit.text(),
                   database=self.databaseEdit.text().strip() or "RedBook")
        return cfg

    def _try(self, cfg):
        db = Database(cfg)
        try:
            db.connect()
        except DbError as exc:
            show_banner(self.statusLabel, str(exc), "error")
            return False
        finally:
            db.close()
        return True

    def on_test(self):
        cfg = self._collect()
        if cfg and self._try(cfg):
            show_banner(self.statusLabel, "Подключение установлено", "success")

    def on_save(self):
        cfg = self._collect()
        if cfg is None:
            return
        if not self._try(cfg):
            return
        save_db_config(cfg)
        self.cfg = cfg
        self.accept()


# ======================================================================
class ObservationDialog(UiDialog):
    """Добавление и изменение наблюдения."""

    def __init__(self, parent, species, species_id, obs=None, observer=""):
        super().__init__("observation_add.ui", parent, primary="saveButton")
        self.editing = obs is not None
        self.setWindowTitle("Изменение наблюдения" if self.editing else "Новое наблюдение")
        self.titleLabel.setText("Изменение наблюдения" if self.editing else "Новое наблюдение")
        for sid, name in species:
            self.speciesCombo.addItem(name, sid)
        idx = self.speciesCombo.findData(species_id)
        if idx >= 0:
            self.speciesCombo.setCurrentIndex(idx)
        self.speciesCombo.setEnabled(False)            # вид задаётся карточкой, из которой открыт диалог
        today = QDate.currentDate()
        self.dateEdit.setMaximumDate(today)
        self.dateEdit.setDate(today)
        self.countSpin.setValue(1)
        self.observerEdit.setText(observer)
        if obs:
            d = obs["observation_date"]
            self.dateEdit.setDate(QDate(d.year, d.month, d.day))
            self.observerEdit.setText(obs["observer_name"] or "")
            self.coordsEdit.setText(obs["coordinates"] or "")
            self.countSpin.setValue(obs["specimen_count"] or 0)
        self.saveButton.clicked.connect(self.on_save)

    def on_save(self):
        clear_errors(self.dateEdit, self.coordsEdit)
        hide_banner(self.errorLabel)
        self.dateErrorLabel.setVisible(False)
        ok = True
        d = self.dateEdit.date().toPyDate()
        if d > date.today():
            self.dateErrorLabel.setVisible(True)
            set_error(self.dateEdit, True)
            ok = False
        msg = check_coords(self.coordsEdit.text())
        if msg:
            set_error(self.coordsEdit, True, msg)
            show_banner(self.errorLabel, msg)
            ok = False
        if ok:
            self.accept()

    def values(self):
        return dict(species_id=self.speciesCombo.currentData(),
                    date=self.dateEdit.date().toPyDate(),
                    observer=self.observerEdit.text().strip(),
                    coords=self.coordsEdit.text().strip(),
                    count=self.countSpin.value())


class ObservationDeleteDialog(UiDialog):
    def __init__(self, parent, details):
        super().__init__("observation_delete.ui", parent, primary="deleteButton")
        self.detailsLabel.setText(details)
        self.deleteButton.clicked.connect(self.accept)


# ======================================================================
class ExportDialog(UiDialog):
    def __init__(self, parent, count):
        super().__init__("export_dialog.ui", parent, primary="exportButton")
        self.scopeLabel.setText(f"Будет выгружено записей: {count} (с учётом текущих поиска и фильтров).")
        self.exportButton.clicked.connect(self.on_export)
        self._checks = {"name": self.nameCheck, "class": self.classCheck, "rarity": self.rarityCheck,
                        "date": self.dateCheck, "population": self.populationCheck}
        for chk in self._checks.values():
            chk.toggled.connect(lambda _=False: self.errorLabel.setVisible(False))

    def on_export(self):
        if not self.columns():
            self.errorLabel.setVisible(True)
            return
        self.accept()

    def columns(self):
        return [k for k, chk in self._checks.items() if chk.isChecked()]

    def format(self):
        return "xlsx" if self.excelRadio.isChecked() else "csv"


# ======================================================================
class ImportDialog(UiDialog):
    """Выбор файла для импорта: кнопка или перетаскивание."""

    def __init__(self, parent):
        super().__init__("import_dialog.ui", parent, primary="importButton")
        self.path = None
        self.setAcceptDrops(True)
        self.chooseFileButton.setAutoDefault(False)
        self.templateButton.setAutoDefault(False)
        self.chooseFileButton.clicked.connect(self.on_choose)
        self.templateButton.clicked.connect(self.on_template)
        self.importButton.clicked.connect(self.accept)

    def _set_path(self, path):
        self.path = path
        self.fileLabel.setText(Path(path).name)
        self.importButton.setEnabled(True)

    def on_choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите файл для импорта", "",
                                              "Таблицы (*.csv *.xlsx);;Все файлы (*.*)")
        if path:
            self._set_path(path)

    def on_template(self):
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить шаблон", "shablon_nablyudenii.csv",
                                              "CSV (*.csv)")
        if path:
            io_files.write_import_template(path)

    # --- перетаскивание файла
    def _drop_path(self, event):
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if p.lower().endswith((".csv", ".xlsx")):
                return p
        return None

    def _highlight(self, on):
        self.dropArea.setProperty("active", "true" if on else "false")
        repolish(self.dropArea)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and self._drop_path(event):
            event.acceptProposedAction()
            self._highlight(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._highlight(False)

    def dropEvent(self, event):
        self._highlight(False)
        p = self._drop_path(event)
        if p:
            self._set_path(p)
            event.acceptProposedAction()


class ImportReportDialog(UiDialog):
    """Отчёт: список ошибок (импорт отменён) либо сообщение об успехе."""

    def __init__(self, parent, errors=None, imported=0, total=0, file_name="", import_kind="наблюдений"):
        super().__init__("import_errors.ui", parent, primary="closeButton")
        self.closeButton.clicked.connect(self.accept)
        if errors:
            rows = len(errors)
            show_banner(self.bannerLabel, "Импорт отменён, данные в базе не изменены", "error")
            self.summaryLabel.setText(f"Файл: {file_name}. Найдено ошибок: {rows}. "
                                      "Исправьте файл и повторите импорт.")
            setup_columns(self.errorsTable, [CONTENTS, CONTENTS, STRETCH])
            fill_table(self.errorsTable, [[make_item(r), make_item(f), make_item(why)]
                                          for r, f, why in errors])
        else:
            self.setWindowTitle("Импорт выполнен")
            self.titleLabel.setText("Импорт выполнен")
            show_banner(self.bannerLabel, f"Успешно добавлено {import_kind}: {imported}", "success")
            self.summaryLabel.setText(f"Файл: {file_name}. Обработано строк: {total}. "
                                      "Копия файла сохранена в архив импортов, событие записано в журнал аудита.")
            self.errorsTable.setVisible(False)
            self.setMinimumHeight(0)
            self.adjustSize()


# ======================================================================
class _FormDialog(QDialog):
    """Диалог-форма, собираемая из описания полей. Сохранение выполняет on_save(values),
    при ошибке (BusinessError) окно остаётся открытым и показывает причину."""

    def __init__(self, parent, title, on_save, save_text="Сохранить"):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setMinimumWidth(500)
        self.on_save = on_save
        self.fields = {}
        self.error_labels = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(10)
        t = QLabel(title)
        t.setProperty("role", "title")
        root.addWidget(t)
        self.banner = QLabel()
        self.banner.setProperty("role", "error")
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)
        root.addWidget(self.banner)
        self.form_box = QVBoxLayout()
        self.form_box.setSpacing(10)
        root.addLayout(self.form_box)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setProperty("variant", "secondary")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        self.save_btn = QPushButton(save_text)
        self.save_btn.setAutoDefault(True)
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self._submit)
        row.addWidget(cancel)
        row.addWidget(self.save_btn)
        root.addSpacing(6)
        root.addLayout(row)

    def add_field(self, key, label, widget, hint=None):
        box = QVBoxLayout()
        box.setSpacing(6)
        box.addWidget(QLabel(label))
        box.addWidget(widget)
        if hint:
            h = QLabel(hint)
            h.setProperty("role", "muted")
            box.addWidget(h)
        err = QLabel()
        err.setProperty("role", "fieldError")
        err.setVisible(False)
        box.addWidget(err)
        self.form_box.addLayout(box)
        self.fields[key] = widget
        self.error_labels[key] = err

    def field_error(self, key, text):
        set_error(self.fields[key], True)
        self.error_labels[key].setText(text)
        self.error_labels[key].setVisible(True)

    def reset_errors(self):
        for key, w in self.fields.items():
            if isinstance(w, QCheckBox):
                continue
            set_error(w, False)
            self.error_labels[key].setVisible(False)
        self.banner.setVisible(False)

    def _submit(self):
        self.reset_errors()
        values = self.collect()
        if values is None:
            return
        try:
            self.on_save(values)
        except BusinessError as exc:
            show_banner(self.banner, str(exc))
            return
        except DbError as exc:
            show_banner(self.banner, f"Ошибка базы данных: {exc}")
            return
        self.accept()

    def collect(self):                 # переопределяется
        raise NotImplementedError


class RecordDialog(_FormDialog):
    """Добавление/изменение записи справочника по описанию из refs.REFERENCES."""

    def __init__(self, parent, spec, on_save, values=None):
        editing = values is not None
        super().__init__(parent, f"{'Изменение' if editing else 'Новая запись'}: {spec['title'].lower()}",
                         on_save)
        self.spec = spec
        for f in spec["fields"]:
            kind = f["kind"]
            if kind == "multiline":
                w = QPlainTextEdit()
                w.setMinimumHeight(90)
                w.setPlainText(str(values.get(f["key"]) or "") if editing else "")
            elif kind == "choice":
                w = QComboBox()
                w.addItem("— не выбрано —", None)
                for opt in f["options"]:
                    w.addItem(opt, opt)
                if editing and values.get(f["key"]):
                    i = w.findData(values[f["key"]])
                    w.setCurrentIndex(max(i, 0))
            else:
                w = QLineEdit()
                if f.get("max_len"):
                    w.setMaxLength(f["max_len"])
                if kind == "date":
                    w.setPlaceholderText("дд.мм.гггг")
                if editing and values.get(f["key"]) is not None:
                    v = values[f["key"]]
                    w.setText(fmt_date(v) if kind == "date" else self._plain(v))
            star = " *" if f["required"] else ""
            self.add_field(f["key"], f["label"] + star, w, f.get("hint") if kind in ("int", "year", "decimal", "date") else None)

    @staticmethod
    def _plain(v):
        from refs import fmt_number
        return fmt_number(v) if not isinstance(v, (int, str)) else str(v)

    def collect(self):
        raw = {}
        for key, w in self.fields.items():
            if isinstance(w, QPlainTextEdit):
                raw[key] = w.toPlainText()
            elif isinstance(w, QComboBox):
                raw[key] = w.currentData()
            else:
                raw[key] = w.text()
        clean, errors = validate_values(self.spec, raw)
        if errors:
            for key, text in errors.items():
                self.field_error(key, text)
            show_banner(self.banner, "Проверьте выделенные поля")
            return None
        return clean


class UserDialog(_FormDialog):
    """Создание и изменение пользователя (только администратор)."""

    def __init__(self, parent, roles, on_save, user=None, is_self=False):
        self.editing = user is not None
        super().__init__(parent, "Изменение пользователя" if self.editing else "Новый пользователь", on_save)
        self.login = QLineEdit()
        self.login.setMaxLength(32)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setMaxLength(128)
        self.role = QComboBox()
        for r in roles:
            self.role.addItem(r["role_name"], r["id_role"])
        self.blocked = QCheckBox("Учётная запись заблокирована")
        if self.editing:
            self.login.setText(user["login"])
            self.login.setEnabled(False)
            i = self.role.findData(user["id_role"])
            self.role.setCurrentIndex(max(i, 0))
            self.blocked.setChecked(bool(user["is_blocked"]))
            if is_self:
                self.role.setEnabled(False)
                self.blocked.setEnabled(False)
                self.blocked.setToolTip("Нельзя заблокировать самого себя")
                self.role.setToolTip("Нельзя изменить собственную роль")
        self.add_field("login", "Логин *", self.login)
        self.add_field("password", "Новый пароль" if self.editing else "Пароль *", self.password,
                       "Оставьте пустым, чтобы не менять пароль" if self.editing else
                       "Не менее 6 символов")
        self.add_field("role", "Роль *", self.role)
        self.form_box.addWidget(self.blocked)
        self.fields["blocked"] = self.blocked
        self.error_labels["blocked"] = QLabel()

    def collect(self):
        ok = True
        login = self.login.text().strip()
        pw = self.password.text()
        if not self.editing:
            msg = check_login(login)
            if msg:
                self.field_error("login", msg)
                ok = False
        if pw or not self.editing:
            msg = check_password(pw)
            if msg:
                self.field_error("password", msg)
                ok = False
        if not ok:
            show_banner(self.banner, "Проверьте выделенные поля")
            return None
        return dict(login=login, password=pw, role_id=self.role.currentData(),
                    blocked=self.blocked.isChecked())
