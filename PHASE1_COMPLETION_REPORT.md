# 阶段一任务完成报告

> 项目：电子数据取证工具集成系统
> 阶段：安全止血与工程基建
> 完成日期：2026-11-30
> 对应计划：`PROJECT_PLAN.md` 阶段一（1-1 至 1-8）

## 一、阶段结论

阶段一的代码与工程基线已完成本地验证：认证、授权、证据路径、上传安全、外部工具参数约束、测试与 CI 配置均已落地。

本轮共建立 **38 个自动化测试用例**，全部通过；后端语句覆盖率为 **41.37%**，达到 CI 当前设定的 40% 基线。关键安全检查、Python 编译检查和差异空白检查均通过。

需要说明：本轮完成的是“安全底座 + 可运行壳子”，不是完整的取证平台。外部工具真实执行、证据链防篡改、跨工具时间线、AI 辅助分析等属于后续阶段。

## 二、任务完成情况

| 任务 | 状态 | 主要交付 | 验证结果 |
|---|---|---|---|
| 1-1 修复审计操作人伪造 | 已完成 | 新增 `get_actor()`，审计操作人统一来自 JWT；新增可信代理配置 | 伪造 `X-Forwarded-For` 不能改变 operator |
| 1-2 证据路径沙箱 | 已完成 | 新增路径规范化与根目录约束；登记接口仅接受 `storage/incoming` 内文件 | 外部路径、父目录穿越被拒绝并返回 403 |
| 1-3 上传加固 | 已完成 | 文件名消毒、1 MiB 分块写入、边写边算 SHA-256、超限清理 | Windows 路径穿越被消毒；超限上传返回 413 且不残留文件 |
| 1-4 JWT 与运行模式强校验 | 已完成 | 取消 desktop 免认证；拒绝空、短及已知默认密钥；Docker 不再内置密钥 | 弱密钥配置测试通过；无凭证访问返回 401 |
| 1-5 实现 RBAC | 已完成 | 新增 admin/analyst/viewer 权限依赖并接入全部业务路由 | viewer 不能创建，analyst 不能删除，admin 可删除 |
| 1-6 外部工具参数白名单 | 已完成 | 六个外部适配器统一参数键、超时、枚举、路径校验 | 注入参数、任意 `extra_args`、空磁盘标识、Fiddler 脚本字符被拒绝 |
| 1-7 测试基线与 CI | 已完成 | pytest、异步测试、临时数据库、覆盖率、GitHub Actions | 38 个测试通过；CI 配置包含安装、lint、test、compile |
| 1-8 清理技术债 | 已完成 | 移除生产代码 Celery 残留与字段；增加 CANCELLED；迁移 User 模型；修正文档与依赖 | 生产代码无 `utcnow`、`celery_task_id`、Celery/Redis 配置残留 |

## 三、关键安全改进

### 1. 可信身份替代客户端伪造身份

原来审计日志使用客户端 IP 作为操作人，且直接信任 `X-Forwarded-For`。现在：

- `operator` 来自已验证 JWT 中的用户名。
- `ip_address` 作为独立字段保存。
- 默认不信任代理头；只有显式配置 `TRUST_PROXY_HEADERS=true` 才按受信任代理层数解析。

核心文件：

- `server/utils/client_context.py`
- `server/middleware/auth.py`
- `server/routers/cases.py`
- `server/routers/evidences.py`
- `server/routers/tasks.py`
- `server/routers/reports.py`

### 2. 证据文件不能任意读取或写入

原来本地证据登记可以提交任意文件路径。现在登记路径必须位于 `storage/incoming` 内，并通过 `resolve()` 规范化后校验根目录边界。

上传文件不再使用原始文件名直接拼接，而是：

1. 将 Windows/Unix 分隔符统一处理。
2. 仅保留 basename。
3. 替换危险字符。
4. 添加随机前缀。
5. 分块写入并实时限制大小。

核心文件：

- `server/utils/path_security.py`
- `server/routers/evidences.py`

### 3. 登录与授权成为强制边界

- 桌面模式不再绕过认证。
- 注册接口仅管理员可调用。
- 新用户默认角色为 viewer。
- 删除操作仅 admin 可执行。
- 案件、证据、报告、任务和工具接口全部要求有效 JWT。

核心文件：

- `server/middleware/rbac.py`
- `server/routers/auth.py`
- `server/config.py`

### 4. 外部工具不能接收任意参数

六个外部工具适配器现在共用参数校验规则，并增加各工具自己的约束：

- John the Ripper：哈希格式、单词表路径、会话名等约束。
- Volatility：插件白名单，移除任意 `extra_args`。
- TestDisk：镜像/输出路径、文件类型、磁盘标识约束。
- WinDbg：转储路径、线程号、地址、长度及自定义命令白名单。
- NetworkMiner：PCAP 路径、输出目录、网卡名约束。
- Fiddler：SAZ 路径、输出目录及脚本字符约束。

核心文件：

- `server/adapters/param_schema.py`
- `server/adapters/*_adapter.py`

## 四、工程与启动改进

### 本地密钥

新增 `launcher/bootstrap.py`：

- 本地启动时自动生成持久随机 JWT 密钥。
- 密钥保存为项目根目录 `.jwt_secret`。
- 已加入 `.gitignore`。
- 环境变量显式提供密钥时优先使用环境变量。

### 管理员初始化

新增 `python -m server.cli --username admin`：

- 密码至少 12 个字符。
- 两次输入密码必须一致。
- 数据库初始化、管理员创建、连接关闭在同一个事件 loop 内完成。

### 测试与 CI

新增：

- `pytest.ini`
- `tests/conftest.py`
- `tests/integration/`
- `tests/unit/`
- `system/requirements-dev.txt`
- `.github/workflows/ci.yml`

CI 在 push 和 pull request 时执行：

1. 安装运行与测试依赖。
2. 运行关键 Python lint 规则。
3. 运行测试并检查后端覆盖率不低于 40%。
4. 执行 `compileall` 编译检查。

## 五、验证证据

执行环境：Windows、Python 3.14.6。

| 检查 | 命令 | 结果 |
|---|---|---|
| 完整测试 | `python -m pytest` | 38 passed |
| 覆盖率 | `python -m pytest --cov=server --cov-report=term --cov-fail-under=40` | 41.37%，通过 |
| 关键 lint | `python -m ruff check --select E9,F63,F7,F82 server tests launcher` | All checks passed |
| 编译检查 | `python -m compileall -q server launcher` | 通过 |
| 差异空白检查 | `git diff --check` | 通过 |
| 弱密钥与默认值扫描 | 生产代码 grep | 仅保留弱密钥黑名单与测试，无默认密钥配置 |
| 旧任务框架扫描 | 生产代码 grep | 无 `utcnow`、`celery_task_id`、Celery/Redis 残留 |
| 登录页浏览器检查 | 启动隔离服务并访问 `/login.html` | 页面结构正确，无公开注册入口 |
| 错误登录 API | 不存在用户登录 | HTTP 401 |

## 六、使用方式

### 本地启动

```bash
python -m pip install -r system/requirements.txt
python launcher/web_launcher.py
```

或运行桌面入口：

```bash
python launcher/desktop_app.py
```

### 创建管理员

```bash
python -m server.cli --username admin
```

然后访问：

```text
http://127.0.0.1:8000/login.html
```

### Web 部署

必须由部署方提供至少 32 字符的随机 `JWT_SECRET`，不再使用默认密钥。反向代理场景下仅在代理会正确覆盖转发头时开启 `TRUST_PROXY_HEADERS`。

## 七、已知限制与后续工作

以下内容不应被表述为“已经完成”：

1. **外部工具未做真实端到端联调**：本轮验证了参数与命令构造安全，但未安装全部商业或大型取证工具逐项执行。
2. **500 MB 上传内存峰值未做实测**：代码采用 1 MiB 流式分块，但本轮没有进行 500 MB 实体文件的进程内存采样。
3. **GitHub Actions 尚未云端执行**：流水线配置已完成，本地执行了等价检查，但未推送仓库或创建 PR。
4. **浏览器验证为结构性验证**：登录页已在浏览器打开并检查可访问性树；当前内置浏览器未提供可见视口，因此没有生成截图。
5. **旧数据库不做破坏性迁移**：模型已移除 `celery_task_id`，但已有 SQLite 文件中的旧物理列不会被 `create_all()` 自动删除；新数据库不再创建该列。
6. **后续阶段尚未实现**：哈希链、Merkle 树、可信时间戳、证据封装、独立验证器、超级时间线和 AI 辅助研判。

## 八、下一步建议

按计划进入阶段二，优先实现证据链防篡改基础：

1. 定义证据链事件模型。
2. 实现 SHA-256 哈希链。
3. 实现 Merkle 根与批量校验。
4. 实现证据封包的导入、导出与验签。
5. 建立独立验证命令行工具。
6. 将验签结果接入案件详情与报告。

完成后，项目才具备从“工具集成壳子”向“可信取证系统”跃迁的核心差异化能力。
