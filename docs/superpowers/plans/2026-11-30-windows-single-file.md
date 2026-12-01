# Windows 单文件桌面打包实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将现有 FastAPI + pywebview 取证系统打包为双击运行、无命令行窗口的 Windows 单文件程序，并提供清晰的项目文件关系树。

**Architecture:** 继续复用 `launcher/desktop_app.py` 启动内置 Uvicorn 和 pywebview。新增统一运行时路径解析，使开发模式使用仓库根目录、冻结模式使用 `%LOCALAPPDATA%\ForensicsPlatform` 保存可变数据，并从 PyInstaller 解包目录读取前端资源。PyInstaller 只产出 `ForensicsPlatform.exe`，外部取证工具仍放在程序旁的 `tools` 目录。

**Tech Stack:** Python 3.14、PyInstaller 6.21、pywebview 6.2、FastAPI、Uvicorn、PowerShell/BAT、pytest。

**Spec:** 本次对话已批准的单文件方案：双击打开原生窗口；数据写入 `%LOCALAPPDATA%\ForensicsPlatform`；外部工具从 EXE 旁 `tools` 查找；增加图标、构建脚本、说明和文件关系树。

## Global Constraints

- 不提交 `.jwt_secret`、数据库、证据、签名私钥或真实案件数据。
- 单文件程序不得要求用户安装 Python。
- 冻结模式不得向 EXE 所在目录写入数据库、证据、报告、签名密钥或日志。
- 前端静态资源必须从 PyInstaller 解包目录读取。
- 外部工具不打入 EXE，保持 EXE 旁 `tools` 目录约定。
- 构建产物放在 `dist/`，不得提交。
- 必须实际构建 EXE，并验证健康检查、首页和原生窗口启动。

## Review Focus

- EXE 放在只读目录或 `Program Files` 时，首次启动仍能创建数据库和密钥。
- 从任意工作目录启动 EXE，都能找到前端、数据和外部工具。
- 单文件解包临时目录清理后，运行中的数据路径仍指向持久目录。
- 后端启动失败时，无控制台用户能看到错误提示而不是静默退出。
- 文件关系树必须区分源码、打包输入、构建产物和运行时数据。

---

### Task 1: 统一运行时路径并修复冻结资源定位

**Files:**
- Create: `server/runtime_paths.py`
- Create: `tests/unit/test_runtime_paths.py`
- Modify: `server/config.py`
- Modify: `server/main.py`
- Modify: `server/tools_config.py`
- Modify: `launcher/desktop_app.py`
- Modify: `launcher/web_launcher.py`

**Interfaces:**
- Produces: `get_bundle_dir() -> Path`、`get_app_dir() -> Path`、`get_data_dir() -> Path`。
- Consumes: 标准库 `sys`、`os`、`pathlib`。

- [ ] **Step 1: Write failing tests**

覆盖冻结/开发模式、`LOCALAPPDATA` 数据目录、bundle 静态目录、EXE 旁 tools 路径；先运行确认失败。

- [ ] **Step 2: Implement runtime path helpers**

`get_bundle_dir()` 在冻结时返回 `sys._MEIPASS`，开发时返回仓库根目录；`get_app_dir()` 在冻结时返回 EXE 父目录；`get_data_dir()` 在冻结时返回 `%LOCALAPPDATA%\ForensicsPlatform`，开发时返回仓库根目录。

- [ ] **Step 3: Wire paths into config, server and launchers**

数据库、存储、错误日志使用数据目录；静态资源使用 bundle 目录；外部工具使用 EXE 旁 `tools`。

- [ ] **Step 4: Run path tests and full suite**

Run: `python -m pytest -q`
Expected: 全部通过。

### Task 2: 完善桌面启动体验

**Files:**
- Modify: `launcher/desktop_app.py`
- Create: `tests/unit/test_desktop_contract.py`

**Interfaces:**
- Consumes: Task 1 的 `get_data_dir()`、`get_app_dir()`。

- [ ] **Step 1: Write failing desktop contract test**

检查无控制台错误提示、运行模式注入、数据目录初始化、窗口图标和关闭行为。

- [ ] **Step 2: Implement startup hardening**

设置 `RUN_MODE=desktop`、`DB_PATH`、`STORAGE_ROOT`；错误日志写数据目录；启动失败使用 Windows MessageBox；窗口加载 bundle 内图标。

- [ ] **Step 3: Run desktop tests**

Run: `python -m pytest -q tests/unit/test_desktop_contract.py`
Expected: 通过。

### Task 3: 更新 PyInstaller 单文件配置与图标

**Files:**
- Modify: `system/ForensicsPlatform.spec`
- Create: `system/app.svg`
- Create: `system/app.ico`
- Create: `system/version_info.txt`
- Modify: `system/requirements-dev.txt`
- Create: `tests/unit/test_packaging_contract.py`

**Interfaces:**
- Consumes: `launcher/desktop_app.py`、`web/`、Task 1–2 的冻结路径。

- [ ] **Step 1: Write failing packaging contract test**

检查 spec 使用单文件 EXE、`console=False`、图标/版本信息、web 数据、server/verifier 子模块和无 COLLECT 目录产物。

- [ ] **Step 2: Create icon and Windows version resource**

生成可编辑 SVG 源和多尺寸 ICO，并添加文件版本信息。

- [ ] **Step 3: Rewrite spec for one-file output**

使用 `collect_submodules` 补齐 server/verifier，保留 pywebview WinForms/EdgeChromium 隐藏导入，移除 COLLECT。

- [ ] **Step 4: Run packaging contract tests**

Run: `python -m pytest -q tests/unit/test_packaging_contract.py`
Expected: 通过。

### Task 4: 构建脚本与项目文件关系树

**Files:**
- Create: `system/build_exe.bat`
- Create: `PACKAGING.md`
- Create: `FILE_STRUCTURE.md`
- Modify: `.gitignore`

**Interfaces:**
- Consumes: Task 3 的 spec、图标和版本信息。

- [ ] **Step 1: Add build script**

检查 Python/PyInstaller，清理旧构建，执行 spec，输出 `dist\ForensicsPlatform.exe` 和体积。

- [ ] **Step 2: Write packaging guide**

说明构建、运行、数据位置、外部工具放置、备份和常见故障。

- [ ] **Step 3: Write file relationship tree**

用树状图和调用关系说明 launcher、server、web、integrity、verifier、alembic、tests、system、docs、dist 与运行时数据。

- [ ] **Step 4: Run diff check**

Run: `git diff --check`
Expected: 无空白错误。

### Task 5: 实际构建与启动验收

**Files:**
- Modify: `PHASE2_COMPLETION_REPORT.md`（追加打包验收状态）

**Interfaces:**
- Consumes: Task 1–4 的全部产物。

- [ ] **Step 1: Run full verification**

Run: `python -m pytest -q`、critical ruff、compileall。
Expected: 全部通过。

- [ ] **Step 2: Build EXE**

Run: `system\build_exe.bat`
Expected: 生成 `dist\ForensicsPlatform.exe`，无构建错误。

- [ ] **Step 3: Smoke-test frozen application**

启动 EXE，读取运行时日志取得端口，请求 `/health` 与 `/`，确认原生窗口标题存在，然后关闭本次启动的进程。

- [ ] **Step 4: Record evidence and limitations**

在完成报告中记录 EXE 路径、体积、启动时间、健康检查、首页、窗口标题和未覆盖项。
