# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 打包配置
构建单 exe 文件：python -m PyInstaller build.spec
"""

# SPECPATH 是 spec 文件所在目录
PROJECT_DIR = SPECPATH

# 与 翻译助手.spec 保持一致的排除列表：仅保留 QtCore/QtGui/QtWidgets/QtSvg
EXCLUDES = [
    'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineCore',
    'PySide6.QtWebEngineQuick', 'PySide6.QtWebChannel',
    'PySide6.QtCharts', 'PySide6.QtDataVisualization',
    'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets',
    'PySide6.QtSpatialAudio',
    'PySide6.QtSensors', 'PySide6.QtTextToSpeech',
    'PySide6.QtVirtualKeyboard', 'PySide6.QtSql', 'PySide6.QtTest',
    'PySide6.QtSerialPort', 'PySide6.QtSerialBus',
    'PySide6.QtRemoteObjects', 'PySide6.QtScxml', 'PySide6.QtStateMachine',
    'PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtQuick3D',
    'PySide6.QtQml', 'PySide6.Qt3DCore', 'PySide6.Qt3DRender',
    'PySide6.Qt3DInput', 'PySide6.Qt3DLogic', 'PySide6.Qt3DAnimation',
    'PySide6.Qt3DExtras',
    'PySide6.QtBluetooth', 'PySide6.QtNfc',
    'PySide6.QtPositioning', 'PySide6.QtLocation',
    'PySide6.QtWebSockets', 'PySide6.QtNetworkAuth', 'PySide6.QtHttpServer',
    'PySide6.QtHelp', 'PySide6.QtDesigner', 'PySide6.QtUiTools',
    'PySide6.QtOpenGL', 'PySide6.QtOpenGLWidgets',
    'PySide6.QtPdf', 'PySide6.QtPdfWidgets',
    'PySide6.QtSvgWidgets', 'PySide6.QtGraphs', 'PySide6.QtGraphsWidgets',
    'PySide6.QtShaderTools', 'PySide6.QtCoap', 'PySide6.QtMqtt',
    'PySide6.QtDBus', 'PySide6.QtPrintSupport', 'PySide6.QtNetwork',
]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        # 应用图标资源（HTML UI 已移除，原生控件不再需要）
        ('assets/icon.png', 'assets'),
        ('assets/icon_light.png', 'assets'),
    ],
    hiddenimports=[
        'PySide6.QtSvg',
        'requests',
        'docx',
        'PyPDF2',
        'pyperclip',
        'pynput',
        'pynput.keyboard._win32',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)

# 精简 PySide6 钩子收集的运行库/资源（与 翻译助手.spec 一致）
_DROP_BIN = (
    'opengl32sw', 'qt6quick', 'qt6qml', 'qt6pdf', 'qt6virtualkeyboard',
    'qt6opengl', 'qt6network', 'qdirect2d', 'qwebp', 'qtiff',
)
a.binaries = [b for b in a.binaries
              if not any(p in b[0].lower().replace('\\', '/') for p in _DROP_BIN)]
a.datas = [d for d in a.datas if not d[0].lower().endswith('.qm')]

pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='TranslatorApp',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # 无控制台窗口
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='assets/icon.ico',  # 应用图标
)
