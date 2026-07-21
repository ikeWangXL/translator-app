# 翻译助手 / Translator Assistant

一个常驻桌面的 Windows 悬浮翻译工具：划词、截图 OCR、剪贴板监听，云端 OpenAI 兼容 API 与本地 Ollama 双引擎流式翻译。

*A floating desktop translator for Windows: selection grab, screenshot OCR, and clipboard monitoring, with streaming translation via OpenAI-compatible API (cloud) or Ollama (local).*

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows)](https://github.com/ikeWangXL/translator-app)
[![Release](https://img.shields.io/github/v/release/ikeWangXL/translator-app?label=Release)](https://github.com/ikeWangXL/translator-app/releases)

> ⚠️ 目前仅支持 Windows（依赖 DWM 亚克力特效、Win32 热键与剪贴板行为）。
> *Windows-only for now (DWM acrylic, Win32 hotkeys & clipboard behavior).*

---

## 功能特性 / Features

| 功能 | 说明 |
|---|---|
| 🌐 **双翻译引擎** | OpenAI 兼容 API（DeepSeek / OpenAI / 通义 / 智谱 / Kimi / Groq …）+ Ollama 本地模型，SSE / NDJSON 流式输出 |
| 🔍 **截图 OCR** | 区域截图后识别图片文字并翻译。**默认 Windows 内置 OCR**（零配置），可选 Ollama 视觉模型 |
| 🖱️ **划词翻译** | 全局热键抓取任意应用选中文本，即时翻译 |
| 📋 **剪贴板监听** | 自动监听剪贴板变化并翻译新文本 |
| 📄 **文档翻译** | 支持 `.txt`、`.docx`（Word）、`.pdf`，解析后送入当前翻译引擎 |
| ⭐ **翻译收藏** | 无上限收藏，支持关键词搜索、图片缩略图、导出 Markdown / CSV |
| 🕘 **历史记录** | 最近 50 条，JSON 存储 + JPEG 缩略图 |
| 🧠 **智能目标语言** | 源文已是目标语言时自动转译（英 ⇄ 中），避免「中译中」 |
| 💭 **思考模式** | 全局开关（默认关闭），关闭后大幅加速 Ollama 翻译 |
| 🔒 **API Key 加密** | Windows DPAPI 加密存储，密钥绑定当前用户账户 |
| ❌ **任务取消** | 新翻译请求自动打断旧 SSE 流，防止并发串字 |
| 🎨 **双主题** | 深色「乌木」/ 浅色「宣纸」，DWM 亚克力毛玻璃窗口 |
| 🧷 **系统托盘** | 常驻托盘、单实例互斥锁、窗口置顶 |
| ⌨️ **全局热键** | 可热重载（pynput），在设置界面中修改即时生效 |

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
  - **OpenAI 兼容 API Key**（DeepSeek / OpenAI / 通义 …）— 云端翻译
  - **Ollama** — 本地翻译模型；截图 OCR 视觉模型（可选，默认用 Windows 内置 OCR）

## 支持的文件格式 / Supported File Formats

文档翻译功能（点击「文档」按钮或在输入框 Ctrl+V 粘贴文件）支持以下格式：

| 格式 | 扩展名 | 解析引擎 | 备注 |
|---|---|---|---|
| 纯文本 | `.txt` | 内置（UTF-8 / 系统编码回退） | 直接读取 |
| Word 文档 | `.docx` | python-docx | 含表格文字提取 |
| PDF | `.pdf` | PyPDF2 | 逐页提取文字 |

> 文档解析在本地完成，与翻译引擎无关——无论选择 OpenAI 兼容端点还是 Ollama 均可使用。
> *Document parsing runs locally and is engine-agnostic — works with both OpenAI-compatible and Ollama backends.*

## OCR 引擎 / OCR Engine

截图翻译的 OCR 识别支持两种引擎：

| 引擎 | 配置 | 说明 |
|---|---|---|
| **Windows 内置 OCR**（默认） | 无需配置 | Windows 10/11 系统自带 OCR 引擎，支持 25+ 语言，零安装 |
| **Ollama 视觉模型**（可选） | 设置 → Ollama → 启用开关 → 选择模型 | 需拉取视觉模型（如 `qwen3-vl`），质量更高 |

在设置面板 Ollama 区块中切换。无论选择哪个引擎，另一个都会在失败时自动兜底。
*Toggle in Settings → Ollama section. Either engine auto-falls-back to the other on failure.*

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

产物输出到 `dist/` 目录。/ *Output goes to `dist/`.*

## 配置 / Configuration

- **配置文件**：`%APPDATA%\TranslatorApp\config.json`
  - 在应用的 **设置界面** 中填写 API Key 与选择模型；或直接编辑配置 JSON。
  - API Key 以 Windows DPAPI 加密存储（`dpapi:` 前缀密文），仅当前 Windows 用户可解密。
- **Ollama**：确保本地 Ollama 服务运行（默认 `http://localhost:11434`），在设置中选择翻译模型与 OCR 视觉模型。
- **历史记录**：`%APPDATA%\TranslatorApp\history.json`（最近 50 条），缩略图存储于 `history_images/`
- **收藏**：`%APPDATA%\TranslatorApp\favorites.json`（无上限），收藏图片存储于 `favorites_images/`
- **日志**：`%APPDATA%\TranslatorApp\logs\`
- **临时截图**：`%TEMP%\translator-app\`

## 项目结构 / Project Structure

```
translator-app/
├── main.py                # 应用入口 / Entry point
├── config.py              # 配置读写 + DPAPI 加密 / Config load & save + encryption
├── utils.py               # 工具函数 / Utilities
├── backend/               # 后端
│   ├── bridge.py          # Qt Bridge（信号/槽调度中心） / Signal/slot dispatch hub
│   ├── pipeline.py        # 翻译管线编排（纯逻辑，可直接单测） / Translation pipeline
│   ├── translator.py      # 翻译引擎（OpenAI 兼容 + Ollama） / Translation engines
│   ├── ocr.py             # OCR 引擎（Windows 内置 + Ollama 视觉模型） / OCR engines
│   ├── history.py         # 历史记录存储 / History store
│   ├── favorites.py       # 收藏存储 / Favorites store
│   └── document_parser.py # 文档解析（.txt / .docx / .pdf） / Document parser
├── ui/                    # PySide6 界面
│   ├── main_panel.py      # 主面板（标题栏 + 输入区 + 结果区） / Main panel
│   ├── titlebar.py        # 自定义标题栏 / Custom title bar
│   ├── widgets.py         # 基础控件（按钮/开关/输入区/Toast） / Base widgets
│   ├── theme.py           # 调色板 & 视觉常量 / Palettes & visual constants
│   ├── styles.py          # QSS 样式生成 / QSS builder
│   ├── icons.py           # SVG 图标 & 渲染 / SVG icons & renderer
│   ├── overlay.py         # 截图选区覆盖层 / Screenshot overlay
│   ├── lightbox.py        # 图片查看器 / Image viewer
│   ├── history.py         # 历史/收藏面板 / History & favorites panel
│   └── settings.py        # 设置面板 / Settings panel
├── tests/                 # 单元测试（pytest，32 个用例） / Unit tests
├── assets/                # 图标等资源 / Icons & assets
├── tools/                 # 图标生成脚本 / Icon generation scripts
├── build.py               # 打包入口 / Build entry
├── build.spec             # PyInstaller 配置 / PyInstaller spec
└── requirements.txt
```

## 路线图 / Roadmap

- [x] OpenAI 兼容接口（任意 OpenAI-compatible endpoint）
- [x] 任务取消机制（快速连续翻译自动打断旧请求）
- [x] 思考模式开关（全局，默认关闭以加速翻译）
- [x] Windows 本地 OCR 兜底（系统内置，零配置）
- [x] 翻译收藏系统（搜索 / MD+CSV 导出 / 图片缩略图）
- [x] 双主题图标（暗色/亮色，随主题自动切换）
- [x] API Key 加密（Windows DPAPI）
- [x] UI 重构（native.py 2177 行 → 9 个模块 < 700 行）
- [x] Bridge 逻辑下沉重构 → TranslationPipeline（纯逻辑可单测）
- [~] 字幕 / 文档批量翻译流水线（暂缓）
- [~] CI 自动构建与发布 Releases（暂缓）

## 贡献 / Contributing

欢迎 Issue 与 Pull Request！提交前请确保：

1. 代码可通过 `python -m py_compile` 语法检查；
2. 不包含任何本地绝对路径或个人配置；
3. 新功能附简要说明。

*Issues and PRs are welcome. Please keep the tree free of local absolute paths and personal config.*

## 许可证 / License

[MIT](LICENSE) © 翻译助手 contributors
