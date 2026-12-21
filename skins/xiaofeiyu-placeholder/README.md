# xiaofeiyu-placeholder 皮肤占位说明

本目录仅用于演示 `deskbuddy-windows` 皮肤包的清单结构（`skin.json`），**不包含任何图片素材**。

## 清单字段说明
- `name`：皮肤名称（必填，非空字符串）。
- `version`：皮肤版本（必填，非空字符串）。
- `frames`：状态名到帧图片相对路径的映射占位（如 `idle`、`blink`、`notify`、`alert`）。
- `eye_anchor`：左右眼锚点坐标（`left: {x, y}`、`right: {x, y}`），用于驱动眼球跟随逻辑。

可用以下方式校验本目录：

```powershell
$env:PYTHONPATH = "src"
python -c "from deskbuddy_windows.skin import validate_skin_dir; print(validate_skin_dir('skins/xiaofeiyu-placeholder'))"
```

输出 `[]` 表示清单结构校验通过。
