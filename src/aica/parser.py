"""ResultParser：解析 AI 返回文本，提取 5 个结构化字段"""
from __future__ import annotations

import json
import re

from .models import StructuredResult

TICKET_TYPES = {"业务", "技术", "排查", "培训"}
ENVIRONMENTS = {"未知", "生产", "测试"}

DEFAULT_TICKET_TYPE = "技术"
DEFAULT_ENVIRONMENT = "未知"
MAX_TASK_DESC_LEN = 100


class ResultParser:
    @staticmethod
    def parse(text: str) -> str:
        """
        解析 AI 返回文本，支持：
        - 标准 JSON
        - markdown 代码块包裹的 JSON（```json ... ```）
        - 解析失败时返回带原始文本的降级结果
        """
        raw = text.strip()

        # 去除 markdown 代码块
        md_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw)
        if md_match:
            raw = md_match.group(1).strip()

        try:
            data = json.loads(raw)
            return str(data)
        except json.JSONDecodeError:
            # 降级：将原始文本作为任务描述
            return raw
