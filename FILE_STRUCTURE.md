# 项目文件关系树

本仓库由桌面/网页启动器、FastAPI 后端、单文件前端、可信证据链模块、离线验证器和构建系统组成。下图区分源码、打包输入、构建产物和用户运行时数据。

## 1. 源码总览

```text
Integration_project/
├── launcher/                       # 启动层
│   ├── desktop_app.py              # 单文件 EXE 入口：内置 Uvicorn + pywebview
│   ├── web_launcher.py             # 浏览器模式入口
│   ├── bootstrap.py                # 本地 JWT 密钥生成与持久化
│   ├── start.bat                   # 开发环境一键启动
│   └── start.vbs                   # 无控制台开发启动
│
├── server/                         # 后端与可信证据链
│   ├── main.py                     # FastAPI app、路由注册、静态资源、生命周期
│   ├── config.py                   # 环境变量、数据库/存储/认证配置
│   ├── runtime_paths.py            # 开发、bundle、EXE、用户数据目录解析
│   ├── tools_config.py             # EXE 旁 tools 外部工具定位
│   ├── cli.py                      # 开发/部署环境管理员维护命令
│   ├── models/
│   │   ├── database.py             # 异步数据库引擎与会话
│   │   ├── user.py                 # 用户与角色
│   │   ├── case.py                 # 案件
│   │   ├── evidence.py             # 证据与 SHA-256
│   │   ├── task.py                 # 取证任务与进度
│   │   ├── report.py               # 报告
│   │   ├── audit_log.py            # 只追加审计日志
│   │   ├── case_seal.py            # 案件封存状态
│   │   └── setup_state.py          # 首次初始化唯一哨兵
│   ├── routers/
│   │   ├── auth.py                 # 登录、管理员创建、桌面首次初始化
│   │   ├── cases.py                # 案件 API
│   │   ├── evidences.py            # 证据 API
│   │   ├── tasks.py                # 任务 API
│   │   ├── reports.py              # 报告 API
│   │   ├── tools.py                # 工具目录 API
│   │   ├── integrity.py            # 审计链、封存、签名、时间戳 API
│   │   └── error_handlers.py       # 统一错误响应
│   ├── services/
│   │   ├── auth_service.py         # 密码哈希、认证、JWT
│   │   ├── case_service.py         # 案件业务
│   │   ├── task_service.py         # 后台任务编排与封存守卫
│   │   ├── report_service.py       # 报告与法律完整性文书
│   │   └── logging.py              # 日志配置
│   ├── integrity/
│   │   ├── canonical.py            # 规范 JSON 编码
│   │   ├── chain.py                # SHA-256 追加式审计链
│   │   ├── merkle.py               # Merkle 树与包含证明
│   │   ├── crypto.py               # SM2/SM3 签名验签
│   │   ├── keys.py                 # 本地密钥管理与进程间锁
│   │   ├── seal.py                 # 案件封存、只读守卫、证据一致性校验
│   │   ├── package.py              # 自包含 ZIP 数字封存包
│   │   ├── tsa.py                  # RFC 3161 时间戳策略
│   │   └── templates.py            # 法律 HTML 文书模板
│   ├── adapters/
│   │   ├── base_adapter.py         # 工具适配器接口
│   │   ├── tool_params.py          # 外部工具参数白名单
│   │   └── *_adapter.py            # 16 个取证工具适配器
│   ├── middleware/
│   │   ├── auth.py                 # JWT 认证与公开端点边界
│   │   └── rbac.py                 # admin/analyst/viewer 权限
│   └── utils/                      # 哈希、路径安全、客户端上下文
│
├── verifier/                       # 独立离线验证器
│   ├── core.py                     # 封存包、审计链、Merkle、签名验证
│   ├── tsa.py                      # 时间戳与证书链验证
│   └── __main__.py                 # python -m verifier 命令行入口
│
├── alembic/                        # 数据库迁移
│   ├── env.py
│   └── versions/                   # 空库与旧审计库迁移
├── alembic.ini
│
├── web/                            # 单文件前端，无需 npm
│   ├── index.html                  # 仪表盘、案件、证据、工具、任务、报告、证据链
│   ├── login.html                  # 登录与桌面首次管理员初始化
│   └── favicon.ico                 # 窗口与网页图标
│
├── tests/
│   ├── integration/                # API、认证、RBAC、证据安全、封存回归
│   ├── integrity/                  # 审计链、签名、封存包、迁移、TSA、验证器
│   └── unit/                       # 路径、启动器、打包、工具参数等契约
│
├── system/                         # 构建输入
│   ├── requirements.txt            # 运行依赖
│   ├── requirements-dev.txt        # 测试、lint、PyInstaller
│   ├── ForensicsPlatform.spec      # Windows 单文件 EXE 配置
│   ├── build_exe.bat               # 一键构建脚本
│   ├── app.svg                     # 可编辑图标源
│   ├── app.ico                     # EXE 图标
│   └── version_info.txt            # Windows 文件版本信息
│
├── tools/
│   └── README.txt                  # 外部工具放置约定；实际 EXE 不纳入 Git
│
├── docs/
│   ├── superpowers/plans/          # 实施计划
│   └── superpowers/specs/          # 设计说明（如有）
│
├── Dockerfile                      # 网页版容器构建
├── nginx.conf                      # 网页版反向代理
├── pytest.ini
├── .gitignore
├── README.md
├── ARCHITECTURE.md
├── DEPLOY.md
├── PROJECT_PLAN.md
├── PACKAGING.md                    # 单文件构建、运行、备份与故障说明
├── PHASE2_COMPLETION_REPORT.md     # 阶段二与 EXE 验收记录
└── FILE_STRUCTURE.md               # 本文件
```

## 2. 启动与请求关系

```text
ForensicsPlatform.exe
  └─ launcher/desktop_app.py
       ├─ launcher/bootstrap.py ────────────────> 用户数据目录/.jwt_secret
       ├─ 后台线程 Uvicorn
       │    └─ server/main.py:app
       │         ├─ AuthMiddleware → RBAC
       │         ├─ routers/auth.py → services/auth_service.py → models/user.py
       │         ├─ routers/cases.py → services/case_service.py → models/case.py
       │         ├─ routers/evidences.py → models/evidence.py + 文件哈希/路径沙箱
       │         ├─ routers/tasks.py → services/task_service.py → adapters/*
       │         ├─ routers/reports.py → services/report_service.py → models/report.py
       │         ├─ routers/tools.py → tools_config.py + adapters/*
       │         └─ routers/integrity.py
       │              └─ integrity/{seal,package,chain,merkle,crypto,keys,tsa}.py
       └─ pywebview 原生窗口 ── HTTP ──> FastAPI
                                  │
                                  └─ web/index.html、login.html、favicon.ico
```

可信证据链的离线验证关系：

```text
数据库审计记录 → integrity/chain.py → integrity/merkle.py
                                   → integrity/crypto.py / keys.py
                                   → integrity/package.py → 自包含 ZIP
                                                              │
                                                              ▼
                                                 verifier/core.py + tsa.py
```

## 3. 构建产物与运行时数据

```text
构建时：
system/ForensicsPlatform.spec
  + launcher/ + server/ + verifier/ + alembic/ + web/ + system/app.ico + version_info.txt
  → PyInstaller 临时 build/
  → dist/ForensicsPlatform.exe                 # 单文件产物，不提交 Git

用户运行时：
程序目录/
  ├─ ForensicsPlatform.exe
  └─ tools/                                    # 外部工具，可选，不打入 EXE

%LOCALAPPDATA%/ForensicsPlatform/               # 冻结模式的持久数据
  ├─ forensics.db
  ├─ .jwt_secret
  ├─ .instance.lock
  ├─ error.log
  ├─ storage/
  └─ integrity/

PyInstaller 临时解包目录/                        # 只读资源，退出后由系统清理
  ├─ web/
  └─ alembic/
```

开发模式的数据库、存储和 `.jwt_secret` 位于项目根目录；冻结模式统一改为用户本地数据目录。两类目录的解析规则集中在 `server/runtime_paths.py`，不要在业务代码中自行拼接。

## 4. 关键设计边界

- **前端与后端分离但同包发布**：前端通过 `/api/v1` 访问后端；EXE 内嵌全部前端资源。
- **外部工具独立部署**：工具路径只从 EXE 旁 `tools` 或 `FORENSICS_TOOLS_DIR` 解析，不写入用户数据目录。
- **封存后只读**：证据、任务、报告和案件写入都必须经过封存守卫。
- **验证器独立**：`verifier` 不依赖运行中的服务器或数据库，可离线验证封存包。
- **密钥与数据分离**：签名私钥和 JWT 密钥属于运行时敏感数据，不打入 EXE、不提交 Git。
- **首次初始化受控**：桌面模式使用单实例锁、数据库唯一哨兵、一次性随机凭证和本机 Host/Origin 校验；网页模式不开放初始化。
