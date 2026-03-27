"""配置管理：AppConfig dataclass + ConfigManager（读写 ~/.aica/config.json）"""
import json
import os
from dataclasses import asdict, dataclass, field


@dataclass
class AppConfig:
    api_key: str = "sk-qltwjyvaobhlwlbdewepmhvfdpmaueaxpfodcvppzvtsfozv"
    model: str = "Qwen/Qwen2.5-VL-72B-Instruct"
    api_base_url: str = "https://api.siliconflow.cn/v1/chat/completions"
    timeout_seconds: int = 30
    max_image_bytes: int = 4 * 1024 * 1024  # 4MB


_CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".aica")
_CONFIG_FILE = os.path.join(_CONFIG_DIR, "config.json")


class ConfigManager:
    def __init__(self, config_path: str = _CONFIG_FILE):
        self._path = config_path

    def load(self) -> AppConfig:
        if not os.path.exists(self._path):
            return AppConfig()
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # 只取 AppConfig 已知字段，忽略多余键
            known = {k: v for k, v in data.items() if k in AppConfig.__dataclass_fields__}
            return AppConfig(**known)
        except Exception:
            return AppConfig()

    def save(self, config: AppConfig) -> None:
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(asdict(config), f, ensure_ascii=False, indent=2)

    def get_api_key(self) -> str:
        return self.load().api_key

    def get_model(self) -> str:
        return self.load().model
