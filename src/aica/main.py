"""AICA 入口：初始化 DPI 感知、QApplication，连接各组件"""
import ctypes
import os
import sys
import traceback
from datetime import datetime

from PyQt6.QtCore import QRect, QTimer
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

from aica.config import ConfigManager
from aica.hotkey import HotkeyManager
from aica.overlay import OverlayWindow
from aica.toolbar import FloatingToolbar
from aica.worker import AIWorker


def _setup_exception_handler() -> None:
    """设置全局异常捕获，记录日志并显示错误对话框。"""
    log_dir = os.path.join(os.path.expanduser("~"), ".aica")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "error.log")

    def exception_hook(exc_type, exc_value, exc_tb):
        # 记录到日志
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"\n{'='*60}\n")
            f.write(f"时间: {datetime.now().isoformat()}\n")
            f.write("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
        
        # 显示错误对话框
        QMessageBox.critical(
            None,
            "程序错误",
            f"发生未处理异常，已记录至日志：\n{log_file}\n\n{exc_type.__name__}: {exc_value}",
        )
    
    sys.excepthook = exception_hook


def main() -> None:
    # DPI 感知（Windows）
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    _setup_exception_handler()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    config_mgr = ConfigManager()
    hotkey_mgr = HotkeyManager()
    overlay = OverlayWindow()
    toolbar = FloatingToolbar()

    # 保存当前选区和截图，供后续操作使用
    current_selection: QRect | None = None
    current_worker: AIWorker | None = None

    def _on_hotkey() -> None:
        """Alt+A 切换：Overlay 已显示则关闭，否则先隐藏 toolbar 再打开。"""
        if overlay.isVisible():
            overlay.hide_overlay()
            toolbar.hide()
        else:
            toolbar.hide()
            QTimer.singleShot(50, overlay.show_overlay)

    def _on_selection_complete(rect: QRect) -> None:
        """选区完成：保存选区，显示 toolbar。"""
        nonlocal current_selection
        current_selection = rect
        toolbar.show_at(rect)

    def _on_summarize() -> None:
        """智能总结：启动 AIWorker。"""
        nonlocal current_worker
        print(f"[DEBUG] _on_summarize called, current_selection={current_selection}")
        if current_selection is None:
            return
        
        config = config_mgr.load()
        if not config.api_key:
            QMessageBox.warning(None, "配置错误", "请先在 ~/.aica/config.json 中配置 api_key")
            return
        
        # 使用 overlay 的背景图片直接裁剪（坐标已经对齐）
        bg_pixmap = overlay.get_background_pixmap()
        if bg_pixmap is None:
            QMessageBox.warning(None, "错误", "无法获取截图")
            return
        
        # 检查是否需要 DPI 缩放
        dpr = bg_pixmap.devicePixelRatio()
        if dpr != 1.0:
            # 需要根据 DPI 比例调整坐标
            scaled_rect = QRect(
                int(current_selection.x() * dpr),
                int(current_selection.y() * dpr),
                int(current_selection.width() * dpr),
                int(current_selection.height() * dpr)
            )
            cropped = bg_pixmap.copy(scaled_rect)
        else:
            cropped = bg_pixmap.copy(current_selection)
        
        # 启动 worker
        toolbar.set_loading(True)
        current_worker = AIWorker(
            cropped,
            config.api_key,
            config.model,
            config.api_base_url,
            config.timeout_seconds,
        )
        current_worker.finished.connect(_on_ai_finished)
        current_worker.error.connect(_on_ai_error)
        current_worker.parse_error.connect(_on_ai_parse_error)
        current_worker.start()

    def _on_save() -> None:
        """保存：将选区图像保存为 PNG 文件。"""
        print(f"[DEBUG] _on_save called, current_selection={current_selection}")
        if current_selection is None:
            return
        
        # 使用 overlay 的背景图片直接裁剪（坐标已经对齐）
        bg_pixmap = overlay.get_background_pixmap()
        if bg_pixmap is None:
            QMessageBox.warning(None, "错误", "无法获取截图")
            return
        
        print(f"[DEBUG] bg_pixmap size: {bg_pixmap.width()}x{bg_pixmap.height()}")
        print(f"[DEBUG] current_selection: {current_selection}")
        print(f"[DEBUG] devicePixelRatio: {bg_pixmap.devicePixelRatio()}")
        
        # 检查是否需要 DPI 缩放
        dpr = bg_pixmap.devicePixelRatio()
        if dpr != 1.0:
            # 需要根据 DPI 比例调整坐标
            scaled_rect = QRect(
                int(current_selection.x() * dpr),
                int(current_selection.y() * dpr),
                int(current_selection.width() * dpr),
                int(current_selection.height() * dpr)
            )
            print(f"[DEBUG] scaled_rect: {scaled_rect}")
            cropped = bg_pixmap.copy(scaled_rect)
        else:
            cropped = bg_pixmap.copy(current_selection)
        
        # 先隐藏 overlay 和 toolbar，避免它们出现在后续对话框上
        overlay.hide_overlay()
        toolbar.hide()
        
        # 打开文件保存对话框
        default_filename = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        file_path, _ = QFileDialog.getSaveFileName(
            None,
            "保存截图",
            default_filename,
            "PNG 图片 (*.png);;所有文件 (*.*)"
        )
        
        if file_path:
            try:
                cropped.save(file_path, "PNG")
                QMessageBox.information(None, "保存成功", f"截图已保存至：\n{file_path}")
            except Exception as e:
                QMessageBox.critical(None, "保存失败", f"保存截图时出错：\n{e}")

    def _on_cancel() -> None:
        """取消：关闭 overlay 和 toolbar。"""
        overlay.hide_overlay()
        toolbar.hide()

    def _on_ai_finished(result) -> None:
        """AI 成功：写入剪贴板并通知。"""
        import pyperclip
        tab_row = result.to_tab_row()
        pyperclip.copy(tab_row)
        toolbar.set_loading(False)
        QMessageBox.information(None, "完成", "已生成表格行，可直接粘贴")
        overlay.hide_overlay()
        toolbar.hide()

    def _on_ai_error(msg: str) -> None:
        """AI 错误：显示错误对话框。"""
        toolbar.set_loading(False)
        QMessageBox.critical(None, "错误", msg)

    def _on_ai_parse_error(raw_text: str) -> None:
        """AI 解析失败：将原始文本写入剪贴板。"""
        import pyperclip
        pyperclip.copy(raw_text)
        toolbar.set_loading(False)
        QMessageBox.warning(None, "格式异常", "AI 返回格式异常，已将原始内容写入剪贴板")
        overlay.hide_overlay()
        toolbar.hide()

    # 信号连接
    hotkey_mgr.hotkey_triggered.connect(_on_hotkey)
    overlay.selection_complete.connect(_on_selection_complete)
    toolbar.summarize_clicked.connect(_on_summarize)
    toolbar.save_clicked.connect(_on_save)
    toolbar.cancel_clicked.connect(_on_cancel)

    hotkey_mgr.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

