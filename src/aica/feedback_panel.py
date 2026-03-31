"""Feedback dialog for reviewing and saving corrections."""
from typing import Callable, Optional

from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from aica.feedback import FeedbackAnalyzer, FeedbackCollector, FeedbackData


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
        self._analyzer = FeedbackAnalyzer(self._collector)

        self._optimize_toggle: QCheckBox | None = None
        self._save_only_button: QPushButton | None = None
        self._save_and_optimize_button: QPushButton | None = None

        self._setup_ui()
        self._apply_style()
        self._load_suggestions()

        self.setWindowTitle("反馈 - 帮助我们改进")
        self.setMinimumWidth(720)
        self.setMinimumHeight(700)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("反馈 - 帮助我们改进识别准确率")
        title_font = title.font()
        title_font.setPointSize(12)
        title_font.setBold(True)
        title.setFont(title_font)
        layout.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setSpacing(12)

        ai_group = QGroupBox("AI 识别结果（可直接编辑修正）")
        ai_layout = QVBoxLayout(ai_group)

        self._ai_result_edit = QTextEdit()
        self._ai_result_edit.setPlainText(self._result_str)
        self._ai_result_edit.setMaximumHeight(160)
        ai_layout.addWidget(self._ai_result_edit)
        scroll_layout.addWidget(ai_group)

        notes_group = QGroupBox("补充说明（可选）")
        notes_layout = QVBoxLayout(notes_group)

        self._notes_edit = QTextEdit()
        self._notes_edit.setPlainText(self._feedback_data.notes)
        self._notes_edit.setMaximumHeight(100)
        self._notes_edit.setPlaceholderText("比如：哪里错了、你希望输出成什么样、这条反馈的背景信息")
        notes_layout.addWidget(self._notes_edit)
        scroll_layout.addWidget(notes_group)

        self._suggestion_label = QLabel()
        self._suggestion_label.setWordWrap(True)
        self._suggestion_label.setStyleSheet("color: #64748b; font-size: 11px;")
        scroll_layout.addWidget(self._suggestion_label)

        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)

        button_layout = QHBoxLayout()

        mode_layout = QVBoxLayout()
        mode_title = QLabel("保存模式")
        mode_title.setStyleSheet("font-weight: bold; color: #334155;")
        mode_layout.addWidget(mode_title)

        self._optimize_toggle = QCheckBox("保存后立即优化提示词")
        self._optimize_toggle.setChecked(True)
        self._optimize_toggle.toggled.connect(self._sync_button_state)
        mode_layout.addWidget(self._optimize_toggle)
        mode_layout.addStretch()
        button_layout.addLayout(mode_layout)

        button_layout.addStretch()

        self._save_only_button = QPushButton("仅保存反馈")
        self._save_only_button.setMinimumWidth(120)
        self._save_only_button.setProperty("variant", "secondary")
        self._save_only_button.clicked.connect(lambda: self._on_save_feedback(False))
        button_layout.addWidget(self._save_only_button)

        self._save_and_optimize_button = QPushButton("保存反馈并立即优化")
        self._save_and_optimize_button.setMinimumWidth(176)
        self._save_and_optimize_button.clicked.connect(lambda: self._on_save_feedback(True))
        button_layout.addWidget(self._save_and_optimize_button)

        layout.addLayout(button_layout)
        self._sync_button_state()

    def _apply_style(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #f8fafc;
            }
            QLabel {
                color: #1e293b;
            }
            QGroupBox {
                border: 1px solid #d8e1ea;
                border-radius: 8px;
                margin-top: 8px;
                padding-top: 10px;
                color: #0f172a;
                background-color: #ffffff;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QTextEdit {
                background-color: #ffffff;
                color: #111827;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                padding: 8px;
                font-size: 12px;
            }
            QTextEdit:focus {
                border: 2px solid #3c5aa6;
            }
            QCheckBox {
                color: #334155;
                spacing: 6px;
            }
            QPushButton {
                background-color: #3c5aa6;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 8px 14px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #314b8e;
            }
            QPushButton:pressed {
                background-color: #23386b;
            }
            QPushButton:disabled {
                background-color: #b7c6ea;
                color: #eef2ff;
            }
            QPushButton[variant="secondary"] {
                background-color: #e5e7eb;
                color: #1f2937;
                border: 1px solid #cbd5e1;
            }
            QPushButton[variant="secondary"]:hover {
                background-color: #dbe2ea;
            }
        """)

    def _load_suggestions(self):
        suggestion = self._analyzer.generate_improvement_suggestion(self._scenario)
        if suggestion:
            self._suggestion_label.setText(suggestion)
        else:
            self._suggestion_label.setText("反馈样本还不多，继续积累后会更容易总结出可复用的优化方向。")

    def _sync_button_state(self):
        if self._optimize_toggle is None:
            return
        optimize_now = self._optimize_toggle.isChecked()
        if self._save_and_optimize_button is not None:
            self._save_and_optimize_button.setEnabled(optimize_now)
            self._save_and_optimize_button.setDefault(optimize_now)
            self._save_and_optimize_button.setAutoDefault(optimize_now)
        if self._save_only_button is not None:
            self._save_only_button.setDefault(not optimize_now)
            self._save_only_button.setAutoDefault(not optimize_now)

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
