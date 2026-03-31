"""反馈系统：收集、存储、分析用户反馈，优化提示词"""
import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Dict, List, Optional
from collections import Counter
import uuid


@dataclass
class FeedbackData:
    """单条反馈数据"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    scenario: str = ""  # 场景名称，如 "工单提取"
    model: str = ""  # 使用的模型，如 "gpt-4v"
    prompt_version: str = "v1.0"  # 提示词版本
    
    # 原始AI输出
    ai_output: Dict = field(default_factory=dict)
    
    # 用户编辑（如果有）
    user_edited: bool = False  # 是否进行了二次编辑
    original_result: str = ""  # 编辑前的结果
    edited_result: str = ""  # 编辑后的结果
    
    # 用户反馈
    feedback_status: str = "correct"  # correct / partial / incorrect
    problem_tags: List[str] = field(default_factory=list)  # ["OCR错误", "逻辑错误", "格式问题"]
    correction: Dict = field(default_factory=dict)  # 用户提供的正确答案
    notes: str = ""  # 用户的补充说明
    
    # AI分析结果
    analysis: str = ""  # AI生成的错误根因分析
    improvement_suggestion: str = ""  # AI生成的改进建议
    
    def to_dict(self) -> Dict:
        """转为可序列化的字典"""
        return asdict(self)


@dataclass
class FeedbackStats:
    """反馈统计数据"""
    total_feedback: int = 0  # 总反馈数
    correct_count: int = 0  # 正确的数量
    partial_count: int = 0  # 部分错误数
    incorrect_count: int = 0  # 完全错误数
    problem_frequency: Dict[str, int] = field(default_factory=dict)  # 问题出现频率
    most_common_problems: List[str] = field(default_factory=list)  # 最常见的问题
    accuracy_rate: float = 0.0  # 准确率


class FeedbackCollector:
    """反馈收集器：存储和读取反馈"""
    
    def __init__(self, feedback_dir: Optional[str] = None):
        """初始化反馈收集器
        
        Args:
            feedback_dir: 反馈存储目录，默认为 ~/.aica/feedback
        """
        if feedback_dir is None:
            aica_dir = os.path.join(os.path.expanduser("~"), ".aica")
            feedback_dir = os.path.join(aica_dir, "feedback")
        
        self._dir = feedback_dir
        os.makedirs(self._dir, exist_ok=True)
        self._feedback_file = os.path.join(self._dir, "feedback.jsonl")
    
    def save_feedback(self, feedback: FeedbackData) -> str:
        """保存反馈到文件
        
        Args:
            feedback: 反馈数据
            
        Returns:
            反馈ID
        """
        # 追加到 jsonl 文件
        with open(self._feedback_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(feedback.to_dict(), ensure_ascii=False) + "\n")
        
        return feedback.id
    
    def load_all_feedback(self) -> List[FeedbackData]:
        """加载所有反馈"""
        if not os.path.exists(self._feedback_file):
            return []
        
        feedback_list = []
        try:
            with open(self._feedback_file, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        data = json.loads(line)
                        feedback_list.append(FeedbackData(**data))
        except Exception as e:
            print(f"加载反馈文件失败: {e}")
        
        return feedback_list
    
    def load_feedback_by_scenario(self, scenario: str) -> List[FeedbackData]:
        """加载特定场景的反馈"""
        all_feedback = self.load_all_feedback()
        return [f for f in all_feedback if f.scenario == scenario]
    
    def load_feedback_by_status(self, status: str) -> List[FeedbackData]:
        """加载特定状态的反馈"""
        all_feedback = self.load_all_feedback()
        return [f for f in all_feedback if f.feedback_status == status]


class FeedbackAnalyzer:
    """反馈分析器：分析反馈数据，生成改进建议"""
    
    def __init__(self, collector: FeedbackCollector):
        """初始化分析器
        
        Args:
            collector: 反馈收集器实例
        """
        self._collector = collector
    
    def analyze_scenario(self, scenario: str) -> FeedbackStats:
        """分析特定场景的反馈统计
        
        Args:
            scenario: 场景名称
            
        Returns:
            统计数据
        """
        feedback_list = self._collector.load_feedback_by_scenario(scenario)
        
        if not feedback_list:
            return FeedbackStats()
        
        stats = FeedbackStats(total_feedback=len(feedback_list))
        
        # 统计反馈状态
        for fb in feedback_list:
            if fb.feedback_status == "correct":
                stats.correct_count += 1
            elif fb.feedback_status == "partial":
                stats.partial_count += 1
            elif fb.feedback_status == "incorrect":
                stats.incorrect_count += 1
        
        # 统计问题标签频率
        problem_counter = Counter()
        for fb in feedback_list:
            for tag in fb.problem_tags:
                problem_counter[tag] += 1
        
        stats.problem_frequency = dict(problem_counter)
        stats.most_common_problems = [tag for tag, _ in problem_counter.most_common(3)]
        
        # 计算准确率
        if stats.total_feedback > 0:
            stats.accuracy_rate = stats.correct_count / stats.total_feedback
        
        return stats
    
    def generate_improvement_suggestion(self, scenario: str) -> Optional[str]:
        """根据反馈生成改进建议
        
        Args:
            scenario: 场景名称
            
        Returns:
            改进建议文本，如果没有足够反馈则返回None
        """
        stats = self.analyze_scenario(scenario)
        
        # 如果反馈少于5条，建议数据不足
        if stats.total_feedback < 5:
            return None
        
        # 准确率低于80%时生成建议
        if stats.accuracy_rate < 0.8:
            suggestion = f"📊 基于 {stats.total_feedback} 条反馈分析：\n"
            suggestion += f"当前准确率 {stats.accuracy_rate*100:.1f}%，"
            
            if stats.most_common_problems:
                suggestion += f"最常见问题是 {', '.join(stats.most_common_problems)}。\n"
                suggestion += "建议优化提示词以强化对这些问题的处理。"
            
            return suggestion
        
        return None
    
    def get_correction_examples(self, scenario: str, problem_tag: str, limit: int = 3) -> List[Dict]:
        """获取特定问题的修正案例
        
        Args:
            scenario: 场景名称
            problem_tag: 问题标签
            limit: 返回的案例数量
            
        Returns:
            修正案例列表
        """
        feedback_list = self._collector.load_feedback_by_scenario(scenario)
        
        # 筛选包含特定问题标签且有修正的反馈
        examples = []
        for fb in feedback_list:
            if problem_tag in fb.problem_tags and fb.correction:
                examples.append({
                    "ai_output": fb.ai_output,
                    "correction": fb.correction,
                    "notes": fb.notes,
                    "timestamp": fb.timestamp
                })
        
        return examples[:limit]
