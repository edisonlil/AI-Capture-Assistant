"""OverlayWindow：全屏半透明截图遮罩层"""
from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QWidget


def normalize_rect(p1: QPoint, p2: QPoint) -> QRect:
    """将任意两点规范化为左上→右下的 QRect，支持任意拖拽方向。"""
    return QRect(
        min(p1.x(), p2.x()),
        min(p1.y(), p2.y()),
        abs(p2.x() - p1.x()),
        abs(p2.y() - p1.y()),
    )


class OverlayWindow(QWidget):
    """全屏半透明遮罩，用户拖拽选区后发射 selection_complete 信号。"""

    selection_complete = pyqtSignal(QRect)  # 有效选区完成时发射

    _MIN_SELECTION_PX = 5  # 小于此像素的选区视为无效

    def __init__(self, parent=None):
        super().__init__(parent)

        # 窗口标志：无边框 + 置顶 + Tool（不出现在任务栏）
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

        self._bg_pixmap: QPixmap | None = None  # 全屏截图背景
        self._virtual_geom: QRect | None = None  # 记录截图时的 virtualGeometry
        self._start: QPoint | None = None        # 拖拽起点
        self._end: QPoint | None = None          # 拖拽终点（实时更新）
        self._dragging = False

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    def get_background_pixmap(self) -> QPixmap | None:
        """返回当前的背景截图。"""
        return self._bg_pixmap

    def show_overlay(self) -> None:
        """截取当前屏幕快照，铺满所有显示器，显示遮罩。"""
        # 先重置窗口状态，避免 showFullScreen 的状态残留
        self.hide()
        self.setWindowState(Qt.WindowState.WindowNoState)
        
        self._bg_pixmap = self._capture_screen()
        self._start = None
        self._end = None
        self._dragging = False

        # 覆盖所有屏幕的联合矩形
        virtual_geom = QApplication.primaryScreen().virtualGeometry()
        self._virtual_geom = virtual_geom
        self.setGeometry(virtual_geom)

        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))

    def hide_overlay(self) -> None:
        """隐藏遮罩并重置状态。"""
        self._start = None
        self._end = None
        self._dragging = False
        self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        self.setWindowState(Qt.WindowState.WindowNoState)  # 退出全屏状态
        self.hide()

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _capture_screen(self) -> QPixmap:
        """截取所有屏幕的联合区域。"""
        screen = QApplication.primaryScreen()
        virtual_geom = screen.virtualGeometry()
        return screen.grabWindow(
            0,
            virtual_geom.x(),
            virtual_geom.y(),
            virtual_geom.width(),
            virtual_geom.height(),
        )

    def _current_rect(self) -> QRect | None:
        """返回当前规范化选区，若无效则返回 None。"""
        if self._start is None or self._end is None:
            return None
        rect = normalize_rect(self._start, self._end)
        if rect.width() < self._MIN_SELECTION_PX or rect.height() < self._MIN_SELECTION_PX:
            return None
        return rect

    # ------------------------------------------------------------------
    # Qt 事件
    # ------------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)

        # 1. 绘制全屏截图背景
        if self._bg_pixmap:
            painter.drawPixmap(0, 0, self._bg_pixmap)

        # 2. 叠加半透明黑色遮罩（opacity 0.3）
        painter.fillRect(self.rect(), QColor(0, 0, 0, 76))  # 76 ≈ 255 * 0.3

        # 3. 在选区内"挖空"遮罩，露出底层截图
        rect = self._current_rect()
        if rect:
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_Clear
            )
            painter.fillRect(rect, Qt.GlobalColor.transparent)

            # 恢复模式，绘制选区边框
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_SourceOver
            )
            painter.setPen(QColor(0, 174, 255))  # 蓝色边框
            painter.drawRect(rect)

        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = event.pos()
            self._end = event.pos()
            self._dragging = True

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging:
            self._end = event.pos()
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self._end = event.pos()
            self.update()

            rect = self._current_rect()
            if rect:
                # 发射相对于 overlay 窗口的坐标（与背景图片坐标一致）
                self.selection_complete.emit(rect)
            # 若选区过小，忽略本次操作（Requirements 2.3）

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.hide_overlay()
