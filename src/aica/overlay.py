from __future__ import annotations

from dataclasses import dataclass
from math import atan2, cos, sin

from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QPainter, QPen, QPixmap, QPolygon, QScreen
from PyQt6.QtWidgets import QLineEdit, QWidget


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


class InlineTextEdit(QLineEdit):
    commit_requested = pyqtSignal()
    cancel_requested = pyqtSignal()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.commit_requested.emit()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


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
        self._text_editor_origin: QPoint | None = None
        self._text_editor = InlineTextEdit(self)
        self._text_editor.hide()
        self._text_editor.setPlaceholderText("输入文字")
        self._text_editor.setFrame(False)
        self._text_editor.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self._text_editor.setStyleSheet(
            """
            QLineEdit {
                color: #ffffff;
                background-color: rgba(239, 68, 68, 220);
                border: 2px solid rgba(255, 255, 255, 0.75);
                border-radius: 8px;
                padding: 5px 8px;
                selection-background-color: rgba(255, 255, 255, 0.28);
                font: 12px 'Segoe UI Variable Text', 'Microsoft YaHei UI';
            }
            """
        )
        self._text_editor.commit_requested.connect(self._commit_pending_text_annotation)
        self._text_editor.cancel_requested.connect(self._cancel_pending_text_annotation)
        self._text_editor.editingFinished.connect(self._on_text_editor_editing_finished)
        self._text_editor.textChanged.connect(self._resize_text_editor)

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
        if self._edit_mode == "text" and mode != "text":
            self._commit_pending_text_annotation()
        self._edit_mode = mode
        self._update_hover_cursor()

    def undo_last_annotation(self) -> None:
        if self._text_editor.isVisible():
            self._cancel_pending_text_annotation()
            return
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
        self._cancel_pending_text_annotation()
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
        self._commit_pending_text_annotation()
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
        self._cancel_pending_text_annotation()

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
            self._start_inline_text_edit(self._selection_local_point(event.pos()))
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
        if self._text_editor.isVisible() and event.key() == Qt.Key.Key_Escape:
            self._cancel_pending_text_annotation()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def _start_inline_text_edit(self, local_point: QPoint) -> None:
        if self._selection_rect is None:
            return

        self._commit_pending_text_annotation()

        editor_height = self._text_editor.sizeHint().height()
        available_width = max(48, self._selection_rect.width() - 8)
        min_width = min(max(120, self._text_editor.fontMetrics().horizontalAdvance("输入文字") + 28), available_width)
        origin_x = min(max(local_point.x(), 4), max(4, self._selection_rect.width() - min_width - 4))
        origin_y = min(max(local_point.y(), 4), max(4, self._selection_rect.height() - editor_height - 4))
        self._text_editor_origin = QPoint(origin_x, origin_y)

        self._text_editor.clear()
        self._resize_text_editor()
        self._text_editor.show()
        self._text_editor.raise_()
        self._text_editor.setFocus(Qt.FocusReason.MouseFocusReason)

    def _resize_text_editor(self) -> None:
        if self._selection_rect is None or self._text_editor_origin is None:
            return

        font_metrics = self._text_editor.fontMetrics()
        base_width = font_metrics.horizontalAdvance(self._text_editor.text() or self._text_editor.placeholderText() or "输入文字") + 28
        available_width = max(48, self._selection_rect.width() - 8)
        min_width = min(max(120, font_metrics.horizontalAdvance("输入文字") + 28), available_width)
        max_width = max(min_width, self._selection_rect.width() - self._text_editor_origin.x() - 4)
        width = min(max(base_width, min_width), max_width)
        height = self._text_editor.sizeHint().height()
        top_left = self._selection_rect.topLeft() + self._text_editor_origin
        self._text_editor.setGeometry(top_left.x(), top_left.y(), width, height)

    def _on_text_editor_editing_finished(self) -> None:
        if self._text_editor.isVisible():
            self._commit_pending_text_annotation()

    def _commit_pending_text_annotation(self) -> None:
        if not self._text_editor.isVisible() or self._text_editor_origin is None:
            return

        text = self._text_editor.text().strip()
        origin = QPoint(self._text_editor_origin)
        self._text_editor.blockSignals(True)
        self._text_editor.hide()
        self._text_editor.clear()
        self._text_editor.blockSignals(False)
        self._text_editor_origin = None

        if text:
            annotation = TextAnnotation(origin, text)
            self._texts.append(annotation)
            self._history.append(("text", annotation))

        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.update()

    def _cancel_pending_text_annotation(self) -> None:
        if not self._text_editor.isVisible():
            self._text_editor_origin = None
            return

        self._text_editor.blockSignals(True)
        self._text_editor.hide()
        self._text_editor.clear()
        self._text_editor.blockSignals(False)
        self._text_editor_origin = None
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.update()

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
