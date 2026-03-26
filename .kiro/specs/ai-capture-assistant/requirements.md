# Requirements Document

## Introduction

AI 集成助手 (AICA) 是一款面向云产品集成工程师的轻量化截图与 AI 分析工具。用户通过全局热键 `Alt+A` 唤起截图遮罩层，框选 IM 工具（微信/钉钉等）中的对话截图，点击"智能总结"后由 AI 视觉模型提取结构化字段（任务描述、协作平台、群聊名称、工单类型、客户环境），并将结果以制表符分隔格式写入剪贴板，方便一键粘贴至多维表格。

## Glossary

- **AICA**: AI Capture Assistant，本系统的简称
- **Overlay**: 截图遮罩层，全屏半透明黑色蒙版
- **SelectionRect**: 用户鼠标拖拽划定的矩形选区
- **Toolbar**: 浮动工具栏，在选区右下角弹出
- **AIWorker**: 负责异步调用 AI API 的后台线程组件
- **SiliconFlow_API**: 硅基流动提供的 OpenAI 兼容视觉接口
- **StructuredResult**: AI 返回并解析后的 5 字段结构化数据
- **TabRow**: 以制表符 `\t` 分隔的单行字符串，用于粘贴至多维表格

---

## Requirements

### Requirement 1: 全局热键唤起截图

**User Story:** 作为云产品集成工程师，我希望通过全局热键 `Alt+A` 随时唤起截图工具，以便在不切换窗口的情况下快速捕获 IM 对话内容。

#### Acceptance Criteria

1. WHEN 用户在任意前台应用中按下 `Alt+A`，THE AICA SHALL 在所有显示器上叠加全屏半透明黑色遮罩层（不透明度 0.3）。
2. WHEN Overlay 已激活，THE AICA SHALL 将鼠标光标变为十字准星样式。
3. WHEN Overlay 已激活时用户再次按下 `Alt+A` 或按下 `Esc`，THE AICA SHALL 关闭 Overlay 并恢复正常状态。
4. THE AICA SHALL 在多显示器环境下正确覆盖所有屏幕。
5. THE AICA SHALL 在高 DPI（HiDPI）显示器上正确缩放，不出现模糊或坐标偏移。

---

### Requirement 2: 鼠标拖拽选区

**User Story:** 作为工程师，我希望通过鼠标拖拽在遮罩层上划定矩形选区，以便精确框选需要分析的截图内容。

#### Acceptance Criteria

1. WHEN 用户在 Overlay 上按下鼠标左键并拖拽，THE AICA SHALL 实时绘制矩形 SelectionRect，选区内区域高亮显示（透明，露出底层内容）。
2. WHEN 用户拖拽时，THE AICA SHALL 实时更新 SelectionRect 的边界坐标。
3. IF 用户拖拽距离小于 5 像素，THEN THE AICA SHALL 忽略本次选区操作，不弹出 Toolbar。
4. THE AICA SHALL 支持从任意方向（左上→右下、右下→左上等）拖拽形成有效选区。

---

### Requirement 3: 浮动工具栏

**User Story:** 作为工程师，我希望在完成选区后看到操作工具栏，以便选择后续动作（AI 分析、保存或取消）。

#### Acceptance Criteria

1. WHEN 用户释放鼠标左键且 SelectionRect 有效，THE AICA SHALL 在选区右下角弹出 Toolbar，包含"智能总结"、"保存"、"取消"三个按钮。
2. THE Toolbar SHALL 采用深色主题样式。
3. WHEN 用户点击"取消"按钮，THE AICA SHALL 关闭 Overlay 和 Toolbar，恢复正常状态。
4. WHEN 用户点击"保存"按钮，THE AICA SHALL 将 SelectionRect 内的图像保存为 PNG 文件到本地，并提示保存路径。
5. WHEN Toolbar 显示时用户按下 `Esc`，THE AICA SHALL 关闭 Overlay 和 Toolbar。

---

### Requirement 4: AI 智能总结

**User Story:** 作为工程师，我希望点击"智能总结"后 AI 自动分析截图并提取结构化字段，以便减少手动录入工单信息的时间。

#### Acceptance Criteria

1. WHEN 用户点击"智能总结"按钮，THE AICA SHALL 将"智能总结"按钮切换为 Loading 状态（显示旋转图标），并禁用该按钮防止重复点击。
2. WHEN 用户点击"智能总结"按钮，THE AIWorker SHALL 将 SelectionRect 内的图像裁剪并编码为 Base64 格式。
3. WHEN Base64 图像准备完毕，THE AIWorker SHALL 通过 `requests` 异步调用 SiliconFlow_API，携带预设 Prompt 和图像数据。
4. THE AIWorker SHALL 在独立线程（QThread 或 QRunnable）中执行 API 调用，不阻塞 UI 主线程。
5. WHEN SiliconFlow_API 返回成功响应，THE AICA SHALL 解析响应并提取 5 个字段：任务描述（100字内）、协作平台、协作群聊、工单类型、客户环境。
6. WHEN 解析成功，THE AICA SHALL 将 5 个字段以制表符 `\t` 拼接为 TabRow 并写入系统剪贴板。
7. WHEN 剪贴板写入成功，THE AICA SHALL 弹出系统通知提示"已生成表格行，可直接粘贴"。
8. WHEN AI 分析完成（无论成功或失败），THE AICA SHALL 恢复"智能总结"按钮为可点击状态。

---

### Requirement 5: 错误处理与异常恢复

**User Story:** 作为工程师，我希望在 API 调用失败或异常时收到明确提示，而不是程序直接崩溃，以便了解问题并重试。

#### Acceptance Criteria

1. IF SiliconFlow_API 请求超时（超过 30 秒），THEN THE AICA SHALL 显示错误提示"请求超时，请检查网络后重试"，并恢复按钮状态。
2. IF SiliconFlow_API 返回非 200 状态码，THEN THE AICA SHALL 显示错误提示，包含状态码信息，并恢复按钮状态。
3. IF AI 返回内容无法解析为 5 个字段，THEN THE AICA SHALL 将原始 AI 返回文本写入剪贴板，并提示用户"AI 返回格式异常，已将原始内容写入剪贴板"。
4. IF 截图区域图像过大（超过 4MB Base64 编码），THEN THE AICA SHALL 自动压缩图像后重试，压缩比例不低于 50%。
5. THE AICA SHALL 在任何异常情况下保持程序运行，不直接退出。

---

### Requirement 6: AI Prompt 与字段规范

**User Story:** 作为工程师，我希望 AI 提取的字段符合预定义规范，以便直接粘贴至多维表格而无需二次编辑。

#### Acceptance Criteria

1. THE AIWorker SHALL 使用固定 Prompt：角色为"资深运维集成专家"，目标为提取 5 个字段并以制表符分隔。
2. THE AICA SHALL 约束工单类型字段值为以下枚举之一：业务、技术、排查、培训。
3. THE AICA SHALL 约束客户环境字段值为以下枚举之一：未知、生产、测试。
4. THE AICA SHALL 约束任务描述字段长度不超过 100 字。
5. WHEN AI 返回的工单类型或客户环境不在枚举范围内，THE AICA SHALL 将该字段设为对应枚举的默认值（工单类型默认"技术"，客户环境默认"未知"）。
