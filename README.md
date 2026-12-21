# deskbuddy-windows

面向 Windows 侧的通用化桌宠 Companion 服务，**纯 Python 标准库、零第三方依赖（Python 3.10+）**。
不绑定任何个人路径、账号或设备配置；通过浏览器（含平板/手机局域网浏览器）即可实时显示像素桌宠状态。

> 灵感来自开源项目 `Shriaman2005/deskbuddy`（MIT），全部代码与文档为独立原创实现，详见 [NOTICE.md](NOTICE.md)。

## 目录结构

```text
deskbuddy-windows/
├── README.md
├── LICENSE
├── NOTICE.md
├── pyproject.toml
├── docs/
│   └── protocol.md
├── src/deskbuddy_windows/
│   ├── __init__.py
│   ├── events.py       # Event 信封、类型常量、校验与日志脱敏 redact()
│   ├── bus.py          # EventBus（可靠通道 + 最新通道 + SSE 订阅 + 快照）
│   ├── config.py       # Config dataclass（from_env / from_json）
│   ├── sources.py      # 通知源抽象、WebhookSource、MockSource、WinRT 接口位
│   ├── hardware.py     # 硬件采集（psutil 可选降级 + GPU ac_only + 诚实 null）
│   ├── mouse.py        # 多屏负坐标归一化、死区过滤、ctypes 懒加载
│   ├── media.py        # MediaInterface 抽象、MockMedia、WindowsSMTC 接口位
│   ├── skin.py         # 皮肤清单 skin.json 校验
│   ├── server.py       # ThreadingHTTPServer（HTML / state / notify / SSE）
│   ├── webpage.py      # 零构建单文件 HTML + SVG 像素脸
│   └── cli.py          # serve / simulate 子命令
├── skins/
│   └── xiaofeiyu-placeholder/
│       ├── skin.json
│       └── README.md
├── acceptance/
│   └── sim_client.py   # 验收模拟客户端
└── tests/              # unittest / pytest 兼容测试（不依赖 Windows）
```

## 架构概览

1. **事件总线（`EventBus`）**：
   - **可靠通道**（`notification`、`alert`）：有界队列 + `dedup_key` 去重 + `ttl_ms` 过期清理。
   - **最新通道**（`mouse`、`hardware`、`media`）：仅保留最新一帧，避免高频采样堆积。
   - **实时订阅**：支持回调函数订阅，供 SSE 推送或其他消费者使用。
2. **HTTP + SSE 服务（`server.py`）**：
   - `GET /`：返回单文件内联 HTML/SVG 页面，无任何外部资源依赖。
   - `GET /api/v1/state`：返回 `EventBus.snapshot()` JSON。
   - `POST /api/v1/notify`：Webhook 推入通知；`POST /api/v1/event`：通用事件推入（alert/mouse/hardware/media，AI 派活完成提醒走这里，与 notify 同鉴权），带来源/Bearer token 校验、限流与去重。
   - `GET /api/v1/events`：SSE 推送，首帧固定为 `state.snapshot`。
3. **跨平台可测试设计**：所有平台相关采集（Windows 光标、AC 电源状态、GPU/NVML、WinRT 通知与媒体）均采用懒加载或依赖注入探针，单元测试可在非 Windows 环境直接通过。

## 安全与工程红线

1. **NVML 默认 `ac_only`**：`gpu_probe_mode` 默认为 `ac_only`。检测不到外接电源（AC）或运行在非 Windows 环境时，**绝不触发 NVML 探测**，直接返回 `gpu: null` 并标记 `battery_saver: true`。
2. **温度等传感器诚实 `null`**：读不到的指标必须返回 `null`，绝不编造或使用假默认值。
3. **Webhook 鉴权默认收紧**：未配置 `webhook_token` 时仅允许 `127.0.0.1` / `::1` 来源；配置了 `webhook_token` 后**所有请求（含本机）必须携带 `Authorization: Bearer <token>`**。
4. **通知正文不落日志**：服务端日志禁止打印通知 `body`，统一调用 `events.redact(event)` 进行脱敏。
5. **SMTC / WASAPI / WinRT 一期只留接口位**：`WinRTNotificationSource` 与 `WindowsSMTC` 仅保留抽象接口、文档说明与 `NotImplementedError`，避免在无包身份（Package Identity）环境下盲写脆弱胶水代码。

## 快速开始

不需要安装任何第三方依赖，在仓库根目录通过 `PYTHONPATH=src` 运行即可：

### 启动服务

```powershell
$env:PYTHONPATH = "src"
python -m deskbuddy_windows.cli serve --host 127.0.0.1 --port 8765
```

浏览器打开 `http://127.0.0.1:8765` 即可看到像素脸页面。

### 发送演示事件（simulate）

另开一个终端：

```powershell
$env:PYTHONPATH = "src"
python -m deskbuddy_windows.cli simulate --url http://127.0.0.1:8765
```

该命令会依次推送鼠标移动、一条通知与一条告警（如果服务配置了 `--token`，可通过 `--token` 或环境变量 `DESKBUDDY_WEBHOOK_TOKEN` 传入）。

## 平板 / 手机浏览器接入（局域网）

1. 在 PC 上以局域网可访问地址启动服务，并**务必配置 Webhook Token**：
   ```powershell
   $env:PYTHONPATH = "src"
   $env:DESKBUDDY_WEBHOOK_TOKEN = "your-strong-random-token"
   python -m deskbuddy_windows.cli serve --host 0.0.0.0 --port 8765
   ```
2. 查看 PC 局域网 IP（例如 `ipconfig` 中的 `192.168.1.20`）。
3. 在 Windows 防火墙放行 TCP `8765` 端口（仅限专用网络/局域网）。
4. 在平板浏览器打开 `http://192.168.1.20:8765`。页面零外部引用，断外网也可用。

## 适配方式

### 1. 配置项（`config.py`）
支持默认值、环境变量和 JSON 文件（`Config.from_env()` / `Config.from_json(path)`）：
- `host`（默认 `127.0.0.1`，环境变量 `DESKBUDDY_HOST`）
- `port`（默认 `8765`，环境变量 `DESKBUDDY_PORT`）
- `webhook_token`（默认 `None`，环境变量 `DESKBUDDY_WEBHOOK_TOKEN`）
- `gpu_probe_mode`（默认 `ac_only`，可选 `ac_only` / `always` / `never`，环境变量 `DESKBUDDY_GPU_PROBE_MODE`）
- `mouse_hz`（默认 `15`，环境变量 `DESKBUDDY_MOUSE_HZ`）

### 2. 通知源插件（`sources.py`）
继承 `NotificationSource` 并实现 `pull()` 或 `start(emit)` 即可接入新通知源；当前内置：
- `WebhookSource`：将 HTTP JSON dict 校验并转为 `Event`。
- `MockSource`：生成演示通知。
- `WinRTNotificationSource`：占位接口位（详见类 docstring 中的包身份/稀疏包说明）。

### 3. 皮肤包（`skin.json`）
在 `skins/<name>/` 下放置 `skin.json`（参见 [skins/xiaofeiyu-placeholder/README.md](skins/xiaofeiyu-placeholder/README.md)），可通过 `deskbuddy_windows.skin.validate_skin_dir(path)` 校验结构是否完整。

## 诚实说明：未真机验证部分

以下部分当前仅保留接口位、文档或 Mock 实现，**尚未在真实 Windows 系统通知 / 多屏 GPU / 平板真机上验证**：
- `WinRTNotificationSource`：未接入 `UserNotificationListener`，仅保留接口位与包身份说明。
- `WindowsSMTC`：未接入 `GlobalSystemMediaTransportControlsSessionManager` 与 WASAPI，仅保留接口位。
- 真实 NVIDIA NVML 探测与 AC 电源检测：硬件采集目前以标准库降级 + 注入式探针测试为主。
- 真实多屏负坐标 DPI 缩放与 `GetCursorPos` 真机采样：归一化与死区逻辑已通过单元测试，真机高分屏混合缩放尚待实测。
- 实际平板/iPad 浏览器长时间 SSE 保活与休眠重连体验尚未真机压测。

## 运行测试

```powershell
python -m unittest discover -s tests -v
```

如果本地安装了 `pytest`，也可以直接运行 `python -m pytest -q`。
