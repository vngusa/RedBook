# -*- coding: utf-8 -*-
"""Разделы администратора: справочники, пользователи, журнал аудита, настройки API и кеш."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QLineEdit

from api_client import DEFAULT_API_URL
from api_worker import ApiWorker
from dialogs import RecordDialog, UserDialog
from refs import REFERENCES, fmt_datetime, fmt_value, ref_label
from ui_base import (CONTENTS, STRETCH, Screen, actions_widget, ask, fill_table, guarded,
                     hide_banner, make_item, show_banner, setup_columns, warn)

TABS = [("classes", "classesTable"), ("editions", "editionsTable"), ("habitats", "habitatsTable"),
        ("threats", "threatsTable"), ("territories", "territoriesTable"), ("measures", "measuresTable")]
ADD_TEXT = {"classes": "Добавить класс", "editions": "Добавить издание", "habitats": "Добавить местообитание",
            "threats": "Добавить угрозу", "territories": "Добавить территорию", "measures": "Добавить меру охраны"}


# ======================================================================
class ReferencesScreen(Screen):
    def __init__(self, app):
        super().__init__("references.ui", app)
        self._rows = {}
        for key, attr in TABS:
            n = len(REFERENCES[key]["fields"])
            setup_columns(getattr(self, attr), [STRETCH] * n + [CONTENTS])
        self.addRecordButton.clicked.connect(self.on_add)
        self.tabs.currentChanged.connect(lambda _i: self.update_add_button())
        self.update_add_button()

    def update_add_button(self):
        key = TABS[self.tabs.currentIndex()][0]
        self.addRecordButton.setText(ADD_TEXT[key])

    @guarded
    def on_open(self, **kw):
        for key, _ in TABS:
            self.reload(key)

    def reload(self, key):
        spec = REFERENCES[key]
        table = getattr(self, dict(TABS)[key])
        rows = self.repo.ref_list(key)
        self._rows[key] = {r[spec["pk"]]: r for r in rows}
        out = []
        for r in rows:
            rid = r[spec["pk"]]
            cells = [make_item(fmt_value(f["kind"], r[f["key"]]), rid if i == 0 else None)
                     for i, f in enumerate(spec["fields"])]
            cells.append(make_item(""))            # место под кнопки «Действия»
            out.append(cells)
        fill_table(table, out)
        for i, r in enumerate(rows):
            rid = r[spec["pk"]]
            table.setCellWidget(i, len(spec["fields"]), actions_widget([
                ("Изменить", "compact", lambda k=key, x=rid: self.on_edit(k, x), True, None),
                ("Удалить", "compactDanger", lambda k=key, x=rid: self.on_delete(k, x), True, None),
            ]))

    @guarded
    def on_add(self):
        key = TABS[self.tabs.currentIndex()][0]
        dlg = RecordDialog(self.window(), REFERENCES[key],
                           lambda values: self.repo.ref_create(key, values, self.user))
        if dlg.exec():
            self.reload(key)

    @guarded
    def on_edit(self, key, rid):
        row = self._rows[key].get(rid)
        if row is None:
            return
        dlg = RecordDialog(self.window(), REFERENCES[key],
                           lambda values: self.repo.ref_update(key, rid, values, self.user), values=row)
        if dlg.exec():
            self.reload(key)

    @guarded
    def on_delete(self, key, rid):
        row = self._rows[key].get(rid)
        if row is None:
            return
        label = ref_label(key, row)
        used = self.repo.ref_usage(key, rid)
        if key == "classes" and used:
            warn(self.window(), "Удаление", f"Нельзя удалить класс «{label}»: на него ссылаются виды ({used}).\n"
                                            "Сначала измените класс у этих видов.")
            return
        text = f"Удалить запись «{label}»?"
        if used:
            text += f"\nОна используется у видов: {used}. Связи с этими видами будут удалены."
        if not ask(self.window(), "Удаление записи", text, yes="Удалить", danger=True):
            return
        self.repo.ref_delete(key, rid, self.user)
        self.reload(key)


# ======================================================================
class UsersScreen(Screen):
    def __init__(self, app):
        super().__init__("users.ui", app)
        self._rows = {}
        setup_columns(self.usersTable, [STRETCH, CONTENTS, CONTENTS, CONTENTS, CONTENTS])
        self.addUserButton.clicked.connect(self.on_add)

    @guarded
    def on_open(self, **kw):
        self.reload()

    def reload(self):
        users = self.repo.list_users()
        self._rows = {u["user_id"]: u for u in users}
        me = self.user["user_id"]
        rows = []
        for u in users:
            status = make_item("Заблокирован" if u["is_blocked"] else "Активен")
            status.setForeground(QColor("#a63a2e" if u["is_blocked"] else "#1e6b3f"))
            rows.append([make_item(u["login"], u["user_id"]), make_item(u["role_name"]), status,
                         make_item(fmt_datetime(u["created_at"])[:10]), make_item("")])
        fill_table(self.usersTable, rows)
        for i, u in enumerate(users):
            uid = u["user_id"]
            self.usersTable.setCellWidget(i, 4, actions_widget([
                ("Изменить", "compact", lambda x=uid: self.on_edit(x), True, None),
                ("Удалить", "compactDanger", lambda x=uid: self.on_delete(x), uid != me,
                 None if uid != me else "Нельзя удалить самого себя"),
            ]))
        self.countLabel.setText(f"Всего пользователей: {len(users)}")

    @guarded
    def on_add(self):
        def save(v):
            self.repo.register_user(v["login"], v["password"], v["role_id"], v["blocked"])
            self.repo.log(self.user, "Создание пользователя", v["login"])
        if UserDialog(self.window(), self.repo.list_roles(), save).exec():
            self.reload()

    @guarded
    def on_edit(self, uid):
        row = self._rows.get(uid)
        if row is None:
            return

        def save(v):
            self.repo.update_user(uid, v["role_id"], v["blocked"], v["password"] or None)
            self.repo.log(self.user, "Изменение пользователя", row["login"])
        dlg = UserDialog(self.window(), self.repo.list_roles(), save, user=row,
                         is_self=uid == self.user["user_id"])
        if dlg.exec():
            self.reload()

    @guarded
    def on_delete(self, uid):
        row = self._rows.get(uid)
        if row is None or uid == self.user["user_id"]:
            return
        if not ask(self.window(), "Удаление пользователя",
                   f"Удалить пользователя «{row['login']}»?\nЕго наблюдения останутся в базе без привязки к автору.",
                   yes="Удалить", danger=True):
            return
        self.repo.delete_user(uid)
        self.repo.log(self.user, "Удаление пользователя", row["login"])
        self.reload()


# ======================================================================
class AuditLogScreen(Screen):
    LIMIT = 1000

    def __init__(self, app):
        super().__init__("audit_log.ui", app)
        setup_columns(self.auditTable, [CONTENTS, CONTENTS, STRETCH, STRETCH])
        self.auditTable.horizontalHeader().setSortIndicator(0, Qt.SortOrder.DescendingOrder)
        self.refreshButton.clicked.connect(self.reload)
        self.searchEdit.textChanged.connect(lambda _t: self.apply_filter())

    @guarded
    def on_open(self, **kw):
        self.searchEdit.clear()
        self.reload()

    @guarded
    def reload(self):
        rows = self.repo.list_audit(self.LIMIT)
        out = []
        for r in rows:
            t = r["event_time"]
            out.append([make_item(fmt_datetime(t), key=t),
                        make_item(r["user_login"] or "—"),
                        make_item(r["action"]),
                        make_item(r["object_info"] or "")])
        fill_table(self.auditTable, out)
        self.apply_filter()

    def apply_filter(self):
        text = self.searchEdit.text().strip().lower()
        shown = 0
        for row in range(self.auditTable.rowCount()):
            hay = " ".join((self.auditTable.item(row, c).text() if self.auditTable.item(row, c) else "")
                           for c in range(1, 4)).lower()
            hidden = bool(text) and text not in hay
            self.auditTable.setRowHidden(row, hidden)
            shown += 0 if hidden else 1
        note = f" (показаны последние {self.LIMIT})" if self.auditTable.rowCount() >= self.LIMIT else ""
        self.countLabel.setText(f"Записей: {shown}{note}")


# ======================================================================
TTL_HOURS = [1, 6, 24, 168]


class ApiSettingsScreen(Screen):
    def __init__(self, app):
        super().__init__("api_settings.ui", app)
        self._token = 0
        self._workers = set()
        self.saveButton.clicked.connect(self.on_save)
        self.testButton.clicked.connect(self.on_test)
        self.clearCacheButton.clicked.connect(self.on_clear)
        self.showKeyCheck.toggled.connect(
            lambda v: self.apiKeyEdit.setEchoMode(QLineEdit.EchoMode.Normal if v else QLineEdit.EchoMode.Password))

    @guarded
    def on_open(self, **kw):
        self._token += 1
        hide_banner(self.statusLabel)
        self.apiUrlEdit.setText(self.repo.get_setting("api_url", DEFAULT_API_URL) or "")
        self.apiKeyEdit.setText(self.repo.get_setting("api_key", "") or "")
        self.showKeyCheck.setChecked(False)
        try:
            ttl = int(self.repo.get_setting("cache_ttl_hours", "24") or 24)
        except ValueError:
            ttl = 24
        self.cacheTtlCombo.setCurrentIndex(TTL_HOURS.index(ttl) if ttl in TTL_HOURS else 2)
        self.testButton.setEnabled(True)
        self.update_cache_info()

    def update_cache_info(self):
        st = self.repo.cache_stats()
        if st and st["n"]:
            self.cacheInfoLabel.setText(f"В кеше сохранено ответов: {st['n']}. "
                                        f"Последнее обновление: {fmt_datetime(st['last_time'])}.")
        else:
            self.cacheInfoLabel.setText("Кеш пуст. Данные появятся после первого просмотра карточек видов.")
        self.clearCacheButton.setEnabled(bool(st and st["n"]))

    def _validate_url(self):
        url = self.apiUrlEdit.text().strip()
        if url and not (url.lower().startswith(("http://", "https://")) and "{name}" in url):
            show_banner(self.statusLabel, "Адрес должен начинаться с http:// или https:// и содержать маркер {name}",
                        "error")
            return None
        return url

    @guarded
    def on_save(self):
        hide_banner(self.statusLabel)
        url = self._validate_url()
        if url is None:
            return
        self.repo.set_setting("api_url", url)
        self.repo.set_setting("api_key", self.apiKeyEdit.text().strip())
        self.repo.set_setting("cache_ttl_hours", str(TTL_HOURS[self.cacheTtlCombo.currentIndex()]))
        self.repo.log(self.user, "Изменение настроек API", url or "API отключён")
        show_banner(self.statusLabel, "Настройки сохранены" if url else
                    "Настройки сохранены. Внешний API отключён — используются только данные из кеша", "success")

    def on_test(self):
        hide_banner(self.statusLabel)
        url = self._validate_url()
        if url is None:
            return
        if not url:
            show_banner(self.statusLabel, "Укажите адрес API, чтобы проверить подключение", "error")
            return
        self._token += 1
        self.testButton.setEnabled(False)
        show_banner(self.statusLabel, "Проверяю подключение…", "muted")
        worker = ApiWorker(self._token, url, "Беркут", self.apiKeyEdit.text().strip())
        worker.done.connect(self.on_test_done)
        worker.failed.connect(self.on_test_failed)
        worker.finished.connect(lambda w=worker: self._workers.discard(w))
        self._workers.add(worker)
        worker.start()

    def on_test_done(self, token, result):
        if token != self._token:
            return
        self.testButton.setEnabled(True)
        show_banner(self.statusLabel, f"Подключение работает. Тестовый ответ: «{result['title'] or 'Беркут'}»", "success")

    def on_test_failed(self, token, message):
        if token != self._token:
            return
        self.testButton.setEnabled(True)
        show_banner(self.statusLabel, f"Проверка не пройдена: {message}", "error")

    @guarded
    def on_clear(self):
        if not ask(self.window(), "Очистка кеша",
                   "Удалить все сохранённые ответы API?\nДанные будут загружены заново при просмотре карточек.",
                   yes="Очистить", danger=True):
            return
        n = self.repo.clear_cache(self.user)
        self.update_cache_info()
        show_banner(self.statusLabel, f"Кеш очищен. Удалено записей: {n}", "success")

    def shutdown(self):
        for w in list(self._workers):
            w.wait(3000)
