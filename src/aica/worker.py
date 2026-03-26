"""AIWorker：异步 AI 调用线程（骨架，Task 7 完整实现）"""
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QPixmap

from .image_utils import compress_if_needed  # noqa: F401 — re-export
from .models import StructuredResult


class AIWorker(QThread):
    finished = pyqtSignal(object)   # StructuredResult
    error = pyqtSignal(str)
    parse_error = pyqtSignal(str)   # 原始文本

    def __init__(self, image: QPixmap, api_key: str, model: str,
                 api_url: str, timeout: int = 30, parent=None):
        super().__init__(parent)
        self._image = image
        self._api_key = api_key
        self._model = model
        self._api_url = api_url
        self._timeout = timeout

    def run(self) -> None:
        # Task 7 中完整实现
        pass
