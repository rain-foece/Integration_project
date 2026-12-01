# 阶段三：跨源时间线与反取证检测 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立统一事件模型与跨源时间线存储，接入 ≥6 类数据源事件抽取，实现 8 条反取证检测规则与前端 swim-lane 时间线视图。

**Architecture:** 新增 `forensic_events` 表与 `timeline_service` 承担事件归一化、批量写入与范围查询；适配器基类新增可选 `extract_events()` 钩子（默认空实现，契约不变）；`services/detection/` 规则引擎对事件流跑 AF-01..AF-08，命中写入 `af_findings` 并降级事件 confidence；前端新增时间线页（Canvas swim-lane + 虚拟滚动）。

**Tech Stack:** FastAPI / SQLAlchemy async / aiosqlite / pytest / pytest-asyncio / 原生 Canvas 前端。

**Spec:** `PROJECT_PLAN.md` 阶段三（3-1、3-2、3-3、3-4、3-5）；G6、G7 为本计划验收门槛，G8/3-6..3-10 留待后续计划。

## Global Constraints

- 不提交 `.jwt_secret`、数据库、私钥或真实案件数据。
- 现有 16 个适配器调用契约不变，旧测试全部通过。
- 审计日志只允许追加；新增表不得破坏 SQLite 只追加触发器范围（触发器仅覆盖 audit_logs）。
- 时间戳一律归一化为 aware UTC 存储；原始偏移保留在 `source_timezone`。
- CI 关键命令：`python -m ruff check --select E9,F63,F7,F82 server tests launcher verifier alembic`。
- 前端保持零依赖（原生 JS/Canvas）。

## Review Focus

- 混合时区/naive 时间戳输入：归一化必须确定且可复现，naive 视为 UTC 并标记 `tz_assumed`。
- 10 万事件范围查询 < 500ms：复合索引 (case_id, timestamp) 必须被查询使用。
- 规则误报：时钟漂移容忍（未来时间戳容忍 5 分钟）、合法批量文件同秒时间戳不得触发克隆规则（阈值 ≥50 条/同一秒且跨 ≥2 证据）。
- 适配器契约：`extract_events` 缺失或抛异常不得影响 `run()` 结果与旧测试。
- 时间线页 0 事件与 10 万事件两种极端：空态提示、虚拟滚动不卡死。

---

### Task 1: 统一事件模型与存储层（3-1）

**Files:**
- Create: `server/models/event.py`
- Create: `server/services/timeline_service.py`
- Modify: `server/models/__init__.py`（导出 ForensicEvent）
- Create: `alembic/versions/0005_forensic_events.py`
- Create: `alembic/versions/0006_af_findings.py`（Task 4 使用，先建表）
- Modify: `server/models/__init__.py`（导出 AFFinding）
- Test: `tests/integrity/test_timeline_storage.py`

**Interfaces:**
- Produces: `ForensicEvent(case_id, evidence_id, source_tool, event_type, timestamp, entity_type, entity_value, description, confidence, source_timezone, tz_assumed, raw_ref)`；`timeline_service.ingest_events(db, events) -> int`；`timeline_service.query_range(db, case_id, start=None, end=None, sources=None, types=None, limit=1000, offset=0) -> list[ForensicEvent]`；`normalize_timestamp(value, source_timezone=None) -> tuple[datetime, bool]`

- [ ] **Step 1: 写失败测试**：批量写入 100 条事件后 `query_range` 按时间升序返回；范围过滤正确；插入 100_000 条后范围查询 < 500ms；naive 时间戳归一化为 UTC 且 `tz_assumed=True`；带 `+08:00` 偏移归一化后 `source_timezone="+08:00"`、`tz_assumed=False`。
- [ ] **Step 2: 运行验证失败**：`pytest tests/integrity/test_timeline_storage.py -q`，Expected: FAIL（模块不存在）。
- [ ] **Step 3: 实现模型与服务**：表 `forensic_events`，索引 `ix_events_case_ts (case_id, timestamp)`、`ix_events_case_tool (case_id, source_tool)`；表 `af_findings (id, case_id, rule_id, evidence_id, event_ids JSON, severity, explanation, created_at)`；迁移 0005/0006 均带 `inspect` 存在性短路（同 0004）。
- [ ] **Step 4: 运行验证通过**：同 Step 2，Expected: PASS；并 `pytest tests/integrity/test_migrations.py -q` PASS。
- [ ] **Step 5: 提交**：`git commit -m "feat: 统一事件模型与时间线存储层"`

### Task 2: 适配器事件抽取第一批（3-2）

**Files:**
- Modify: `server/adapters/base_adapter.py`（新增 `extract_events(self, result, params) -> list[dict]` 默认 `[]`）
- Modify: `server/adapters/exiftool_adapter.py`、`wireshark_adapter.py`、`ten_editor_adapter.py`
- Test: `tests/unit/test_adapter_events.py`

**Interfaces:**
- Consumes: Task 1 `normalize_timestamp`
- Produces: 每个适配器 `extract_events` 返回 dict 列表（键与 ForensicEvent 字段对齐，timestamp 为原始字符串/数值）

- [ ] **Step 1: 写失败测试**：基类默认返回 `[]`；exiftool _fixture JSON（含 DateTimeOriginal、CreateDate）抽出 ≥2 事件且 event_type 区分；wireshark _fixture（含 frame.time_epoch）抽出事件且保留源时区偏移；010editor _fixture 抽出文件访问时间事件；任一适配器 `extract_events` 抛异常时调用方 helper `safe_extract` 返回 `[]` 且不掩盖 `run()` 结果。
- [ ] **Step 2: 运行验证失败**。
- [ ] **Step 3: 实现**：基类非抽象方法；三个适配器解析各自既有输出结构；新增 `server/adapters/event_extract.py::safe_extract(adapter, result, params)`。
- [ ] **Step 4: 运行验证通过**：新测试 + 全量 `pytest -q` 通过（旧适配器契约不变）。
- [ ] **Step 5: 提交**：`git commit -m "feat: exiftool/wireshark/010editor 事件抽取"`

### Task 3: 适配器事件抽取第二批（3-3）

**Files:**
- Modify: `ibackupbot_adapter.py`、`volatility_adapter.py`、`networkminer_adapter.py`、`fiddler_adapter.py`、`testdisk_adapter.py`
- Test: `tests/unit/test_adapter_events_batch2.py`

- [ ] **Step 1: 写失败测试**：5 个适配器各从 fixture 抽出 ≥1 事件；volatility 的 naive 时间标记 `tz_assumed`；networkminer/fiddler 保留 HTTP 日期时区；累计数据源 ≥6 类（断言 `TOOLS_WITH_EVENTS >= 8`）。
- [ ] **Step 2: 运行验证失败**。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 运行验证通过**：全量测试通过。
- [ ] **Step 5: 提交**：`git commit -m "feat: 第二批适配器事件抽取，累计 8 类数据源"`

### Task 4: 反取证检测规则引擎（3-4）

**Files:**
- Create: `server/services/detection/__init__.py`、`rules.py`、`engine.py`
- Test: `tests/integrity/test_detection_rules.py`

**Interfaces:**
- Consumes: Task 1 模型与 `query_range`
- Produces: `run_detection(db, case_id) -> DetectionReport(findings, events_downgraded)`；规则 AF-01..AF-08 注册表 `RULES`

- [ ] **Step 1: 写失败测试**：每条规则一个正例一个反例——AF-01 修改时间早于创建时间；AF-02 mtime 与 ctime 完全相同且秒以下为零（timestomping 特征）；AF-03 同源事件混合 ≥2 种偏移；AF-04 时间戳晚于 now+5min（反例：now+4min 不报）；AF-05 epoch=0/1970-01-01；AF-06 同一日志源相邻事件时间跳变 > 30 天；AF-07 同一秒 ≥50 条且跨 ≥2 证据（反例：同秒 49 条不报）；AF-08 工具输出序号递增但时间戳递减 ≥3 次。命中后事件 confidence 降至 0.3 并写 `af_findings`，explanation 含 rule_id 与事件 id。
- [ ] **Step 2: 运行验证失败**。
- [ ] **Step 3: 实现**：规则基类 `Rule(rule_id, name, severity)` + `check(events) -> list[Finding]`；引擎加载案件事件、逐规则执行、持久化 findings、更新 confidence（内存 + flush）。
- [ ] **Step 4: 运行验证通过**：新测试 + 全量通过；检出率数据以测试参数化样本形式可复现。
- [ ] **Step 5: 提交**：`git commit -m "feat: AF-01..AF-08 反取证规则引擎"`

### Task 5: 时间线可视化（3-5）

**Files:**
- Modify: `server/routers/` 新增 `timeline.py`（GET `/api/v1/cases/{id}/timeline`，参数 start/end/sources/types/limit/offset，返回事件 + findings）
- Modify: `server/main.py`（注册 router）
- Modify: `web/index.html`（新增「时间线」页：Canvas swim-lane、范围缩放、来源/类型筛选、告警红标与依据展开、虚拟滚动）
- Test: `tests/integration/test_timeline_api.py`

- [ ] **Step 1: 写失败测试**：API 返回升序事件与 findings；sources 过滤生效；未认证 401；封存案件仍可读时间线（只读允许）。
- [ ] **Step 2: 运行验证失败**。
- [ ] **Step 3: 实现 router + 前端页**（前端零依赖；10 万事件下仅按窗口渲染）。
- [ ] **Step 4: 运行验证通过**：新测试 + 全量通过；浏览器实测时间线页渲染与筛选（记录证据）。
- [ ] **Step 5: 提交**：`git commit -m "feat: 时间线 API 与 swim-lane 可视化"`
