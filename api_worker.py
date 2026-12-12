# -*- coding: utf-8 -*-
"""Запрос к внешнему API в отдельном потоке — интерфейс не «замирает»."""
from PyQt6.QtCore import QThread, pyqtSignal

from api_client import ApiError, fetch_species_info


class ApiWorker(QThread):
    done = pyqtSignal(int, object)      # (метка запроса, результат)
    failed = pyqtSignal(int, str)       # (метка запроса, причина)

    def __init__(self, token, template, name, api_key="", parent=None):
        super().__init__(parent)
        self.token = token
        self.template = template
        self.name = name
        self.api_key = api_key

    def run(self):
        try:
            result = fetch_species_info(self.template, self.name, self.api_key)
        except ApiError as exc:
            self.failed.emit(self.token, str(exc))
        except Exception as exc:  # noqa: BLE001 — поток не должен падать
            self.failed.emit(self.token, f"Ошибка обращения к API: {exc}")
        else:
            self.done.emit(self.token, result)
