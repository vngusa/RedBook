# -*- coding: utf-8 -*-
"""Доступ к данным: все SQL-запросы приложения. Только параметризованные запросы."""
from datetime import date, datetime

from refs import REFERENCES, ref_label, to_date
from schema import ROLE_ADMIN
from security import hash_password, verify_password


class BusinessError(Exception):
    """Нарушение бизнес-правила — текст показывается пользователю как есть."""


class AuthError(Exception):
    """Неверный логин/пароль или заблокированная учётная запись."""


LINKS = {
    "editions": ("species_red_book", "edition_id", "editions"),
    "habitats": ("species_habitat", "habitat_id", "habitats"),
    "threats": ("species_threat", "threat_id", "threats"),
    "territories": ("species_protected_area", "protected_area_id", "territories"),
    "measures": ("species_protection_measure", "measure_id", "measures"),
}
LINK_TITLES = {
    "editions": "Издание Красной книги",
    "habitats": "Местообитание",
    "threats": "Угроза",
    "territories": "Охраняемая территория",
    "measures": "Мера охраны",
}


def _like(text):
    """Экранирование спецсимволов LIKE (символ-экран — «|»)."""
    return "%" + text.replace("|", "||").replace("%", "|%").replace("_", "|_") + "%"


class Repo:
    def __init__(self, db):
        self.db = db

    # ======================= пользователи и вход =======================
    def get_user(self, login):
        return self.db.query_one(
            "SELECT u.user_id, u.login, u.password_hash, u.id_role, u.is_blocked, u.created_at, "
            "r.role_name FROM user_account u JOIN role r ON r.id_role = u.id_role "
            "WHERE u.login = %s", (login,))

    def authenticate(self, login, password):
        user = self.get_user(login)
        # Одинаковое сообщение для неверного логина и неверного пароля (ТЗ, п. 4.4)
        if not user or not verify_password(password, user["password_hash"]):
            raise AuthError("Неверный логин или пароль")
        if user["is_blocked"]:
            raise AuthError("Учётная запись заблокирована администратором")
        user.pop("password_hash", None)
        return user

    def login_exists(self, login):
        return self.get_user(login) is not None

    def register_user(self, login, password, role_id=1, blocked=False):
        if self.login_exists(login):
            raise BusinessError("Пользователь с таким логином уже существует")
        uid = self.db.execute(
            "INSERT INTO user_account (login, password_hash, id_role, is_blocked, created_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (login, hash_password(password), role_id, 1 if blocked else 0, datetime.now()))
        return uid

    def set_password(self, user_id, password):
        self.db.execute("UPDATE user_account SET password_hash = %s WHERE user_id = %s",
                        (hash_password(password), user_id))

    def list_roles(self):
        return self.db.query("SELECT id_role, role_name FROM role ORDER BY id_role")

    def list_users(self):
        return self.db.query(
            "SELECT u.user_id, u.login, u.id_role, u.is_blocked, u.created_at, r.role_name "
            "FROM user_account u JOIN role r ON r.id_role = u.id_role ORDER BY u.login")

    def _admins_left(self, excluding_user_id):
        return self.db.query_one(
            "SELECT COUNT(*) AS n FROM user_account "
            "WHERE id_role = %s AND is_blocked = 0 AND user_id <> %s",
            (ROLE_ADMIN, excluding_user_id))["n"]

    def update_user(self, user_id, role_id, blocked, new_password=None):
        cur = self.db.query_one("SELECT id_role, is_blocked FROM user_account WHERE user_id = %s", (user_id,))
        if not cur:
            raise BusinessError("Пользователь не найден")
        was_active_admin = cur["id_role"] == ROLE_ADMIN and not cur["is_blocked"]
        stays_active_admin = role_id == ROLE_ADMIN and not blocked
        if was_active_admin and not stays_active_admin and self._admins_left(user_id) == 0:
            raise BusinessError("Нельзя лишить прав или заблокировать последнего администратора")
        with self.db.transaction():
            self.db.execute("UPDATE user_account SET id_role = %s, is_blocked = %s WHERE user_id = %s",
                            (role_id, 1 if blocked else 0, user_id))
            if new_password:
                self.set_password(user_id, new_password)

    def delete_user(self, user_id):
        cur = self.db.query_one("SELECT id_role, is_blocked FROM user_account WHERE user_id = %s", (user_id,))
        if not cur:
            return
        if cur["id_role"] == ROLE_ADMIN and not cur["is_blocked"] and self._admins_left(user_id) == 0:
            raise BusinessError("Нельзя удалить последнего администратора")
        self.db.execute("DELETE FROM user_account WHERE user_id = %s", (user_id,))

    # ======================= журнал аудита =======================
    def log(self, user, action, obj=None):
        uid = user["user_id"] if user else None
        login = user["login"] if user else None
        self.db.execute(
            "INSERT INTO audit_log (event_time, user_id, user_login, action, object_info) "
            "VALUES (%s, %s, %s, %s, %s)",
            (datetime.now(), uid, login, action, (obj or "")[:500]))

    def log_login_attempt(self, login, action):
        """Запись о входе/ошибке входа (учётная запись может быть неизвестна)."""
        self.db.execute(
            "INSERT INTO audit_log (event_time, user_id, user_login, action, object_info) "
            "VALUES (%s, NULL, %s, %s, NULL)", (datetime.now(), login[:64], action))

    def list_audit(self, limit=1000):
        return self.db.query(
            "SELECT audit_id, event_time, user_login, action, object_info FROM audit_log "
            "ORDER BY event_time DESC, audit_id DESC LIMIT %s", (int(limit),))

    # ======================= настройки =======================
    def get_setting(self, key, default=None):
        row = self.db.query_one("SELECT setting_value FROM app_setting WHERE setting_key = %s", (key,))
        return row["setting_value"] if row and row["setting_value"] is not None else default

    def set_setting(self, key, value):
        with self.db.transaction():
            n = self.db.query_one("SELECT COUNT(*) AS n FROM app_setting WHERE setting_key = %s", (key,))["n"]
            if n:
                self.db.execute("UPDATE app_setting SET setting_value = %s WHERE setting_key = %s", (value, key))
            else:
                self.db.execute("INSERT INTO app_setting (setting_key, setting_value) VALUES (%s, %s)", (key, value))

    # ======================= справочники =======================
    def ref_list(self, key):
        spec = REFERENCES[key]
        return self.db.query(f"SELECT * FROM `{spec['table']}` ORDER BY {spec['order']}")

    def ref_options(self, key):
        """[(id, название)] для списков и фильтров."""
        spec = REFERENCES[key]
        return [(r[spec["pk"]], ref_label(key, r)) for r in self.ref_list(key)]

    def ref_usage(self, key, record_id):
        table, column = REFERENCES[key]["usage"]
        return self.db.query_one(f"SELECT COUNT(*) AS n FROM `{table}` WHERE `{column}` = %s", (record_id,))["n"]

    def _ref_unique_check(self, key, values, exclude_id=None):
        spec = REFERENCES[key]
        if key == "editions":
            sql = f"SELECT `{spec['pk']}` AS id FROM `{spec['table']}` WHERE edition_number = %s AND publication_year = %s"
            params = [values["edition_number"], values["publication_year"]]
            msg = "Издание с таким номером и годом уже есть"
        else:
            name_key = spec["fields"][0]["key"]
            sql = f"SELECT `{spec['pk']}` AS id FROM `{spec['table']}` WHERE `{name_key}` = %s"
            params = [values[name_key]]
            msg = "Запись с таким названием уже существует"
        for row in self.db.query(sql, params):
            if exclude_id is None or row["id"] != exclude_id:
                raise BusinessError(msg)

    def ref_create(self, key, values, user=None):
        spec = REFERENCES[key]
        self._ref_unique_check(key, values)
        cols = [f["key"] for f in spec["fields"]]
        sql = (f"INSERT INTO `{spec['table']}` ({', '.join('`'+c+'`' for c in cols)}) "
               f"VALUES ({', '.join(['%s'] * len(cols))})")
        with self.db.transaction():
            rid = self.db.execute(sql, [values[c] for c in cols])
            self.log(user, f"Справочник «{spec['title']}»: добавление", self._ref_title(key, values))
        return rid

    def ref_update(self, key, record_id, values, user=None):
        spec = REFERENCES[key]
        self._ref_unique_check(key, values, exclude_id=record_id)
        cols = [f["key"] for f in spec["fields"]]
        sql = (f"UPDATE `{spec['table']}` SET {', '.join('`'+c+'`=%s' for c in cols)} "
               f"WHERE `{spec['pk']}` = %s")
        with self.db.transaction():
            self.db.execute(sql, [values[c] for c in cols] + [record_id])
            self.log(user, f"Справочник «{spec['title']}»: изменение", self._ref_title(key, values))

    def ref_delete(self, key, record_id, user=None):
        spec = REFERENCES[key]
        row = self.db.query_one(f"SELECT * FROM `{spec['table']}` WHERE `{spec['pk']}` = %s", (record_id,))
        if not row:
            return
        used = self.ref_usage(key, record_id)
        if key == "classes" and used:
            raise BusinessError(f"Нельзя удалить класс: на него ссылаются виды ({used}). "
                                "Сначала измените класс у этих видов.")
        with self.db.transaction():
            self.db.execute(f"DELETE FROM `{spec['table']}` WHERE `{spec['pk']}` = %s", (record_id,))
            self.log(user, f"Справочник «{spec['title']}»: удаление", ref_label(key, row))

    @staticmethod
    def _ref_title(key, values):
        if key == "editions":
            return f"Издание №{values['edition_number']} ({values['publication_year']})"
        return str(values[REFERENCES[key]["fields"][0]["key"]])

    # ======================= виды =======================
    def list_species(self, search="", class_id=None, rarity=None, edition_id=None, habitat_id=None):
        sql = ("SELECT s.species_id, s.species_name, c.class_name, s.rarity_category, s.entry_date, "
               "s.population_size, s.species_description FROM species s "
               "JOIN taxonomic_class c ON c.class_id = s.class_id WHERE 1 = 1")
        params = []
        if search:
            sql += " AND s.species_name LIKE %s ESCAPE '|'"
            params.append(_like(search))
        if class_id:
            sql += " AND s.class_id = %s"
            params.append(class_id)
        if rarity:
            sql += " AND s.rarity_category = %s"
            params.append(rarity)
        if edition_id:
            sql += " AND EXISTS (SELECT 1 FROM species_red_book x WHERE x.species_id = s.species_id AND x.edition_id = %s)"
            params.append(edition_id)
        if habitat_id:
            sql += " AND EXISTS (SELECT 1 FROM species_habitat x WHERE x.species_id = s.species_id AND x.habitat_id = %s)"
            params.append(habitat_id)
        sql += " ORDER BY s.species_name"
        return self.db.query(sql, params)

    def species_names(self):
        return self.db.query("SELECT species_id, species_name FROM species ORDER BY species_name")

    def get_species(self, species_id):
        return self.db.query_one(
            "SELECT s.*, c.class_name FROM species s JOIN taxonomic_class c ON c.class_id = s.class_id "
            "WHERE s.species_id = %s", (species_id,))

    def species_link_ids(self, species_id):
        out = {}
        for name, (table, col, _) in LINKS.items():
            rows = self.db.query(f"SELECT `{col}` AS id FROM `{table}` WHERE species_id = %s", (species_id,))
            out[name] = [r["id"] for r in rows]
        return out

    def species_link_labels(self, species_id):
        """[(тип связи, значение)] для вкладки «Связи»."""
        ids = self.species_link_ids(species_id)
        result = []
        for name in LINKS:
            options = dict(self.ref_options(LINKS[name][2]))
            for i in ids[name]:
                if i in options:
                    result.append((LINK_TITLES[name], options[i]))
        return result

    def species_name_taken(self, name, exclude_id=None):
        for row in self.db.query("SELECT species_id FROM species WHERE species_name = %s", (name,)):
            if exclude_id is None or row["species_id"] != exclude_id:
                return True
        return False

    def _save_links(self, species_id, links):
        for name, (table, col, _) in LINKS.items():
            self.db.execute(f"DELETE FROM `{table}` WHERE species_id = %s", (species_id,))
            for rid in sorted(set(links.get(name, []))):
                self.db.execute(f"INSERT INTO `{table}` (species_id, `{col}`) VALUES (%s, %s)", (species_id, rid))

    def create_species(self, data, links, user=None):
        if self.species_name_taken(data["species_name"]):
            raise BusinessError("Вид с таким названием уже есть в Красной книге")
        with self.db.transaction():
            sid = self.db.execute(
                "INSERT INTO species (species_name, rarity_category, entry_date, population_size, "
                "species_description, class_id) VALUES (%s, %s, %s, %s, %s, %s)",
                (data["species_name"], data["rarity_category"], data["entry_date"],
                 data["population_size"], data["species_description"], data["class_id"]))
            self._save_links(sid, links)
            self.log(user, "Занесение вида", data["species_name"])
        return sid

    def update_species(self, species_id, data, links, user=None):
        if self.species_name_taken(data["species_name"], exclude_id=species_id):
            raise BusinessError("Вид с таким названием уже есть в Красной книге")
        with self.db.transaction():
            self.db.execute(
                "UPDATE species SET species_name = %s, rarity_category = %s, entry_date = %s, "
                "population_size = %s, species_description = %s, class_id = %s WHERE species_id = %s",
                (data["species_name"], data["rarity_category"], data["entry_date"],
                 data["population_size"], data["species_description"], data["class_id"], species_id))
            self._save_links(species_id, links)
            self.log(user, "Изменение вида", data["species_name"])

    def delete_species(self, species_id, user=None):
        row = self.get_species(species_id)
        if not row:
            return
        with self.db.transaction():
            self.db.execute("DELETE FROM species WHERE species_id = %s", (species_id,))
            self.log(user, "Удаление вида", row["species_name"])

    # ======================= наблюдения =======================
    def list_observations(self, species_id):
        return self.db.query(
            "SELECT observation_id, observation_date, observer_name, coordinates, specimen_count, user_id "
            "FROM observation WHERE species_id = %s AND is_deleted = 0 "
            "ORDER BY observation_date DESC, observation_id DESC", (species_id,))

    def get_observation(self, observation_id):
        return self.db.query_one(
            "SELECT o.*, s.species_name FROM observation o JOIN species s ON s.species_id = o.species_id "
            "WHERE o.observation_id = %s AND o.is_deleted = 0", (observation_id,))

    @staticmethod
    def can_edit_observation(user, obs):
        return bool(user) and (user["id_role"] == ROLE_ADMIN or obs.get("user_id") == user["user_id"])

    def add_observation(self, user, species_id, obs_date, observer, coords, count):
        if to_date(obs_date) is None:
            raise BusinessError("Укажите дату наблюдения")
        if to_date(obs_date) > date.today():
            raise BusinessError("Дата наблюдения не может быть позже текущей")
        if count is not None and count < 0:
            raise BusinessError("Количество особей не может быть отрицательным")
        sp = self.get_species(species_id)
        if not sp:
            raise BusinessError("Вид не найден")
        with self.db.transaction():
            oid = self.db.execute(
                "INSERT INTO observation (observation_date, observer_name, coordinates, specimen_count, "
                "species_id, is_deleted, user_id) VALUES (%s, %s, %s, %s, %s, 0, %s)",
                (to_date(obs_date), observer or None, coords or None, count, species_id, user["user_id"]))
            self.log(user, "Фиксация наблюдения", f"{sp['species_name']}, {to_date(obs_date):%d.%m.%Y}")
        return oid

    def update_observation(self, user, observation_id, obs_date, observer, coords, count):
        obs = self.get_observation(observation_id)
        if not obs:
            raise BusinessError("Наблюдение не найдено или уже удалено")
        if not self.can_edit_observation(user, obs):
            raise BusinessError("Редактировать можно только собственные наблюдения")
        if to_date(obs_date) is None or to_date(obs_date) > date.today():
            raise BusinessError("Дата наблюдения не может быть позже текущей")
        with self.db.transaction():
            self.db.execute(
                "UPDATE observation SET observation_date = %s, observer_name = %s, coordinates = %s, "
                "specimen_count = %s WHERE observation_id = %s",
                (to_date(obs_date), observer or None, coords or None, count, observation_id))
            self.log(user, "Изменение наблюдения", f"{obs['species_name']}, {to_date(obs_date):%d.%m.%Y}")

    def delete_observation(self, user, observation_id):
        obs = self.get_observation(observation_id)
        if not obs:
            raise BusinessError("Наблюдение не найдено или уже удалено")
        if not self.can_edit_observation(user, obs):
            raise BusinessError("Удалять можно только собственные наблюдения")
        with self.db.transaction():
            self.db.execute("UPDATE observation SET is_deleted = 1 WHERE observation_id = %s", (observation_id,))
            self.log(user, "Удаление наблюдения (мягкое)",
                     f"{obs['species_name']}, {to_date(obs['observation_date']):%d.%m.%Y}")

    # ======================= импорт =======================
    def species_name_map(self):
        return {r["species_name"].strip().lower(): r["species_id"] for r in self.species_names()}

    def import_species(self, user, rows, file_name, archive_path):
        """Импорт видов Красной книги одной транзакцией: либо все строки, либо ни одной."""
        with self.db.transaction():
            for r in rows:
                self.db.execute(
                    "INSERT INTO species (species_name, rarity_category, entry_date, population_size, "
                    "species_description, class_id) VALUES (%s, %s, %s, %s, %s, %s)",
                    (r["species_name"], r["rarity_category"], r["entry_date"],
                     r["population_size"], r["species_description"], r["class_id"]))
            self.db.execute(
                "INSERT INTO import_registry (user_id, file_name, archive_path, rows_total, rows_imported, imported_at) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (user["user_id"], file_name, str(archive_path), len(rows), len(rows), datetime.now()))
            self.log(user, "Импорт видов Красной книги", f"{file_name}: {len(rows)} видов")

    def import_observations(self, user, rows, file_name, archive_path):
        """rows: [{species_id, date, observer, coords, count}]. Всё или ничего."""
        with self.db.transaction():
            for r in rows:
                self.db.execute(
                    "INSERT INTO observation (observation_date, observer_name, coordinates, specimen_count, "
                    "species_id, is_deleted, user_id) VALUES (%s, %s, %s, %s, %s, 0, %s)",
                    (r["date"], r["observer"], r["coords"], r["count"], r["species_id"], user["user_id"]))
            self.db.execute(
                "INSERT INTO import_registry (user_id, file_name, archive_path, rows_total, rows_imported, imported_at) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (user["user_id"], file_name, str(archive_path), len(rows), len(rows), datetime.now()))
            self.log(user, "Импорт наблюдений", f"{file_name}: {len(rows)} записей")

    # ======================= кеш внешнего API =======================
    def get_cache(self, species_id):
        return self.db.query_one("SELECT * FROM api_cache WHERE species_id = %s", (species_id,))

    def save_cache(self, species_id, title, text, image, url):
        with self.db.transaction():
            self.db.execute("DELETE FROM api_cache WHERE species_id = %s", (species_id,))
            self.db.execute(
                "INSERT INTO api_cache (species_id, title, extract_text, image_data, source_url, fetched_at) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (species_id, title, text, image, url, datetime.now()))

    def clear_cache(self, user=None):
        with self.db.transaction():
            n = self.db.execute_count("DELETE FROM api_cache")
            self.log(user, "Очистка кеша API", f"Удалено записей: {n}")
        return n

    def cache_stats(self):
        return self.db.query_one(
            "SELECT COUNT(*) AS n, MAX(fetched_at) AS last_time FROM api_cache")

    # ======================= экспорт =======================
    def log_export(self, user, fmt, count):
        self.log(user, "Экспорт данных", f"{fmt}: {count} записей")
