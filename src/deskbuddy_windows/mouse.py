"""鼠标位置采样：多屏负坐标归一化、死区过滤与 Windows GetCursorPos 懒加载。"""

from __future__ import annotations

import sys
from typing import Callable, Sequence


MonitorRect = tuple[int, int, int, int]  # (left, top, right, bottom)
PositionGetter = Callable[[], tuple[int, int] | None]


def normalize(
    x: float,
    y: float,
    monitors: Sequence[MonitorRect],
) -> tuple[float, float]:
    """将虚拟桌面像素坐标（支持多屏负坐标）归一化到 [0.0, 1.0]。"""
    if not monitors:
        raise ValueError("monitors 不能为空")

    min_x = min(m[0] for m in monitors)
    min_y = min(m[1] for m in monitors)
    max_x = max(m[2] for m in monitors)
    max_y = max(m[3] for m in monitors)

    width = max_x - min_x
    height = max_y - min_y
    if width <= 0 or height <= 0:
        raise ValueError("monitors 包围盒宽高必须大于 0")

    nx = (x - min_x) / width
    ny = (y - min_y) / height
    return (max(0.0, min(1.0, nx)), max(0.0, min(1.0, ny)))


def get_cursor_pos_windows() -> tuple[int, int] | None:
    """使用 ctypes 懒加载调用 Windows GetCursorPos；非 Windows 返回 None。"""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        class _Point(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        pt = _Point()
        ok = ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        if not ok:
            return None
        return (int(pt.x), int(pt.y))
    except Exception:
        return None


class MouseSampler:
    """带死区过滤的鼠标采样器（支持注入位置函数以便测试）。"""

    def __init__(
        self,
        monitors: Sequence[MonitorRect] | None = None,
        get_pos: PositionGetter | None = None,
        deadzone: float = 0.01,
    ) -> None:
        self._monitors: list[MonitorRect] = (
            list(monitors) if monitors is not None else [(0, 0, 1920, 1080)]
        )
        self._get_pos: PositionGetter = get_cursor_pos_windows if get_pos is None else get_pos
        if deadzone < 0:
            raise ValueError("deadzone 不能为负数")
        self._deadzone = deadzone
        self._last_norm: tuple[float, float] | None = None

    def sample(self) -> dict[str, float | int] | None:
        """读取一次鼠标位置。

        返回 None 表示无法获取位置，或移动幅度未超过死区。
        """
        pos = self._get_pos()
        if pos is None:
            return None
        raw_x, raw_y = pos
        nx, ny = normalize(raw_x, raw_y, self._monitors)

        if self._last_norm is not None:
            dx = abs(nx - self._last_norm[0])
            dy = abs(ny - self._last_norm[1])
            if dx < self._deadzone and dy < self._deadzone:
                return None

        self._last_norm = (nx, ny)
        return {
            "x": round(nx, 4),
            "y": round(ny, 4),
            "raw_x": raw_x,
            "raw_y": raw_y,
        }
