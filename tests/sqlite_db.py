# -*- coding: utf-8 -*-
"""Тестовая БД на SQLite: те же методы, что у database.Database, без MySQL."""
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from database import Database  # noqa: E402

import decimal
sqlite3.register_adapter(decimal.Decimal, str)
sqlite3.register_adapter(date, lambda d: d.isoformat())
sqlite3.register_adapter(datetime, lambda d: d.isoformat(sep=" "))
sqlite3.register_converter("date", lambda b: date.fromisoformat(b.decode()))
sqlite3.register_converter("datetime", lambda b: datetime.fromisoformat(b.decode()))

SCHEMA = """
CREATE TABLE taxonomic_class (class_id INTEGER PRIMARY KEY AUTOINCREMENT, class_name TEXT NOT NULL, class_description TEXT);
CREATE TABLE red_book_edition (edition_id INTEGER PRIMARY KEY AUTOINCREMENT, edition_number INT NOT NULL, publication_year INT NOT NULL, responsible_editor TEXT);
CREATE TABLE habitat (habitat_id INTEGER PRIMARY KEY AUTOINCREMENT, habitat_name TEXT NOT NULL, landscape_type TEXT, area DECIMAL);
CREATE TABLE threat (threat_id INTEGER PRIMARY KEY AUTOINCREMENT, threat_name TEXT NOT NULL, threat_description TEXT, danger_level TEXT);
CREATE TABLE protected_area (protected_area_id INTEGER PRIMARY KEY AUTOINCREMENT, territory_name TEXT NOT NULL, creation_year INT, territory_area DECIMAL);
CREATE TABLE protection_measure (measure_id INTEGER PRIMARY KEY AUTOINCREMENT, measure_name TEXT NOT NULL, responsible_organization TEXT, start_date date);
CREATE TABLE species (species_id INTEGER PRIMARY KEY AUTOINCREMENT, species_name TEXT NOT NULL, rarity_category TEXT, entry_date date, population_size INT, species_description TEXT,
  class_id INT NOT NULL REFERENCES taxonomic_class(class_id) ON DELETE RESTRICT ON UPDATE CASCADE);
CREATE TABLE role (id_role INTEGER PRIMARY KEY AUTOINCREMENT, role_name TEXT NOT NULL UNIQUE);
CREATE TABLE user_account (user_id INTEGER PRIMARY KEY AUTOINCREMENT, login TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash TEXT NOT NULL,
  id_role INT NOT NULL REFERENCES role(id_role), is_blocked INT NOT NULL DEFAULT 0, created_at datetime NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE observation (observation_id INTEGER PRIMARY KEY AUTOINCREMENT, observation_date date NOT NULL, observer_name TEXT, coordinates TEXT, specimen_count INT,
  species_id INT NOT NULL REFERENCES species(species_id) ON DELETE CASCADE, is_deleted INT NOT NULL DEFAULT 0,
  user_id INT REFERENCES user_account(user_id) ON DELETE SET NULL);
CREATE TABLE species_habitat (species_id INT NOT NULL REFERENCES species ON DELETE CASCADE, habitat_id INT NOT NULL REFERENCES habitat ON DELETE CASCADE, PRIMARY KEY(species_id, habitat_id));
CREATE TABLE species_threat (species_id INT NOT NULL REFERENCES species ON DELETE CASCADE, threat_id INT NOT NULL REFERENCES threat ON DELETE CASCADE, PRIMARY KEY(species_id, threat_id));
CREATE TABLE species_protected_area (species_id INT NOT NULL REFERENCES species ON DELETE CASCADE, protected_area_id INT NOT NULL REFERENCES protected_area ON DELETE CASCADE, PRIMARY KEY(species_id, protected_area_id));
CREATE TABLE species_protection_measure (species_id INT NOT NULL REFERENCES species ON DELETE CASCADE, measure_id INT NOT NULL REFERENCES protection_measure ON DELETE CASCADE, PRIMARY KEY(species_id, measure_id));
CREATE TABLE species_red_book (species_id INT NOT NULL REFERENCES species ON DELETE CASCADE, edition_id INT NOT NULL REFERENCES red_book_edition ON DELETE CASCADE, PRIMARY KEY(species_id, edition_id));
CREATE TABLE audit_log (audit_id INTEGER PRIMARY KEY AUTOINCREMENT, event_time datetime NOT NULL, user_id INT REFERENCES user_account ON DELETE SET NULL, user_login TEXT, action TEXT NOT NULL, object_info TEXT);
CREATE TABLE app_setting (setting_key TEXT PRIMARY KEY, setting_value TEXT);
CREATE TABLE api_cache (species_id INT PRIMARY KEY REFERENCES species ON DELETE CASCADE, title TEXT, extract_text TEXT, image_data BLOB, source_url TEXT, fetched_at datetime NOT NULL);
CREATE TABLE import_registry (import_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INT REFERENCES user_account ON DELETE SET NULL, file_name TEXT NOT NULL, archive_path TEXT, rows_total INT NOT NULL DEFAULT 0, rows_imported INT NOT NULL DEFAULT 0, imported_at datetime NOT NULL);
INSERT INTO role VALUES (1,'Пользователь'),(2,'Администратор');
"""


class _Cur:
    def __init__(self, cur):
        self.cur = cur

    def execute(self, sql, params=()):
        self.cur.execute(sql.replace("%s", "?"), params)

    def fetchall(self):
        return [dict(r) for r in self.cur.fetchall()]

    @property
    def lastrowid(self):
        return self.cur.lastrowid

    @property
    def rowcount(self):
        return self.cur.rowcount

    def close(self):
        self.cur.close()


class SqliteDatabase(Database):
    def __init__(self):
        super().__init__({})

    def _driver_errors(self):
        return (sqlite3.Error,)

    def _raw_connect(self):
        conn = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)
        return conn

    def _alive(self):
        return self.conn is not None

    def _cursor(self):
        return _Cur(self._ensure().cursor())

    def _begin(self):
        self.conn.execute("BEGIN")

    def _commit(self):
        self.conn.execute("COMMIT")

    def _rollback(self):
        try:
            self.conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
