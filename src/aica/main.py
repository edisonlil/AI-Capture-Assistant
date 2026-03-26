"""AICA 入口：初始化 DPI 感知、QApplication，连接各组件（Task 8 完整集成）"""
import ctypes
import sys

from PyQt6.QtWidgets import QApplication

from aica.config import ConfigManager
from aica.hotkey import HotkeyManager
from aica.overlay import OverlayWindow
from aica.toolbar import FloatingToolbar


def main() -> None:
    # DPI 感知（Windows）
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    config_mgr = ConfigManager()
    hotkey_mgr = HotkeyManager()
    overlay = OverlayWindow()
    toolbar = FloatingToolbar()

    def _on_hotkey() -> None:
        """Alt+A 切换：Overlay 已显示则关闭，否则先隐藏 toolbar 再打开。"""
        if overlay.isVisible():
            overlay.hide_overlay()
            toolbar.hide()
        else:
            # 先隐藏 toolbar，等 Qt 重绘后再截图
            toolbar.hide()
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(50, overlay.show_overlay)

    # 信号连接（Task 8 中完整实现）
    hotkey_mgr.hotkey_triggered.connect(_on_hotkey)
    overlay.selection_complete.connect(toolbar.show_at)
    def _on_cancel() -> None:
        overlay.hide_overlay()
        toolbar.hide()

    toolbar.cancel_clicked.connect(_on_cancel)

    hotkey_mgr.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
