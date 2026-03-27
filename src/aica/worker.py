"""AIWorker：异步 AI 调用线程"""
import base64

import requests
from PyQt6.QtCore import QBuffer, QByteArray, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap

from .image_utils import compress_if_needed
from .models import StructuredResult
from .parser import ResultParser

SYSTEM_PROMPT = "你是一位资深运维集成专家，擅长从截图中提取工单信息。"

USER_PROMPT = """请分析截图中的文字和 UI 界面，提取以下 5 个字段，严格按照 JSON 格式返回：

{
  "task_desc": "任务描述（100字以内）",
  "platform": "协作平台（微信/钉钉/飞书/其他）",
  "group_name": "协作群聊名称",
  "ticket_type": "工单类型（业务/技术/排查/培训 之一）",
  "environment": "客户环境（未知/生产/测试 之一）"
}

只返回 JSON，不要有其他文字。"""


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
        """执行 API 调用：QPixmap → bytes → 压缩 → Base64 → API → 解析。"""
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

    def _call_api(self, b64_image: str) -> str:
        """调用 SiliconFlow API，返回原始响应文本。"""
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": USER_PROMPT},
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

