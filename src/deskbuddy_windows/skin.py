"""皮肤包清单 skin.json 校验工具。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


REQUIRED_FIELDS = ("name", "version", "frames", "eye_anchor")


def validate_skin_manifest(data: Any) -> list[str]:
    """校验 skin.json 对象结构，返回错误消息列表（空列表表示通过）。"""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["skin.json 顶层必须是 JSON 对象"]

    for field in REQUIRED_FIELDS:
        if field not in data:
            errors.append(f"缺少必填字段: {field}")

    name = data.get("name")
    if "name" in data and (not isinstance(name, str) or not name.strip()):
        errors.append("name 必须是非空字符串")

    version = data.get("version")
    if "version" in data and (not isinstance(version, str) or not version.strip()):
        errors.append("version 必须是非空字符串")

    frames = data.get("frames")
    if "frames" in data:
        if not isinstance(frames, dict) or not frames:
            errors.append("frames 必须是非空对象（映射状态名到帧占位路径）")
        else:
            for state, ref in frames.items():
                if not isinstance(state, str) or not state.strip():
                    errors.append("frames 的键必须是非空字符串")
                if not isinstance(ref, str) or not ref.strip():
                    errors.append(f"frames[{state!r}] 必须是非空字符串")

    eye_anchor = data.get("eye_anchor")
    if "eye_anchor" in data:
        if not isinstance(eye_anchor, dict):
            errors.append("eye_anchor 必须是对象（包含 left/right 坐标）")
        else:
            for side in ("left", "right"):
                pt = eye_anchor.get(side)
                if (
                    not isinstance(pt, dict)
                    or not isinstance(pt.get("x"), (int, float))
                    or not isinstance(pt.get("y"), (int, float))
                ):
                    errors.append(f"eye_anchor.{side} 必须包含数值型 x 和 y")

    return errors


def validate_skin_dir(skin_dir: str | Path) -> list[str]:
    """校验指定皮肤目录中的 skin.json，返回错误消息列表。"""
    directory = Path(skin_dir)
    if not directory.exists() or not directory.is_dir():
        return [f"皮肤目录不存在或不是目录: {directory}"]

    manifest_path = directory / "skin.json"
    if not manifest_path.exists() or not manifest_path.is_file():
        return [f"缺少皮肤清单文件: {manifest_path}"]

    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"读取或解析 skin.json 失败: {exc}"]

    return validate_skin_manifest(raw)
