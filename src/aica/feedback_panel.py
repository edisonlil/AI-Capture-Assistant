"""反馈面板：收集用户反馈，显示改进建议"""
from typing import Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QTextEdit,
    QPushButton, QCheckBox, QFormLayout, QWidget, QGroupBox, QScrollArea
)

from aica.feedback import FeedbackData, FeedbackCollector, FeedbackAnalyzer


class FeedbackPanel(QDialog):
    """反馈面板：收集用户对识别结果的反馈"""
    
    # 问题标签选项
    PROBLEM_TAGS = ["OCR识别错误", "逻辑错误", "格式问题", "其他"]
    
    def __init__(self, result_str: str, feedback_data: FeedbackData,
                 scenario: str, model: str,
                 save_callback: Optional[Callable] = None,
                 parent=None):
        """初始化反馈面板
        
        Args:
            result_str: 识别结果字符串
            feedback_data: 反馈数据（初始状态）
            scenario: 场景名称
            model: 使用的模型
            save_callback: 保存反馈回调，签名: (feedback_data)
            parent: 父窗口
        """
        super().__init__(parent)
        self._result_str = result_str
        self._feedback_data = feedback_data
        self._scenario = scenario
        self._model = model
        self._save_callback = save_callback
        self._collector = FeedbackCollector()
        self._analyzer = FeedbackAnalyzer(self._collector)
        
        self._setup_ui()
        self._apply_style()
        self._load_suggestions()
        
        self.setWindowTitle("反馈 - 帮助我们改进")
        self.setMinimumWidth(700)
        self.setMinimumHeight(700)
    
    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        
        # 标题
        title = QLabel("反馈 - 帮助我们改进识别准确率")
        title_font = title.font()
        title_font.setPointSize(12)
        title_font.setBold(True)
        title.setFont(title_font)
        layout.addWidget(title)
        
        # 使用滚动区域以容纳所有内容
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setSpacing(12)
        
        # ==================== AI识别的结果 ====================
        ai_group = QGroupBox("AI识别的结果")
        ai_layout = QVBoxLayout(ai_group)
        
        ai_display = QTextEdit()
        ai_display.setPlainText(self._result_str)
        ai_display.setReadOnly(True)
        ai_display.setMaximumHeight(100)
        ai_layout.addWidget(ai_display)
        
        scroll_layout.addWidget(ai_group)
        
        # ==================== 问题所在 ====================
        problem_group = QGroupBox("问题所在 (可多选)")
        problem_layout = QVBoxLayout(problem_group)
        
        self._problem_checks = {}
        for tag in self.PROBLEM_TAGS:
            check = QCheckBox(tag)
            check.setChecked(tag in self._feedback_data.problem_tags)
            self._problem_checks[tag] = check
            problem_layout.addWidget(check)
        
        scroll_layout.addWidget(problem_group)
        
        # ==================== 正确答案应该是 ====================
        correction_group = QGroupBox("正确答案应该是")
        correction_layout = QVBoxLayout(correction_group)
        
        self._correction_edit = QTextEdit()
        if self._feedback_data.correction:
            self._correction_edit.setPlainText(
                self._feedback_data.correction.get("raw", "")
            )
        else:
            self._correction_edit.setPlainText(self._result_str)
        correction_layout.addWidget(self._correction_edit)
        
        scroll_layout.addWidget(correction_group)
        
        # ==================== 补充说明 ====================
        notes_group = QGroupBox("补充说明 (可选)")
        notes_layout = QVBoxLayout(notes_group)
        
        self._notes_edit = QTextEdit()
        self._notes_edit.setPlainText(self._feedback_data.notes)
        self._notes_edit.setMaximumHeight(80)
        notes_layout.addWidget(self._notes_edit)
        
        scroll_layout.addWidget(notes_group)
        
        # ==================== 分析建议 ====================
        self._suggestion_label = QLabel()
        self._suggestion_label.setWordWrap(True)
        self._suggestion_label.setStyleSheet("color: #666666; font-size: 11px;")
        scroll_layout.addWidget(self._suggestion_label)
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)
        
        # ==================== 按钮 ====================
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        btn_save = QPushButton("保存反馈")
        btn_save.setMinimumWidth(100)
        btn_save.clicked.connect(self._on_save_feedback)
        button_layout.addWidget(btn_save)
        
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
            QGroupBox {
                border: 1px solid #cccccc;
                border-radius: 4px;
                margin-top: 8px;
                padding-top: 8px;
                color: #333333;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 8px;
                padding: 0 3px 0 3px;
            }
            QLineEdit, QTextEdit {
                background-color: #ffffff;
                color: #333333;
                border: 1px solid #cccccc;
                border-radius: 4px;
                padding: 4px;
                font-size: 12px;
            }
            QLineEdit:focus, QTextEdit:focus {
                border: 2px solid #3c5aa6;
            }
            QCheckBox {
                color: #333333;
                spacing: 5px;
            }
            QPushButton {
                background-color: #3c5aa6;
                color: #ffffff;
                border: none;
                border-radius: 4px;
                padding: 6px 12px;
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
    
    def _load_suggestions(self):
        """加载并显示改进建议"""
        suggestion = self._analyzer.generate_improvement_suggestion(self._scenario)
        if suggestion:
            self._suggestion_label.setText(suggestion)
        else:
            self._suggestion_label.setText(
                "💡 反馈数据不足，继续提交反馈以获得改进建议"
            )
    
    def _on_save_feedback(self):
        """保存反馈"""
        # 更新反馈数据
        self._feedback_data.problem_tags = [
            tag for tag, check in self._problem_checks.items()
            if check.isChecked()
        ]
        
        self._feedback_data.correction = {
            "raw": self._correction_edit.toPlainText()
        }
        
        self._feedback_data.notes = self._notes_edit.toPlainText()
        
        # 保存到数据库
        self._collector.save_feedback(self._feedback_data)
        
        # 调用保存回调
        if self._save_callback:
            self._save_callback(self._feedback_data)
        
        self.accept()
