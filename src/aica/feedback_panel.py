"""Feedback dialog for reviewing and saving corrections."""
from typing import Callable, Optional

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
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
        self._mode_hint_label: QLabel | None = None
        self._suggestion_body: QLabel | None = None

        self._setup_ui()
        self._apply_style()
        self._load_suggestions()

        self.setWindowTitle("反馈 - 帮助我们改进")
        self.resize(900, 740)
        self.setMinimumSize(820, 660)

    def _setup_ui(self):
        self.setObjectName("feedbackDialog")

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(16, 16, 16, 16)
        root_layout.setSpacing(12)

        surface = QFrame()
        surface.setObjectName("surface")
        surface_layout = QVBoxLayout(surface)
        surface_layout.setContentsMargins(18, 18, 18, 16)
        surface_layout.setSpacing(14)
        root_layout.addWidget(surface)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(15, 23, 42, 24))
        surface.setGraphicsEffect(shadow)

        header = QFrame()
        header.setObjectName("heroCard")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(16, 14, 16, 14)
        header_layout.setSpacing(10)

        eyebrow = QLabel("Feedback")
        eyebrow.setObjectName("eyebrowLabel")
        header_layout.addWidget(eyebrow)

        title = QLabel("把这次结果修正清楚，我们会据此继续优化识别效果")
        title.setObjectName("titleLabel")
        title.setWordWrap(True)
        header_layout.addWidget(title)

        subtitle = QLabel("直接编辑识别结果、补充说明，并决定这条反馈是只保存，还是立即驱动提示词更新。")
        subtitle.setObjectName("subtitleLabel")
        subtitle.setWordWrap(True)
        header_layout.addWidget(subtitle)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        meta_row.addWidget(self._build_chip(f"场景 {self._scenario}"))
        meta_row.addWidget(self._build_chip(f"模型 {self._model}"))
        meta_row.addWidget(self._build_chip("反馈将进入历史样本"))
        meta_row.addStretch()
        header_layout.addLayout(meta_row)
        surface_layout.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setObjectName("contentScroll")

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(10)

        result_card = self._build_section_card(
            "修正识别结果",
            "直接修改成你真正想要的输出，这会成为后续优化最有价值的参考。",
        )
        result_body = result_card.layout().itemAt(2).widget().layout()
        self._ai_result_edit = QTextEdit()
        self._ai_result_edit.setObjectName("editorPrimary")
        self._ai_result_edit.setPlainText(self._result_str)
        self._ai_result_edit.setMinimumHeight(250)
        result_body.addWidget(self._ai_result_edit)
        content_layout.addWidget(result_card)

        notes_card = self._build_section_card(
            "补充说明",
            "可选填写：哪里错了、为什么错、以后希望它遵循什么格式或约束。",
        )
        notes_body = notes_card.layout().itemAt(2).widget().layout()
        self._notes_edit = QTextEdit()
        self._notes_edit.setObjectName("editorSecondary")
        self._notes_edit.setPlainText(self._feedback_data.notes)
        self._notes_edit.setPlaceholderText("补充背景、限制条件、风格要求或纠错原因")
        self._notes_edit.setMinimumHeight(132)
        notes_body.addWidget(self._notes_edit)
        content_layout.addWidget(notes_card)

        insight_card = self._build_section_card(
            "优化提示",
            "系统会根据当前场景的反馈积累情况，给你一个简短判断，帮助决定要不要立即优化。",
        )
        insight_body = insight_card.layout().itemAt(2).widget().layout()
        self._suggestion_body = QLabel()
        self._suggestion_body.setObjectName("suggestionBody")
        self._suggestion_body.setWordWrap(True)
        insight_body.addWidget(self._suggestion_body)
        content_layout.addWidget(insight_card)

        scroll.setWidget(content)
        surface_layout.addWidget(scroll, 1)

        footer = QFrame()
        footer.setObjectName("footerBar")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(14, 12, 14, 12)
        footer_layout.setSpacing(10)

        mode_card = QFrame()
        mode_card.setObjectName("modeCard")
        mode_layout = QVBoxLayout(mode_card)
        mode_layout.setContentsMargins(12, 10, 12, 10)
        mode_layout.setSpacing(4)

        mode_title = QLabel("保存模式")
        mode_title.setObjectName("modeTitle")
        mode_layout.addWidget(mode_title)

        self._optimize_toggle = QCheckBox("保存后立即优化提示词")
        self._optimize_toggle.setChecked(True)
        self._optimize_toggle.toggled.connect(self._sync_button_state)
        mode_layout.addWidget(self._optimize_toggle)

        self._mode_hint_label = QLabel()
        self._mode_hint_label.setObjectName("modeHint")
        self._mode_hint_label.setWordWrap(True)
        mode_layout.addWidget(self._mode_hint_label)

        footer_layout.addWidget(mode_card, 1)

        action_layout = QHBoxLayout()
        action_layout.setSpacing(8)

        self._save_only_button = QPushButton("仅保存反馈")
        self._save_only_button.setObjectName("secondaryAction")
        self._save_only_button.setMinimumWidth(112)
        self._save_only_button.clicked.connect(lambda: self._on_save_feedback(False))
        action_layout.addWidget(self._save_only_button)

        self._save_and_optimize_button = QPushButton("保存并优化")
        self._save_and_optimize_button.setObjectName("primaryAction")
        self._save_and_optimize_button.setMinimumWidth(126)
        self._save_and_optimize_button.clicked.connect(lambda: self._on_save_feedback(True))
        action_layout.addWidget(self._save_and_optimize_button)

        footer_layout.addLayout(action_layout)
        surface_layout.addWidget(footer)

        self._sync_button_state()

    def _build_chip(self, text: str) -> QLabel:
        chip = QLabel(text)
        chip.setObjectName("metaChip")
        return chip

    def _build_section_card(self, title: str, description: str) -> QFrame:
        card = QFrame()
        card.setObjectName("sectionCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(8)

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
                border: 1px solid #e4e7ec;
                border-radius: 18px;
            }
            QFrame#heroCard {
                background-color: #fbfbfc;
                border: 1px solid #e4e7ec;
                border-radius: 14px;
            }
            QLabel#eyebrowLabel {
                color: #6b7280;
                font-size: 11px;
                font-weight: 600;
            }
            QLabel#titleLabel {
                color: #111827;
                font-size: 20px;
                font-weight: 700;
            }
            QLabel#subtitleLabel {
                color: #6b7280;
                font-size: 12px;
                line-height: 1.5;
            }
            QLabel#metaChip {
                color: #4b5563;
                background-color: #f3f4f6;
                border: 1px solid #e5e7eb;
                border-radius: 9px;
                padding: 4px 9px;
                font-size: 11px;
                font-weight: 600;
            }
            QScrollArea#contentScroll {
                background: transparent;
            }
            QFrame#sectionCard {
                background-color: #ffffff;
                border: 1px solid #e5e7eb;
                border-radius: 14px;
            }
            QLabel#sectionTitle {
                color: #111827;
                font-size: 14px;
                font-weight: 700;
            }
            QLabel#sectionDesc {
                color: #6b7280;
                font-size: 12px;
                line-height: 1.45;
            }
            QTextEdit {
                background-color: #ffffff;
                color: #111827;
                border: 1px solid #d7dce2;
                border-radius: 12px;
                padding: 12px 13px;
                selection-background-color: #dbeafe;
                font-size: 12px;
                line-height: 1.55;
            }
            QTextEdit:focus {
                border: 1px solid #5e6ad2;
                background-color: #ffffff;
            }
            QLabel#suggestionBody {
                color: #374151;
                background-color: #f8fafc;
                border: 1px solid #e5e7eb;
                border-radius: 12px;
                padding: 11px 12px;
                font-size: 12px;
                line-height: 1.55;
            }
            QFrame#footerBar {
                background-color: #ffffff;
                border: 1px solid #e5e7eb;
                border-radius: 14px;
            }
            QFrame#modeCard {
                background-color: #fcfcfd;
                border: 1px solid #e5e7eb;
                border-radius: 12px;
            }
            QLabel#modeTitle {
                color: #111827;
                font-size: 12px;
                font-weight: 700;
            }
            QLabel#modeHint {
                color: #6b7280;
                font-size: 11px;
                line-height: 1.45;
            }
            QCheckBox {
                color: #374151;
                font-size: 12px;
                font-weight: 600;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
                border-radius: 4px;
                border: 1px solid #c7cdd4;
                background-color: #ffffff;
            }
            QCheckBox::indicator:checked {
                background-color: #5e6ad2;
                border: 1px solid #5e6ad2;
            }
            QPushButton {
                border-radius: 10px;
                padding: 7px 12px;
                font-size: 12px;
                font-weight: 600;
                min-height: 18px;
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
            QPushButton#primaryAction:disabled {
                color: #9ca3af;
                background-color: #f3f4f6;
                border: 1px solid #e5e7eb;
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

    def _load_suggestions(self):
        suggestion = self._analyzer.generate_improvement_suggestion(self._scenario)
        if suggestion:
            self._suggestion_body.setText(suggestion)
        else:
            self._suggestion_body.setText(
                "当前反馈样本还不多，建议先把这次修正写清楚。等同场景反馈再积累一些后，系统会更容易总结出稳定的优化方向。"
            )

    def _sync_button_state(self):
        if self._optimize_toggle is None:
            return
        optimize_now = self._optimize_toggle.isChecked()

        if self._mode_hint_label is not None:
            if optimize_now:
                self._mode_hint_label.setText("这次反馈会先保存，再在后台触发一次提示词微调，你不需要等待。")
            else:
                self._mode_hint_label.setText("这次反馈只进入反馈库，不会立刻改动提示词，适合先积累样本。")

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
