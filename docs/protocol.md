# 事件协议与接口文档（deskbuddy-windows）

本文档定义 `deskbuddy-windows` 的统一事件信封、事件类型、HTTP 与 SSE 接口。

## 1. 统一事件信封（Event Envelope）

所有内部与对外（SSE / Snapshot）事件都采用统一的 JSON 对象：

```json
{
  "type": "notification",
  "ts": 1734678493123,
  "source": "webhook",
  "payload": {},
  "ttl_ms": 15000,
  "dedup_key": "webhook:msg-001"
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `type` | `string` | 是 | 事件类型，见第 2 节 |
| `ts` | `int` | 是 | Unix 毫秒时间戳（`>= 0`） |
| `source` | `string` | 是 | 事件来源标识（如 `webhook`、`mouse`、`hardware`、`mock`、`bus`） |
| `payload` | `object` | 是 | 事件负载（JSON 对象） |
| `ttl_ms` | `int` | 否 | 生存时间（毫秒，`>= 0`），过期事件在总线清理时被剔除 |
| `dedup_key` | `string \| null` | 否 | 可靠通道去重键；相同 `dedup_key` 在未过期前不会重复入队 |

## 2. 事件类型常量

| 常量 | 字符串值 | 通道 | 说明 |
| --- | --- | --- | --- |
| `TYPE_NOTIFICATION` | `notification` | 可靠通道（不主动丢弃，受上限保护） | 桌面/外部通知 |
| `TYPE_ALERT` | `alert` | 可靠通道 | 告警提示 |
| `TYPE_MOUSE` | `mouse` | 最新通道（只保留最新） | 归一化鼠标坐标 |
| `TYPE_HARDWARE` | `hardware` | 最新通道 | 硬件指标（CPU/内存/运行时长/GPU） |
| `TYPE_MEDIA` | `media` | 最新通道 | 媒体播放状态 |
| `TYPE_STATE_SNAPSHOT` | `state.snapshot` | 快照帧 | SSE 建立连接时发送的首帧全量状态 |

### 2.1 `notification` payload 规范

```json
{
  "app": "DeskBuddy",
  "title": "构建完成",
  "body": "所有单元测试已通过"
}
```

长度上限（由 `events.py` 校验）：
- `app`: 最多 `64` 字符
- `title`: 最多 `120` 字符
- `body`: 最多 `500` 字符

安全红线：**`notification` 的 `body`（以及敏感标题）不得写入服务器日志**。日志记录请统一使用 `events.redact(event)`。

### 2.2 `mouse` payload 规范

```json
{
  "x": 0.42,
  "y": 0.65,
  "raw_x": 806,
  "raw_y": 702
}
```

`x` / `y` 为多屏虚拟桌面归一化后的 `[0.0, 1.0]` 坐标（支持负坐标屏幕）。

### 2.3 `hardware` payload 规范

```json
{
  "cpu_percent": 12.5,
  "memory": {
    "total_bytes": 17179869184,
    "used_bytes": 8589934592,
    "percent": 50.0
  },
  "uptime_seconds": 3600.0,
  "gpu": null,
  "battery_saver": true,
  "ac_online": false,
  "temperature_c": null,
  "collector": "stdlib"
}
```

读不到的指标必须返回 `null`，绝不编造数值。

## 3. HTTP / SSE 接口

默认监听地址：`http://127.0.0.1:8765`

### `GET /`
返回零构建单文件 HTML 页面（内联 SVG 像素脸 + EventSource 客户端），无任何外部 CDN 或资源引用。

### `GET /api/v1/state`
返回当前 `EventBus.snapshot()` JSON：

```json
{
  "latest": {
    "mouse": { "...": "..." },
    "hardware": { "...": "..." }
  },
  "notifications": [],
  "alerts": []
}
```

### `POST /api/v1/event`

通用事件信封推入（alert/mouse/hardware/media），与 notify 同鉴权/限流；state.snapshot 与 notification 不接受。AI 派活完成提醒示例：`{"type":"alert","source":"agent","payload":{"title":"派活完成"},"ttl_ms":30000}`。

### `POST /api/v1/notify`
通过 Webhook 推入一条通知事件。

鉴权与来源限制：
- 若配置了 `webhook_token`，则请求必须携带 `Authorization: Bearer <token>`（使用常量时间比较 `hmac.compare_digest`）。
- 若未配置 `webhook_token`，仅允许本机来源（`127.0.0.1` / `::1`），非本机来源返回 `403 Forbidden`。
- 内置简单内存限流（默认每 IP 每分钟限制请求数）与 `dedup_key` 去重。

请求体（JSON）：
```json
{
  "app": "Demo",
  "title": "你好",
  "body": "这是一条测试通知",
  "dedup_key": "optional-key",
  "ttl_ms": 15000
}
```

成功响应 `202 Accepted`：
```json
{
  "accepted": true,
  "deduplicated": false,
  "type": "notification",
  "ts": 1734678493123,
  "dedup_key": "optional-key"
}
```

### `GET /api/v1/events`
Server-Sent Events (`text/event-stream`) 实时推送：
1. 连接建立后立即发送首帧 `state.snapshot` 事件。
2. 之后持续推送可靠通道与最新通道的新事件。

帧格式示例：
```text
event: state.snapshot
data: {"type":"state.snapshot","ts":...,"source":"bus","payload":{...},"ttl_ms":0,"dedup_key":null}

event: notification
data: {"type":"notification","ts":...,"source":"webhook","payload":{...},"ttl_ms":15000,"dedup_key":"..."}
```
