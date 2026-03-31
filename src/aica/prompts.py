"""提示词管理：支持多场景提示词配置和管理"""
import json
import os
from dataclasses import asdict, dataclass, field
from typing import Dict, Optional


@dataclass
class PromptTemplate:
    """单个提示词模板"""
    system: str  # 系统提示
    user: str    # 用户提示
    version: str = "v1.0"  # 版本号
    last_improved_feedback_count: int = 0  # 上次改进时的反馈数，用于增量优化


@dataclass
class PromptsConfig:
    """提示词配置"""
    current_scenario: str = "工单提取"  # 当前使用的场景
    scenarios: Dict[str, PromptTemplate] = field(default_factory=dict)

    def __post_init__(self):
        pass

class PromptManager:
    """提示词管理器"""

    def __init__(self, config_path: Optional[str] = None):
        """初始化提示词管理器
        
        Args:
            config_path: 提示词配置文件路径，默认为 ~/.aica/prompts.json
        """
        if config_path is None:
            config_dir = os.path.join(os.path.expanduser("~"), ".aica")
            config_path = os.path.join(config_dir, "prompts.json")
        self._path = config_path
        self._config = self._load_config()

    def _load_config(self) -> PromptsConfig:
        """从文件加载配置，如果不存在则使用默认配置"""
        if not os.path.exists(self._path):
            return PromptsConfig()
        
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # 重构 PromptsConfig
            scenarios = {}
            for name, template_data in data.get("scenarios", {}).items():
                scenarios[name] = PromptTemplate(
                    system=template_data.get("system", ""),
                    user=template_data.get("user", ""),
                    version=template_data.get("version", "v1.0"),
                    last_improved_feedback_count=template_data.get("last_improved_feedback_count", 0),
                )
            
            return PromptsConfig(
                current_scenario=data.get("current_scenario", "工单提取"),
                scenarios=scenarios if scenarios else PromptsConfig().scenarios
            )
        except Exception:
            return PromptsConfig()

    def save(self) -> None:
        """将当前配置保存到文件"""
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        
        # 转换为可序列化的格式
        data = {
            "current_scenario": self._config.current_scenario,
            "scenarios": {
                name: asdict(template)
                for name, template in self._config.scenarios.items()
            }
        }
        
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def get_current_prompt(self) -> PromptTemplate:
        """获取当前场景的提示词"""
        scenario = self._config.current_scenario
        if scenario not in self._config.scenarios:
            # 如果当前场景不存在，返回第一个可用的或默认的
            if self._config.scenarios:
                return next(iter(self._config.scenarios.values()))
            return PromptTemplate(system="", user="")
        return self._config.scenarios[scenario]

    def get_prompt(self, scenario: str) -> Optional[PromptTemplate]:
        """获取指定场景的提示词"""
        return self._config.scenarios.get(scenario)

    def set_current_scenario(self, scenario: str) -> bool:
        """设置当前场景
        
        Args:
            scenario: 场景名称
            
        Returns:
            True 如果设置成功，False 如果场景不存在
        """
        if scenario not in self._config.scenarios:
            return False
        self._config.current_scenario = scenario
        self.save()
        return True

    def add_scenario(self, name: str, template: PromptTemplate) -> None:
        """添加新的场景提示词"""
        self._config.scenarios[name] = template
        self.save()

    def update_scenario(self, name: str, template: PromptTemplate, reason: str = "") -> bool:
        """更新场景提示词
        
        Args:
            name: 场景名称
            template: 新的提示词模板
            reason: 更新原因，会写入历史版本
            
        Returns:
            True 如果更新成功，False 如果场景不存在
        """
        if name not in self._config.scenarios:
            return False

        # 更新前先归档旧版本，避免历史版本被覆盖
        self.save_version_history(name, reason=reason or "更新前自动归档")

        self._config.scenarios[name] = template
        self.save()
        return True

    def delete_scenario(self, name: str) -> bool:
        """删除场景提示词
        
        Args:
            name: 场景名称
            
        Returns:
            True 如果删除成功，False 如果场景不存在或是当前场景
        """
        if name not in self._config.scenarios:
            return False
        
        # 不允许删除当前场景
        if name == self._config.current_scenario:
            return False
        
        del self._config.scenarios[name]
        self.save()
        return True

    def list_scenarios(self) -> Dict[str, PromptTemplate]:
        """列出所有可用的场景"""
        return self._config.scenarios.copy()

    def get_current_scenario_name(self) -> str:
        """获取当前场景的名称"""
        return self._config.current_scenario

    def is_scenario_exists(self, name: str) -> bool:
        """检查场景是否存在"""
        return name in self._config.scenarios
    
    def increment_version(self, scenario: str) -> Optional[str]:
        """提升场景的版本号
        
        Args:
            scenario: 场景名称
            
        Returns:
            新的版本号，如果失败返回None
        """
        if scenario not in self._config.scenarios:
            return None
        
        template = self._config.scenarios[scenario]
        
        # 解析版本号（如 v1.0 -> v1.1）
        try:
            version_str = template.version.lstrip('v')
            parts = version_str.split('.')
            
            # 提升小版本号
            if len(parts) >= 2:
                parts[-1] = str(int(parts[-1]) + 1)
            else:
                parts.append('1')
            
            new_version = 'v' + '.'.join(parts)
            template.version = new_version
            self.save()
            return new_version
        except Exception as e:
            print(f"版本号提升失败: {e}")
            return None
    
    def save_version_history(self, scenario: str, reason: str = "") -> bool:
        """保存当前版本到历史记录
        
        Args:
            scenario: 场景名称
            reason: 保存原因（如"基于反馈优化"）
            
        Returns:
            是否保存成功
        """
        if scenario not in self._config.scenarios:
            return False
        
        try:
            import json
            from datetime import datetime
            
            history_dir = os.path.join(os.path.dirname(self._path), "prompt_history")
            os.makedirs(history_dir, exist_ok=True)
            
            template = self._config.scenarios[scenario]
            history_file = os.path.join(
                history_dir, 
                f"{scenario}_{template.version}.json"
            )
            
            history_data = {
                "scenario": scenario,
                "version": template.version,
                "timestamp": datetime.now().isoformat(),
                "reason": reason,
                "system": template.system,
                "user": template.user,
                "last_improved_feedback_count": template.last_improved_feedback_count,
            }
            
            with open(history_file, 'w', encoding='utf-8') as f:
                json.dump(history_data, f, ensure_ascii=False, indent=2)
            
            return True
        except Exception as e:
            print(f"保存版本历史失败: {e}")
            return False
    
    def get_version_history(self, scenario: str) -> list:
        """获取场景的版本历史
        
        Args:
            scenario: 场景名称
            
        Returns:
            版本历史列表
        """
        try:
            import json
            history_dir = os.path.join(os.path.dirname(self._path), "prompt_history")
            
            if not os.path.exists(history_dir):
                return []
            
            history_files = [
                f for f in os.listdir(history_dir)
                if f.startswith(scenario + "_")
            ]
            
            histories = []
            for filename in sorted(history_files, reverse=True):
                with open(os.path.join(history_dir, filename), 'r', encoding='utf-8') as f:
                    histories.append(json.load(f))
            
            return histories
        except Exception as e:
            print(f"读取版本历史失败: {e}")
            return []
