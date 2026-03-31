"""AICA entrypoint: initialize app and connect the main workflow."""
import ctypes
import os
import sys
import traceback
from datetime import datetime

from PyQt6.QtCore import QRect, QTimer
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QMessageBox

from aica.config import ConfigManager
from aica.feedback import FeedbackData
from aica.feedback_panel import FeedbackPanel
from aica.hotkey import HotkeyManager
from aica.overlay import OverlayWindow
from aica.prompts import PromptManager
from aica.result_dialog import ResultDialog
from aica.toolbar import FloatingToolbar
from aica.worker import AIWorker, FeedbackOptimizeWorker, MultiCaptureAIWorker


def _setup_exception_handler() -> None:
    """Install a global exception hook and persist uncaught errors to disk."""
    log_dir = os.path.join(os.path.expanduser("~"), ".aica")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "error.log")

    def exception_hook(exc_type, exc_value, exc_tb):
        with open(log_file, "a", encoding="utf-8") as handle:
            handle.write(f"\n{'=' * 60}\n")
            handle.write(f"时间: {datetime.now().isoformat()}\n")
            handle.write("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))

        QMessageBox.critical(
            None,
            "程序错误",
            f"发生未处理异常，已记录到日志:\n{log_file}\n\n{exc_type.__name__}: {exc_value}",
        )

    sys.excepthook = exception_hook


def main() -> None:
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

    toolbar.set_scenarios(prompt_mgr.list_scenarios())
    toolbar.set_current_scenario(prompt_mgr.get_current_scenario_name())

    current_selection: QRect | None = None
    current_capture: QPixmap | None = None
    capture_session: list[QPixmap] = []
    current_worker = None
    feedback_workers: list[FeedbackOptimizeWorker] = []
    capture_locked = False

    def _show_overlays() -> None:
        for current_overlay in overlays:
            current_overlay.show_overlay()

    def _hide_overlays() -> None:
        for current_overlay in overlays:
            current_overlay.hide_overlay()

    def _clear_capture_state() -> None:
        nonlocal current_selection, current_capture, capture_session
        _hide_overlays()
        current_selection = None
        current_capture = None
        capture_session = []
        toolbar.set_single_capture_mode()
        toolbar.hide()

    def _restore_toolbar_for_current_capture() -> None:
        if current_capture is None or current_selection is None:
            return
        if capture_session:
            toolbar.set_multi_capture_mode(_session_capture_count())
        else:
            toolbar.set_single_capture_mode()
        toolbar.show_at(current_selection)

    def _session_capture_count() -> int:
        return len(capture_session) + (1 if current_capture is not None else 0)

    def _queue_current_capture() -> bool:
        nonlocal current_selection, current_capture
        if current_capture is None:
            return False
        capture_session.append(current_capture)
        current_selection = None
        current_capture = None
        return True

    def _cleanup_feedback_worker(worker: FeedbackOptimizeWorker) -> None:
        if worker in feedback_workers:
            feedback_workers.remove(worker)
        worker.deleteLater()

    def _on_feedback_optimization_finished(summary: dict) -> None:
        nonlocal prompt_mgr

        sender = app.sender()
        if isinstance(sender, FeedbackOptimizeWorker):
            _cleanup_feedback_worker(sender)

        updated_parts = []
        if summary.get("immediate_prompt_updated"):
            updated_parts.append("Immediate prompt tuning applied from this feedback.")
        if summary.get("threshold_prompt_updated"):
            updated_parts.append("Threshold-based prompt optimization applied.")

        if updated_parts:
            prompt_mgr = PromptManager()
            toolbar.set_scenarios(prompt_mgr.list_scenarios())
            toolbar.set_current_scenario(prompt_mgr.get_current_scenario_name())
            QMessageBox.information(
                None,
                "Prompt Updated",
                f"Scenario: {summary.get('scenario', '')}\n\n" + "\n".join(updated_parts),
            )

    def _on_feedback_optimization_error(message: str) -> None:
        sender = app.sender()
        if isinstance(sender, FeedbackOptimizeWorker):
            _cleanup_feedback_worker(sender)
        print(f"Feedback background optimization failed: {message}")

    def _start_feedback_optimization(feedback: FeedbackData) -> None:
        config = config_mgr.load()
        if not config.api_key:
            return

        worker = FeedbackOptimizeWorker(
            config.api_key,
            config.model,
            config.api_base_url,
            config.timeout_seconds,
            feedback,
        )
        feedback_workers.append(worker)
        worker.finished.connect(_on_feedback_optimization_finished)
        worker.error.connect(_on_feedback_optimization_error)
        worker.start()

    def _on_hotkey() -> None:
        nonlocal capture_locked
        if capture_locked or toolbar.is_loading() or current_capture is not None:
            return

        if any(current_overlay.isVisible() for current_overlay in overlays):
            _hide_overlays()
            toolbar.hide()
        else:
            toolbar.hide()
            QTimer.singleShot(50, _show_overlays)

    def _on_selection_complete(rect: QRect, cropped: QPixmap) -> None:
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
        if capture_session:
            toolbar.set_multi_capture_mode(_session_capture_count())
        else:
            toolbar.set_single_capture_mode()
        toolbar.show_at(rect)

    def _create_analysis_worker(images: list[QPixmap], config):
        if len(images) == 1:
            return AIWorker(
                images[0],
                config.api_key,
                config.model,
                config.api_base_url,
                config.timeout_seconds,
                prompt_manager=prompt_mgr,
                scenario=toolbar.get_current_scenario(),
            )
        return MultiCaptureAIWorker(
            images,
            config.api_key,
            config.model,
            config.api_base_url,
            config.timeout_seconds,
            prompt_manager=prompt_mgr,
            scenario=toolbar.get_current_scenario(),
        )

    def _on_summarize() -> None:
        nonlocal current_worker, capture_locked
        print(f"[DEBUG] _on_summarize called, current_selection={current_selection}, session_count={len(capture_session)}")
        if current_capture is None or capture_locked:
            return

        images_to_analyze = [*capture_session, current_capture]
        if not images_to_analyze:
            return

        capture_locked = True
        _hide_overlays()
        toolbar.hide()

        config = config_mgr.load()
        if not config.api_key:
            capture_locked = False
            QMessageBox.warning(None, "配置错误", "请先在 ~/.aica/config.json 中配置 api_key")
            _restore_toolbar_for_current_capture()
            return

        toolbar.set_loading(True)
        current_worker = _create_analysis_worker(images_to_analyze, config)
        current_worker.finished.connect(_on_ai_finished)
        current_worker.error.connect(_on_ai_error)
        current_worker.parse_error.connect(_on_ai_parse_error)
        current_worker.start()

    def _on_continue_capture() -> None:
        if current_capture is None:
            return
        _queue_current_capture()
        _hide_overlays()
        toolbar.hide()

    def _on_cancel() -> None:
        _clear_capture_state()

    def _on_copy_capture() -> None:
        if current_capture is None:
            QMessageBox.warning(None, "错误", "当前没有可复制的截图")
            return

        QApplication.clipboard().setPixmap(current_capture)
        _clear_capture_state()

    def _on_ai_finished(result) -> None:
        import pyperclip

        nonlocal capture_locked
        toolbar.set_loading(False)

        def on_save_result(result_str):
            pyperclip.copy(result_str)
            QMessageBox.information(None, "完成", "结果已复制到剪贴板")
            _clear_capture_state()

        def on_feedback(result_str, feedback_data):
            result_dialog.close()

            feedback_data.original_result = str(result)
            feedback_data.edited_result = result_str
            feedback_data.user_edited = str(result) != result_str
            feedback_data.image_base64 = getattr(current_worker, "_feedback_image_base64", "")
            feedback_data.correction = {"raw": result_str}

            def on_save_feedback(fb_data, optimize_now):
                if optimize_now:
                    QMessageBox.information(
                        None,
                        "Feedback Saved",
                        "Feedback saved. Prompt optimization is running in the background.",
                    )
                    _start_feedback_optimization(fb_data)
                else:
                    QMessageBox.information(None, "Feedback Saved", "Feedback saved.")
                _clear_capture_state()

            config = config_mgr.load()
            feedback_panel = FeedbackPanel(
                result_str,
                feedback_data,
                toolbar.get_current_scenario(),
                config.model,
                save_callback=on_save_feedback,
                parent=None,
            )
            feedback_panel.exec()

        config = config_mgr.load()
        result_dialog = ResultDialog(
            result,
            toolbar.get_current_scenario(),
            config.model,
            feedback_callback=on_feedback,
            save_callback=on_save_result,
            parent=None,
        )
        result_dialog.exec()
        _clear_capture_state()
        capture_locked = False

    def _on_ai_error(message: str) -> None:
        nonlocal capture_locked
        toolbar.set_loading(False)
        capture_locked = False
        QMessageBox.critical(None, "错误", message)
        _restore_toolbar_for_current_capture()

    def _on_ai_parse_error(raw_text: str) -> None:
        import pyperclip

        nonlocal capture_locked
        pyperclip.copy(raw_text)
        toolbar.set_loading(False)
        capture_locked = False
        QMessageBox.warning(None, "格式异常", "AI 返回格式异常，已将原始内容写入剪贴板")
        _restore_toolbar_for_current_capture()

    def _on_scenario_changed(scenario_name: str) -> None:
        if prompt_mgr.set_current_scenario(scenario_name):
            toolbar.set_current_scenario(scenario_name)

    hotkey_mgr.hotkey_triggered.connect(_on_hotkey)
    for current_overlay in overlays:
        current_overlay.selection_complete.connect(_on_selection_complete)
        current_overlay.cancelled.connect(_on_cancel)
    toolbar.summarize_clicked.connect(_on_summarize)
    toolbar.continue_capture_clicked.connect(_on_continue_capture)
    toolbar.copy_clicked.connect(_on_copy_capture)
    toolbar.cancel_clicked.connect(_on_cancel)
    toolbar.scenario_changed.connect(_on_scenario_changed)

    hotkey_mgr.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
