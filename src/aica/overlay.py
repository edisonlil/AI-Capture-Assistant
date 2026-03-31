from __future__ import annotations

from dataclasses import dataclass
from math import atan2, cos, sin

from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QPainter, QPen, QPixmap, QPolygon, QScreen
from PyQt6.QtWidgets import QInputDialog, QWidget


def normalize_rect(p1: QPoint, p2: QPoint) -> QRect:
    """Normalize any two points into a top-left/bottom-right QRect."""
    return QRect(
        min(p1.x(), p2.x()),
        min(p1.y(), p2.y()),
        abs(p2.x() - p1.x()),
        abs(p2.y() - p1.y()),
    )


def translate_rect_within_bounds(rect: QRect, delta: QPoint, bounds: QRect) -> QRect:
    """Move a QRect by delta while keeping the whole rect inside bounds."""
    max_x = bounds.left() + max(0, bounds.width() - rect.width())
    max_y = bounds.top() + max(0, bounds.height() - rect.height())
    x = min(max(rect.x() + delta.x(), bounds.left()), max_x)
    y = min(max(rect.y() + delta.y(), bounds.top()), max_y)
    return QRect(x, y, rect.width(), rect.height())


@dataclass
class TextAnnotation:
    position: QPoint
    text: str


@dataclass
class ArrowAnnotation:
    start: QPoint
    end: QPoint


class OverlayWindow(QWidget):
    """Single-screen capture overlay with post-selection editing."""

    selection_complete = pyqtSignal(QRect, object)
    selection_changed = pyqtSignal(QRect)
    cancelled = pyqtSignal()
    _MIN_SELECTION_PX = 5
    _EDIT_MODES = {"move", "rect", "arrow", "text"}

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
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._bg_pixmap: QPixmap | None = None
        self._start: QPoint | None = None
        self._end: QPoint | None = None
        self._selection_rect: QRect | None = None
        self._dragging = False
        self._drag_mode: str | None = None
        self._selection_locked = False
        self._edit_mode = "move"
        self._move_start: QPoint | None = None
        self._move_origin_rect: QRect | None = None
        self._rects: list[QRect] = []
        self._texts: list[TextAnnotation] = []
        self._arrows: list[ArrowAnnotation] = []
        self._history: list[tuple[str, object]] = []

    def screen_geometry(self) -> QRect:
        return self._screen.geometry()

    def show_overlay(self) -> None:
        self.hide()
        self.setWindowState(Qt.WindowState.WindowNoState)
        self._bg_pixmap = self._screen.grabWindow(0)
        self._reset_editor_state()
        self.setGeometry(self._screen.geometry())

        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))

    def dismiss_overlay(self) -> None:
        self._reset_editor_state()
        self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        self.setWindowState(Qt.WindowState.WindowNoState)
        self.hide()

    def suspend_overlay(self) -> None:
        self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        self.hide()

    def resume_overlay(self) -> None:
        if self._bg_pixmap is None:
            return
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self._update_hover_cursor()
        self.update()

    def has_selection(self) -> bool:
        return self._selection_rect is not None

    def lock_selection(self) -> None:
        if self._selection_rect is None:
            self._selection_rect = self._current_rect()
        self._selection_locked = self._selection_rect is not None
        self._dragging = False
        self._drag_mode = None
        self._move_start = None
        self._move_origin_rect = None
        self._edit_mode = "move"
        self._update_hover_cursor()
        self.update()

    def set_edit_mode(self, mode: str) -> None:
        if mode not in self._EDIT_MODES:
            return
        self._edit_mode = mode
        self._update_hover_cursor()

    def undo_last_annotation(self) -> None:
        if not self._history:
            return
        kind, _payload = self._history.pop()
        if kind == "rect" and self._rects:
            self._rects.pop()
        elif kind == "text" and self._texts:
            self._texts.pop()
        elif kind == "arrow" and self._arrows:
            self._arrows.pop()
        self.update()

    def clear_annotations(self) -> None:
        self._rects.clear()
        self._texts.clear()
        self._arrows.clear()
        self._history.clear()
        self._start = None
        self._end = None
        self._dragging = False
        self._drag_mode = None
        self.update()

    def current_global_selection(self) -> QRect | None:
        if self._selection_rect is None:
            return None
        return self._selection_rect.translated(self.geometry().topLeft())

    def export_selection_pixmap(self) -> QPixmap:
        cropped = self._crop_selection_pixmap()
        if cropped is None:
            return QPixmap()

        annotated = QPixmap.fromImage(cropped.toImage())
        annotated.setDevicePixelRatio(1.0)

        painter = QPainter(annotated)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        dpr = cropped.devicePixelRatio() or 1.0
        if dpr != 1.0:
            painter.scale(dpr, dpr)
        self._paint_annotations(painter)
        painter.end()
        return annotated

    def _reset_editor_state(self) -> None:
        self._start = None
        self._end = None
        self._selection_rect = None
        self._dragging = False
        self._drag_mode = None
        self._selection_locked = False
        self._edit_mode = "move"
        self._move_start = None
        self._move_origin_rect = None
        self._rects.clear()
        self._texts.clear()
        self._arrows.clear()
        self._history.clear()

    def _current_rect(self) -> QRect | None:
        if self._start is None or self._end is None:
            return None
        rect = normalize_rect(self._start, self._end)
        if rect.width() < self._MIN_SELECTION_PX or rect.height() < self._MIN_SELECTION_PX:
            return None
        return rect

    def _active_rect(self) -> QRect | None:
        if self._selection_rect is not None:
            return self._selection_rect
        return self._current_rect()

    def _crop_selection_pixmap(self) -> QPixmap | None:
        if self._bg_pixmap is None or self._selection_rect is None:
            return None

        rect = self._selection_rect
        dpr = self._bg_pixmap.devicePixelRatio() or 1.0
        if dpr != 1.0:
            scaled_rect = QRect(
                int(round(rect.x() * dpr)),
                int(round(rect.y() * dpr)),
                max(1, int(round(rect.width() * dpr))),
                max(1, int(round(rect.height() * dpr))),
            )
            cropped = self._bg_pixmap.copy(scaled_rect)
            cropped.setDevicePixelRatio(dpr)
            return cropped
        return self._bg_pixmap.copy(rect)

    def _selection_local_point(self, point: QPoint) -> QPoint:
        if self._selection_rect is None:
            return QPoint()
        x = min(max(point.x() - self._selection_rect.left(), 0), self._selection_rect.width())
        y = min(max(point.y() - self._selection_rect.top(), 0), self._selection_rect.height())
        return QPoint(x, y)

    def _update_hover_cursor(self) -> None:
        if not self._selection_locked:
            self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
            return

        local_pos = self.mapFromGlobal(QCursor.pos())
        if self._selection_rect and self._selection_rect.contains(local_pos):
            if self._edit_mode == "move":
                cursor = Qt.CursorShape.OpenHandCursor
            elif self._edit_mode == "text":
                cursor = Qt.CursorShape.IBeamCursor
            else:
                cursor = Qt.CursorShape.CrossCursor
        else:
            cursor = Qt.CursorShape.ArrowCursor
        self.setCursor(QCursor(cursor))

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self._bg_pixmap:
            painter.drawPixmap(0, 0, self._bg_pixmap)

        rect = self._active_rect()
        shade_color = QColor(0, 0, 0, 88)
        if rect:
            painter.fillRect(QRect(0, 0, self.width(), rect.top()), shade_color)
            painter.fillRect(QRect(0, rect.top(), rect.left(), rect.height()), shade_color)
            painter.fillRect(QRect(rect.right() + 1, rect.top(), self.width() - rect.right() - 1, rect.height()), shade_color)
            painter.fillRect(QRect(0, rect.bottom() + 1, self.width(), self.height() - rect.bottom() - 1), shade_color)

            border_color = QColor(56, 189, 248) if self._selection_locked else QColor(125, 211, 252)
            painter.setPen(QPen(border_color, 2))
            painter.drawRect(rect)

            if self._selection_locked:
                painter.save()
                painter.setClipRect(rect)
                painter.translate(rect.topLeft())
                self._paint_annotations(painter)
                painter.restore()
        else:
            painter.fillRect(self.rect(), shade_color)

        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            event.accept()
            return

        if not self._selection_locked:
            self._start = event.pos()
            self._end = event.pos()
            self._dragging = True
            self._drag_mode = "select"
            event.accept()
            return

        if self._selection_rect is None or not self._selection_rect.contains(event.pos()):
            event.accept()
            return

        if self._edit_mode == "text":
            text, ok = QInputDialog.getText(self, "文字标注", "输入标注内容")
            if ok and text.strip():
                annotation = TextAnnotation(self._selection_local_point(event.pos()), text.strip())
                self._texts.append(annotation)
                self._history.append(("text", annotation))
                self.update()
            event.accept()
            return

        self._dragging = True
        if self._edit_mode == "move":
            self._drag_mode = "move"
            self._move_start = event.pos()
            self._move_origin_rect = QRect(self._selection_rect)
            self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))
        else:
            local_point = self._selection_local_point(event.pos())
            self._drag_mode = "annotate"
            self._start = local_point
            self._end = local_point
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging and self._drag_mode == "select":
            self._end = event.pos()
            self.update()
            event.accept()
            return

        if self._dragging and self._drag_mode == "move":
            if self._selection_rect is not None and self._move_start is not None and self._move_origin_rect is not None:
                delta = event.pos() - self._move_start
                moved = translate_rect_within_bounds(self._move_origin_rect, delta, self.rect())
                if moved != self._selection_rect:
                    self._selection_rect = moved
                    global_rect = self.current_global_selection()
                    if global_rect is not None:
                        self.selection_changed.emit(global_rect)
                    self.update()
            event.accept()
            return

        if self._dragging and self._drag_mode == "annotate":
            self._end = self._selection_local_point(event.pos())
            self.update()
            event.accept()
            return

        self._update_hover_cursor()
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton or not self._dragging:
            event.accept()
            return

        self._dragging = False

        if self._drag_mode == "select":
            self._end = event.pos()
            self._selection_rect = self._current_rect()
            self._drag_mode = None
            self.update()

            global_rect = self.current_global_selection()
            if global_rect is not None and self._bg_pixmap is not None:
                self.selection_complete.emit(global_rect, self.export_selection_pixmap())
            event.accept()
            return

        if self._drag_mode == "move":
            self._drag_mode = None
            self._move_start = None
            self._move_origin_rect = None
            self._update_hover_cursor()
            self.update()
            event.accept()
            return

        if self._drag_mode == "annotate":
            self._end = self._selection_local_point(event.pos())
            if self._edit_mode == "arrow":
                if self._start is not None and self._end is not None and (self._start - self._end).manhattanLength() >= 12:
                    annotation = ArrowAnnotation(self._start, self._end)
                    self._arrows.append(annotation)
                    self._history.append(("arrow", annotation))
            else:
                rect = self._current_annotation_rect()
                if rect.width() >= 8 and rect.height() >= 8:
                    self._rects.append(rect)
                    self._history.append(("rect", rect))
            self._start = None
            self._end = None
            self._drag_mode = None
            self.update()
            event.accept()
            return

        self._drag_mode = None
        event.accept()

    def wheelEvent(self, event) -> None:  # noqa: N802
        event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def _current_annotation_rect(self) -> QRect:
        if self._start is None or self._end is None:
            return QRect()
        return QRect(
            min(self._start.x(), self._end.x()),
            min(self._start.y(), self._end.y()),
            abs(self._end.x() - self._start.x()),
            abs(self._end.y() - self._start.y()),
        )

    def _paint_annotations(self, painter: QPainter) -> None:
        pen = QPen(QColor(239, 68, 68), 3)
        painter.setPen(pen)

        for rect in self._rects:
            painter.drawRect(rect)

        for arrow in self._arrows:
            self._draw_arrow(painter, arrow.start, arrow.end)

        if self._drag_mode == "annotate" and self._start is not None and self._end is not None:
            if self._edit_mode == "arrow":
                self._draw_arrow(painter, self._start, self._end)
            else:
                preview_rect = self._current_annotation_rect()
                if not preview_rect.isNull():
                    painter.drawRect(preview_rect)

        for item in self._texts:
            text_rect = painter.fontMetrics().boundingRect(item.text).adjusted(-8, -6, 8, 6)
            text_rect.moveTopLeft(item.position)
            painter.fillRect(text_rect, QColor(239, 68, 68, 220))
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, item.text)
            painter.setPen(pen)

    def _draw_arrow(self, painter: QPainter, start: QPoint, end: QPoint) -> None:
        painter.drawLine(start, end)
        angle = atan2(end.y() - start.y(), end.x() - start.x())
        arrow_size = 14
        left = QPoint(
            int(end.x() - arrow_size * cos(angle - 0.45)),
            int(end.y() - arrow_size * sin(angle - 0.45)),
        )
        right = QPoint(
            int(end.x() - arrow_size * cos(angle + 0.45)),
            int(end.y() - arrow_size * sin(angle + 0.45)),
        )
        painter.setBrush(QColor(239, 68, 68))
        painter.drawPolygon(QPolygon([end, left, right]))
        painter.setBrush(Qt.BrushStyle.NoBrush)
