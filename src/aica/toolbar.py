from PyQt6.QtCore import QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)


class FloatingToolbar(QWidget):
    summarize_clicked = pyqtSignal()
    continue_capture_clicked = pyqtSignal()
    copy_clicked = pyqtSignal()
    cancel_clicked = pyqtSignal()
    scenario_changed = pyqtSignal(str)

    _LOADING_FRAMES = ["分析中", "分析中.", "分析中..", "分析中..."]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._loading = False
        self._loading_frame = 0
        self._toolbar_mode = "single"
        self._timer = QTimer(self)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._tick_loading)
        self._updating_combo = False

        self._setup_ui()
        self._apply_style()
        self.set_single_capture_mode()

    def _setup_ui(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        self._surface = QFrame()
        self._surface.setObjectName("toolbarSurface")
        surface_layout = QHBoxLayout(self._surface)
        surface_layout.setContentsMargins(10, 8, 10, 8)
        surface_layout.setSpacing(8)

        self._status_label = QLabel("")
        self._status_label.setObjectName("statusLabel")
        self._status_label.hide()
        surface_layout.addWidget(self._status_label)

        self._scene_label = QLabel("场景")
        self._scene_label.setObjectName("toolbarLabel")
        surface_layout.addWidget(self._scene_label)

        self._scenario_combo = QComboBox()
        self._scenario_combo.setObjectName("scenarioCombo")
        self._scenario_combo.currentTextChanged.connect(self._on_scenario_changed)
        self._scenario_combo.setMinimumWidth(132)
        self._scenario_combo.setMaximumWidth(170)
        surface_layout.addWidget(self._scenario_combo)

        self._btn_summarize = QPushButton("智能总结")
        self._btn_summarize.setObjectName("primaryButton")
        self._btn_summarize.clicked.connect(self.summarize_clicked)
        surface_layout.addWidget(self._btn_summarize)

        self._btn_continue = QPushButton("继续截图")
        self._btn_continue.setObjectName("secondaryButton")
        self._btn_continue.clicked.connect(self.continue_capture_clicked)
        surface_layout.addWidget(self._btn_continue)

        self._btn_copy = QPushButton("复制截图")
        self._btn_copy.setObjectName("secondaryButton")
        self._btn_copy.clicked.connect(self.copy_clicked)
        surface_layout.addWidget(self._btn_copy)

        self._btn_cancel = QPushButton("取消")
        self._btn_cancel.setObjectName("ghostButton")
        self._btn_cancel.clicked.connect(self.cancel_clicked)
        surface_layout.addWidget(self._btn_cancel)

        root_layout.addWidget(self._surface)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(7, 10, 18, 110))
        self._surface.setGraphicsEffect(shadow)

    def _apply_style(self):
        self.setStyleSheet(
            """
            QWidget {
                background: transparent;
                color: #f6f7fb;
                font-family: 'Segoe UI Variable Text', 'Microsoft YaHei UI', sans-serif;
            }
            QFrame#toolbarSurface {
                background-color: rgba(19, 22, 31, 228);
                border: 1px solid rgba(136, 149, 176, 72);
                border-radius: 14px;
            }
            QLabel#toolbarLabel {
                color: rgba(224, 229, 238, 0.88);
                font-size: 11px;
                font-weight: 600;
                padding: 0 2px 0 2px;
            }
            QLabel#statusLabel {
                color: #dbeafe;
                background-color: rgba(59, 130, 246, 0.18);
                border: 1px solid rgba(96, 165, 250, 0.24);
                border-radius: 9px;
                padding: 4px 8px;
                font-size: 10px;
                font-weight: 700;
            }
            QComboBox#scenarioCombo {
                background-color: rgba(255, 255, 255, 0.07);
                color: #f8fafc;
                border: 1px solid rgba(148, 163, 184, 0.18);
                border-radius: 10px;
                padding: 6px 28px 6px 10px;
                font-size: 11px;
                min-height: 16px;
            }
            QComboBox#scenarioCombo:hover {
                border: 1px solid rgba(125, 211, 252, 0.45);
                background-color: rgba(255, 255, 255, 0.11);
            }
            QComboBox#scenarioCombo:focus {
                border: 1px solid rgba(125, 211, 252, 0.7);
            }
            QComboBox#scenarioCombo::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 24px;
                border: none;
            }
            QComboBox#scenarioCombo::down-arrow {
                image: none;
                width: 0;
                height: 0;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 6px solid rgba(241, 245, 249, 0.9);
                margin-right: 8px;
            }
            QComboBox QAbstractItemView {
                background-color: rgba(19, 22, 31, 245);
                color: #f8fafc;
                border: 1px solid rgba(148, 163, 184, 0.16);
                border-radius: 12px;
                outline: none;
                padding: 3px;
                selection-background-color: rgba(56, 189, 248, 0.24);
            }
            QPushButton {
                border-radius: 10px;
                padding: 7px 12px;
                font-size: 11px;
                font-weight: 700;
                min-width: 68px;
            }
            QPushButton#primaryButton {
                color: #08111f;
                border: 1px solid rgba(125, 211, 252, 0.55);
                background: qlineargradient(
                    x1: 0, y1: 0, x2: 1, y2: 1,
                    stop: 0 #a5f3fc,
                    stop: 0.55 #7dd3fc,
                    stop: 1 #38bdf8
                );
            }
            QPushButton#primaryButton:hover {
                background: qlineargradient(
                    x1: 0, y1: 0, x2: 1, y2: 1,
                    stop: 0 #cffafe,
                    stop: 0.55 #93c5fd,
                    stop: 1 #60a5fa
                );
            }
            QPushButton#primaryButton:pressed {
                background: #38bdf8;
            }
            QPushButton#secondaryButton {
                color: #dff7ff;
                border: 1px solid rgba(125, 211, 252, 0.22);
                background-color: rgba(56, 189, 248, 0.12);
            }
            QPushButton#secondaryButton:hover {
                background-color: rgba(56, 189, 248, 0.2);
                border: 1px solid rgba(125, 211, 252, 0.4);
            }
            QPushButton#secondaryButton:pressed {
                background-color: rgba(56, 189, 248, 0.26);
            }
            QPushButton#ghostButton {
                color: #e5edf7;
                border: 1px solid rgba(148, 163, 184, 0.18);
                background-color: rgba(255, 255, 255, 0.07);
            }
            QPushButton#ghostButton:hover {
                background-color: rgba(255, 255, 255, 0.12);
                border: 1px solid rgba(148, 163, 184, 0.3);
            }
            QPushButton#ghostButton:pressed {
                background-color: rgba(255, 255, 255, 0.16);
            }
            QPushButton:disabled {
                color: rgba(226, 232, 240, 0.55);
                background-color: rgba(148, 163, 184, 0.18);
                border: 1px solid rgba(148, 163, 184, 0.08);
            }
            """
        )

    def set_single_capture_mode(self) -> None:
        self._toolbar_mode = "single"
        self._status_label.hide()
        self._btn_summarize.setText("智能总结")
        self._btn_continue.setText("继续截图")
        self._btn_continue.show()
        self._btn_copy.show()

    def set_multi_capture_mode(self, capture_count: int) -> None:
        self._toolbar_mode = "multi"
        self._status_label.setText(f"已收集 {capture_count} 张")
        self._status_label.show()
        self._btn_summarize.setText("完成总结")
        self._btn_continue.setText("添加下一张")
        self._btn_continue.show()
        self._btn_copy.hide()

    def show_at(self, rect: QRect) -> None:
        self.adjustSize()

        anchor = rect.bottomRight()
        screen = QApplication.screenAt(anchor) or QApplication.primaryScreen()
        screen_geo = screen.availableGeometry() if screen else QApplication.primaryScreen().availableGeometry()

        x = rect.right() - self.width()
        y = rect.bottom() + 10

        if y + self.height() > screen_geo.bottom():
            y = rect.top() - self.height() - 10
        if x < screen_geo.left():
            x = screen_geo.left() + 10
        if x + self.width() > screen_geo.right():
            x = screen_geo.right() - self.width() - 10

        self.move(x, y)
        self.show()
        self.raise_()

    def set_scenarios(self, scenarios: dict) -> None:
        self._updating_combo = True
        self._scenario_combo.clear()
        self._scenario_combo.addItems(scenarios.keys())
        self._updating_combo = False

    def set_current_scenario(self, scenario_name: str) -> None:
        self._updating_combo = True
        index = self._scenario_combo.findText(scenario_name)
        if index >= 0:
            self._scenario_combo.setCurrentIndex(index)
        self._updating_combo = False

    def get_current_scenario(self) -> str:
        return self._scenario_combo.currentText()

    def is_loading(self) -> bool:
        return self._loading

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        self._scenario_combo.setEnabled(not loading)
        self._btn_continue.setEnabled(not loading)
        self._btn_copy.setEnabled(not loading)
        self._btn_cancel.setEnabled(not loading)

        if loading:
            self._loading_frame = 0
            self._btn_summarize.setEnabled(False)
            self._btn_summarize.setText(self._LOADING_FRAMES[0])
            self._timer.start()
        else:
            self._timer.stop()
            self._btn_summarize.setEnabled(True)
            if self._toolbar_mode == "multi":
                self._btn_summarize.setText("完成总结")
            else:
                self._btn_summarize.setText("智能总结")

    def _on_scenario_changed(self, scenario_name: str) -> None:
        if not self._updating_combo:
            self.scenario_changed.emit(scenario_name)

    def _tick_loading(self):
        self._loading_frame = (self._loading_frame + 1) % len(self._LOADING_FRAMES)
        self._btn_summarize.setText(self._LOADING_FRAMES[self._loading_frame])
