# Design Document: AI Capture Assistant (AICA)

## Overview

AICA 是一个基于 PyQt6 的 Windows 桌面工具，通过全局热键唤起截图遮罩层，用户框选区域后可一键调用 SiliconFlow 视觉 AI 提取结构化工单字段，并将结果写入剪贴板。

技术栈：Python 3.10+、PyQt6、pynput（热键）、Pillow（图像处理）、requests（API 调用）、pyperclip（剪贴板）。

---

## Architecture

系统采用单进程、事件驱动架构，主线程负责 UI，API 调用在 QThread 中异步执行。

```mermaid
graph TD
    A[pynput GlobalHotkeyListener] -->|Alt+A 信号| B[OverlayWindow]
    B -->|鼠标事件| C[SelectionRect]
    C -->|mouseRelease| D[FloatingToolbar]
    D -->|点击智能总结| E[AIWorker QThread]
    E -->|截图 + Base64| F[SiliconFlow API]
    F -->|JSON 响应| G[ResultParser]
    G -->|TabRow| H[pyperclip 剪贴板]
    G -->|通知| I[Windows Toast 通知]
    D -->|点击保存| J[Pillow 保存 PNG]
```

---

## Components and Interfaces

### 1. HotkeyManager

负责注册和监听全局热键，与 UI 主线程解耦。

```python
class HotkeyManager:
    def start(self) -> None: ...          # 启动 pynput 监听线程
    def stop(self) -> None: ...           # 停止监听
    # 信号：通过 Qt Signal 通知主线程
    hotkey_triggered: pyqtSignal          # Alt+A 触发时发射
```

**设计决策**：使用 `pynput` 而非 `system_hotkey`，因为 pynput 在 Windows 上对 PyQt6 的兼容性更稳定，且支持在独立线程中运行监听器，通过 `QMetaObject.invokeMethod` 安全地跨线程触发 Qt 信号。

### 2. OverlayWindow

全屏半透明遮罩窗口，处理鼠标事件并绘制选区。

```python
class OverlayWindow(QWidget):
    def __init__(self): ...
    def show_overlay(self) -> None: ...   # 截取当前屏幕快照并显示遮罩
    def hide_overlay(self) -> None: ...   # 隐藏并重置状态
    
    # 内部方法
    def _capture_screen(self) -> QPixmap: ...   # 截取全屏作为背景
    def paintEvent(self, event): ...             # 绘制遮罩 + 选区高亮
    def mousePressEvent(self, event): ...
    def mouseMoveEvent(self, event): ...
    def mouseReleaseEvent(self, event): ...      # 触发 Toolbar 显示
    def keyPressEvent(self, event): ...          # Esc 关闭
```

**关键实现细节**：
- 窗口标志：`Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool`
- `WA_TranslucentBackground = True` 实现透明背景
- `paintEvent` 中先绘制全屏截图，再叠加半透明黑色蒙版，最后在选区矩形处用 `CompositionMode_Clear` 挖空实现高亮效果
- 多显示器：使用 `QApplication.primaryScreen().virtualGeometry()` 获取所有屏幕的联合矩形

### 3. FloatingToolbar

选区完成后弹出的浮动工具栏。

```python
class FloatingToolbar(QWidget):
    def __init__(self, parent: OverlayWindow): ...
    def show_at(self, rect: QRect) -> None: ...  # 在选区右下角显示
    def set_loading(self, loading: bool) -> None: # 切换 Loading 状态
    
    # 信号
    summarize_clicked: pyqtSignal   # 触发 AI 分析
    save_clicked: pyqtSignal        # 触发保存
    cancel_clicked: pyqtSignal      # 触发取消
```

**样式**：深色主题，背景 `#2b2b2b`，圆角 8px，按钮悬停高亮。Loading 状态使用 `QMovie` 播放 GIF 旋转图标，或用 `QTimer` 驱动旋转动画。

### 4. AIWorker

异步 AI 调用工作线程。

```python
class AIWorker(QThread):
    finished: pyqtSignal(dict)    # 成功：返回解析后的字段字典
    error: pyqtSignal(str)        # 失败：返回错误信息
    
    def __init__(self, image: QPixmap, api_key: str, model: str): ...
    def run(self) -> None: ...    # 执行 API 调用
    
    # 内部方法
    def _encode_image(self, pixmap: QPixmap) -> str: ...   # 转 Base64
    def _compress_if_needed(self, img_bytes: bytes) -> bytes: ... # 超 4MB 压缩
    def _call_api(self, b64: str) -> str: ...              # requests POST
    def _parse_response(self, text: str) -> dict: ...      # 解析 5 字段
```

### 5. ResultParser

解析 AI 返回文本，提取 5 个字段。

```python
class ResultParser:
    TICKET_TYPES = {"业务", "技术", "排查", "培训"}
    ENVIRONMENTS = {"未知", "生产", "测试"}
    
    @staticmethod
    def parse(text: str) -> dict:
        """
        返回: {
            "task_desc": str,      # 任务描述，截断至100字
            "platform": str,       # 协作平台
            "group_name": str,     # 协作群聊
            "ticket_type": str,    # 工单类型（枚举）
            "environment": str     # 客户环境（枚举）
        }
        """
    
    @staticmethod
    def to_tab_row(fields: dict) -> str:
        """拼接为制表符分隔的单行字符串"""
```

### 6. ConfigManager

管理 API Key、模型选择等配置，存储于 `~/.aica/config.json`。

```python
class ConfigManager:
    def load(self) -> dict: ...
    def save(self, config: dict) -> None: ...
    def get_api_key(self) -> str: ...
    def get_model(self) -> str: ...   # 默认 "Qwen/Qwen2-VL-7B-Instruct"
```

---

## Data Models

### StructuredResult

```python
@dataclass
class StructuredResult:
    task_desc: str       # 任务描述，最多100字
    platform: str        # 协作平台：微信/钉钉/飞书/其他
    group_name: str      # 协作群聊名称
    ticket_type: str     # 工单类型：业务/技术/排查/培训
    environment: str     # 客户环境：未知/生产/测试
    
    def to_tab_row(self) -> str:
        return "\t".join([
            self.task_desc,
            self.platform,
            self.group_name,
            self.ticket_type,
            self.environment
        ])
```

### AppConfig

```python
@dataclass
class AppConfig:
    api_key: str = ""
    model: str = "Qwen/Qwen2-VL-7B-Instruct"
    api_base_url: str = "https://api.siliconflow.cn/v1/chat/completions"
    timeout_seconds: int = 30
    max_image_bytes: int = 4 * 1024 * 1024   # 4MB
```

### AI Prompt 模板

```python
SYSTEM_PROMPT = "你是一位资深运维集成专家，擅长从截图中提取工单信息。"

USER_PROMPT = """请分析截图中的文字和 UI 界面，提取以下 5 个字段，严格按照 JSON 格式返回：

{
  "task_desc": "任务描述（100字以内）",
  "platform": "协作平台（微信/钉钉/飞书/其他）",
  "group_name": "协作群聊名称",
  "ticket_type": "工单类型（业务/技术/排查/培训 之一）",
  "environment": "客户环境（未知/生产/测试 之一）"
}

只返回 JSON，不要有其他文字。"""
```

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: TabRow 字段完整性

*For any* 有效的 `StructuredResult` 对象，调用 `to_tab_row()` 后，返回的字符串应恰好包含 4 个制表符（即 5 个字段），且每个字段均非空。

**Validates: Requirements 4.6**

---

### Property 2: 工单类型枚举约束

*For any* AI 返回的原始文本，经 `ResultParser.parse()` 解析后，`ticket_type` 字段的值必须属于集合 `{"业务", "技术", "排查", "培训"}`。

**Validates: Requirements 6.2, 6.5**

---

### Property 3: 客户环境枚举约束

*For any* AI 返回的原始文本，经 `ResultParser.parse()` 解析后，`environment` 字段的值必须属于集合 `{"未知", "生产", "测试"}`。

**Validates: Requirements 6.3, 6.5**

---

### Property 4: 任务描述长度约束

*For any* AI 返回的原始文本，经 `ResultParser.parse()` 解析后，`task_desc` 字段的字符数不超过 100。

**Validates: Requirements 6.4**

---

### Property 5: StructuredResult 序列化往返一致性

*For any* 有效的 `StructuredResult` 对象，将其序列化为 TabRow 字符串后，按制表符分割应能还原出与原始对象字段完全一致的 5 个值。

**Validates: Requirements 4.6**

---

### Property 6: 图像压缩后大小约束

*For any* 超过 4MB 的图像字节流，经 `_compress_if_needed()` 处理后，返回的字节流大小应小于 4MB。

**Validates: Requirements 5.4**

---

## Error Handling

| 场景 | 处理方式 |
|------|----------|
| API 超时（>30s） | `requests.Timeout` 捕获，发射 `error` 信号，显示"请求超时，请检查网络后重试" |
| API 非 200 响应 | 捕获状态码，发射 `error` 信号，显示"API 错误: HTTP {status_code}" |
| JSON 解析失败 | 将原始文本写入剪贴板，提示"AI 返回格式异常，已将原始内容写入剪贴板" |
| 图像过大（>4MB） | 自动用 Pillow 以 JPEG 质量 50% 压缩后重试 |
| 选区过小（<5px） | 忽略本次操作，不弹出 Toolbar |
| 任意未捕获异常 | 全局 `sys.excepthook` 捕获，记录日志，显示通用错误对话框，程序继续运行 |

---

## Testing Strategy

### 单元测试（pytest）

针对具体示例和边界条件：

- `ResultParser.parse()` 的各种 AI 返回格式（标准 JSON、带 markdown 代码块、纯文本）
- `ResultParser.to_tab_row()` 的字段拼接
- `_compress_if_needed()` 的压缩逻辑
- 枚举字段的默认值回退逻辑
- 任务描述超过 100 字时的截断

### 属性测试（Hypothesis）

使用 [Hypothesis](https://hypothesis.readthedocs.io/) 库进行属性测试，每个属性测试最少运行 100 次。

每个属性测试用注释标注对应的设计属性：

```python
# Feature: ai-capture-assistant, Property 1: TabRow 字段完整性
@given(st.builds(StructuredResult, ...))
@settings(max_examples=100)
def test_tab_row_completeness(result): ...
```

**属性测试覆盖**：
- Property 1：TabRow 字段完整性（生成随机 StructuredResult）
- Property 2：工单类型枚举约束（生成随机 AI 响应文本）
- Property 3：客户环境枚举约束（生成随机 AI 响应文本）
- Property 4：任务描述长度约束（生成超长随机字符串）
- Property 5：序列化往返一致性（生成随机 StructuredResult）
- Property 6：图像压缩后大小约束（生成随机大图像字节流）

### UI 测试

UI 交互（Overlay 显示/隐藏、Toolbar 弹出位置、Loading 状态切换）通过手动测试验证，不纳入自动化测试范围。
