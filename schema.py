# -*- coding: utf-8 -*-
"""Служебные таблицы приложения и автоматическая «доработка БД».

Основные 13 таблиц (species, habitat, ...) берутся из дампа RedBook.sql и здесь
не создаются. Приложению дополнительно нужны (см. ТЗ, п. 4.2):
  role, user_account, audit_log, api_cache, import_registry, app_setting
и два поля в observation: is_deleted (мягкое удаление) и user_id (автор записи).
Все операции идемпотентны — повторный запуск ничего не ломает.
"""
from datetime import datetime

from security import hash_password

ENGINE = "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"

BASE_TABLES = ["taxonomic_class", "species", "habitat", "threat", "protected_area",
               "protection_measure", "red_book_edition", "observation", "species_habitat",
               "species_threat", "species_protected_area", "species_protection_measure",
               "species_red_book"]
APP_TABLES = ["role", "user_account", "audit_log", "app_setting", "api_cache", "import_registry"]

CREATE_STATEMENTS = [
    f"""CREATE TABLE IF NOT EXISTS `role` (
  `id_role` int NOT NULL AUTO_INCREMENT,
  `role_name` varchar(50) NOT NULL,
  PRIMARY KEY (`id_role`),
  UNIQUE KEY `uq_role_name` (`role_name`)
) {ENGINE}""",

    f"""CREATE TABLE IF NOT EXISTS `user_account` (
  `user_id` int NOT NULL AUTO_INCREMENT,
  `login` varchar(64) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `id_role` int NOT NULL,
  `is_blocked` tinyint(1) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `uq_user_login` (`login`),
  KEY `id_role` (`id_role`),
  CONSTRAINT `fk_redbook_user_role` FOREIGN KEY (`id_role`) REFERENCES `role` (`id_role`) ON DELETE RESTRICT ON UPDATE CASCADE
) {ENGINE}""",

    f"""CREATE TABLE IF NOT EXISTS `audit_log` (
  `audit_id` int NOT NULL AUTO_INCREMENT,
  `event_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `user_id` int DEFAULT NULL,
  `user_login` varchar(64) DEFAULT NULL,
  `action` varchar(100) NOT NULL,
  `object_info` varchar(500) DEFAULT NULL,
  PRIMARY KEY (`audit_id`),
  KEY `user_id` (`user_id`),
  KEY `event_time` (`event_time`),
  CONSTRAINT `fk_redbook_audit_user` FOREIGN KEY (`user_id`) REFERENCES `user_account` (`user_id`) ON DELETE SET NULL ON UPDATE CASCADE
) {ENGINE}""",

    f"""CREATE TABLE IF NOT EXISTS `app_setting` (
  `setting_key` varchar(64) NOT NULL,
  `setting_value` text,
  PRIMARY KEY (`setting_key`)
) {ENGINE}""",

    f"""CREATE TABLE IF NOT EXISTS `api_cache` (
  `species_id` int NOT NULL,
  `title` varchar(255) DEFAULT NULL,
  `extract_text` text,
  `image_data` mediumblob,
  `source_url` varchar(500) DEFAULT NULL,
  `fetched_at` datetime NOT NULL,
  PRIMARY KEY (`species_id`),
  CONSTRAINT `fk_redbook_cache_species` FOREIGN KEY (`species_id`) REFERENCES `species` (`species_id`) ON DELETE CASCADE ON UPDATE CASCADE
) {ENGINE}""",

    f"""CREATE TABLE IF NOT EXISTS `import_registry` (
  `import_id` int NOT NULL AUTO_INCREMENT,
  `user_id` int DEFAULT NULL,
  `file_name` varchar(255) NOT NULL,
  `archive_path` varchar(500) DEFAULT NULL,
  `rows_total` int NOT NULL DEFAULT 0,
  `rows_imported` int NOT NULL DEFAULT 0,
  `imported_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`import_id`),
  KEY `user_id` (`user_id`),
  CONSTRAINT `fk_redbook_import_user` FOREIGN KEY (`user_id`) REFERENCES `user_account` (`user_id`) ON DELETE SET NULL ON UPDATE CASCADE
) {ENGINE}""",
]

# Ожидаемые столбцы служебных таблиц. Если в базе уже есть одноимённая таблица с ДРУГОЙ
# структурой, она не удаляется, а переименовывается в <имя>_old_<дата> (данные сохраняются).
APP_COLUMNS = {
    "role": ["id_role", "role_name"],
    "user_account": ["user_id", "login", "password_hash", "id_role", "is_blocked", "created_at"],
    "audit_log": ["audit_id", "event_time", "user_id", "user_login", "action", "object_info"],
    "app_setting": ["setting_key", "setting_value"],
    "api_cache": ["species_id", "title", "extract_text", "image_data", "source_url", "fetched_at"],
    "import_registry": ["import_id", "user_id", "file_name", "archive_path", "rows_total",
                        "rows_imported", "imported_at"],
}

# (таблица, столбец, оператор добавления) — выполняется, только если столбца ещё нет
ALTER_STATEMENTS = [
    ("observation", "is_deleted",
     "ALTER TABLE `observation` ADD COLUMN `is_deleted` tinyint(1) NOT NULL DEFAULT 0"),
    ("observation", "user_id",
     "ALTER TABLE `observation` ADD COLUMN `user_id` int DEFAULT NULL, "
     "ADD KEY `user_id` (`user_id`), "
     "ADD CONSTRAINT `fk_redbook_observation_user` FOREIGN KEY (`user_id`) REFERENCES `user_account` (`user_id`) "
     "ON DELETE SET NULL ON UPDATE CASCADE"),
]

SEED_ROLES = "INSERT IGNORE INTO `role` (`id_role`, `role_name`) VALUES (1, 'Пользователь'), (2, 'Администратор')"

ROLE_USER = 1
ROLE_ADMIN = 2

DEFAULT_ADMIN_LOGIN = "admin"
DEFAULT_ADMIN_PASSWORD = "admin"


def table_columns(db, table):
    rows = db.query(
        "SELECT COLUMN_NAME AS c FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s", (table,))
    return {r["c"].lower() for r in rows}


def missing_objects(db):
    """Что не так в БД: (список проблем, критично ли). Пустой список — всё на месте."""
    present = {r["t"] for r in db.query(
        "SELECT TABLE_NAME AS t FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()")}
    missing = [t for t in BASE_TABLES if t not in present]
    if missing:
        return missing, True          # (список, критично)
    for t in APP_TABLES:
        if t not in present:
            missing.append(t)
        elif not set(APP_COLUMNS[t]) <= table_columns(db, t):
            missing.append(f"{t} (другая структура)")
    if not missing:
        for table, column, _ in ALTER_STATEMENTS:
            n = db.query_one(
                "SELECT COUNT(*) AS n FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
                (table, column))["n"]
            if not n:
                missing.append(f"{table}.{column}")
    return missing, False


def _table_of(create_sql):
    return create_sql.split("`")[1]


def migrate(db):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    for stmt in CREATE_STATEMENTS:
        table = _table_of(stmt)
        cols = table_columns(db, table)
        if cols and not set(APP_COLUMNS[table]) <= cols:
            # чужая таблица с тем же именем: сохраняем её под новым именем
            db.execute(f"RENAME TABLE `{table}` TO `{table}_old_{stamp}`")
        db.execute(stmt)
    for table, column, stmt in ALTER_STATEMENTS:
        n = db.query_one(
            "SELECT COUNT(*) AS n FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
            (table, column))["n"]
        if not n:
            db.execute(stmt)
    db.execute(SEED_ROLES)
    seed_admin(db)


def seed_admin(db):
    """Если в системе нет ни одного администратора — создаём admin/admin."""
    n = db.query_one("SELECT COUNT(*) AS n FROM user_account WHERE id_role = %s", (ROLE_ADMIN,))["n"]
    if not n:
        exists = db.query_one("SELECT user_id FROM user_account WHERE login = %s", (DEFAULT_ADMIN_LOGIN,))
        if exists:
            db.execute("UPDATE user_account SET id_role = %s WHERE user_id = %s",
                       (ROLE_ADMIN, exists["user_id"]))
        else:
            db.execute("INSERT INTO user_account (login, password_hash, id_role) VALUES (%s, %s, %s)",
                       (DEFAULT_ADMIN_LOGIN, hash_password(DEFAULT_ADMIN_PASSWORD), ROLE_ADMIN))


def ensure_schema(db, auto_migrate=True):
    """Проверяет схему; при необходимости (и разрешении) достраивает её.
    Возвращает строку с описанием проблемы или None, если всё в порядке."""
    missing, critical = missing_objects(db)
    if critical:
        return ("В базе данных нет основных таблиц: " + ", ".join(missing) +
                ".\nИмпортируйте файл RedBook.sql через phpMyAdmin и перезапустите программу.")
    if missing:
        if not auto_migrate:
            return ("В базе данных не хватает служебных объектов: " + ", ".join(missing) +
                    ".\nВключите auto_migrate=yes в config.ini или выполните database/app_schema.sql.")
        migrate(db)
    else:
        # всё создано, но убедимся, что роли и администратор на месте
        db.execute(SEED_ROLES)
        seed_admin(db)
    return None


def dump_sql():
    """Текст файла database/app_schema.sql (для запуска вручную в phpMyAdmin)."""
    parts = ["-- Служебные таблицы приложения «Красная книга Коми».",
             "-- Приложение создаёт их само при первом запуске; файл нужен, если вы хотите",
             "-- выполнить доработку БД вручную (phpMyAdmin → вкладка SQL, база RedBook).",
             "-- Выполнять один раз: повторный запуск ALTER-команд завершится ошибкой «столбец уже существует».",
             ""]
    parts += [s + ";\n" for s in CREATE_STATEMENTS]
    parts += ["-- Поля наблюдений: мягкое удаление и автор записи", ""]
    parts += [s[2] + ";\n" for s in ALTER_STATEMENTS]
    parts += ["-- Справочник ролей", SEED_ROLES + ";", ""]
    parts += ["-- Учётная запись администратора (логин admin, пароль admin).",
              "-- Хэш создаётся приложением при первом запуске, поэтому вручную её добавлять не нужно.", ""]
    return "\n".join(parts)
