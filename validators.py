# -*- coding: utf-8 -*-
"""Общие проверки значений (используются формами и импортом)."""
import re
from datetime import date, datetime

COORDS_RE = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*[;,\s]\s*(-?\d{1,3}(?:\.\d+)?)\s*$")
LOGIN_RE = re.compile(r"^[\w.\-]{3,32}$", re.UNICODE)


def check_coords(text):
    """None, если координаты корректны (или не заданы), иначе текст ошибки."""
    text = (text or "").strip()
    if not text:
        return None
    m = COORDS_RE.match(text)
    if not m:
        return "Укажите широту и долготу через запятую, например 62.1234, 50.5678"
    lat, lon = float(m.group(1)), float(m.group(2))
    if not -90 <= lat <= 90:
        return "Широта должна быть от −90 до 90"
    if not -180 <= lon <= 180:
        return "Долгота должна быть от −180 до 180"
    return None


def check_login(login):
    if not LOGIN_RE.match(login or ""):
        return "Логин: 3–32 символа — буквы, цифры, точка, дефис, подчёркивание"
    return None


def check_password(password):
    if len(password or "") < 6:
        return "Пароль должен содержать не менее 6 символов"
    return None


def parse_user_date(value):
    """Дата из файла или строки: datetime/date, ГГГГ-ММ-ДД, дд.мм.гггг, дд/мм/гггг."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%d.%m.%Y %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_count(value):
    """(число | None, ошибка | None). Пусто — допустимо."""
    if value is None or str(value).strip() == "":
        return None, None
    try:
        f = float(str(value).strip().replace(",", "."))
    except ValueError:
        return None, "Количество особей должно быть целым числом"
    if f != int(f):
        return None, "Количество особей должно быть целым числом"
    if f < 0:
        return None, "Количество особей не может быть отрицательным"
    if f > 1_000_000_000:
        return None, "Слишком большое количество особей"
    return int(f), None
