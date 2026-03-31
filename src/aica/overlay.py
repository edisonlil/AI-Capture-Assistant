from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QPainter, QPixmap, QScreen
from PyQt6.QtWidgets import QWidget


def normalize_rect(p1: QPoint, p2: QPoint) -> QRect:
    """将任意两点规范化为左上到右下的 QRect。"""
    return QRect(
        min(p1.x(), p2.x()),
        min(p1.y(), p2.y()),
        abs(p2.x() - p1.x()),
        abs(p2.y() - p1.y()),
    )


class OverlayWindow(QWidget):
    """单屏截图遮罩层。"""

    selection_complete = pyqtSignal(QRect, object)
    cancelled = pyqtSignal()
    _MIN_SELECTION_PX = 5

    def __init__(self, screen: QScreen, parent=None):
        super().__init__(parent)
        self._screen = screen
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

        self._bg_pixmap: QPixmap | None = None
        self._start: QPoint | None = None
        self._end: QPoint | None = None
        self._dragging = False
        self._selection_locked = False

    def screen_geometry(self) -> QRect:
        return self._screen.geometry()

    def show_overlay(self) -> None:
        self.hide()
        self.setWindowState(Qt.WindowState.WindowNoState)

        self._bg_pixmap = self._screen.grabWindow(0)
        self._start = None
        self._end = None
        self._dragging = False
        self._selection_locked = False
        self.setGeometry(self._screen.geometry())

        self.show()
        self.raise_()
        self.activateWindow()
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))

    def hide_overlay(self) -> None:
        self._start = None
        self._end = None
        self._dragging = False
        self._selection_locked = False
        self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        self.setWindowState(Qt.WindowState.WindowNoState)
        self.hide()

    def lock_selection(self) -> None:
        self._selection_locked = True
        self._dragging = False
        self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))

    def _current_rect(self) -> QRect | None:
        if self._start is None or self._end is None:
            return None
        rect = normalize_rect(self._start, self._end)
        if rect.width() < self._MIN_SELECTION_PX or rect.height() < self._MIN_SELECTION_PX:
            return None
        return rect

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)

        if self._bg_pixmap:
            painter.drawPixmap(0, 0, self._bg_pixmap)

        painter.fillRect(self.rect(), QColor(0, 0, 0, 88))

        rect = self._current_rect()
        if rect:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(rect, Qt.GlobalColor.transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.setPen(QColor(125, 211, 252))
            painter.drawRect(rect)

        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._selection_locked:
            return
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
            if rect and self._bg_pixmap:
                global_rect = rect.translated(self.geometry().topLeft())
                dpr = self._bg_pixmap.devicePixelRatio()
                if dpr != 1.0:
                    scaled_rect = QRect(
                        int(rect.x() * dpr),
                        int(rect.y() * dpr),
                        int(rect.width() * dpr),
                        int(rect.height() * dpr),
                    )
                    cropped = self._bg_pixmap.copy(scaled_rect)
                    cropped.setDevicePixelRatio(dpr)
                else:
                    cropped = self._bg_pixmap.copy(rect)
                self.selection_complete.emit(global_rect, cropped)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
