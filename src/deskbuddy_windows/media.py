"""媒体控制抽象接口、Mock 实现与 Windows SMTC 占位接口位。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class MediaInterface(ABC):
    """媒体控制与状态抽象基类。"""

    @abstractmethod
    def now_playing(self) -> dict[str, Any] | None:
        """返回当前播放信息；无播放内容或不可用时返回 None。"""

    @abstractmethod
    def set_volume(self, level: float) -> bool:
        """设置系统音量（0.0..1.0），返回是否成功。"""

    @abstractmethod
    def control(self, action: str) -> bool:
        """执行播放控制动作（play / pause / toggle / next / previous）。"""


class MockMedia(MediaInterface):
    """用于演示与测试的内存 Mock 媒体控制器。"""

    VALID_ACTIONS = frozenset({"play", "pause", "toggle", "next", "previous"})

    def __init__(self, title: str = "Demo Track", artist: str = "Mock Artist") -> None:
        self._title = title
        self._artist = artist
        self._playing = False
        self._volume = 0.5

    def now_playing(self) -> dict[str, Any]:
        return {
            "title": self._title,
            "artist": self._artist,
            "playing": self._playing,
            "volume": round(self._volume, 2),
        }

    def set_volume(self, level: float) -> bool:
        if not (0.0 <= level <= 1.0):
            raise ValueError("volume level 必须在 0.0..1.0 之间")
        self._volume = float(level)
        return True

    def control(self, action: str) -> bool:
        if action not in self.VALID_ACTIONS:
            raise ValueError(f"不支持的媒体控制动作: {action!r}")
        if action == "play":
            self._playing = True
        elif action == "pause":
            self._playing = False
        elif action == "toggle":
            self._playing = not self._playing
        return True


class WindowsSMTC(MediaInterface):
    """Windows SMTC / WASAPI 占位接口位。

    说明：
    Windows 媒体控制涉及 WinRT `GlobalSystemMediaTransportControlsSessionManager`
    与 COM/WASAPI (`IAudioEndpointVolume`)。在零第三方依赖前提下，一期不盲写
    未经过真机验证的 WinRT/COM 胶水代码，仅保留接口契约供后续插件实现。
    """

    def now_playing(self) -> dict[str, Any] | None:
        raise NotImplementedError("WindowsSMTC 一期仅保留接口位，尚未接入 WinRT/WASAPI。")

    def set_volume(self, level: float) -> bool:
        raise NotImplementedError("WindowsSMTC 一期仅保留接口位，尚未接入 WASAPI 音量控制。")

    def control(self, action: str) -> bool:
        raise NotImplementedError("WindowsSMTC 一期仅保留接口位，尚未接入 SMTC 播放控制。")
