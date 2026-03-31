"""Feedback dialog for reviewing and saving corrections."""
from typing import Callable, Optional

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from aica.feedback import FeedbackCollector, FeedbackData


class FeedbackPanel(QDialog):
    """Collects user feedback on AI recognition results."""

    def __init__(self, result_str: str, feedback_data: FeedbackData,
                 scenario: str, model: str,
                 save_callback: Optional[Callable] = None,
                 parent=None):
        super().__init__(parent)
        self._result_str = result_str
        self._feedback_data = feedback_data
        self._scenario = scenario
        self._model = model
        self._save_callback = save_callback
        self._collector = FeedbackCollector()

        self._save_only_button: QPushButton | None = None
        self._save_and_optimize_button: QPushButton | None = None

        self._setup_ui()
        self._apply_style()

        self.setWindowTitle("反馈 - 帮助我们改进")
        self.resize(900, 620)
        self.setMinimumSize(780, 560)

    def _setup_ui(self):
        self.setObjectName("feedbackDialog")

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(14, 14, 14, 14)
        root_layout.setSpacing(10)

        surface = QFrame()
        surface.setObjectName("surface")
        surface_layout = QVBoxLayout(surface)
        surface_layout.setContentsMargins(16, 16, 16, 14)
        surface_layout.setSpacing(10)
        root_layout.addWidget(surface)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(15, 23, 42, 18))
        surface.setGraphicsEffect(shadow)

        result_card = self._build_section_card(
            "修正识别结果",
            "直接修改成你真正想要的输出。",
        )
        result_body = result_card.layout().itemAt(2).widget().layout()
        self._ai_result_edit = QTextEdit()
        self._ai_result_edit.setObjectName("editorPrimary")
        self._ai_result_edit.setPlainText(self._result_str)
        self._ai_result_edit.setMinimumHeight(300)
        result_body.addWidget(self._ai_result_edit)
        surface_layout.addWidget(result_card, 1)

        notes_card = self._build_section_card(
            "补充说明",
            "可选填写：哪里错了、为什么错、以后希望它遵循什么格式或约束。",
        )
        notes_body = notes_card.layout().itemAt(2).widget().layout()
        self._notes_edit = QTextEdit()
        self._notes_edit.setObjectName("editorSecondary")
        self._notes_edit.setPlainText(self._feedback_data.notes)
        self._notes_edit.setPlaceholderText("补充背景、限制条件、风格要求或纠错原因")
        self._notes_edit.setMinimumHeight(96)
        self._notes_edit.setMaximumHeight(120)
        notes_body.addWidget(self._notes_edit)
        surface_layout.addWidget(notes_card)

        footer = QFrame()
        footer.setObjectName("footerBar")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(12, 10, 12, 10)
        footer_layout.setSpacing(8)
        footer_layout.addStretch()

        self._save_only_button = QPushButton("仅保存反馈")
        self._save_only_button.setObjectName("secondaryAction")
        self._save_only_button.setMinimumWidth(104)
        self._save_only_button.clicked.connect(lambda: self._on_save_feedback(False))
        footer_layout.addWidget(self._save_only_button)

        self._save_and_optimize_button = QPushButton("保存并优化")
        self._save_and_optimize_button.setObjectName("primaryAction")
        self._save_and_optimize_button.setMinimumWidth(116)
        self._save_and_optimize_button.clicked.connect(lambda: self._on_save_feedback(True))
        footer_layout.addWidget(self._save_and_optimize_button)

        surface_layout.addWidget(footer)

    def _build_section_card(self, title: str, description: str) -> QFrame:
        card = QFrame()
        card.setObjectName("sectionCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 12, 14, 12)
        card_layout.setSpacing(6)

        title_label = QLabel(title)
        title_label.setObjectName("sectionTitle")
        card_layout.addWidget(title_label)

        desc_label = QLabel(description)
        desc_label.setObjectName("sectionDesc")
        desc_label.setWordWrap(True)
        card_layout.addWidget(desc_label)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        card_layout.addWidget(body)
        return card

    def _apply_style(self):
        self.setStyleSheet("""
            QDialog#feedbackDialog {
                background-color: #f6f7f9;
                color: #111827;
                font-family: 'Segoe UI Variable Text', 'Microsoft YaHei UI', sans-serif;
            }
            QFrame#surface {
                background-color: #fbfbfc;
                border: 1px solid #e5e7eb;
                border-radius: 16px;
            }
            QFrame#sectionCard {
                background-color: #ffffff;
                border: 1px solid #e5e7eb;
                border-radius: 12px;
            }
            QLabel#sectionTitle {
                color: #111827;
                font-size: 13px;
                font-weight: 700;
            }
            QLabel#sectionDesc {
                color: #6b7280;
                font-size: 11px;
                line-height: 1.4;
            }
            QTextEdit {
                background-color: #ffffff;
                color: #111827;
                border: 1px solid #d7dce2;
                border-radius: 10px;
                padding: 10px 12px;
                selection-background-color: #dbeafe;
                font-size: 12px;
                line-height: 1.5;
            }
            QTextEdit:focus {
                border: 1px solid #5e6ad2;
                background-color: #ffffff;
            }
            QFrame#footerBar {
                background-color: #ffffff;
                border: 1px solid #e5e7eb;
                border-radius: 12px;
            }
            QPushButton {
                border-radius: 9px;
                padding: 6px 10px;
                font-size: 11px;
                font-weight: 600;
                min-height: 16px;
            }
            QPushButton#primaryAction {
                color: #ffffff;
                background-color: #111827;
                border: 1px solid #111827;
            }
            QPushButton#primaryAction:hover {
                background-color: #1f2937;
                border: 1px solid #1f2937;
            }
            QPushButton#primaryAction:pressed {
                background-color: #0f172a;
            }
            QPushButton#secondaryAction {
                color: #111827;
                background-color: #ffffff;
                border: 1px solid #d1d5db;
            }
            QPushButton#secondaryAction:hover {
                background-color: #f9fafb;
                border: 1px solid #9ca3af;
            }
            QPushButton#secondaryAction:pressed {
                background-color: #f3f4f6;
            }
        """)

    def _prepare_feedback_data(self) -> None:
        edited_ai_result = self._ai_result_edit.toPlainText()
        self._feedback_data.user_edited = edited_ai_result != self._result_str
        self._feedback_data.original_result = self._result_str
        self._feedback_data.edited_result = edited_ai_result
        self._feedback_data.notes = self._notes_edit.toPlainText()
        self._feedback_data.problem_tags = []
        self._collector.save_feedback(self._feedback_data)

    def _on_save_feedback(self, optimize_now: bool):
        self._prepare_feedback_data()

        if self._save_callback:
            self._save_callback(self._feedback_data, optimize_now)

        self.accept()
