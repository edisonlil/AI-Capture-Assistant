"""AICA 入口：初始化 DPI 感知、QApplication，连接各组件"""
import ctypes
import os
import sys
import traceback
from datetime import datetime

from PyQt6.QtCore import QRect, QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox

from aica.config import ConfigManager
from aica.hotkey import HotkeyManager
from aica.overlay import OverlayWindow
from aica.toolbar import FloatingToolbar
from aica.worker import AIWorker
from aica.prompts import PromptManager
from aica.result_dialog import ResultDialog
from aica.feedback_panel import FeedbackPanel
from aica.feedback import FeedbackData
from aica.prompt_optimizer import PromptOptimizer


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
    prompt_mgr = PromptManager()
    hotkey_mgr = HotkeyManager()
    overlays = [OverlayWindow(screen) for screen in app.screens()]
    toolbar = FloatingToolbar()
    
    # 初始化工具栏的场景列表
    toolbar.set_scenarios(prompt_mgr.list_scenarios())
    toolbar.set_current_scenario(prompt_mgr.get_current_scenario_name())

    # 保存当前选区和截图，供后续操作使用
    current_selection: QRect | None = None
    current_capture = None
    current_worker: AIWorker | None = None
    capture_locked = False

    def _show_overlays() -> None:
        for current_overlay in overlays:
            current_overlay.show_overlay()

    def _hide_overlays() -> None:
        for current_overlay in overlays:
            current_overlay.hide_overlay()

    def _on_hotkey() -> None:
        """Alt+A 切换：Overlay 已显示则关闭，否则先隐藏 toolbar 再打开。"""
        nonlocal capture_locked
        if capture_locked or toolbar.is_loading():
            return

        if any(current_overlay.isVisible() for current_overlay in overlays):
            _hide_overlays()
            toolbar.hide()
        else:
            toolbar.hide()
            QTimer.singleShot(50, _show_overlays)

    def _on_selection_complete(rect: QRect, cropped) -> None:
        """选区完成：保存选区，显示 toolbar。"""
        nonlocal current_selection, current_capture
        selected_overlay = app.sender()
        for current_overlay in overlays:
            if current_overlay is selected_overlay:
                current_overlay.lock_selection()
                current_overlay.raise_()
            else:
                current_overlay.hide_overlay()
        current_selection = rect
        current_capture = cropped
        toolbar.show_at(rect)

    def _on_summarize() -> None:
        """智能总结：启动 AIWorker。"""
        nonlocal current_worker, current_capture, capture_locked
        print(f"[DEBUG] _on_summarize called, current_selection={current_selection}")
        if current_selection is None or current_capture is None or capture_locked:
            return
        
        capture_locked = True

        # 先隐藏 overlay 和 toolbar，避免弹窗被遮挡
        _hide_overlays()
        toolbar.hide()
        
        config = config_mgr.load()
        if not config.api_key:
            capture_locked = False
            QMessageBox.warning(None, "配置错误", "请先在 ~/.aica/config.json 中配置 api_key")
            return
        
        if current_capture is None:
            capture_locked = False
            QMessageBox.warning(None, "错误", "无法获取截图")
            return

        cropped = current_capture
        
        # 启动 worker，传递 prompt_mgr 和 scenario
        toolbar.set_loading(True)
        current_worker = AIWorker(
            cropped,
            config.api_key,
            config.model,
            config.api_base_url,
            config.timeout_seconds,
            prompt_manager=prompt_mgr,
            scenario=toolbar.get_current_scenario()
        )
        current_worker.finished.connect(_on_ai_finished)
        current_worker.error.connect(_on_ai_error)
        current_worker.parse_error.connect(_on_ai_parse_error)
        current_worker.start()

    def _on_cancel() -> None:
        """取消：关闭 overlay 和 toolbar。"""
        nonlocal current_selection, current_capture
        _hide_overlays()
        current_selection = None
        current_capture = None
        toolbar.hide()

    def _on_copy_capture() -> None:
        """复制当前截图到系统剪贴板。"""
        nonlocal current_selection, current_capture
        if current_capture is None:
            QMessageBox.warning(None, "错误", "当前没有可复制的截图")
            return

        QApplication.clipboard().setPixmap(current_capture)
        _hide_overlays()
        current_selection = None
        current_capture = None
        toolbar.hide()

    def _on_ai_finished(result) -> None:
        """AI 成功：打开结果对话框，由用户决定保存或反馈。"""
        import pyperclip
        nonlocal capture_locked

        toolbar.set_loading(False)
        
        # 创建结果对话框
        def on_save_result(result_str):
            """用户点击保存"""
            pyperclip.copy(result_str)
            QMessageBox.information(None, "完成", "结果已复制到剪贴板")
            _hide_overlays()
            toolbar.hide()
        
        def on_feedback(result_str, feedback_data):
            """用户点击不保存，打开反馈面板"""
            result_dialog.close()
            
            # 记录编辑信息和截图
            feedback_data.original_result = str(result)  # 原始AI输出
            feedback_data.edited_result = result_str  # 用户可能进行的编辑
            feedback_data.user_edited = (str(result) != result_str)  # 标记是否进行了编辑
            feedback_data.image_base64 = current_worker._image_base64  # 保存截图
            
            # 更新反馈数据的修正内容
            feedback_data.correction = {"raw": result_str}
            
            def on_save_feedback(fb_data):
                """反馈已保存"""
                QMessageBox.information(None, "感谢反馈", "您的反馈已保存，将帮助我们改进识别准确率")
                
                # 创建优化器进行分析和优化
                try:
                    from aica.feedback import FeedbackCollector, FeedbackAnalyzer
                    from aica.prompts import PromptManager
                    
                    collector = FeedbackCollector()
                    analyzer = FeedbackAnalyzer(collector)
                    optimizer = PromptOptimizer(
                        config.api_key,
                        config.model,
                        config.api_base_url,
                        collector,
                        analyzer
                    )
                    
                    # 分析单条反馈（包含图片）
                    if fb_data.user_edited and fb_data.feedback_status != "correct":
                        optimizer.analyze_feedback(fb_data, config.timeout_seconds)
                    
                    # 每次提交反馈后都检查该场景是否达到改进阈值
                    prompt_manager = PromptManager()
                    if optimizer.check_feedback_threshold(fb_data.scenario, prompt_manager):
                        # 该场景反馈数达到增量阈值，自动改进提示词
                        success = optimizer.apply_style_to_prompt(
                            fb_data.scenario, 
                            prompts_module=prompt_manager
                        )
                        
                        if success:
                            QMessageBox.information(
                                None, 
                                "提示词已自动优化",
                                f"✅ 场景'{fb_data.scenario}'的提示词已根据你的风格偏好自动更新！\n\n后续的生成结果会更符合你的要求。"
                            )
                except Exception as e:
                    print(f"反馈分析失败: {e}")
                
                _hide_overlays()
                toolbar.hide()
            
            feedback_panel = FeedbackPanel(
                result_str,
                feedback_data,
                toolbar.get_current_scenario(),
                config.model,
                save_callback=on_save_feedback,
                parent=None
            )
            feedback_panel.exec()
        
        config = config_mgr.load()
        result_dialog = ResultDialog(
            result,
            toolbar.get_current_scenario(),
            config.model,
            feedback_callback=on_feedback,
            save_callback=on_save_result,
            parent=None
        )
        result_dialog.exec()
        capture_locked = False

    def _on_ai_error(msg: str) -> None:
        """AI 错误：显示错误对话框。"""
        nonlocal capture_locked
        toolbar.set_loading(False)
        capture_locked = False
        QMessageBox.critical(None, "错误", msg)

    def _on_ai_parse_error(raw_text: str) -> None:
        """AI 解析失败：将原始文本写入剪贴板。"""
        import pyperclip
        nonlocal capture_locked
        pyperclip.copy(raw_text)
        toolbar.set_loading(False)
        capture_locked = False
        QMessageBox.warning(None, "格式异常", "AI 返回格式异常，已将原始内容写入剪贴板")
        _hide_overlays()
        toolbar.hide()

    def _on_scenario_changed(scenario_name: str) -> None:
        """场景下拉框改变时处理"""
        if prompt_mgr.set_current_scenario(scenario_name):
            toolbar.set_current_scenario(scenario_name)

    # 信号连接
    hotkey_mgr.hotkey_triggered.connect(_on_hotkey)
    for current_overlay in overlays:
        current_overlay.selection_complete.connect(_on_selection_complete)
        current_overlay.cancelled.connect(_on_cancel)
    toolbar.summarize_clicked.connect(_on_summarize)
    toolbar.copy_clicked.connect(_on_copy_capture)
    toolbar.cancel_clicked.connect(_on_cancel)
    toolbar.scenario_changed.connect(_on_scenario_changed)

    hotkey_mgr.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

