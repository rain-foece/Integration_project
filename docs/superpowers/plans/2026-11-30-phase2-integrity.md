# 阶段二可信证据链实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为案件增加可验证、防篡改、可独立离线校验的审计链与封存包。

**Architecture:** 在现有 FastAPI/SQLAlchemy 异步栈内新增 `server/integrity`，所有审计记录通过统一追加接口写入 SHA-256 哈希链；案件闭合时生成 Merkle 根、SM2 签名、RFC 3161 时间戳并导出自包含 ZIP。独立 `verifier` 只依赖标准库与 gmssl，不访问后端数据库。

**Tech Stack:** Python 3.12+、SQLAlchemy 2.0、Alembic、gmssl、cryptography（RFC 3161）、pytest、FastAPI。

**Spec:** `PROJECT_PLAN.md` 阶段二（2-1 至 2-11）。

## Global Constraints

- 保持阶段一 38 个测试全部通过。
- 审计日志只允许追加；SQLite 使用触发器禁止 UPDATE/DELETE。
- 所有哈希链记录使用规范化 JSON：UTF-8、`sort_keys=True`、`separators=(",", ":")`、`ensure_ascii=False`。
- 案件封存后禁止新增证据、任务、报告以及修改案件内容。
- 封存包必须自包含，验证器不得依赖服务器、数据库或网络。
- TSA 不可达时必须降级为 `local` 状态，且封存包明确标注，不得伪装成可信时间戳。
- 不提交 `.jwt_secret`、数据库、私钥或真实案件数据。

## Review Focus

- 审计 detail 中嵌套字典键顺序不同不得改变记录哈希。
- 并发追加不得产生重复 `seq` 或分叉链；冲突时重试。
- 旧数据库迁移必须保留既有审计记录并回填有效链字段。
- 封存包 ZIP 内任何 JSON、审计记录、签名或时间戳被修改都必须验证失败。
- 独立验证器对路径穿越、超大 ZIP、缺失公钥和畸形 SM2 签名必须安全失败。

---

### Task 1: 可信层基础设施

**Files:**
- Create: `server/integrity/__init__.py`
- Create: `server/integrity/canonical.py`
- Create: `server/integrity/crypto.py`
- Test: `tests/integrity/test_crypto.py`

**Interfaces:**
- Produces: `canonical_json(value: object) -> bytes`、`sha256_hex(data: bytes) -> str`、`generate_sm2_keypair() -> tuple[str, str]`、`sm2_sign(private_key_pem: str, data: bytes) -> str`、`sm2_verify(public_key_pem: str, data: bytes, signature_hex: str) -> bool`。

- [ ] 编写失败测试：规范化 JSON 忽略插入顺序；SM2 密钥生成、签名、验签往返；篡改数据验签失败。
- [ ] 运行测试确认失败。
- [ ] 实现 canonical 与 SM2/SM3 封装，签名输出十六进制。
- [ ] 运行测试确认通过。

### Task 2: 审计哈希链与只追加约束

**Files:**
- Modify: `server/models/audit_log.py`
- Create: `server/integrity/chain.py`
- Modify: `server/models/database.py`
- Test: `tests/integrity/test_chain.py`

**Interfaces:**
- Consumes: Task 1 的 `canonical_json()`、`sha256_hex()`。
- Produces: `append_audit_log(db, case_id, action, detail, operator, ip_address) -> AuditLog`、`verify_chain(records: Sequence[AuditLog]) -> ChainVerificationResult`、`record_hash(record: AuditLog) -> str`。

- [ ] 编写失败测试：连续追加 1000 条可验证；修改 action 或 detail 后定位首个断裂 seq；直接 UPDATE/DELETE 被触发器拒绝。
- [ ] 实现 `seq/prev_hash/record_hash/integrity_status` 字段与统一追加函数。
- [ ] 在 SQLite 建表后安装只追加触发器。
- [ ] 将 `case_service`、`task_service`、`report_service`、`evidences` 路由的审计写入改为统一追加接口。
- [ ] 运行测试确认通过。

### Task 3: Alembic 迁移体系

**Files:**
- Create: `alembic.ini`
- Create: `alembic/env.py`
- Create: `alembic/script.py.mako`
- Create: `alembic/versions/0001_integrity_chain.py`
- Modify: `system/requirements.txt`
- Test: `tests/integrity/test_migrations.py`

**Interfaces:**
- Produces: `alembic upgrade head` 从空库建立全部表、审计链字段、索引与触发器；旧库迁移保留已有审计数据。

- [ ] 编写失败测试：空库迁移后存在全部业务表和审计链触发器。
- [ ] 初始化 Alembic 并生成基线迁移。
- [ ] 运行迁移测试确认通过。

### Task 4: Merkle 树与包含证明

**Files:**
- Create: `server/integrity/merkle.py`
- Test: `tests/integrity/test_merkle.py`

**Interfaces:**
- Produces: `merkle_root(leaves: Sequence[bytes]) -> str`、`merkle_proof(leaves: Sequence[bytes], index: int) -> MerkleProof`、`verify_merkle_proof(leaf: bytes, proof: MerkleProof, root: str) -> bool`。

- [ ] 编写失败测试：1000 叶证明验证小于 5ms；篡改任一叶 root 改变；错误索引证明失败；空树和单叶树行为明确。
- [ ] 实现二叉 Merkle 树，叶哈希采用 SHA-256，节点哈希采用带前缀域分隔的双 SHA-256。
- [ ] 运行测试确认通过。

### Task 5: 案件封存

**Files:**
- Create: `server/models/case_seal.py`
- Create: `server/integrity/seal.py`
- Create: `server/routers/integrity.py`
- Modify: `server/services/case_service.py`
- Modify: `server/routers/cases.py`
- Modify: `server/routers/evidences.py`
- Modify: `server/routers/tasks.py`
- Modify: `server/routers/reports.py`
- Test: `tests/integration/test_case_seal.py`

**Interfaces:**
- Produces: `seal_case(db, case_id, operator, ip_address) -> CaseSeal`、`get_case_integrity(db, case_id) -> dict`；API `POST /api/v1/cases/{case_id}/seal`、`GET /api/v1/cases/{case_id}/integrity`。

- [ ] 编写失败测试：封存返回 Merkle root 与 SM2 签名；封存后新增证据/任务/报告和修改案件返回 409；验签成功。
- [ ] 实现 `case_seals` 模型、封存服务与只读守卫。
- [ ] 注册完整性路由并更新模型导出。
- [ ] 运行测试确认通过。

### Task 6: RFC 3161 时间戳

**Files:**
- Create: `server/integrity/tsa.py`
- Modify: `server/config.py`
- Test: `tests/integrity/test_tsa.py`

**Interfaces:**
- Produces: `request_timestamp(data: bytes, tsa_url: str | None = None, timeout: float = 5.0) -> TimestampResult`，结果状态为 `tsa` 或 `local`，包含 token、序列号、签发时间和错误原因。

- [ ] 编写失败测试：注入本地测试 TSA 响应可验证 token；无效 URL 或超时返回 `local` 且不抛出。
- [ ] 实现 RFC 3161 客户端与明确降级。
- [ ] 增加 `TSA_URL`、`TSA_TIMEOUT` 配置。
- [ ] 运行测试确认通过。

### Task 7: 数字封存包

**Files:**
- Create: `server/integrity/package.py`
- Modify: `server/routers/integrity.py`
- Test: `tests/integrity/test_package.py`

**Interfaces:**
- Produces: `export_case_package(db, case_id, output_path) -> Path`、`verify_case_package(package_path: str | Path, public_key_pem: str | None = None) -> PackageVerificationResult`；API `GET /api/v1/cases/{case_id}/package`。

- [ ] 编写失败测试：包内包含 manifest、public key、audit chain、Merkle proof、TSA token、signature；合法包完整验证；修改 manifest、审计记录、签名、TSA token 均失败。
- [ ] 实现 ZIP 导出与自包含验证，固定成员名并拒绝路径穿越。
- [ ] 运行测试确认通过。

### Task 8: 独立验证器

**Files:**
- Create: `verifier/__init__.py`
- Create: `verifier/core.py`
- Create: `verifier/__main__.py`
- Create: `verifier/requirements.txt`
- Test: `tests/integrity/test_verifier.py`

**Interfaces:**
- Produces: `verify_package(path: str) -> VerificationReport`；CLI `python -m verifier <package.zip> [--json]`。

- [ ] 编写失败测试：合法包输出 `complete`；篡改包输出 `broken` 并包含记录 ID/seq；缺公钥、畸形签名、危险 ZIP 成员安全失败。
- [ ] 实现不依赖后端服务的验证核心与 CLI。
- [ ] 运行测试确认通过。

### Task 9: 法律文书模板

**Files:**
- Create: `server/integrity/templates.py`
- Modify: `server/services/report_service.py`
- Test: `tests/integrity/test_documents.py`

**Interfaces:**
- Produces: `render_examination_record(context: dict) -> str`、`render_integrity_report(context: dict) -> str`。

- [ ] 编写失败测试：两类 HTML 包含案件编号、Merkle root、签名、时间戳状态、验证方法和只读提示，并进行 HTML 转义。
- [ ] 实现模板并接入报告生成内容。
- [ ] 运行测试确认通过。

### Task 10: 前端证据链视图

**Files:**
- Modify: `web/index.html`
- Test: `tests/integrity/test_frontend_contract.py`

**Interfaces:**
- Consumes: Task 5/7 的完整性与封存包 API。

- [ ] 编写失败测试：页面包含证据链导航、封存按钮、验证状态与下载入口，并调用约定 API。
- [ ] 新增证据链页面与交互，展示链状态、Merkle root、TSA 状态和封存包下载。
- [ ] 启动隔离服务，用浏览器检查页面结构与无 JS 异常。
- [ ] 运行测试确认通过。

### Task 11: 阶段二测试与验收报告

**Files:**
- Create: `PHASE2_COMPLETION_REPORT.md`
- Modify: `.github/workflows/ci.yml`
- Test: `tests/integrity/`

**Interfaces:**
- Produces: 阶段二测试套件、CI 覆盖门槛与完成报告。

- [ ] 补齐至少 25 个完整性测试与 6 类篡改场景。
- [ ] 运行完整测试、覆盖率、lint、编译、迁移与独立验证器 CLI。
- [ ] 编写完成报告，明确真实 TSA 联调与打包 EXE 的完成状态。
- [ ] 提交并推送阶段二代码。
