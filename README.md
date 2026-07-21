# 翻译助手 / Translator Assistant

一个常驻桌面的 Windows 悬浮翻译工具：划词、截图 OCR、剪贴板监听，云端 DeepSeek 与本地 Ollama 双引擎流式翻译。

*A floating desktop translator for Windows: selection grab, screenshot OCR, and clipboard monitoring, with streaming translation via DeepSeek (cloud) or Ollama (local).*

> ⚠️ 目前仅支持 Windows（依赖 DWM 亚克力特效、Win32 热键与剪贴板行为）。
> Windows-only for now (DWM acrylic, Win32 hotkeys & clipboard behavior).

---

## 功能特性 / Features

- 🌐 **双翻译引擎**：OpenAI 兼容 API（DeepSeek / OpenAI / 通义 / 智谱 / Kimi / Groq …）+ Ollama 本地模型，SSE / NDJSON 流式输出
- 🖱️ **划词翻译**：模拟 Ctrl+C 抓取任意应用选中文本并即时翻译
- 📷 **截图翻译**：区域截图 + Ollama 视觉模型 OCR 后翻译
- 📋 **剪贴板监听**：自动监听剪贴板变化并翻译新文本
- 📄 **文档翻译**：支持 `.txt`、`.docx`（Word）、`.pdf` 三种格式，解析后送入当前翻译引擎（所有引擎均支持）
- 🕘 **历史记录**：最近 50 条，JSON 存储 + JPEG 缩略图
- 🎨 **深色 / 浅色主题**，DWM 亚克力毛玻璃窗口
- 🧷 **系统托盘**常驻、单实例互斥锁
- ⌨️ **全局热键**可热重载（pynput）

### 默认热键 / Hotkeys

| 功能 Action | 默认快捷键 Default Hotkey |
| --- | --- |
| 划词翻译 Selection translate | `Ctrl+Alt+1` |
| 截图翻译 Screenshot translate | `Ctrl+Alt+2` |
| 剪贴板监听开关 Toggle clipboard monitor | `Ctrl+Alt+3` |

热键可在设置界面中修改并即时生效（无需重启）。
*Hotkeys are configurable in Settings and hot-reload without restart.*

## 截图 / Screenshots

<!-- TODO: 在 docs/screenshots/ 添加应用截图后更新此处
     TODO: add screenshots under docs/screenshots/ and update this section -->

*（待补充 / Coming soon）*

## 环境要求 / Requirements

- Windows 10 / 11
- Python 3.10+
- 可选 Optional:
  - **DeepSeek API Key** — 云端翻译
  - **Ollama** — 本地翻译模型与截图 OCR 视觉模型

## 支持的文件格式 / Supported File Formats

文档翻译功能（点击「文档」按钮或在输入框 Ctrl+V 粘贴文件）支持以下格式：

| 格式 | 扩展名 | 解析引擎 | 备注 |
|---|---|---|---|
| 纯文本 | `.txt` | 内置（UTF-8 / 系统编码回退） | 直接读取 |
| Word 文档 | `.docx` | python-docx | 含表格文字提取 |
| PDF | `.pdf` | PyPDF2 | 逐页提取文字 |

> 文档解析在本地完成，与翻译引擎无关——无论选择 OpenAI 兼容端点还是 Ollama 均可使用。

*Document parsing runs locally and is engine-agnostic — works with both OpenAI-compatible and Ollama backends.*

## 快速开始 / Quick Start

```bash
pip install -r requirements.txt
python main.py
```

## 打包为 exe / Build Executable

使用 PyInstaller（配置见 `build.spec`）：

```bash
python build.py
```

产物输出到 `dist/` 目录。/ Output goes to `dist/`.

## 配置 / Configuration

- 配置文件：`%APPDATA%\TranslatorApp\config.json`
  - 在应用的设置界面中填写 **DeepSeek API Key** 与选择模型；
    或直接编辑配置 JSON。
- Ollama：确保本地 Ollama 服务运行（默认 `http://localhost:11434`），
  在设置中选择本地模型与 OCR 视觉模型。
- 历史记录：`%APPDATA%\TranslatorApp\` 下的历史 JSON 与 `history_images/`
- 日志：`~/.translator-app/logs/app.log`
- 临时截图：`%TEMP%\translator-app\`

## 项目结构 / Project Structure

```
translator-app/
├── main.py            # 应用入口 / Entry point
├── config.py          # 配置读写 / Config load & save
├── utils.py           # 工具函数 / Utilities
├── backend/           # 翻译后端（DeepSeek / Ollama / OCR）/ Backends
├── ui/                # PySide6 界面（主窗口、设置、历史、主题）/ UI
├── assets/            # 图标等资源 / Icons & assets
├── tools/             # 图标生成脚本 / Icon generation scripts
├── build.py           # 打包入口 / Build entry
├── build.spec         # PyInstaller 配置 / PyInstaller spec
└── requirements.txt
```

## 路线图 / Roadmap

- [x] OpenAI 兼容接口（任意 OpenAI-compatible endpoint）
- [x] 任务取消机制（快速连续翻译自动打断旧请求）
- [x] 思考模式开关（全局，默认关闭以加速翻译）
- [ ] SQLite 历史存储（替代 JSON）
- [ ] 字幕 / 文档批量翻译流水线
- [ ] 界面国际化（i18n）
- [ ] CI 自动构建与发布 Releases

## 贡献 / Contributing

欢迎 Issue 与 Pull Request！提交前请确保：

1. 代码可通过 `python -m py_compile` 语法检查；
2. 不包含任何本地绝对路径或个人配置；
3. 新功能附简要说明。

*Issues and PRs are welcome. Please keep the tree free of local absolute paths and personal config.*

## 许可证 / License

[MIT](LICENSE) © 翻译助手 contributors
