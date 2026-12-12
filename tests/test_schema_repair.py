import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import schema


class FakeDb:
    """Имитация information_schema: tables = {имя: [столбцы]}."""
    def __init__(self, tables):
        self.tables = dict(tables)
        self.executed = []

    def query(self, sql, params=()):
        if "information_schema.TABLES" in sql:
            return [{"t": t} for t in self.tables]
        if "information_schema.COLUMNS" in sql and "COLUMN_NAME = " not in sql:
            return [{"c": c} for c in self.tables.get(params[0], [])]
        return []

    def query_one(self, sql, params=()):
        if "COLUMN_NAME = " in sql:
            return {"n": 1 if params[1] in self.tables.get(params[0], []) else 0}
        if "FROM user_account" in sql and "COUNT" in sql:
            return {"n": 1}          # администратор уже есть
        return {"n": 0}

    def execute(self, sql, params=()):
        self.executed.append(sql)
        if sql.startswith("RENAME TABLE"):
            old = sql.split("`")[1]
            new = sql.split("`")[3]
            self.tables[new] = self.tables.pop(old)
        elif sql.lstrip().upper().startswith("CREATE TABLE"):
            t = schema._table_of(sql)
            self.tables.setdefault(t, list(schema.APP_COLUMNS[t]))
        return 1


class SchemaRepair(unittest.TestCase):
    def base(self):
        return {t: ["x"] for t in schema.BASE_TABLES}

    def test_foreign_audit_log_is_renamed(self):
        tables = self.base()
        tables["audit_log"] = ["id", "message"]          # чужая структура
        db = FakeDb(tables)
        missing, critical = schema.missing_objects(db)
        self.assertFalse(critical)
        self.assertIn("audit_log (другая структура)", missing)
        schema.migrate(db)
        renamed = [t for t in db.tables if t.startswith("audit_log_old_")]
        self.assertEqual(len(renamed), 1)
        self.assertEqual(db.tables[renamed[0]], ["id", "message"])   # данные не потеряны
        self.assertIn("audit_id", db.tables["audit_log"])

    def test_compatible_table_untouched(self):
        tables = self.base()
        db = FakeDb(tables)
        schema.migrate(db)
        n = len(db.executed)
        before = dict(db.tables)
        db2 = FakeDb(before)
        schema.migrate(db2)
        self.assertFalse([s for s in db2.executed if s.startswith("RENAME")])


if __name__ == "__main__":
    unittest.main()
