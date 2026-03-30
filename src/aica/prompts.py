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


@dataclass
class PromptsConfig:
    """提示词配置"""
    current_scenario: str = "工单提取"  # 当前使用的场景
    scenarios: Dict[str, PromptTemplate] = field(default_factory=dict)

    def __post_init__(self):
        """初始化默认场景"""
        if not self.scenarios:
            self.scenarios = {
                "工单提取": PromptTemplate(
                    system="你是一位资深运维集成专家，擅长从截图中提取工单信息。",
                    user="""请分析截图中的文字和 UI 界面，提取以下 5 个字段，严格按照 JSON 格式返回：

{
  "task_desc": "任务描述（100字以内）",
  "platform": "协作平台（微信/钉钉/飞书/其他）",
  "group_name": "协作群聊名称",
  "ticket_type": "工单类型（业务/技术/排查/培训 之一）",
  "environment": "客户环境（未知/生产/测试 之一）"
}

只返回 JSON，不要有其他文字。"""
                ),
                "代码审查": PromptTemplate(
                    system="你是一位资深代码审查专家，擅长从截图中识别代码问题。",
                    user="""请分析截图中的代码，提取以下信息，严格按照 JSON 格式返回：

{
  "language": "编程语言",
  "issues": ["问题1", "问题2", "问题3"],
  "suggestions": ["建议1", "建议2"],
  "risk_level": "低/中/高"
}

只返回 JSON，不要有其他文字。"""
                ),
                "数据提取": PromptTemplate(
                    system="你是一位数据提取专家，擅长从图片中识别和提取结构化数据。",
                    user="""请分析截图中的内容，提取所有表格、列表等结构化数据，返回 JSON 格式：

{
  "content_type": "表格/列表/表单",
  "data": [提取的数据],
  "completeness": "完整/部分/缺失"
}

只返回 JSON，不要有其他文字。"""
                ),
                "界面审计": PromptTemplate(
                    system="你是一位 UI/UX 审计专家，擅长评估界面设计质量。",
                    user="""请分析截图中的用户界面，评估以下方面，返回 JSON 格式：

{
  "overall_rating": 1-5,
  "design_quality": "评价",
  "usability_issues": ["问题1", "问题2"],
  "improvements": ["改进建议1", "改进建议2"]
}

只返回 JSON，不要有其他文字。"""
                ),
            }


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
                    user=template_data.get("user", "")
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

    def update_scenario(self, name: str, template: PromptTemplate) -> bool:
        """更新场景提示词
        
        Args:
            name: 场景名称
            template: 新的提示词模板
            
        Returns:
            True 如果更新成功，False 如果场景不存在
        """
        if name not in self._config.scenarios:
            return False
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
