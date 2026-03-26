"""单元测试：normalize_rect 矩形规范化"""
from PyQt6.QtCore import QPoint

from src.aica.overlay import normalize_rect


class TestNormalizeRect:
    def test_top_left_to_bottom_right(self):
        """标准方向：左上 → 右下"""
        r = normalize_rect(QPoint(10, 20), QPoint(100, 200))
        assert r.left() == 10
        assert r.top() == 20
        assert r.width() == 90
        assert r.height() == 180

    def test_bottom_right_to_top_left(self):
        """反向拖拽：右下 → 左上，结果应与正向一致"""
        r = normalize_rect(QPoint(100, 200), QPoint(10, 20))
        assert r.left() == 10
        assert r.top() == 20
        assert r.width() == 90
        assert r.height() == 180

    def test_top_right_to_bottom_left(self):
        """右上 → 左下"""
        r = normalize_rect(QPoint(100, 20), QPoint(10, 200))
        assert r.left() == 10
        assert r.top() == 20

    def test_bottom_left_to_top_right(self):
        """左下 → 右上"""
        r = normalize_rect(QPoint(10, 200), QPoint(100, 20))
        assert r.left() == 10
        assert r.top() == 20

    def test_left_always_le_right(self):
        """任意两点，left 始终 ≤ right"""
        cases = [
            (QPoint(0, 0), QPoint(50, 50)),
            (QPoint(50, 50), QPoint(0, 0)),
            (QPoint(200, 10), QPoint(5, 300)),
        ]
        for p1, p2 in cases:
            r = normalize_rect(p1, p2)
            assert r.left() <= r.right(), f"left > right for {p1}, {p2}"

    def test_top_always_le_bottom(self):
        """任意两点，top 始终 ≤ bottom"""
        cases = [
            (QPoint(0, 0), QPoint(50, 50)),
            (QPoint(50, 50), QPoint(0, 0)),
            (QPoint(200, 10), QPoint(5, 300)),
        ]
        for p1, p2 in cases:
            r = normalize_rect(p1, p2)
            assert r.top() <= r.bottom(), f"top > bottom for {p1}, {p2}"

    def test_same_point_gives_zero_size(self):
        """起点终点相同时，宽高为 0"""
        r = normalize_rect(QPoint(50, 50), QPoint(50, 50))
        assert r.width() == 0
        assert r.height() == 0
