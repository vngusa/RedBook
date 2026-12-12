# -*- coding: utf-8 -*-
"""Подключение к MySQL. Все запросы — только с параметрами (защита от SQL-инъекций)."""
from contextlib import contextmanager


class DbError(Exception):
    """Ошибка работы с базой данных (с понятным текстом для пользователя)."""

    def __init__(self, message, errno=None):
        super().__init__(message)
        self.errno = errno


class Database:
    """Тонкая обёртка над mysql-connector-python.

    Соединение работает в режиме autocommit, а группа операций, которая должна
    выполниться целиком, оборачивается в `with db.transaction():`.
    """

    def __init__(self, params):
        self.params = dict(params)
        self.conn = None
        self._depth = 0

    # ---------- подключение ----------
    def _driver_errors(self):
        import mysql.connector
        return (mysql.connector.Error,)

    def _raw_connect(self):
        try:
            import mysql.connector
        except ImportError as exc:
            raise DbError("Не установлен драйвер MySQL. Выполните в терминале PyCharm:\n"
                          "pip install mysql-connector-python") from exc
        return mysql.connector.connect(
            host=self.params["host"],
            port=int(self.params["port"] or 3306),
            user=self.params["user"],
            password=self.params["password"],
            database=self.params["database"],
            charset="utf8mb4",
            use_pure=True,
            autocommit=True,
            connection_timeout=5,
        )

    def connect(self):
        self.close()
        try:
            self.conn = self._raw_connect()
        except DbError:
            raise
        except Exception as exc:  # noqa: BLE001 — драйвер бросает разные типы
            raise DbError(self._human(exc), getattr(exc, "errno", None)) from exc

    def close(self):
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:  # noqa: BLE001
                pass
            self.conn = None
        self._depth = 0

    def _alive(self):
        return self.conn is not None and self.conn.is_connected()

    def _ensure(self):
        if not self._alive():
            if self._depth:
                raise DbError("Соединение с базой данных потеряно во время операции.")
            self.connect()
        return self.conn

    @staticmethod
    def _human(exc):
        errno = getattr(exc, "errno", None)
        text = str(exc)
        if errno == 1045:
            return "Неверный логин или пароль MySQL. Проверьте настройки подключения."
        if errno == 1049:
            return "База данных не найдена. Создайте базу RedBook (импортируйте RedBook.sql)."
        if errno in (2003, 2002, 2005):
            return "Не удаётся подключиться к серверу MySQL. Проверьте, что сервер запущен, а адрес и порт указаны верно."
        return text

    # ---------- выполнение запросов ----------
    def _cursor(self):
        return self._ensure().cursor(dictionary=True)

    def _wrap(self, exc):
        return DbError(self._human(exc), getattr(exc, "errno", None))

    def query(self, sql, params=()):
        cur = None
        try:
            cur = self._cursor()
            cur.execute(sql, tuple(params))
            return cur.fetchall()
        except DbError:
            raise
        except self._driver_errors() as exc:
            raise self._wrap(exc) from exc
        finally:
            if cur is not None:
                cur.close()

    def query_one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql, params=()):
        """Выполняет INSERT/UPDATE/DELETE/DDL, возвращает lastrowid."""
        cur = None
        try:
            cur = self._cursor()
            cur.execute(sql, tuple(params))
            return cur.lastrowid
        except DbError:
            raise
        except self._driver_errors() as exc:
            raise self._wrap(exc) from exc
        finally:
            if cur is not None:
                cur.close()

    def execute_count(self, sql, params=()):
        """Как execute, но возвращает число затронутых строк."""
        cur = None
        try:
            cur = self._cursor()
            cur.execute(sql, tuple(params))
            return cur.rowcount
        except DbError:
            raise
        except self._driver_errors() as exc:
            raise self._wrap(exc) from exc
        finally:
            if cur is not None:
                cur.close()

    # ---------- транзакции ----------
    def _begin(self):
        self._ensure().start_transaction()

    def _commit(self):
        self.conn.commit()

    def _rollback(self):
        try:
            self.conn.rollback()
        except Exception:  # noqa: BLE001
            pass

    @contextmanager
    def transaction(self):
        """Вложенные вызовы объединяются в одну внешнюю транзакцию."""
        outer = self._depth == 0
        if outer:
            try:
                self._begin()
            except DbError:
                raise
            except self._driver_errors() as exc:
                raise self._wrap(exc) from exc
        self._depth += 1
        try:
            yield self
        except BaseException:
            self._depth -= 1
            if outer:
                self._rollback()
            raise
        else:
            self._depth -= 1
            if outer:
                try:
                    self._commit()
                except self._driver_errors() as exc:
                    self._rollback()
                    raise self._wrap(exc) from exc

    def is_fk_violation(self, exc):
        return isinstance(exc, DbError) and exc.errno in (1451, 1452)
