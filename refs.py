# -*- coding: utf-8 -*-
"""Описание справочников (одна спецификация — общий код для таблиц и диалога)
и проверка введённых значений (без зависимости от Qt — удобно тестировать)."""
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

DANGER_LEVELS = ["Низкий", "Средний", "Высокий", "Критический"]

RARITY_CATEGORIES = [
    "0 — Вероятно исчезнувшие",
    "1 — Находящиеся под угрозой исчезновения",
    "2 — Сокращающиеся в численности",
    "3 — Редкие",
    "4 — Неопределённые по статусу",
    "5 — Восстанавливаемые и восстанавливающиеся",
]


def F(key, label, kind="text", required=False, max_len=None, options=None, hint=None):
    return dict(key=key, label=label, kind=kind, required=required,
                max_len=max_len, options=options, hint=hint)


REFERENCES = {
    "classes": dict(
        title="Класс", table="taxonomic_class", pk="class_id", order="class_name",
        usage=("species", "class_id"),
        fields=[F("class_name", "Название класса", required=True, max_len=255),
                F("class_description", "Описание", "multiline")],
    ),
    "editions": dict(
        title="Издание", table="red_book_edition", pk="edition_id", order="publication_year DESC, edition_number DESC",
        usage=("species_red_book", "edition_id"),
        fields=[F("edition_number", "Номер издания", "int", True, hint="Целое число, не меньше 1"),
                F("publication_year", "Год издания", "year", True, hint="Например, 2019"),
                F("responsible_editor", "Ответственный редактор", max_len=255)],
    ),
    "habitats": dict(
        title="Местообитание", table="habitat", pk="habitat_id", order="habitat_name",
        usage=("species_habitat", "habitat_id"),
        fields=[F("habitat_name", "Название местообитания", required=True, max_len=255),
                F("landscape_type", "Тип ландшафта", max_len=255),
                F("area", "Площадь", "decimal", hint="Число, например 1250.5")],
    ),
    "threats": dict(
        title="Угроза", table="threat", pk="threat_id", order="threat_name",
        usage=("species_threat", "threat_id"),
        fields=[F("threat_name", "Название угрозы", required=True, max_len=255),
                F("threat_description", "Описание", "multiline"),
                F("danger_level", "Уровень опасности", "choice", options=DANGER_LEVELS)],
    ),
    "territories": dict(
        title="Территория", table="protected_area", pk="protected_area_id", order="territory_name",
        usage=("species_protected_area", "protected_area_id"),
        fields=[F("territory_name", "Название территории", required=True, max_len=255),
                F("creation_year", "Год создания", "year", hint="Например, 1930"),
                F("territory_area", "Площадь, км²", "decimal", hint="Число, например 7213.22")],
    ),
    "measures": dict(
        title="Мера охраны", table="protection_measure", pk="measure_id", order="measure_name",
        usage=("species_protection_measure", "measure_id"),
        fields=[F("measure_name", "Название меры", required=True, max_len=255),
                F("responsible_organization", "Ответственная организация", max_len=255),
                F("start_date", "Дата начала", "date")],
    ),
}


def ref_label(key, row):
    """Название записи справочника для списков и фильтров."""
    if key == "editions":
        return f"Издание №{row['edition_number']} ({row['publication_year']})"
    spec = REFERENCES[key]
    return str(row[spec["fields"][0]["key"]])


# ---------- форматирование значений ----------
def to_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value)[:10]
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def fmt_date(value):
    d = to_date(value)
    return d.strftime("%d.%m.%Y") if d else "—"


def fmt_datetime(value):
    if value is None:
        return "—"
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return value
    return value.strftime("%d.%m.%Y %H:%M:%S")


def fmt_number(value):
    if value is None or value == "":
        return "—"
    try:
        d = Decimal(str(value))
    except InvalidOperation:
        return str(value)
    text = f"{d:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def fmt_value(kind, value):
    """Как показывать значение поля в таблице."""
    if value is None or value == "":
        return "—"
    if kind == "date":
        return fmt_date(value)
    if kind == "decimal":
        return fmt_number(value)
    text = str(value).replace("\n", " ")
    return text if len(text) <= 140 else text[:137] + "…"


# ---------- проверка значений ----------
def validate_values(spec, raw):
    """raw: {ключ: строка | date}. Возвращает (чистые значения, {ключ: ошибка})."""
    clean, errors = {}, {}
    for f in spec["fields"]:
        key, kind = f["key"], f["kind"]
        value = raw.get(key)
        text = value.strip() if isinstance(value, str) else value
        if text in (None, ""):
            if f["required"]:
                errors[key] = "Обязательное поле"
            clean[key] = None
            continue
        if kind in ("text", "multiline", "choice"):
            if f.get("max_len") and len(text) > f["max_len"]:
                errors[key] = f"Не более {f['max_len']} символов"
            clean[key] = text
        elif kind == "int":
            if not re.fullmatch(r"\d{1,9}", str(text)) or int(text) < 1:
                errors[key] = "Введите целое число не меньше 1"
            else:
                clean[key] = int(text)
        elif kind == "year":
            if not re.fullmatch(r"\d{4}", str(text)) or not 1901 <= int(text) <= 2155:
                errors[key] = "Введите год от 1901 до 2155"
            else:
                clean[key] = int(text)
        elif kind == "decimal":
            try:
                d = Decimal(str(text).replace(",", ".").replace(" ", ""))
                if d < 0 or d >= Decimal("10000000000") or not d.is_finite():
                    raise InvalidOperation
                clean[key] = d.quantize(Decimal("0.01"))
            except InvalidOperation:
                errors[key] = "Введите неотрицательное число (до 2 знаков после запятой)"
        elif kind == "date":
            d = to_date(text)
            if d is None:
                errors[key] = "Введите дату в формате дд.мм.гггг"
            else:
                clean[key] = d
    return clean, errors
