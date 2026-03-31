"""AIWorker：异步 AI 调用线程"""
import base64

import requests
from PyQt6.QtCore import QBuffer, QByteArray, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap

from .image_utils import compress_if_needed
from .models import StructuredResult
from .parser import ResultParser
from .prompts import PromptManager
from .result_dialog import ResultDialog
from .feedback_panel import FeedbackPanel
from .feedback import FeedbackCollector


class AIWorker(QThread):
    finished = pyqtSignal(object)   # StructuredResult
    error = pyqtSignal(str)
    parse_error = pyqtSignal(str)   # 原始文本
    show_result = pyqtSignal(object, str, str)  # result, scenario, model

    def __init__(self, image: QPixmap, api_key: str, model: str,
                 api_url: str, timeout: int = 30, 
                 prompt_manager: PromptManager = None,
                 scenario: str = "工单提取",
                 parent=None):
        super().__init__(parent)
        self._image = image
        self._image_base64 = self._pixmap_to_base64(image)  # 保存截图的Base64
        self._api_key = api_key
        self._model = model
        self._api_url = api_url
        self._timeout = timeout
        self._prompt_manager = prompt_manager or PromptManager()
        self._scenario = scenario
        self._collector = FeedbackCollector()

    def run(self) -> None:
        """执行 API 调用：QPixmap → bytes → 压缩 → Base64 → API → 解析 → 打开结果窗口。"""
        try:
            # 1. QPixmap → bytes
            img_bytes = self._pixmap_to_bytes(self._image)
            
            # 2. 压缩检查
            img_bytes = compress_if_needed(img_bytes)
            
            # 3. Base64 编码
            b64_str = base64.b64encode(img_bytes).decode("utf-8")
            
            # 4. 调用 API
            raw_text = self._call_api(b64_str)
            
            # 5. 解析响应
            try:
                result = ResultParser.parse(raw_text)
                # 6. 发送 show_result 信号，让 main window 打开结果对话框
                self.show_result.emit(result, self._scenario, self._model)
                self.finished.emit(result)
            except (ValueError, KeyError, TypeError):
                # JSON 解析失败，发射原始文本
                self.parse_error.emit(raw_text)
            
        except requests.Timeout:
            self.error.emit("请求超时，请检查网络后重试")
        except requests.RequestException as e:
            self.error.emit(f"网络错误: {e}")
        except Exception as e:
            self.error.emit(f"未知错误: {e}")

    def _pixmap_to_bytes(self, pixmap: QPixmap) -> bytes:
        """将 QPixmap 转为 PNG 格式的字节流。"""
        byte_array = QByteArray()
        buf = QBuffer(byte_array)
        buf.open(QBuffer.OpenModeFlag.WriteOnly)
        pixmap.save(buf, "PNG")
        buf.close()
        return bytes(byte_array)
    
    def _pixmap_to_base64(self, pixmap: QPixmap) -> str:
        """将 QPixmap 转为 Base64 编码的字符串。"""
        img_bytes = self._pixmap_to_bytes(pixmap)
        return base64.b64encode(img_bytes).decode("utf-8")

    def _call_api(self, b64_image: str) -> str:
        """调用 SiliconFlow API，返回原始响应文本。"""
        # 获取当前场景的提示词
        prompt = self._prompt_manager.get_current_prompt()
        
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": prompt.system},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt.user},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{b64_image}"},
                        },
                    ],
                },
            ],
            "temperature": 0.3,
        }
        
        resp = requests.post(
            self._api_url,
            json=payload,
            headers=headers,
            timeout=self._timeout,
        )
        
        if resp.status_code != 200:
            raise requests.RequestException(f"HTTP {resp.status_code}")
        
        data = resp.json()
        return data["choices"][0]["message"]["content"]

