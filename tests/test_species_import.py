import unittest
from datetime import date

import io_files


class TestSpeciesImport(unittest.TestCase):
    def test_import_red_book_export(self):
        table = [
            ["Название вида", "Класс", "Категория редкости", "Дата занесения", "Численность популяции"],
            ["Тестовый вид", "Птицы", "Редкий", date(2020, 5, 1), 12],
        ]
        valid, errors, total = io_files.validate_species_import(table, {"птицы": 2}, set())
        self.assertEqual(errors, [])
        self.assertEqual(total, 1)
        self.assertEqual(valid[0]["species_name"], "Тестовый вид")
        self.assertEqual(valid[0]["class_id"], 2)
        self.assertEqual(valid[0]["entry_date"], date(2020, 5, 1))
        self.assertEqual(valid[0]["population_size"], 12)

    def test_unknown_class_is_reported(self):
        table = [["Название вида", "Класс"], ["Тестовый вид", "Неизвестный"]]
        valid, errors, total = io_files.validate_species_import(table, {"птицы": 2}, set())
        self.assertEqual(valid, [])
        self.assertEqual(errors[0][1], "Класс")

    def test_duplicate_existing_species_is_reported(self):
        table = [["Название вида", "Класс"], ["Орлан", "Птицы"]]
        valid, errors, total = io_files.validate_species_import(table, {"птицы": 2}, {"орлан"})
        self.assertEqual(valid, [])
        self.assertIn("уже существует", errors[0][2])


if __name__ == "__main__":
    unittest.main()
