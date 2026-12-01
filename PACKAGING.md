# Windows 单文件程序打包

## 产物与运行方式

构建得到 `dist\ForensicsPlatform.exe`。将 EXE 放到任意有读写权限的目录，双击即可打开原生桌面窗口；用户不需要安装 Python，也不会出现命令行窗口。程序内置后端并自动选择 `127.0.0.1:8000–8019` 中的可用端口。

首次启动时，登录页会显示“首次使用”，用于创建本机管理员账号（密码至少 12 位）。启动器会生成一次性随机初始化凭证，只注入原生窗口；后端同时校验本机 Host/Origin，网页部署模式不能调用。请妥善保管密码，丢失后不能通过公开注册重置。

## 构建环境

- Windows 10/11 x64
- Python 3.12+，建议使用与开发验证一致的 Python 3.14
- Microsoft Edge WebView2 Runtime（Windows 11 通常已安装）
- 可访问的 Python 包源

在项目根目录执行：

```bat
python -m pip install -r system\requirements.txt -r system\requirements-dev.txt
system\build_exe.bat
```

脚本会检查 Python 和 PyInstaller，清理旧的 `build\` 与目标 EXE，然后输出：

```text
dist\ForensicsPlatform.exe
```

构建输入由 `system\ForensicsPlatform.spec` 管理，包含启动器、`server`、`verifier`、`alembic`、`web`、图标和 Windows 版本信息。当前没有配置代码签名，也未启用 UPX，以减少压缩造成的兼容性问题。

## 数据与文件位置

冻结后的程序严格区分三类目录：

| 类型 | 位置 | 内容 |
|------|------|------|
| 程序目录 | EXE 所在目录 | `ForensicsPlatform.exe`、可选 `tools\` |
| 解包目录 | PyInstaller 临时目录 | 只读的 `web\`、`alembic\` 等运行资源 |
| 持久数据 | `%LOCALAPPDATA%\ForensicsPlatform` | 数据库、存储、签名密钥、日志 |

持久数据目录结构：

```text
%LOCALAPPDATA%\ForensicsPlatform\
├── forensics.db
├── .jwt_secret
├── .instance.lock         # 单实例锁，进程退出后由操作系统释放
├── error.log
├── storage\
│   ├── evidences\
│   ├── reports\
│   ├── temp\
│   └── incoming\
└── integrity\              # 本地签名密钥等（如已使用）
```

因此把 EXE 放在只读目录不会妨碍首次初始化；升级或搬迁 EXE 也不需要复制数据库。清理 PyInstaller 解包目录不会删除案件数据。开发模式仍使用项目根目录，不会自动迁移开发数据库到用户数据目录。

备份时关闭程序，备份整个 `%LOCALAPPDATA%\ForensicsPlatform`。其中 `.jwt_secret` 和 `integrity` 含敏感密钥，应与数据库一样限制访问，不要提交到 Git 或随公开封存包分发。

## 外部取证工具

外部工具不打入 EXE。将工具放在 EXE 旁的 `tools\`，保持以下相对路径：

```text
ForensicsPlatform.exe
tools\
├── Fiddler\Fiddler.exe
├── Volatility3\vol.exe
├── WinDbg\cdb.exe
├── john\run\john.exe
├── NetworkMiner\NetworkMiner.exe
└── testdisk\testdisk_win.exe
```

也可用环境变量 `FORENSICS_TOOLS_DIR` 指向其他工具根目录。未放置外部工具时，内置工具和完整性功能仍可使用，对应外部工具会显示未安装。

## 常见故障

- **没有弹出窗口**：查看 `%LOCALAPPDATA%\ForensicsPlatform\error.log`；确认 Edge WebView2 Runtime 已安装。
- **提示程序已经运行**：程序只允许一个桌面实例；请使用已有窗口，不要重复启动。
- **提示服务器启动超时**：检查日志中的详细堆栈，确认 `8000–8019` 没有被防火墙或其他程序完全占用。
- **外部工具不可用**：核对 EXE 旁的 `tools` 路径；不要只在仓库的 `tools` 目录放置工具后单独拷贝 EXE。
- **登录页无法打开**：确认 EXE 已完整解包启动，暂未退出；安全软件可能拦截无签名的 PyInstaller 程序。
- **忘记管理员密码**：不要直接删除数据库，这会丢失案件记录。保留数据目录并请开发人员通过受控本地维护流程处理。

## 验收建议

1. 在没有 Python 的 Windows 用户上双击 EXE。
2. 首次启动创建管理员并登录，关闭后再次启动确认账号和数据仍在。
3. 从不同工作目录、只读程序目录各启动一次。
4. 核对 `%LOCALAPPDATA%\ForensicsPlatform` 中的数据库和日志，程序目录不应出现新的数据文件。
5. 分别验证内置工具、外部工具和案件封存/离线验证流程。
