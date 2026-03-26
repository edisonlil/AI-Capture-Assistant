# Implementation Plan: AI Capture Assistant (AICA)

## Overview

按照设计文档，将 AICA 拆分为 6 个递进实现阶段：项目骨架 → 数据模型与解析器 → 截图遮罩层 → 浮动工具栏 → AI 异步调用 → 集成与收尾。

---

## Tasks

- [x] 1. 项目骨架与依赖配置
  - 创建目录结构：`src/aica/`，包含 `__init__.py`、`main.py`、`config.py`、`models.py`、`parser.py`、`hotkey.py`、`overlay.py`、`toolbar.py`、`worker.py`
  - 创建 `requirements.txt`，列出 PyQt6、pynput、Pillow、requests、pyperclip、hypothesis、pytest
  - 在 `main.py` 中添加 DPI 感知初始化：`ctypes.windll.shcore.SetProcessDpiAwareness(1)`
  - 创建 `src/aica/config.py`，实现 `AppConfig` dataclass 和 `ConfigManager`（读写 `~/.aica/config.json`）
  - _Requirements: 1.5_

- [x] 2. 数据模型与结果解析器
  - [x] 2.1 实现 `StructuredResult` dataclass 和 `to_tab_row()` 方法
    - 在 `src/aica/models.py` 中定义 `StructuredResult`
    - `to_tab_row()` 返回 5 个字段以 `\t` 拼接的字符串
    - _Requirements: 4.6, 6.2, 6.3, 6.4_

  - [ ]* 2.2 为 StructuredResult 编写属性测试
    - **Property 1: TabRow 序列化往返一致性**
    - **Property 5: TabRow 字段完整性（恰好 4 个制表符）**
    - **Validates: Requirements 4.6**

  - [x] 2.3 实现 `ResultParser`
    - 在 `src/aica/parser.py` 中实现 `ResultParser.parse(text: str) -> StructuredResult`
    - 支持解析标准 JSON、带 markdown 代码块（```json ... ```）的响应
    - 枚举字段不在范围内时回退到默认值（工单类型→"技术"，客户环境→"未知"）
    - `task_desc` 超过 100 字时截断
    - _Requirements: 4.5, 6.2, 6.3, 6.4, 6.5_

  - [ ]* 2.4 为 ResultParser 编写属性测试
    - **Property 2: 工单类型枚举约束**
    - **Property 3: 客户环境枚举约束**
    - **Property 4: 任务描述长度约束**
    - **Validates: Requirements 6.2, 6.3, 6.4, 6.5**

  - [x]* 2.5 为 ResultParser 编写单元测试
    - 测试标准 JSON 解析、markdown 代码块解析、纯文本降级处理
    - 测试枚举默认值回退
    - _Requirements: 4.5, 5.3_

- [x] 3. 图像处理工具
  - [x] 3.1 实现图像压缩函数 `compress_if_needed(img_bytes: bytes) -> bytes`
    - 在 `src/aica/worker.py` 中实现
    - 超过 4MB 时用 Pillow 以 JPEG 质量 50% 压缩，循环直到小于 4MB
    - _Requirements: 5.4_

  - [ ]* 3.2 为图像压缩编写属性测试
    - **Property 6: 图像压缩后大小约束（输出 < 4MB）**
    - **Validates: Requirements 5.4**

- [x] 4. 截图遮罩层（OverlayWindow）
  - [x] 4.1 实现 `OverlayWindow` 基础框架
    - 在 `src/aica/overlay.py` 中创建 `OverlayWindow(QWidget)`
    - 设置窗口标志：`FramelessWindowHint | WindowStaysOnTopHint | Tool`
    - 设置 `WA_TranslucentBackground = True`
    - 使用 `QApplication.primaryScreen().virtualGeometry()` 覆盖所有屏幕
    - _Requirements: 1.1, 1.4, 1.5_

  - [x] 4.2 实现全屏截图背景与遮罩绘制
    - `show_overlay()` 中截取当前屏幕快照存为 `QPixmap`
    - `paintEvent()` 中先绘制背景截图，再叠加半透明黑色蒙版（opacity 0.3）
    - _Requirements: 1.1_

  - [x] 4.3 实现鼠标拖拽选区
    - `mousePressEvent`：记录起点，初始化 SelectionRect
    - `mouseMoveEvent`：更新终点，调用 `update()` 触发重绘，选区内用 `CompositionMode_Clear` 挖空高亮
    - `mouseReleaseEvent`：计算最终矩形，若宽高均 ≥ 5px 则发射 `selection_complete` 信号
    - 实现 `normalize_rect(p1, p2) -> QRect` 支持任意方向拖拽
    - _Requirements: 2.1, 2.2, 2.3, 2.4_

  - [ ]* 4.4 为矩形规范化编写属性测试
    - **Property 6（矩形）: 任意两点 normalize_rect 后 left ≤ right 且 top ≤ bottom**
    - **Validates: Requirements 2.4**

  - [x] 4.5 实现 Esc 键关闭与光标样式
    - `keyPressEvent`：Esc 键调用 `hide_overlay()`
    - `show_overlay()` 时设置十字准星光标 `Qt.CrossCursor`
    - `hide_overlay()` 时恢复默认光标并重置选区状态
    - _Requirements: 1.2, 1.3_

- [x] 5. 浮动工具栏（FloatingToolbar）
  - [x] 5.1 实现 `FloatingToolbar` 基础 UI
    - 在 `src/aica/toolbar.py` 中创建 `FloatingToolbar(QWidget)`
    - 深色主题：背景 `#2b2b2b`，圆角 8px，按钮悬停高亮
    - 包含"智能总结"、"保存"、"取消"三个按钮
    - `show_at(rect: QRect)` 将工具栏定位到选区右下角
    - _Requirements: 3.1, 3.2_

  - [x] 5.2 实现工具栏按钮信号与 Loading 状态
    - 三个按钮分别发射 `summarize_clicked`、`save_clicked`、`cancel_clicked` 信号
    - `set_loading(True)` 时禁用"智能总结"按钮并显示旋转动画（QTimer 驱动文字轮换或 QMovie）
    - `set_loading(False)` 时恢复按钮文字和可点击状态
    - _Requirements: 3.3, 3.4, 3.5, 4.1_

- [x] 6. 全局热键管理（HotkeyManager）
  - 在 `src/aica/hotkey.py` 中实现 `HotkeyManager`
  - 使用 `pynput.keyboard.GlobalHotKeys` 在独立线程监听 `<alt>+a`
  - 通过 `QMetaObject.invokeMethod` 安全地跨线程触发 Qt 信号 `hotkey_triggered`
  - _Requirements: 1.1, 1.3_

- [x] 7. AI 异步工作线程（AIWorker）
  - [x] 7.1 实现 `AIWorker(QThread)` 核心逻辑
    - 在 `src/aica/worker.py` 中实现
    - `run()` 中：裁剪 QPixmap → Pillow 转 bytes → 压缩检查 → Base64 编码 → 调用 API → 解析响应
    - 使用 `requests.post` 调用 SiliconFlow API，携带 `SYSTEM_PROMPT` 和 `USER_PROMPT`（含 base64 图像）
    - 超时设为 30 秒
    - _Requirements: 4.2, 4.3, 4.4_

  - [x] 7.2 实现 API 错误处理与信号发射
    - `requests.Timeout` → 发射 `error("请求超时，请检查网络后重试")`
    - HTTP 非 200 → 发射 `error(f"API 错误: HTTP {status_code}")`
    - JSON 解析失败 → 发射 `parse_error(raw_text)`（原始文本）
    - 成功 → 发射 `finished(structured_result)`
    - _Requirements: 5.1, 5.2, 5.3, 5.5_

- [x] 8. 主程序集成与信号连接
  - [x] 8.1 在 `main.py` 中连接所有组件
    - 初始化 `QApplication`、`HotkeyManager`、`OverlayWindow`、`FloatingToolbar`、`ConfigManager`
    - 连接信号：`hotkey_triggered` → `overlay.show_overlay()`
    - 连接信号：`overlay.selection_complete` → `toolbar.show_at(rect)`
    - 连接信号：`toolbar.summarize_clicked` → 启动 `AIWorker`
    - 连接信号：`toolbar.save_clicked` → 保存 PNG 文件
    - 连接信号：`toolbar.cancel_clicked` → `overlay.hide_overlay()`
    - _Requirements: 1.1, 3.1, 3.3, 3.4, 4.1_

  - [x] 8.2 实现 AI 结果处理与剪贴板写入
    - `AIWorker.finished` → `pyperclip.copy(tab_row)` → 弹出 Windows 通知"已生成表格行，可直接粘贴"
    - `AIWorker.error` → 显示错误对话框 → 恢复 Toolbar 按钮状态
    - `AIWorker.parse_error` → `pyperclip.copy(raw_text)` → 提示"AI 返回格式异常，已将原始内容写入剪贴板"
    - Windows 通知使用 `ctypes` 或 `win10toast` 实现
    - _Requirements: 4.6, 4.7, 4.8, 5.1, 5.2, 5.3_

  - [x] 8.3 实现全局异常捕获
    - 设置 `sys.excepthook` 捕获未处理异常，记录到 `~/.aica/error.log`，显示通用错误对话框
    - _Requirements: 5.5_

- [ ] 9. 最终检查点
  - 确保所有测试通过，如有问题请告知。

---

## Notes

- 标有 `*` 的子任务为可选测试任务，可跳过以加快 MVP 进度
- 属性测试使用 Hypothesis 库，每个属性最少运行 100 次
- 所有属性测试均在 `tests/` 目录下，文件名以 `test_` 开头
- Windows 通知优先使用 `win10toast` 库（需加入 requirements.txt），若不可用则降级为 `QMessageBox`
