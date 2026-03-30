"""FloatingToolbar：浮动工具栏"""
from PyQt6.QtCore import QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QWidget, QComboBox, QLabel


class FloatingToolbar(QWidget):
    summarize_clicked = pyqtSignal()
    save_clicked = pyqtSignal()
    cancel_clicked = pyqtSignal()
    scenario_changed = pyqtSignal(str)  # 场景改变信号

    _LOADING_FRAMES = ["智能总结 ◐", "智能总结 ◓", "智能总结 ◑", "智能总结 ◒"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._loading = False
        self._loading_frame = 0
        self._timer = QTimer(self)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._tick_loading)
        self._updating_combo = False  # 防止重复触发信号

        self._setup_ui()
        self._apply_style()

    # ------------------------------------------------------------------
    # UI setup
    # ------------------------------------------------------------------

    def _setup_ui(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(6)

        self._btn_summarize = QPushButton("智能总结")
        self._btn_save = QPushButton("保存")
        
        # 场景选择下拉框
        layout.addWidget(QLabel("场景:"))
        self._scenario_combo = QComboBox()
        self._scenario_combo.currentTextChanged.connect(self._on_scenario_changed)
        self._scenario_combo.setMinimumWidth(100)
        self._scenario_combo.setMaximumWidth(150)
        layout.addWidget(self._scenario_combo)
        
        self._btn_cancel = QPushButton("取消")

        for btn in (self._btn_summarize, self._btn_save, self._btn_cancel):
            btn.setFixedHeight(28)
            btn.setMinimumWidth(64)
            layout.addWidget(btn)

        self._btn_summarize.clicked.connect(self.summarize_clicked)
        self._btn_save.clicked.connect(self.save_clicked)
        self._btn_cancel.clicked.connect(self.cancel_clicked)

    def _apply_style(self):
        self.setStyleSheet("""
            QWidget {
                background-color: #2b2b2b;
                border-radius: 8px;
            }
            QPushButton {
                background-color: #3c3f41;
                color: #ffffff;
                border: none;
                border-radius: 4px;
                padding: 0 10px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #4c5052;
            }
            QPushButton:pressed {
                background-color: #2d5a8e;
            }
            QPushButton:disabled {
                color: #777777;
                background-color: #3c3f41;
            }
            QLabel {
                color: #ffffff;
                font-size: 12px;
            }
            QComboBox {
                background-color: #3c3f41;
                color: #ffffff;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 2px 5px;
                font-size: 12px;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox QAbstractItemView {
                background-color: #3c3f41;
                color: #ffffff;
                selection-background-color: #2d5a8e;
            }
        """)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def show_at(self, rect: QRect) -> None:
        """将工具栏定位到选区右下角并显示。"""
        self.adjustSize()
        x = rect.right() - self.width()
        y = rect.bottom() + 6
        # 防止超出屏幕底部：若超出则显示在选区上方
        from PyQt6.QtWidgets import QApplication
        screen_geo = QApplication.primaryScreen().availableGeometry()
        if y + self.height() > screen_geo.bottom():
            y = rect.top() - self.height() - 6
        if x < screen_geo.left():
            x = screen_geo.left()
        self.move(x, y)
        self.show()
        self.raise_()

    def set_scenarios(self, scenarios: dict) -> None:
        """设置场景列表
        
        Args:
            scenarios: {'场景名称': ...} 字典
        """
        self._updating_combo = True
        self._scenario_combo.clear()
        self._scenario_combo.addItems(scenarios.keys())
        self._updating_combo = False

    def set_current_scenario(self, scenario_name: str) -> None:
        """设置当前选中的场景"""
        self._updating_combo = True
        index = self._scenario_combo.findText(scenario_name)
        if index >= 0:
            self._scenario_combo.setCurrentIndex(index)
        self._updating_combo = False

    def get_current_scenario(self) -> str:
        """获取当前选中的场景"""
        return self._scenario_combo.currentText()

    def set_loading(self, loading: bool) -> None:
        """切换 Loading 状态：禁用/启用智能总结按钮并播放旋转动画。"""
        self._loading = loading
        if loading:
            self._loading_frame = 0
            self._btn_summarize.setEnabled(False)
            self._btn_summarize.setText(self._LOADING_FRAMES[0])
            self._timer.start()
        else:
            self._timer.stop()
            self._btn_summarize.setEnabled(True)
            self._btn_summarize.setText("智能总结")

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    def _on_scenario_changed(self, scenario_name: str) -> None:
        """场景下拉框改变时触发"""
        if not self._updating_combo:
            self.scenario_changed.emit(scenario_name)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _tick_loading(self):
        self._loading_frame = (self._loading_frame + 1) % len(self._LOADING_FRAMES)
        self._btn_summarize.setText(self._LOADING_FRAMES[self._loading_frame])
