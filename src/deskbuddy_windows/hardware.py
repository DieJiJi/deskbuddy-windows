"""硬件指标采集：psutil 可选降级、GPU ac_only 保护、诚实 null 与探针注入。"""

from __future__ import annotations

import os
import sys
import time
from typing import Any, Callable

try:
    import psutil  # type: ignore
except ImportError:  # pragma: no cover - 零依赖默认环境走标准库降级
    psutil = None


AcProbe = Callable[[], bool | None]
GpuProbe = Callable[[], dict[str, Any] | None]
TempProbe = Callable[[], float | None]


def _default_is_windows() -> bool:
    return sys.platform == "win32"


def _default_ac_probe() -> bool | None:
    """尝试检测 AC 外接电源状态；无法确定时返回 None。"""
    if not _default_is_windows():
        return None
    if psutil is not None:
        try:
            battery = psutil.sensors_battery()
            if battery is not None:
                return bool(battery.power_plugged)
        except Exception:
            pass
    try:
        import ctypes

        class _SystemPowerStatus(ctypes.Structure):
            _fields_ = [
                ("ACLineStatus", ctypes.c_ubyte),
                ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte),
                ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_ulong),
                ("BatteryFullLifeTime", ctypes.c_ulong),
            ]

        status = _SystemPowerStatus()
        ok = ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))
        if ok:
            if status.ACLineStatus == 1:
                return True
            if status.ACLineStatus == 0:
                return False
    except Exception:
        pass
    return None


def _default_gpu_probe() -> dict[str, Any] | None:
    """默认 GPU 探针占位（不引入 pynvml 依赖，一期返回 None）。"""
    return None


def _default_temp_probe() -> float | None:
    """默认温度探针：读不到诚实返回 None，绝不编造。"""
    return None


def _collect_memory_stdlib() -> dict[str, Any]:
    """仅用标准库尽力采集内存信息；不可用字段诚实返回 None。"""
    if sys.platform.startswith("linux"):
        try:
            info: dict[str, int] = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.split(":", 1)
                    if len(parts) == 2:
                        val_str = parts[1].strip().split()[0]
                        if val_str.isdigit():
                            info[parts[0].strip()] = int(val_str) * 1024
            total = info.get("MemTotal")
            avail = info.get("MemAvailable", info.get("MemFree"))
            if total and avail is not None:
                used = max(0, total - avail)
                return {
                    "total_bytes": total,
                    "used_bytes": used,
                    "percent": round(used * 100.0 / total, 1),
                }
        except Exception:
            pass
    elif sys.platform == "win32":
        try:
            import ctypes

            class _MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemoryStatusEx()
            stat.dwLength = ctypes.sizeof(_MemoryStatusEx)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                total = int(stat.ullTotalPhys)
                used = max(0, total - int(stat.ullAvailPhys))
                return {
                    "total_bytes": total,
                    "used_bytes": used,
                    "percent": float(stat.dwMemoryLoad),
                }
        except Exception:
            pass

    return {"total_bytes": None, "used_bytes": None, "percent": None}


def _collect_uptime_stdlib() -> float | None:
    """尽力采集系统运行时长（秒）；不可用则返回 None。"""
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/uptime", "r", encoding="utf-8") as f:
                return float(f.read().split()[0])
        except Exception:
            return None
    if sys.platform == "win32":
        try:
            import ctypes

            return float(ctypes.windll.kernel32.GetTickCount64()) / 1000.0
        except Exception:
            return None
    return None


def _collect_cpu_stdlib() -> float | None:
    """尽力采集 CPU 使用率；os.getloadavg 仅作为不可用时的诚实 null 处理。"""
    try:
        # 不使用 loadavg 伪造 cpu_percent，读不到百分比诚实返回 None。
        _ = os.cpu_count()
        return None
    except Exception:
        return None


def collect(
    *,
    gpu_probe_mode: str = "ac_only",
    ac_probe: AcProbe | None = None,
    gpu_probe: GpuProbe | None = None,
    temp_probe: TempProbe | None = None,
    is_windows: bool | None = None,
) -> dict[str, Any]:
    """采集硬件快照，支持注入式探针以便 Mock 测试。

    红线：
    - gpu_probe_mode == "ac_only" 时，若非 Windows 或检测不到 AC 电源（False / None），
      绝不调用 gpu_probe（NVML），直接返回 gpu=None 且 battery_saver=True。
    - 任何无法读取的指标诚实返回 None，绝不编造。
    """
    win = _default_is_windows() if is_windows is None else is_windows
    check_ac = _default_ac_probe if ac_probe is None else ac_probe
    probe_gpu = _default_gpu_probe if gpu_probe is None else gpu_probe
    probe_temp = _default_temp_probe if temp_probe is None else temp_probe

    collector = "stdlib"
    cpu_percent: float | None = None
    memory: dict[str, Any]
    uptime_seconds: float | None = None

    if psutil is not None:
        collector = "psutil"
        try:
            cpu_percent = float(psutil.cpu_percent(interval=None))
        except Exception:
            cpu_percent = None
        try:
            vm = psutil.virtual_memory()
            memory = {
                "total_bytes": int(vm.total),
                "used_bytes": int(vm.used),
                "percent": float(vm.percent),
            }
        except Exception:
            memory = _collect_memory_stdlib()
        try:
            uptime_seconds = max(0.0, time.time() - float(psutil.boot_time()))
        except Exception:
            uptime_seconds = _collect_uptime_stdlib()
    else:
        cpu_percent = _collect_cpu_stdlib()
        memory = _collect_memory_stdlib()
        uptime_seconds = _collect_uptime_stdlib()

    ac_online: bool | None = check_ac() if win else None
    battery_saver = False
    gpu_info: dict[str, Any] | None = None

    if gpu_probe_mode == "never":
        battery_saver = True
    elif gpu_probe_mode == "ac_only":
        if not win or ac_online is not True:
            battery_saver = True
        else:
            gpu_info = probe_gpu()
    elif gpu_probe_mode == "always":
        gpu_info = probe_gpu()
    else:
        raise ValueError(f"未知的 gpu_probe_mode: {gpu_probe_mode!r}")

    temperature_c = probe_temp()

    return {
        "cpu_percent": cpu_percent,
        "memory": memory,
        "uptime_seconds": uptime_seconds,
        "gpu": gpu_info,
        "battery_saver": battery_saver,
        "ac_online": ac_online,
        "temperature_c": temperature_c,
        "collector": collector,
    }
