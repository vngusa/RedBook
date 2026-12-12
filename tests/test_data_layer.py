# -*- coding: utf-8 -*-
import sys
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlite_db import SqliteDatabase  # noqa: E402
import io_files  # noqa: E402
import refs  # noqa: E402
import schema  # noqa: E402
import validators  # noqa: E402
from api_client import ApiError, build_url, parse_response  # noqa: E402
from database import DbError  # noqa: E402
from repo import AuthError, BusinessError, Repo  # noqa: E402
from security import hash_password, verify_password  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.db = SqliteDatabase()
        self.db.connect()
        schema.seed_admin(self.db)
        self.repo = Repo(self.db)
        self.admin = self.repo.authenticate("admin", "admin")
        self.repo.register_user("ivan", "secret1")
        self.user = self.repo.authenticate("ivan", "secret1")
        self.cls = self.repo.ref_create("classes", {"class_name": "Птицы", "class_description": None}, self.admin)
        self.ed = self.repo.ref_create("editions", {"edition_number": 3, "publication_year": 2021,
                                                   "responsible_editor": "Петров"}, self.admin)
        self.hab = self.repo.ref_create("habitats", {"habitat_name": "Тайга", "landscape_type": "Лес",
                                                    "area": Decimal("10.50")}, self.admin)

    def make_species(self, name="Беркут", **kw):
        data = dict(species_name=name, rarity_category="3 — Редкие", entry_date=date(2020, 1, 5),
                    population_size=12, species_description="Крупная птица", class_id=self.cls)
        data.update(kw)
        return self.repo.create_species(data, {"editions": [self.ed], "habitats": [self.hab]}, self.admin)


class TestSecurity(unittest.TestCase):
    def test_hash(self):
        h = hash_password("пароль123")
        self.assertTrue(verify_password("пароль123", h))
        self.assertFalse(verify_password("другой", h))
        self.assertNotEqual(h, hash_password("пароль123"))       # соль
        self.assertNotIn("пароль123", h)
        self.assertFalse(verify_password("x", "мусор"))


class TestAuth(Base):
    def test_login(self):
        self.assertEqual(self.admin["role_name"], "Администратор")
        with self.assertRaises(AuthError) as a:
            self.repo.authenticate("admin", "wrong")
        with self.assertRaises(AuthError) as b:
            self.repo.authenticate("nobody", "wrong")
        self.assertEqual(str(a.exception), str(b.exception))       # одинаковое сообщение
        self.assertNotIn("password_hash", self.user)

    def test_register_duplicate_case_insensitive(self):
        with self.assertRaises(BusinessError):
            self.repo.register_user("IVAN", "secret2")

    def test_blocked(self):
        self.repo.update_user(self.user["user_id"], 1, True)
        with self.assertRaises(AuthError):
            self.repo.authenticate("ivan", "secret1")

    def test_last_admin_protected(self):
        with self.assertRaises(BusinessError):
            self.repo.update_user(self.admin["user_id"], 1, False)
        with self.assertRaises(BusinessError):
            self.repo.update_user(self.admin["user_id"], 2, True)
        with self.assertRaises(BusinessError):
            self.repo.delete_user(self.admin["user_id"])
        self.repo.update_user(self.user["user_id"], 2, False)      # второй админ
        self.repo.update_user(self.admin["user_id"], 1, False)     # теперь можно

    def test_password_change(self):
        self.repo.update_user(self.user["user_id"], 1, False, new_password="novyi123")
        self.repo.authenticate("ivan", "novyi123")
        with self.assertRaises(AuthError):
            self.repo.authenticate("ivan", "secret1")


class TestSpecies(Base):
    def test_create_and_read(self):
        sid = self.make_species()
        sp = self.repo.get_species(sid)
        self.assertEqual(sp["class_name"], "Птицы")
        links = self.repo.species_link_ids(sid)
        self.assertEqual(links["editions"], [self.ed])
        labels = self.repo.species_link_labels(sid)
        self.assertIn(("Издание Красной книги", "Издание №3 (2021)"), labels)
        self.assertIn(("Местообитание", "Тайга"), labels)
        self.assertTrue(any(r["action"] == "Занесение вида" for r in self.repo.list_audit()))

    def test_duplicate_name(self):
        self.make_species()
        with self.assertRaises(BusinessError):
            self.make_species()

    def test_update_replaces_links(self):
        sid = self.make_species()
        h2 = self.repo.ref_create("habitats", {"habitat_name": "Тундра", "landscape_type": None, "area": None})
        self.repo.update_species(sid, dict(species_name="Беркут", rarity_category="1 — Находящиеся под угрозой исчезновения",
                                           entry_date=date(2020, 1, 5), population_size=None,
                                           species_description=None, class_id=self.cls),
                                 {"editions": [self.ed], "habitats": [h2]}, self.admin)
        self.assertEqual(self.repo.species_link_ids(sid)["habitats"], [h2])
        self.assertIsNone(self.repo.get_species(sid)["population_size"])

    def test_filters(self):
        a = self.make_species("Беркут")
        self.make_species("Сапсан", rarity_category="1 — Находящиеся под угрозой исчезновения")
        self.assertEqual(len(self.repo.list_species()), 2)
        self.assertEqual([r["species_name"] for r in self.repo.list_species(search="Берк")], ["Беркут"])
        self.assertEqual(len(self.repo.list_species(rarity="3 — Редкие")), 1)
        self.assertEqual(len(self.repo.list_species(class_id=self.cls, edition_id=self.ed, habitat_id=self.hab)), 2)
        self.assertEqual(len(self.repo.list_species(edition_id=9999)), 0)
        self.assertEqual(self.repo.list_species(search="100%"), [])      # спецсимволы LIKE
        self.assertTrue(a)

    def test_delete_cascades(self):
        sid = self.make_species()
        self.repo.add_observation(self.user, sid, date.today(), "И", None, 1)
        self.repo.delete_species(sid, self.admin)
        self.assertEqual(self.db.query_one("SELECT COUNT(*) AS n FROM observation")["n"], 0)
        self.assertEqual(self.db.query_one("SELECT COUNT(*) AS n FROM species_habitat")["n"], 0)

    def test_transaction_rollback(self):
        before = self.db.query_one("SELECT COUNT(*) AS n FROM species")["n"]
        with self.assertRaises(DbError):
            self.repo.create_species(dict(species_name="X", rarity_category=None, entry_date=None,
                                          population_size=None, species_description=None, class_id=self.cls),
                                     {"editions": [999999]}, self.admin)       # нарушение внешнего ключа
        self.assertEqual(self.db.query_one("SELECT COUNT(*) AS n FROM species")["n"], before)
        self.assertEqual(self.db.query_one("SELECT COUNT(*) AS n FROM audit_log WHERE action='Занесение вида'")["n"], 0)


class TestObservations(Base):
    def setUp(self):
        super().setUp()
        self.sid = self.make_species()

    def test_add_edit_delete_own(self):
        oid = self.repo.add_observation(self.user, self.sid, date.today(), "Иванов", "62.1, 50.2", 3)
        self.assertEqual(len(self.repo.list_observations(self.sid)), 1)
        self.repo.update_observation(self.user, oid, date.today() - timedelta(days=1), "Иванов И.", None, 5)
        o = self.repo.get_observation(oid)
        self.assertEqual((o["specimen_count"], o["observer_name"]), (5, "Иванов И."))
        self.repo.delete_observation(self.user, oid)
        self.assertEqual(self.repo.list_observations(self.sid), [])
        self.assertEqual(self.db.query_one("SELECT is_deleted AS d FROM observation")["d"], 1)   # мягкое удаление

    def test_foreign_observation_protected(self):
        oid = self.repo.add_observation(self.user, self.sid, date.today(), None, None, 1)
        self.repo.register_user("petr", "secret1")
        petr = self.repo.authenticate("petr", "secret1")
        with self.assertRaises(BusinessError):
            self.repo.update_observation(petr, oid, date.today(), None, None, 1)
        with self.assertRaises(BusinessError):
            self.repo.delete_observation(petr, oid)
        self.repo.delete_observation(self.admin, oid)             # админ может

    def test_validation(self):
        with self.assertRaises(BusinessError):
            self.repo.add_observation(self.user, self.sid, date.today() + timedelta(days=1), None, None, 1)
        with self.assertRaises(BusinessError):
            self.repo.add_observation(self.user, self.sid, date.today(), None, None, -1)


class TestReferences(Base):
    def test_class_in_use_cannot_be_deleted(self):
        self.make_species()
        with self.assertRaises(BusinessError):
            self.repo.ref_delete("classes", self.cls, self.admin)
        self.assertEqual(self.repo.ref_usage("classes", self.cls), 1)

    def test_delete_habitat_unlinks(self):
        sid = self.make_species()
        self.assertEqual(self.repo.ref_usage("habitats", self.hab), 1)
        self.repo.ref_delete("habitats", self.hab, self.admin)
        self.assertEqual(self.repo.species_link_ids(sid)["habitats"], [])

    def test_unique(self):
        with self.assertRaises(BusinessError):
            self.repo.ref_create("classes", {"class_name": "Птицы", "class_description": None})
        with self.assertRaises(BusinessError):
            self.repo.ref_create("editions", {"edition_number": 3, "publication_year": 2021, "responsible_editor": None})
        self.repo.ref_update("classes", self.cls, {"class_name": "Птицы", "class_description": "Описание"})

    def test_validate_values(self):
        spec = refs.REFERENCES["territories"]
        clean, err = refs.validate_values(spec, {"territory_name": " Парк ", "creation_year": "1994",
                                                 "territory_area": "18917,01"})
        self.assertEqual(err, {})
        self.assertEqual(clean["territory_area"], Decimal("18917.01"))
        _, err = refs.validate_values(spec, {"territory_name": "", "creation_year": "99", "territory_area": "abc"})
        self.assertEqual(set(err), {"territory_name", "creation_year", "territory_area"})
        _, err = refs.validate_values(refs.REFERENCES["editions"], {"edition_number": "0", "publication_year": "2021"})
        self.assertIn("edition_number", err)


class TestSettingsCacheAudit(Base):
    def test_settings(self):
        self.assertEqual(self.repo.get_setting("api_url", "def"), "def")
        self.repo.set_setting("api_url", "a")
        self.repo.set_setting("api_url", "b")
        self.assertEqual(self.repo.get_setting("api_url"), "b")

    def test_cache(self):
        sid = self.make_species()
        self.assertIsNone(self.repo.get_cache(sid))
        self.repo.save_cache(sid, "T", "text", b"\x89PNG", "http://x")
        self.repo.save_cache(sid, "T2", "text2", None, "http://x")
        c = self.repo.get_cache(sid)
        self.assertEqual(c["title"], "T2")
        self.assertEqual(self.repo.cache_stats()["n"], 1)
        self.assertEqual(self.repo.clear_cache(self.admin), 1)
        self.assertIsNone(self.repo.get_cache(sid))


class TestImportExport(Base):
    def setUp(self):
        super().setUp()
        self.sid = self.make_species()
        self.tmp = Path(tempfile.mkdtemp())

    def test_csv_import_ok(self):
        p = self.tmp / "ok.csv"
        p.write_text("Вид;Дата наблюдения;ФИО наблюдателя;Координаты;Количество особей\n"
                     "беркут;01.02.2024;Иванов;62.1, 50.2;3\n"
                     "Беркут;2024-03-05;;;\n\n", encoding="utf-8-sig")
        valid, errors, total = io_files.validate_import(io_files.read_table(p), self.repo.species_name_map())
        self.assertEqual((len(valid), errors, total), (2, [], 2))
        arch = io_files.archive_file(p, self.tmp / "arch")
        self.repo.import_observations(self.user, valid, p.name, arch)
        self.assertEqual(len(self.repo.list_observations(self.sid)), 2)
        self.assertTrue(arch.exists())
        self.assertEqual(self.db.query_one("SELECT rows_imported AS n FROM import_registry")["n"], 2)

    def test_csv_import_errors_nothing_written(self):
        p = self.tmp / "bad.csv"
        tomorrow = (date.today() + timedelta(days=1)).strftime("%d.%m.%Y")
        p.write_text("Вид,Дата наблюдения,Количество особей,Координаты\n"
                     f"Неизвестный,01.02.2024,1,\nБеркут,{tomorrow},1,\nБеркут,32.13.2024,1,\n"
                     "Беркут,01.02.2024,-2,\nБеркут,01.02.2024,abc,\nБеркут,01.02.2024,1,999,1\n"
                     "Беркут,01.02.2024,1,95.0 10.0\n", encoding="utf-8")
        valid, errors, total = io_files.validate_import(io_files.read_table(p), self.repo.species_name_map())
        self.assertEqual(valid, [])
        self.assertEqual(total, 7)
        lines = sorted({e[0] for e in errors})
        self.assertEqual(lines, [2, 3, 4, 5, 6, 7, 8])      # в каждой строке есть ошибка
        self.assertEqual(len(self.repo.list_observations(self.sid)), 0)

    def test_cp1251_and_missing_columns(self):
        p = self.tmp / "w.csv"
        p.write_bytes("Вид;Дата наблюдения\nБеркут;01.02.2024\n".encode("cp1251"))
        valid, errors, _ = io_files.validate_import(io_files.read_table(p), self.repo.species_name_map())
        self.assertEqual((len(valid), errors), (1, []))
        p2 = self.tmp / "x.csv"
        p2.write_text("Название;Что-то\na;b\n", encoding="utf-8")
        valid, errors, _ = io_files.validate_import(io_files.read_table(p2), {})
        self.assertEqual(valid, [])
        self.assertEqual(len(errors), 2)

    def test_xlsx_roundtrip(self):
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(io_files.IMPORT_HEADERS)
        ws.append(["Беркут", date(2024, 2, 1), "Иванов", "62.1, 50.2", 4.0])
        p = self.tmp / "t.xlsx"
        wb.save(p)
        valid, errors, _ = io_files.validate_import(io_files.read_table(p), self.repo.species_name_map())
        self.assertEqual((errors, valid[0]["count"], valid[0]["date"]), ([], 4, date(2024, 2, 1)))

    def test_export(self):
        rows = [["Беркут", "Птицы", "3 — Редкие"]]
        io_files.write_export(self.tmp / "e.csv", "csv", ["Название вида", "Класс", "Категория"], rows)
        text = (self.tmp / "e.csv").read_text(encoding="utf-8-sig")
        self.assertIn("Беркут;Птицы", text)
        io_files.write_export(self.tmp / "e.xlsx", "xlsx", ["Название вида", "Класс", "Категория"], rows)
        from openpyxl import load_workbook
        ws = load_workbook(self.tmp / "e.xlsx").active
        self.assertEqual(ws["A2"].value, "Беркут")

    def test_bad_extension(self):
        p = self.tmp / "a.txt"
        p.write_text("x")
        with self.assertRaises(io_files.FileFormatError):
            io_files.read_table(p)

    def test_template_is_valid(self):
        p = self.tmp / "tpl.csv"
        io_files.write_import_template(p)
        valid, errors, _ = io_files.validate_import(io_files.read_table(p), self.repo.species_name_map())
        self.assertEqual((len(valid), errors), (1, []))


class TestValidatorsApi(unittest.TestCase):
    def test_coords(self):
        self.assertIsNone(validators.check_coords(""))
        self.assertIsNone(validators.check_coords("62.1234, 50.5678"))
        self.assertIsNone(validators.check_coords("-62 50"))
        self.assertIsNotNone(validators.check_coords("abc"))
        self.assertIsNotNone(validators.check_coords("91, 10"))
        self.assertIsNotNone(validators.check_coords("10, 181"))

    def test_login_password(self):
        self.assertIsNone(validators.check_login("ivan_1"))
        self.assertIsNotNone(validators.check_login("ab"))
        self.assertIsNotNone(validators.check_login("bad login"))
        self.assertIsNotNone(validators.check_password("12345"))

    def test_api(self):
        self.assertEqual(build_url("https://x/{name}", "Орлан белохвост"), "https://x/%D0%9E%D1%80%D0%BB%D0%B0%D0%BD_%D0%B1%D0%B5%D0%BB%D0%BE%D1%85%D0%B2%D0%BE%D1%81%D1%82")
        with self.assertRaises(ApiError):
            build_url("https://x/", "a")
        info = parse_response({"title": "Беркут", "extract": "Птица", "thumbnail": {"source": "http://i/1.jpg"},
                               "content_urls": {"desktop": {"page": "http://p"}}})
        self.assertEqual((info["text"], info["image_url"], info["page_url"]), ("Птица", "http://i/1.jpg", "http://p"))
        with self.assertRaises(ApiError):
            parse_response([1])


class TestSchemaSql(unittest.TestCase):
    def test_dump(self):
        sql = schema.dump_sql()
        for t in schema.APP_TABLES:
            self.assertIn(f"`{t}`", sql)
        self.assertIn("is_deleted", sql)


if __name__ == "__main__":
    unittest.main(verbosity=2)
