# 3111 疑似重复裁决：裁决接口、预演联动与并排对比页面

导入批次内「疑似重复组」的人工裁决系统。后端提供裁决表与两个接口，前端提供并排对比页面（字段为行、成员为列、差异单元格高亮）。

## 目录结构

```
repo/
  backend/            FastAPI + SQLAlchemy 2 + Alembic
    app/              模型、服务、路由
    alembic/         迁移脚本（SQLite 与 PostgreSQL 16 通用）
    tests/           接口测试（AC1-AC3 及分组接口）
    scripts/         迁移校验 / PG16 建库工具 / 离线自检
  frontend/           React + TypeScript + TDesign（Vite + Vitest）
    src/pages/        /data/imports/:id/duplicates 页面
    src/components/   分组列表、并排对比表、差异判定
    src/**/*.test.tsx 组件测试（AC4）
  docs/checks/        真实测试与迁移原始日志
  docs/screenshots/   页面截图
```

## 环境

- Python 3.11+；Node.js 18+（本地实测 Python 3.11.9、Node 26）
- 后端依赖见 `backend/requirements.txt`（FastAPI 0.115、SQLAlchemy 2.0、Alembic 1.14、psycopg 3.2、pytest）
- 前端依赖见 `frontend/package.json`（React 18、TDesign 1.x、Vite 6、Vitest 2）

## 后端：安装、迁移与测试

```
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows；Linux/macOS 用 source .venv/bin/activate
pip install -r requirements.txt

# SQLite 迁移（默认 sqlite:///./imports.db 可覆盖）
set DATABASE_URL=sqlite:///./migrate_test.db   # PowerShell: $env:DATABASE_URL='sqlite:///./migrate_test.db'
python -m alembic upgrade head
python scripts/verify_migration.py

# 全量接口测试（默认内存 SQLite）
python -m pytest -v

# 离线端到端自检：临时 SQLite 建库 + 跑真实迁移 + 走真实 HTTP 路由，
# 覆盖 AC1-AC3、只读组与乐观锁，不需要任何外部服务
python scripts/selfcheck_dedup.py
```

### 在 PostgreSQL 16 上跑迁移与全量用例

先准备可用的 PostgreSQL 16 实例（本地或经 SSH 隧道），将连接串放入环境变量（口令绝不写入仓库）：

```
set DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:<port>/<db>
python -m alembic upgrade head
python scripts/verify_migration.py

# 全量用例跑在真实 PG16 上
set TEST_DATABASE_URL=%DATABASE_URL%
python -m pytest -v
```

迁移脚本同时兼容 SQLite 与 PostgreSQL 16（`JSONB` 类型在 PG 上渲染为 JSONB、在 SQLite 上退化为 JSON；布尔默认值用 `sa.false()` 兼容两种方言）。

## 后端：接口

- `GET /api/imports/{id}/dedup-groups?level=1|2&decided=true|false`：返回每组的级别、相似度、是否已裁决、成员字段值；第一级（信用代码相同）组带 `read_only=true`。
- `PUT /api/imports/{id}/dedup-groups/{group_id}/decision`：body `{decision: merge|distinct|defer, master_ref?, field_choices?, expected_version?}`。
- `POST /api/imports/{id}/preview`：应用待生效裁决（merge 行映射主记录、distinct 记入外部引用表、defer 行置 `DEDUP_PENDING`）。
- `POST /api/imports/{id}/detect-groups`：为批次检测疑似重复组；已判定为 distinct 的信用代码会被跳过，因此后续导入不再重复提示。
- `GET /api/imports/{id}/rows`：返回暂存行最终状态（用于断言 target_id / error_code）。
- `POST /api/imports/{id}/commit`：提交批次；提交后改裁决返回 409。

## 前端：运行与截图

```
cd frontend
npm install
npm run test          # 组件测试（AC4）
npm run typecheck     # 类型检查
npm run build         # 生产构建
npm run dev           # 本地预览页面（走 mock 数据）
```

页面路由 `/data/imports/:id/duplicates` 由 `DedupPage` 承载；独立预览使用 `src/mock/data.ts` 的虚构数据。截图由无头浏览器对构建产物 `dist/index.html` 生成：

- `docs/screenshots/duplicates-merge-highlight.png`：合并场景，差异字段（企业名称、信用代码、联系人、电话、地址）两成员单元格均红色高亮，每字段可单选取值。
- `docs/screenshots/duplicates-level1-readonly.png`：第一级自动判定组，只读展示，三个操作按钮置灰。

## 规则要点

- 第一级（信用代码相同）组自动判定、只读，不接受人工裁决（接口返回 409 `GROUP_READ_ONLY`）。
- 裁决在下一次预演生效：merge 行映射主记录并按 `field_choices` 取值；distinct 各自新建并写入 `external_ref_registry`，后续导入不再重复提示；defer 行变为 `error/DEDUP_PENDING`。
- 批次 committed 后修改裁决返回 409 `BATCH_COMMITTED`。
- 并发裁决用乐观锁：`import_dedup_decision.version` 每次写入自增，请求可带 `expected_version`（0 表示该组尚无裁决）。版本不一致时返回 409 `VERSION_CONFLICT`，不会静默覆盖别人刚提交的裁决；不带该字段时保持原有的后写覆盖行为。

## 测试与证据

真实测试日志见 `docs/checks/`：

- `backend-pytest-sqlite.log` / `backend-pytest-pg16.log`：16 passed（含 junit 计数行与退出码）。
- `selfcheck.log`：`python scripts/selfcheck_dedup.py` 的离线自检输出，9 步全过、`RESULT: PASS`。
- `frontend-vitest.log`：9 passed；`frontend-typecheck.log`、`frontend-build.log` 退出码 0。
- `migration-sqlite.log` / `migration-pg16.log`：迁移后 6 表就绪、`RESULT: OK`。
- `ac-states.log`：AC 状态机读表。

## 数据说明

全部数据为虚构示例，不含任何真实个人信息或企业信息。
