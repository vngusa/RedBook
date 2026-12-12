# -*- coding: utf-8 -*-
"""Настройки подключения к базе данных (файл config.ini рядом с программой)."""
import configparser
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.ini"
ARCHIVE_DIR = APP_DIR / "imports_archive"      # копии импортированных файлов
LOG_PATH = APP_DIR / "redbook_error.log"       # журнал непредвиденных ошибок

DB_DEFAULTS = {
    "host": "127.0.0.1",
    "port": "3306",
    "user": "root",
    "password": "",
    "database": "RedBook",
    "auto_migrate": "yes",   # автоматически создавать служебные таблицы (users, audit_log и др.)
}


def load_db_config(path=CONFIG_PATH):
    """Возвращает словарь параметров подключения (значения по умолчанию, если файла нет)."""
    cfg = dict(DB_DEFAULTS)
    parser = configparser.ConfigParser()
    if Path(path).exists():
        parser.read(path, encoding="utf-8")
        if parser.has_section("database"):
            for key in DB_DEFAULTS:
                if parser.has_option("database", key):
                    cfg[key] = parser.get("database", key)
    return cfg


def save_db_config(cfg, path=CONFIG_PATH):
    parser = configparser.ConfigParser()
    parser["database"] = {k: str(cfg.get(k, DB_DEFAULTS[k])) for k in DB_DEFAULTS}
    with open(path, "w", encoding="utf-8") as fh:
        parser.write(fh)
