"""提示词优化器：基于反馈分析错误根因，自动优化提示词"""
import requests
from typing import Optional, List, Dict
from collections import Counter

from aica.feedback import FeedbackData, FeedbackCollector, FeedbackAnalyzer


class PromptOptimizer:
    """通过AI分析反馈并自动优化提示词"""
    
    # 触发自动优化的阈值：单个场景的反馈数 >= 5时触发
    FEEDBACK_THRESHOLD = 5
    
    def __init__(self, api_key: str, model: str, api_url: str, 
                 collector: FeedbackCollector, analyzer: FeedbackAnalyzer):
        """初始化优化器
        
        Args:
            api_key: API密钥
            model: 使用的模型
            api_url: API URL
            collector: 反馈收集器
            analyzer: 反馈分析器
        """
        self._api_key = api_key
        self._model = model
        self._api_url = api_url
        self._collector = collector
        self._analyzer = analyzer
    
    def analyze_feedback(self, feedback: FeedbackData, api_timeout: int = 30) -> bool:
        """分析单条反馈，生成错误根因分析
        
        Args:
            feedback: 反馈数据
            api_timeout: API超时时间
            
        Returns:
            是否分析成功
        """
        # 只有在用户进行了编辑且认为有误时才分析
        if not feedback.user_edited or feedback.feedback_status == "correct":
            return False
        
        try:
            # 构建分析提示
            analysis_prompt = self._build_analysis_prompt(feedback)
            
            # 调用API获取分析（包含图片）
            analysis_text = self._call_analysis_api(analysis_prompt, feedback, api_timeout)
            
            feedback.analysis = analysis_text
            feedback.problem_tags = []  # 不再标注问题类型
            return True
            
        except Exception as e:
            print(f"反馈分析失败: {e}")
            return False
    
    
    def apply_style_to_prompt(self, scenario: str, prompts_module=None) -> bool:
        """根据用户编辑规律自动改进提示词
        
        Args:
            scenario: 场景名称
            prompts_module: prompts模块，用于获取和更新提示词
            
        Returns:
            是否成功应用改进
        """
        # 获取该场景的所有反馈
        feedback_list = self._collector.load_feedback_by_scenario(scenario)
        
        # 统一统计可用于改进的反馈，而不只依赖用户是否修改了输出文本
        actionable_feedbacks = self._get_actionable_feedbacks(feedback_list)
        current_feedback_count = len(actionable_feedbacks)
        
        # 反馈数不足
        if current_feedback_count < self.FEEDBACK_THRESHOLD:
            return False
        
        try:
            # 1. 提取用户风格规律
            style_prompt = self._build_style_analysis_prompt(scenario, actionable_feedbacks)
            example_feedback = actionable_feedbacks[0] if actionable_feedbacks else None
            style_patterns = self._call_analysis_api(style_prompt, example_feedback)
            
            # 2. 根据规律改进提示词
            if prompts_module:
                current_template = prompts_module.get_prompt(scenario)
                
                # 获取当前提示词内容
                if current_template:
                    current_prompt_text = f"{current_template.system}\n\n{current_template.user}"
                else:
                    current_prompt_text = ""
                
                improvement_prompt = self._build_improvement_from_style(
                    scenario, current_prompt_text, style_patterns, actionable_feedbacks
                )
                improved_prompt = self._call_analysis_api(improvement_prompt)
                
                # 3. 创建新的提示词模板，更新改进反馈数
                from aica.prompts import PromptTemplate
                new_template = PromptTemplate(
                    system=improved_prompt[:len(improved_prompt)//2],  # 简单分割
                    user=improved_prompt[len(improved_prompt)//2:],
                    version=f"v{self._increment_version(current_template.version if current_template else 'v1.0')}",
                    last_improved_feedback_count=current_feedback_count  # 记录当前反馈数
                )
                
                # 4. 保存新版本
                prompts_module.update_scenario(
                    scenario,
                    new_template,
                    reason=f"基于 {current_feedback_count} 条有效反馈自动优化"
                )
                
                print(f"✅ 场景'{scenario}'的提示词已自动更新（第{current_feedback_count}条反馈时触发）")
                return True
            else:
                print(f"⚠️ prompts_module未提供，无法更新提示词")
                return False
                
        except Exception as e:
            print(f"自动优化提示词失败: {e}")
            return False
    
    def _get_actionable_feedbacks(self, feedback_list: List[FeedbackData]) -> List[FeedbackData]:
        """筛选可用于优化提示词的反馈。"""
        actionable_feedbacks: List[FeedbackData] = []

        for fb in feedback_list:
            has_meaningful_notes = bool((fb.notes or "").strip())
            has_correction = bool(fb.correction)
            is_negative_feedback = fb.feedback_status in ("incorrect", "partial")

            if fb.user_edited or is_negative_feedback or has_meaningful_notes or has_correction:
                actionable_feedbacks.append(fb)

        return actionable_feedbacks

    def _increment_version(self, version: str) -> str:
        """版本号递增，如 v1.0 -> v1.1
        
        Args:
            version: 当前版本号
            
        Returns:
            递增后的版本号
        """
        try:
            # 移除 'v' 前缀
            version = version.lstrip('v')
            parts = version.split('.')
            
            if len(parts) >= 2:
                # 递增次版本号
                parts[1] = str(int(parts[1]) + 1)
                return '.'.join(parts)
            else:
                return f"{parts[0]}.1"
        except:
            return "v1.0"
            return False
    
    def _build_style_analysis_prompt(self, scenario: str, feedbacks: List[FeedbackData]) -> str:
        """构建风格规律分析提示词
        
        Args:
            scenario: 场景名称
            feedbacks: 用户的编辑反馈列表
            
        Returns:
            分析提示词
        """
        # 构建反馈示例
        feedback_examples = []
        for i, fb in enumerate(feedbacks[:5], 1):  # 只用前5条示例
            feedback_examples.append(f"""
【示例 {i}】
原始输出: {fb.original_result}
---
用户修正: {fb.edited_result}
用户说明: {fb.notes or '（无补充说明）'}
""")
        
        return f"""请分析用户的修正反馈，总结出用户偏好的风格规律。

场景: {scenario}

{chr(10).join(feedback_examples)}

请从以下几个方面总结用户的风格偏好（只列举观察到的方面）：
1. 格式偏好（如长度、结构、排版）
2. 语气和表达风格（如专业度、口语化程度）
3. 内容组织方式（如顺序、层级、重点）
4. 其他特殊要求或偏好

请给出具体、可操作的总结，这些总结将被用来改进提示词。"""
    
    def _build_improvement_from_style(self, scenario: str, current_prompt: str, 
                                      style_patterns: str, feedbacks: List[FeedbackData]) -> str:
        """根据风格规律生成改进提示词
        
        Args:
            scenario: 场景名称
            current_prompt: 当前提示词
            style_patterns: AI总结的用户风格规律
            feedbacks: 用户反馈列表
            
        Returns:
            改进提示词的请求
        """
        # 构建几个修正案例
        examples = []
        for i, fb in enumerate(feedbacks[:3], 1):
            examples.append(f"""
案例{i}:
原始输出: {fb.original_result}
用户修正: {fb.edited_result}
""")
        
        return f"""基于用户的修正规律，请改进提示词。

场景: {scenario}

【当前提示词】
{current_prompt}

【用户风格偏好】
{style_patterns}

【用户修正案例】
{chr(10).join(examples)}

请生成改进后的提示词，使得AI生成的内容更符合用户的风格偏好。

要求：
1. 保留原有的核心功能和逻辑
2. 在提示词中融入用户的风格要求
3. 直接返回改进后的完整提示词，不需要额外说明
4. 提示词应该更加具体和可操作

改进后的提示词:"""
    
    def _build_analysis_prompt(self, feedback: FeedbackData) -> str:
        """构建分析提示"""
        # 如果有图片，在提示中引用
        image_ref = ""
        image_base64 = self._collector.get_feedback_image_base64(feedback)
        if image_base64:
            image_ref = """
【原始截图】 (已上传)

"""
        
        return f"""分析以下AI输出的错误原因。{image_ref}
场景: {feedback.scenario}
模型: {feedback.model}

AI输出:
{feedback.original_result}

正确答案:
{feedback.edited_result}

用户说明: {feedback.notes}

请分析:
1. AI出错的根本原因是什么?
2. 这个错误属于什么类型(OCR、理解、格式等)?
3. 如何在提示词中避免这类错误?

请以简洁的方式回答。"""
        """构建改进建议提示"""
        # 收集所有相关的错误案例
        examples = "\n\n".join([
            f"案例{i+1}:\nAI输出: {f.original_result}\n正确答案: {f.edited_result}\n分析: {f.analysis}"
            for i, f in enumerate(feedbacks[:5])
        ])
        
        return f"""基于以下多个相同类型的错误，请生成提示词改进建议。

场景: {scenario}
问题类型: {problem_tag}
错误案例数: {len(feedbacks)}

典型错误案例:
{examples}

请生成:
1. 问题的共同特征是什么?
2. 建议在提示词中如何强调和纠正这个问题?
3. 具体改进的提示词内容(以"改进后的提示词:"开头)

要求: 改进建议必须具体可行，可以直接用于更新现有提示词。"""
    
    def _call_analysis_api(self, prompt: str, feedback: Optional[FeedbackData] = None, 
                          timeout: int = 30) -> str:
        """调用API进行分析，支持包含图片
        
        Args:
            prompt: 分析提示
            feedback: 反馈数据（用于获取图片）
            timeout: 超时时间
            
        Returns:
            API返回的分析结果
        """
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        
        # 构建消息内容
        content = [{"type": "text", "text": prompt}]
        
        # 如果有图片，添加到消息中
        image_base64 = self._collector.get_feedback_image_base64(feedback) if feedback else ""
        if image_base64:
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{image_base64}"}
            })
        
        payload = {
            "model": self._model,
            "messages": [
                {
                    "role": "user",
                    "content": content
                }
            ],
            "temperature": 0.5,
        }
        
        resp = requests.post(
            self._api_url,
            json=payload,
            headers=headers,
            timeout=timeout,
        )
        
        if resp.status_code != 200:
            raise requests.RequestException(f"HTTP {resp.status_code}")
        
        data = resp.json()
        return data["choices"][0]["message"]["content"]
    
    def check_feedback_threshold(self, scenario: str, prompts_manager=None) -> bool:
        """检查某场景是否应该触发改进
        
        基于场景隔离和增量触发：
        - 首次：反馈数 >= 5 时触发
        - 后续：反馈数 >= (上次改进时反馈数 + 5) 时触发
        
        Args:
            scenario: 场景名称
            prompts_manager: prompts模块管理器（用于获取上次改进时的反馈数）
            
        Returns:
            是否应该触发改进
        """
        feedback_list = self._collector.load_feedback_by_scenario(scenario)
        
        actionable_feedbacks = self._get_actionable_feedbacks(feedback_list)
        current_count = len(actionable_feedbacks)
        print(f"[检查改进] 场景'{scenario}': 当前有效反馈数={current_count} (总反馈={len(feedback_list)})")
        
        # 如果没有提供prompts_manager，使用简单的阈值判断
        if prompts_manager is None:
            print(f"[检查改进] prompts_manager未提供，使用简单阈值判断")
            result = current_count >= self.FEEDBACK_THRESHOLD
            print(f"[检查改进] 简单判断结果: {result} (阈值={self.FEEDBACK_THRESHOLD})")
            return result
        
        # 获取上次改进时的反馈数
        try:
            prompt_template = prompts_manager.get_prompt(scenario)
            if prompt_template is None:
                print(f"[检查改进] 场景'{scenario}'的提示词不存在")
                return False
            
            last_improved_count = prompt_template.last_improved_feedback_count
            print(f"[检查改进] 上次改进时反馈数={last_improved_count}")
            
            # 首次改进（上次改进数为0）且达到初始阈值
            if last_improved_count == 0 and current_count >= self.FEEDBACK_THRESHOLD:
                print(f"[检查改进] ✅ 触发首次改进 (当前={current_count} >= 初始阈值={self.FEEDBACK_THRESHOLD})")
                return True
            
            # 后续改进：当前反馈数 >= 上次改进数 + 5
            if last_improved_count > 0 and current_count >= last_improved_count + self.FEEDBACK_THRESHOLD:
                print(f"[检查改进] ✅ 触发增量改进 (当前={current_count} >= {last_improved_count}+{self.FEEDBACK_THRESHOLD}={last_improved_count + self.FEEDBACK_THRESHOLD})")
                return True
            
            print(f"[检查改进] ❌ 不触发 (当前={current_count}, 下次触发条件={last_improved_count + self.FEEDBACK_THRESHOLD if last_improved_count > 0 else self.FEEDBACK_THRESHOLD})")
            return False
            
        except Exception as e:
            print(f"[检查改进] ❌ 异常: {e}")
            # 失败时使用简单判断
            result = current_count >= self.FEEDBACK_THRESHOLD
            print(f"[检查改进] 降级为简单判断: {result}")
            return result
