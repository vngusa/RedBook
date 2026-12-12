# -*- coding: utf-8 -*-
"""Экспорт списка видов и импорт наблюдений (CSV и Excel)."""
import csv
import shutil
from datetime import date, datetime
from pathlib import Path

from validators import check_coords, parse_count, parse_user_date

EXPORT_COLUMNS = {
    "name": "Название вида",
    "class": "Класс",
    "rarity": "Категория редкости",
    "date": "Дата занесения",
    "population": "Численность популяции",
}

IMPORT_HEADERS = ["Вид", "Дата наблюдения", "ФИО наблюдателя", "Координаты", "Количество особей"]
_ALIASES = {
    "species": {"вид", "название вида", "species", "species_name"},
    "date": {"дата наблюдения", "дата", "observation_date", "date"},
    "observer": {"фио наблюдателя", "наблюдатель", "фио", "observer_name", "observer"},
    "coords": {"координаты", "coordinates", "coords"},
    "count": {"количество особей", "количество", "specimen_count", "count"},
    "entry_date": {"дата занесения", "дата включения", "entry_date"},
    "class": {"класс", "название класса", "class", "class_name"},
    "rarity": {"категория редкости", "редкость", "rarity_category", "rarity"},
    "population": {"численность популяции", "численность", "population_size", "population"},
    "description": {"описание", "описание вида", "species_description", "description"},
}


class FileFormatError(Exception):
    pass


# ---------------------------------------------------------------- экспорт
def write_export(path, fmt, headers, rows):
    """fmt: 'csv' | 'xlsx'. rows — списки значений в порядке headers."""
    path = Path(path)
    if fmt == "csv":
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(headers)
            w.writerows(rows)
        return
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Красная книга"
    ws.append(headers)
    for r in rows:
        ws.append(list(r))
    head_fill = PatternFill("solid", fgColor="1F4D3A")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head_fill
        cell.alignment = Alignment(vertical="center")
    for idx, header in enumerate(headers, start=1):
        width = max([len(str(header))] + [len(str(r[idx - 1])) for r in rows if idx - 1 < len(r)] or [10])
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = min(max(width + 3, 12), 60)
    ws.freeze_panes = "A2"
    wb.save(path)


def write_import_template(path):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(IMPORT_HEADERS)
        w.writerow(["Беркут", date.today().strftime("%d.%m.%Y"), "Иванов Иван Иванович", "62.1234, 50.5678", 2])


# ---------------------------------------------------------------- импорт: чтение
def _read_csv(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1251"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FileFormatError("Не удалось определить кодировку файла (ожидается UTF-8 или Windows-1251)")
    lines = text.splitlines()
    if not lines:
        raise FileFormatError("Файл пуст")
    first = lines[0]
    delimiter = max((";", ",", "\t"), key=first.count)
    return [list(r) for r in csv.reader(lines, delimiter=delimiter)]


def _read_xlsx(path):
    try:
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise FileFormatError(f"Не удалось открыть Excel-файл: {exc}") from exc
    ws = wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    if not rows:
        raise FileFormatError("Файл пуст")
    return rows


def read_table(path):
    ext = Path(path).suffix.lower()
    if ext == ".csv":
        return _read_csv(path)
    if ext in (".xlsx", ".xlsm"):
        return _read_xlsx(path)
    raise FileFormatError("Поддерживаются только файлы .csv и .xlsx")


def _map_header(header_row):
    mapping = {}
    for idx, cell in enumerate(header_row):
        name = str(cell or "").strip().lower()
        for key, aliases in _ALIASES.items():
            if name in aliases and key not in mapping:
                mapping[key] = idx
    return mapping


def validate_import(table, species_map):
    """table — список строк файла (первая — заголовок).
    Возвращает (valid_rows, errors, total), errors = [(№ строки, поле, причина)]."""
    errors = []
    mapping = _map_header(table[0])
    for key, title in (("species", "Вид"), ("date", "Дата наблюдения")):
        if key not in mapping:
            errors.append((1, title, f"Не найден обязательный столбец «{title}»"))
    if errors:
        return [], errors, 0

    def cell(row, key):
        idx = mapping.get(key)
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    valid, total = [], 0
    today = date.today()
    for line_no, row in enumerate(table[1:], start=2):
        if not any(str(c or "").strip() for c in row):
            continue
        total += 1
        row_errors = []

        name = str(cell(row, "species") or "").strip()
        species_id = None
        if not name:
            row_errors.append((line_no, "Вид", "Не указан вид"))
        else:
            species_id = species_map.get(name.lower())
            if species_id is None:
                row_errors.append((line_no, "Вид", f"Вид «{name}» не найден в реестре"))

        raw_date = cell(row, "date")
        d = None
        if raw_date is None or str(raw_date).strip() == "":
            row_errors.append((line_no, "Дата наблюдения", "Не указана дата"))
        else:
            d = parse_user_date(raw_date)
            if d is None:
                row_errors.append((line_no, "Дата наблюдения", "Неверный формат даты (нужно дд.мм.гггг)"))
            elif d > today:
                row_errors.append((line_no, "Дата наблюдения", "Дата не может быть позже текущей"))

        count, err = parse_count(cell(row, "count"))
        if err:
            row_errors.append((line_no, "Количество особей", err))

        coords = str(cell(row, "coords") or "").strip()
        err = check_coords(coords)
        if err:
            row_errors.append((line_no, "Координаты", err))

        observer = str(cell(row, "observer") or "").strip()
        if len(observer) > 255:
            row_errors.append((line_no, "ФИО наблюдателя", "Не более 255 символов"))

        if row_errors:
            errors.extend(row_errors)
        else:
            valid.append({"species_id": species_id, "date": d, "observer": observer or None,
                          "coords": coords or None, "count": count})
    if total == 0 and not errors:
        errors.append((2, "—", "В файле нет строк с данными"))
    return valid, errors, total


def archive_file(src, archive_dir):
    """Копия импортированного файла в архив; возвращает путь копии."""
    archive_dir = Path(archive_dir)
    archive_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dst = archive_dir / f"{stamp}_{Path(src).name}"
    shutil.copy2(src, dst)
    return dst


def validate_species_import(table, class_map, existing_names):
    """Проверяет Excel/CSV-выгрузку реестра видов Красной книги.
    class_map: {название класса в нижнем регистре: class_id}; existing_names: множество имён.
    Возвращает (valid_rows, errors, total).
    """
    errors = []
    mapping = _map_header(table[0])
    for key, title in (("species", "Название вида"), ("class", "Класс")):
        if key not in mapping:
            errors.append((1, title, f"Не найден обязательный столбец «{title}»"))
    if errors:
        return [], errors, 0

    def cell(row, key):
        idx = mapping.get(key)
        return row[idx] if idx is not None and idx < len(row) else None

    valid, total = [], 0
    seen = set()
    for line_no, row in enumerate(table[1:], start=2):
        if not any(str(c or "").strip() for c in row):
            continue
        total += 1
        row_errors = []
        name = str(cell(row, "species") or "").strip()
        if not name:
            row_errors.append((line_no, "Название вида", "Не указано название вида"))
        elif name.lower() in existing_names or name.lower() in seen:
            row_errors.append((line_no, "Название вида", f"Вид «{name}» уже существует в реестре или повторяется в файле"))
        else:
            seen.add(name.lower())

        class_name = str(cell(row, "class") or "").strip()
        class_id = class_map.get(class_name.lower()) if class_name else None
        if not class_name:
            row_errors.append((line_no, "Класс", "Не указан класс вида"))
        elif class_id is None:
            row_errors.append((line_no, "Класс", f"Класс «{class_name}» не найден в справочнике"))

        raw_date = cell(row, "entry_date")
        entry_date = None
        if raw_date is not None and str(raw_date).strip():
            entry_date = parse_user_date(raw_date)
            if entry_date is None:
                row_errors.append((line_no, "Дата занесения", "Неверная дата (используйте дд.мм.гггг)"))

        population, err = parse_count(cell(row, "population"))
        if err:
            row_errors.append((line_no, "Численность популяции", err))

        rarity = str(cell(row, "rarity") or "").strip() or None
        description = str(cell(row, "description") or "").strip() or None
        if len(name) > 255:
            row_errors.append((line_no, "Название вида", "Не более 255 символов"))
        if rarity and len(rarity) > 100:
            row_errors.append((line_no, "Категория редкости", "Не более 100 символов"))

        if row_errors:
            errors.extend(row_errors)
        else:
            valid.append({"species_name": name, "class_id": class_id, "rarity_category": rarity,
                          "entry_date": entry_date, "population_size": population,
                          "species_description": description})
    if total == 0 and not errors:
        errors.append((2, "—", "В файле нет строк с данными"))
    return valid, errors, total
