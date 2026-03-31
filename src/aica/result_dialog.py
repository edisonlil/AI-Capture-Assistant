"""结果展示对话框：简洁的文本框编辑，支持保存和反馈操作"""
from typing import Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QTextEdit,
    QPushButton
)

from aica.feedback import FeedbackData, FeedbackCollector


class ResultDialog(QDialog):
    """结果展示和编辑对话框"""
    
    def __init__(self, result, scenario: str, model: str,
                 feedback_callback: Optional[Callable] = None,
                 save_callback: Optional[Callable] = None,
                 parent=None):
        """初始化结果对话框
        
        Args:
            result: 识别结果（可以是任意类型：字符串、对象、字典等）
            scenario: 场景名称
            model: 使用的模型
            feedback_callback: 反馈回调函数，签名: (result_str, feedback_data)
            save_callback: 保存回调函数，签名: (result_str)
            parent: 父窗口
        """
        super().__init__(parent)
        self._original_result = result
        self._original_result_str = str(result)
        self._scenario = scenario
        self._model = model
        self._feedback_callback = feedback_callback
        self._save_callback = save_callback
        self._collector = FeedbackCollector()
        
        self._setup_ui()
        self._apply_style()
        self.setWindowTitle(f"识别结果 - {scenario}")
        self.setMinimumWidth(600)
        self.setMinimumHeight(400)
    
    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        
        # 标题
        title = QLabel(f"识别结果 - {self._scenario}")
        title_font = title.font()
        title_font.setPointSize(12)
        title_font.setBold(True)
        title.setFont(title_font)
        layout.addWidget(title)
        
        # 结果文本框
        self._result_edit = QTextEdit()
        self._result_edit.setPlainText(self._original_result_str)
        self._result_edit.setFont(self._result_edit.font())
        layout.addWidget(self._result_edit)
        
        # 提示信息
        hint = QLabel("💡 编辑结果后点击\"不保存\"可反馈修正内容，系统将对比修改前后进行智能分析")
        hint.setStyleSheet("color: #666666; font-size: 11px;")
        layout.addWidget(hint)
        
        # 按钮区域
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        btn_save = QPushButton("保存")
        btn_save.setMinimumWidth(100)
        btn_save.clicked.connect(self._on_save)
        button_layout.addWidget(btn_save)
        
        btn_feedback = QPushButton("不保存")
        btn_feedback.setMinimumWidth(100)
        btn_feedback.clicked.connect(self._on_not_save)
        button_layout.addWidget(btn_feedback)
        
        layout.addLayout(button_layout)
    
    def _apply_style(self):
        """应用样式"""
        self.setStyleSheet("""
            QDialog {
                background-color: #f5f5f5;
            }
            QLabel {
                color: #333333;
            }
            QTextEdit {
                background-color: #ffffff;
                color: #333333;
                border: 1px solid #cccccc;
                border-radius: 4px;
                padding: 8px;
                font-family: 'Courier New', monospace;
                font-size: 11px;
            }
            QTextEdit:focus {
                border: 2px solid #3c5aa6;
            }
            QPushButton {
                background-color: #3c5aa6;
                color: #ffffff;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #2d4a7f;
            }
            QPushButton:pressed {
                background-color: #1e3555;
            }
        """)
    
    def _on_save(self):
        """保存按钮点击"""
        edited_result = self._result_edit.toPlainText()
        
        if self._save_callback:
            self._save_callback(edited_result)
        
        self.accept()
    
    def _on_not_save(self):
        """不保存按钮点击 - 打开反馈面板"""
        edited_result = self._result_edit.toPlainText()
        
        # 创建反馈数据（初始状态）
        feedback_data = FeedbackData(
            scenario=self._scenario,
            model=self._model,
            ai_output={"raw": self._original_result_str},
            user_edited=(edited_result != self._original_result_str),
            original_result=self._original_result_str,
            edited_result=edited_result,
            feedback_status="incorrect"
        )
        
        # 调用反馈回调
        if self._feedback_callback:
            self._feedback_callback(edited_result, feedback_data)
        
        self.reject()
