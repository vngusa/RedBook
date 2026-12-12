# -*- coding: utf-8 -*-
"""Экраны работы с видами: список, карточка, занесение/редактирование."""
from datetime import date, datetime, timedelta
from pathlib import Path

from PyQt6.QtCore import QDate, QTimer, Qt
from PyQt6.QtGui import QIntValidator, QPixmap
from PyQt6.QtWidgets import QFileDialog

import io_files
from api_client import DEFAULT_API_URL
from api_worker import ApiWorker
from config import ARCHIVE_DIR
from database import DbError
from dialogs import (ExportDialog, ImportDialog, ImportReportDialog, ObservationDeleteDialog,
                     ObservationDialog)
from refs import fmt_date, fmt_datetime, fmt_number, to_date
from repo import BusinessError
from ui_base import (CONTENTS, ROLE_ID, STRETCH, Screen, ask, checked_ids,
                     clear_errors, error, fill_checklist, fill_table, guarded, hide_banner, info,
                     make_item, selected_id, set_error, setup_columns, show_banner, toggle_item, warn)

LINK_LISTS = [("editions", "editionsList"), ("habitats", "habitatsList"), ("threats", "threatsList"),
              ("territories", "territoriesList"), ("measures", "measuresList")]


# ======================================================================
class SpeciesListScreen(Screen):
    def __init__(self, app):
        super().__init__("species_list.ui", app)
        self._rows = []
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.reload)
        self.searchEdit.textChanged.connect(lambda _text: self._timer.start())
        for combo in self._combos():
            combo.currentIndexChanged.connect(lambda _i: self.reload())
        self.resetButton.clicked.connect(self.on_reset)
        self.exportButton.clicked.connect(self.on_export)
        self.importButton.clicked.connect(self.on_import)
        self.addSpeciesButton.clicked.connect(lambda _=False: self.app.go("species_add"))
        self.speciesTable.itemActivated.connect(self.on_activated)
        setup_columns(self.speciesTable, [STRETCH, STRETCH, STRETCH, CONTENTS, CONTENTS])
        self.speciesTable.horizontalHeader().setSortIndicator(0, Qt.SortOrder.AscendingOrder)

    def _combos(self):
        return (self.classFilterCombo, self.rarityFilterCombo, self.editionFilterCombo, self.habitatFilterCombo)

    @staticmethod
    def _fill_combo(combo, options):
        current = combo.currentData()
        combo.clear()
        combo.addItem("Все", None)
        for rid, label in options:
            combo.addItem(label, rid)
        idx = combo.findData(current) if current is not None else 0
        combo.setCurrentIndex(max(idx, 0))

    @guarded
    def on_open(self, **kw):
        self._loading = True
        try:
            self._fill_combo(self.classFilterCombo, self.repo.ref_options("classes"))
            self._fill_combo(self.editionFilterCombo, self.repo.ref_options("editions"))
            self._fill_combo(self.habitatFilterCombo, self.repo.ref_options("habitats"))
        finally:
            self._loading = False
        self.addSpeciesButton.setVisible(self.app.is_admin)
        self.reload()

    def filters_active(self):
        return bool(self.searchEdit.text().strip()) or any(c.currentIndex() > 0 for c in self._combos())

    @guarded
    def reload(self):
        if self._loading:
            return
        rarity = self.rarityFilterCombo.currentText() if self.rarityFilterCombo.currentIndex() > 0 else None
        rows = self.repo.list_species(
            search=self.searchEdit.text().strip(),
            class_id=self.classFilterCombo.currentData(), rarity=rarity,
            edition_id=self.editionFilterCombo.currentData(),
            habitat_id=self.habitatFilterCombo.currentData())
        self._rows = rows
        table_rows = []
        for r in rows:
            d = to_date(r["entry_date"])
            pop = r["population_size"]
            table_rows.append([
                make_item(r["species_name"], r["species_id"]),
                make_item(r["class_name"]),
                make_item(r["rarity_category"] or "—"),
                make_item(fmt_date(d), key=d or date.min),
                make_item(fmt_number(pop), key=pop if pop is not None else -1),
            ])
        fill_table(self.speciesTable, table_rows)
        if rows:
            self.countLabel.setText(f"Найдено видов: {len(rows)}")
        elif self.filters_active():
            self.countLabel.setText("По вашему запросу ничего не найдено — измените поиск или нажмите «Сбросить»")
        else:
            self.countLabel.setText("В реестре пока нет видов" +
                                    (" — нажмите «Занести вид»" if self.app.is_admin else ""))

    def on_reset(self):
        self._loading = True
        self.searchEdit.clear()
        for combo in self._combos():
            combo.setCurrentIndex(0)
        self._loading = False
        self.reload()

    def on_activated(self, item):
        sid = self.speciesTable.item(item.row(), 0).data(ROLE_ID)
        if sid is not None:
            self.app.go("species_card", species_id=sid)

    # ---------------------------------------------------------- экспорт
    @staticmethod
    def _export_value(row, col):
        if col == "name":
            return row["species_name"]
        if col == "class":
            return row["class_name"]
        if col == "rarity":
            return row["rarity_category"] or ""
        if col == "date":
            return fmt_date(row["entry_date"]) if row["entry_date"] else ""
        return row["population_size"] if row["population_size"] is not None else ""

    @guarded
    def on_export(self):
        if not self._rows:
            warn(self.window(), "Экспорт", "Нет данных для выгрузки: список пуст.")
            return
        dlg = ExportDialog(self.window(), len(self._rows))
        if not dlg.exec():
            return
        cols, fmt = dlg.columns(), dlg.format()
        default = f"krasnaya_kniga_{date.today():%Y-%m-%d}.{fmt}"
        path, _ = QFileDialog.getSaveFileName(
            self.window(), "Сохранить файл", default,
            "Excel (*.xlsx)" if fmt == "xlsx" else "CSV (*.csv)")
        if not path:
            return
        if not path.lower().endswith("." + fmt):
            path += "." + fmt
        headers = [io_files.EXPORT_COLUMNS[c] for c in cols]
        rows = [[self._export_value(r, c) for c in cols] for r in self._rows]
        try:
            io_files.write_export(path, fmt, headers, rows)
        except ImportError:
            error(self.window(), "Экспорт", "Для экспорта в Excel нужна библиотека openpyxl:\npip install openpyxl")
            return
        except OSError as exc:
            error(self.window(), "Экспорт", f"Не удалось сохранить файл:\n{exc}\n\n"
                                            "Возможно, он открыт в другой программе.")
            return
        self.repo.log_export(self.user, fmt.upper(), len(rows))
        info(self.window(), "Экспорт", f"Файл сохранён:\n{path}")

    # ---------------------------------------------------------- импорт
    @guarded
    def on_import(self):
        if not self.user:                      # право на импорт проверяется до начала
            warn(self.window(), "Импорт", "Импорт доступен только авторизованным пользователям.")
            return
        dlg = ImportDialog(self.window())
        if not dlg.exec() or not dlg.path:
            return
        path = Path(dlg.path)
        try:
            table = io_files.read_table(path)
        except io_files.FileFormatError as exc:
            error(self.window(), "Импорт", str(exc))
            return
        except OSError as exc:
            error(self.window(), "Импорт", f"Не удалось прочитать файл:\n{exc}")
            return
        # Определяем тип файла по заголовкам: экспорт реестра видов или таблица наблюдений.
        header_mapping = io_files._map_header(table[0] if table else [])
        species_export = ("class" in header_mapping or "entry_date" in header_mapping or
                          ("species" in header_mapping and "date" not in header_mapping))
        if species_export:
            classes = self.repo.ref_list("classes")
            class_map = {r["class_name"].strip().lower(): r["class_id"] for r in classes}
            existing = {r["species_name"].strip().lower() for r in self.repo.species_names()}
            valid, errors, total = io_files.validate_species_import(table, class_map, existing)
            import_kind = "видов Красной книги"
            importer = self.repo.import_species
        else:
            valid, errors, total = io_files.validate_import(table, self.repo.species_name_map())
            import_kind = "наблюдений"
            importer = self.repo.import_observations
        if errors:
            ImportReportDialog(self.window(), errors=errors, file_name=path.name).exec()
            return
        archive = io_files.archive_file(path, ARCHIVE_DIR)
        try:
            importer(self.user, valid, path.name, archive)
        except DbError:
            archive.unlink(missing_ok=True)
            raise
        ImportReportDialog(self.window(), imported=len(valid), total=total, file_name=path.name,
                           import_kind=import_kind).exec()


# ======================================================================
class SpeciesCardScreen(Screen):
    back_to = "species_list"

    def __init__(self, app):
        super().__init__("species_card.ui", app)
        self.species = None
        self._obs = {}
        self._token = 0
        self._workers = set()
        for lbl in (self.speciesTitleLabel, self.classValueLabel, self.rarityValueLabel, self.dateValueLabel,
                    self.populationValueLabel, self.descriptionValueLabel, self.apiTextLabel,
                    self.apiStatusLabel):
            lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.backButton.clicked.connect(lambda _=False: self.app.go("species_list"))
        self.editSpeciesButton.clicked.connect(self.on_edit_species)
        self.deleteSpeciesButton.clicked.connect(self.on_delete_species)
        self.addObservationButton.clicked.connect(self.on_add_obs)
        self.editObservationButton.clicked.connect(self.on_edit_obs)
        self.deleteObservationButton.clicked.connect(self.on_delete_obs)
        self.syncButton.clicked.connect(lambda _=False: self.start_api(force=True))
        self.observationsTable.itemSelectionChanged.connect(self.update_obs_buttons)
        self.observationsTable.itemActivated.connect(lambda _item: self.on_edit_obs())
        setup_columns(self.relationsTable, [CONTENTS, STRETCH])
        setup_columns(self.observationsTable, [CONTENTS, STRETCH, STRETCH, CONTENTS])

    @guarded
    def on_open(self, species_id=None, **kw):
        sp = self.repo.get_species(species_id) if species_id else None
        if not sp:
            warn(self.window(), "Карточка вида", "Вид не найден — возможно, он был удалён.")
            self.app.go("species_list")
            return
        self.species = sp
        self.tabs.setCurrentIndex(0)
        self.speciesTitleLabel.setText(sp["species_name"])
        self.classValueLabel.setText(sp["class_name"])
        self.rarityValueLabel.setText(sp["rarity_category"] or "—")
        self.dateValueLabel.setText(fmt_date(sp["entry_date"]))
        self.populationValueLabel.setText(fmt_number(sp["population_size"]))
        self.descriptionValueLabel.setText(sp["species_description"] or "—")
        is_admin = self.app.is_admin
        self.editSpeciesButton.setVisible(is_admin)
        self.deleteSpeciesButton.setVisible(is_admin)
        self.observationsHintLabel.setText(
            "Администратор может изменять и удалять любые наблюдения" if is_admin
            else "Изменять и удалять можно только собственные наблюдения")
        links = self.repo.species_link_labels(sp["species_id"])
        fill_table(self.relationsTable, [[make_item(t), make_item(v)] for t, v in links]
                   or [[make_item("—"), make_item("Связи не указаны")]])
        self.load_observations()
        self.start_api()

    # ---------------------------------------------------------- наблюдения
    def load_observations(self):
        rows = self.repo.list_observations(self.species["species_id"])
        self._obs = {r["observation_id"]: r for r in rows}
        table_rows = []
        for r in rows:
            d = to_date(r["observation_date"])
            n = r["specimen_count"]
            table_rows.append([make_item(fmt_date(d), r["observation_id"], key=d or date.min),
                               make_item(r["observer_name"] or "—"),
                               make_item(r["coordinates"] or "—"),
                               make_item(fmt_number(n), key=n if n is not None else -1)])
        fill_table(self.observationsTable, table_rows)
        self.tabs.setTabText(2, f"Наблюдения ({len(rows)})")
        self.update_obs_buttons()

    def update_obs_buttons(self):
        obs = self._obs.get(selected_id(self.observationsTable))
        allowed = obs is not None and self.repo.can_edit_observation(self.user, obs)
        self.editObservationButton.setEnabled(allowed)
        self.deleteObservationButton.setEnabled(allowed)
        tip = "" if (allowed or obs is None) else "Это наблюдение добавил другой пользователь"
        self.editObservationButton.setToolTip(tip)
        self.deleteObservationButton.setToolTip(tip)

    def _species_choices(self):
        return [(r["species_id"], r["species_name"]) for r in self.repo.species_names()]

    @guarded
    def on_add_obs(self):
        dlg = ObservationDialog(self.window(), self._species_choices(), self.species["species_id"],
                                observer=getattr(self, "_last_observer", ""))
        if not dlg.exec():
            return
        v = dlg.values()
        self._last_observer = v["observer"]
        self.repo.add_observation(self.user, self.species["species_id"], v["date"], v["observer"],
                                  v["coords"], v["count"])
        self.load_observations()
        self.tabs.setCurrentWidget(self.tabObservations)
        info(self.window(), "Наблюдение", "Наблюдение сохранено.")

    @guarded
    def on_edit_obs(self):
        oid = selected_id(self.observationsTable)
        obs = self._obs.get(oid)
        if obs is None or not self.repo.can_edit_observation(self.user, obs):
            return
        dlg = ObservationDialog(self.window(), self._species_choices(), self.species["species_id"], obs=obs)
        if not dlg.exec():
            return
        v = dlg.values()
        self.repo.update_observation(self.user, oid, v["date"], v["observer"], v["coords"], v["count"])
        self.load_observations()
        info(self.window(), "Наблюдение", "Изменения сохранены.")

    @guarded
    def on_delete_obs(self):
        oid = selected_id(self.observationsTable)
        obs = self._obs.get(oid)
        if obs is None or not self.repo.can_edit_observation(self.user, obs):
            return
        details = (f"{fmt_date(obs['observation_date'])}, {obs['observer_name'] or 'наблюдатель не указан'}, "
                   f"особей: {fmt_number(obs['specimen_count'])}")
        if not ObservationDeleteDialog(self.window(), details).exec():
            return
        self.repo.delete_observation(self.user, oid)
        self.load_observations()

    # ---------------------------------------------------------- вид (администратор)
    def on_edit_species(self):
        if self.species:
            self.app.go("species_add", species_id=self.species["species_id"])

    @guarded
    def on_delete_species(self):
        if not self.species or not self.app.is_admin:
            return
        if not ask(self.window(), "Удаление вида",
                   f"Удалить вид «{self.species['species_name']}»?\n"
                   "Будут также удалены его наблюдения и связи. Действие нельзя отменить.",
                   yes="Удалить", danger=True):
            return
        self.repo.delete_species(self.species["species_id"], self.user)
        self.app.go("species_list")

    # ---------------------------------------------------------- внешний API и кеш
    def _show_api(self, title, text, image, source):
        body = (text or "").strip()
        if len(body) > 900:
            body = body[:897] + "…"
        if source:
            body += f"\n\nИсточник: {source}"
        self.apiTextLabel.setText(body or "Описание отсутствует")
        pm = QPixmap()
        if image and pm.loadFromData(bytes(image)):
            self.apiImageLabel.setPixmap(pm.scaled(320, 180, Qt.AspectRatioMode.KeepAspectRatio,
                                                   Qt.TransformationMode.SmoothTransformation))
        else:
            self.apiImageLabel.clear()
            self.apiImageLabel.setText("Изображение недоступно")

    def _show_empty_api(self):
        self.apiTextLabel.setText("")
        self.apiImageLabel.clear()
        self.apiImageLabel.setText("Изображение недоступно")

    def start_api(self, force=False):
        sp = self.species
        cache = self.repo.get_cache(sp["species_id"])
        if cache:
            self._show_api(cache["title"], cache["extract_text"], cache["image_data"], cache["source_url"])
        else:
            self._show_empty_api()
        url = (self.repo.get_setting("api_url", DEFAULT_API_URL) or "").strip()
        key = self.repo.get_setting("api_key", "") or ""
        try:
            ttl = int(self.repo.get_setting("cache_ttl_hours", "24") or 24)
        except ValueError:
            ttl = 24
        self._token += 1
        if not url:
            self.apiStatusLabel.setText("Внешний API не настроен администратором" +
                                        (" — показаны данные из кеша" if cache else ""))
            self.syncButton.setEnabled(False)
            return
        self.syncButton.setEnabled(True)
        fetched = cache["fetched_at"] if cache else None
        if isinstance(fetched, str):
            fetched = datetime.fromisoformat(fetched)
        fresh = bool(cache) and fetched is not None and datetime.now() - fetched < timedelta(hours=ttl)
        if fresh and not force:
            self.apiStatusLabel.setText(f"Показаны данные из кеша (обновлено {fmt_datetime(fetched)})")
            return
        self.apiStatusLabel.setText("Загрузка данных из внешнего API…")
        self.syncButton.setEnabled(False)
        worker = ApiWorker(self._token, url, sp["species_name"], key)
        worker.done.connect(self.on_api_done)
        worker.failed.connect(self.on_api_failed)
        worker.finished.connect(lambda w=worker: self._workers.discard(w))
        self._workers.add(worker)
        worker.start()

    def on_api_done(self, token, result):
        if token != self._token or not self.species:
            return
        self.syncButton.setEnabled(True)
        self._show_api(result["title"], result["text"], result["image"], result["url"])
        try:
            self.repo.save_cache(self.species["species_id"], result["title"], result["text"],
                                 result["image"], result["url"])
            self.apiStatusLabel.setText(f"Данные получены из API ({fmt_datetime(datetime.now())})")
        except DbError:
            self.apiStatusLabel.setText("Данные получены из API, но сохранить их в кеш не удалось")

    def on_api_failed(self, token, message):
        if token != self._token or not self.species:
            return
        self.syncButton.setEnabled(True)
        cache = self.repo.get_cache(self.species["species_id"])
        if cache:
            self.apiStatusLabel.setText(f"{message}. Показаны данные из кеша (офлайн-режим)")
        else:
            self.apiStatusLabel.setText(f"{message}. Сохранённых данных нет — локальные сведения доступны полностью")

    def shutdown(self):
        for w in list(self._workers):
            w.wait(3000)


# ======================================================================
class SpeciesAddScreen(Screen):
    """Занесение нового вида и редактирование существующего (только администратор)."""
    back_to = "species_list"

    def __init__(self, app):
        super().__init__("species_add.ui", app)
        self.editing_id = None
        self.populationEdit.setValidator(QIntValidator(0, 999999999, self))
        self.backButton.clicked.connect(self.go_back)
        self.cancelButton.clicked.connect(self.go_back)
        self.saveButton.clicked.connect(self.on_save)
        for _, attr in LINK_LISTS:
            getattr(self, attr).itemClicked.connect(toggle_item)

    def go_back(self):
        if self.editing_id:
            self.app.go("species_card", species_id=self.editing_id)
        else:
            self.app.go("species_list")

    @guarded
    def on_open(self, species_id=None, **kw):
        self.editing_id = species_id
        for w in (self.nameEdit, self.rarityCombo, self.classCombo, self.dateEdit, self.populationEdit,
                  self.descriptionEdit, self.editionsList):
            clear_errors(w)
        hide_banner(self.errorLabel)

        self.classCombo.clear()
        self.classCombo.addItem("Выберите", None)
        for cid, name in self.repo.ref_options("classes"):
            self.classCombo.addItem(name, cid)
        self.rarityCombo.setCurrentIndex(0)

        today = QDate.currentDate()
        self.dateEdit.setMaximumDate(today)
        sp, links = None, {}
        if species_id:
            sp = self.repo.get_species(species_id)
            if not sp:
                warn(self.window(), "Редактирование", "Вид не найден — возможно, он был удалён.")
                self.app.go("species_list")
                return
            links = self.repo.species_link_ids(species_id)
        self.pageTitleLabel.setText("Редактирование вида" if sp else "Занесение вида в Красную книгу")
        self.saveButton.setText("Сохранить изменения" if sp else "Сохранить вид")

        self.nameEdit.setText(sp["species_name"] if sp else "")
        if sp:
            idx = self.rarityCombo.findText(sp["rarity_category"] or "")
            self.rarityCombo.setCurrentIndex(max(idx, 0))
            self.classCombo.setCurrentIndex(max(self.classCombo.findData(sp["class_id"]), 0))
            d = to_date(sp["entry_date"]) or date.today()
            self.dateEdit.setDate(QDate(d.year, d.month, d.day))
            self.populationEdit.setText("" if sp["population_size"] is None else str(sp["population_size"]))
            self.descriptionEdit.setPlainText(sp["species_description"] or "")
        else:
            self.dateEdit.setDate(today)
            self.populationEdit.clear()
            self.descriptionEdit.clear()

        empty = "Справочник пуст — добавьте записи в разделе «Справочники»"
        fill_checklist(self.editionsList, self.repo.ref_options("editions"), links.get("editions"), empty)
        fill_checklist(self.habitatsList, self.repo.ref_options("habitats"), links.get("habitats"), empty)
        fill_checklist(self.threatsList, self.repo.ref_options("threats"), links.get("threats"), empty)
        fill_checklist(self.territoriesList, self.repo.ref_options("territories"), links.get("territories"), empty)
        fill_checklist(self.measuresList, self.repo.ref_options("measures"), links.get("measures"), empty)
        self.nameEdit.setFocus()

    @guarded
    def on_save(self):
        for w in (self.nameEdit, self.rarityCombo, self.classCombo, self.populationEdit, self.editionsList):
            clear_errors(w)
        hide_banner(self.errorLabel)
        missing = []
        name = self.nameEdit.text().strip()
        if not name:
            missing.append("название вида")
            set_error(self.nameEdit, True, "Введите название вида")
        if self.rarityCombo.currentIndex() == 0:
            missing.append("категорию редкости")
            set_error(self.rarityCombo, True, "Выберите категорию редкости")
        if self.classCombo.currentData() is None:
            missing.append("класс")
            set_error(self.classCombo, True, "Выберите класс")
        editions = checked_ids(self.editionsList)
        if not editions:
            missing.append("издание Красной книги")
            set_error(self.editionsList, True, "Отметьте хотя бы одно издание")
        if missing:
            show_banner(self.errorLabel, "Заполните обязательные поля: " + ", ".join(missing) + ".")
            return
        pop_text = self.populationEdit.text().strip()
        data = dict(
            species_name=name,
            rarity_category=self.rarityCombo.currentText(),
            entry_date=self.dateEdit.date().toPyDate(),
            population_size=int(pop_text) if pop_text else None,
            species_description=self.descriptionEdit.toPlainText().strip() or None,
            class_id=self.classCombo.currentData(),
        )
        links = {"editions": editions}
        for key, attr in LINK_LISTS[1:]:
            links[key] = checked_ids(getattr(self, attr))
        try:
            if self.editing_id:
                self.repo.update_species(self.editing_id, data, links, self.user)
                sid, message = self.editing_id, f"Изменения вида «{name}» сохранены."
            else:
                sid = self.repo.create_species(data, links, self.user)
                message = f"Вид «{name}» занесён в Красную книгу."
        except BusinessError as exc:
            show_banner(self.errorLabel, str(exc))
            set_error(self.nameEdit, True, str(exc))
            return
        except DbError as exc:
            show_banner(self.errorLabel, f"Ошибка базы данных: {exc}")
            return
        info(self.window(), "Красная книга", message)
        if self.editing_id:
            self.app.go("species_card", species_id=sid)
        else:
            self.app.go("species_list")
