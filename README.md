# 土壤污染详查数据系统

环境工程师、采样员和数据分析师共同管理农用地和建设用地土壤污染详查，记录样品检测结果和风险分级，核验修复效果后按地块编制污染管控方案。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/views/ImportReceiptView.vue  检测导入回单工作流（导入/签发/留样/复检/回查）
│   ├── src/data/modules.ts              业务模块配置（18个基础模块 + 回单工作流聚合）
│   ├── src/api/              统一请求封装（含 import-flow.ts）
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/import_flow.py  检测导入回单工作流接口（注册在通配路由之前）
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/import_flow.py  回单/版本/签发/留样/复检领域引擎
│   ├── app/services/import_receipt.py  九个回单工作流聚合的通用资源服务
│   ├── app/flow_seed.py      回单叙事场景种子
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存/SQLite 数据仓库与示例数据
├── scripts/verify_import_flow.py  工作流端到端不变量核验（标准库）
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 地块登记 | `plot_register` | 地块档案 | 地块编号、地块位置、地块类型 |
| 采样布点 | `sample_point` | 采样点位 | 关联地块、点位编号、经纬度 |
| 样品流转 | `sample_dispatch` | 流转档案 | 采样点位、样品编号、样品类型 |
| 检测结果 | `detect_result` | 检测报告 | 样品编号、检测项目、分析方法 |
| 风险分级 | `risk_grade` | 分级结果 | 关联地块、污染物种类、污染程度 |
| 修复方案 | `remedy_plan` | 方案文档 | 关联地块、修复目标、修复技术 |
| 修复进展 | `remedy_progress` | 实施记录 | 关联方案、施工阶段、完成进度 |
| 效果评估 | `effect_assess` | 评估报告 | 关联方案、评估指标、修复前值 |
| 管控措施 | `control_measure` | 管控档案 | 关联地块、管控类型、管控范围 |
| 监测井管理 | `monitor_well` | 监测井档案 | 井位编号、关联地块、井深 |
| 地下水检测 | `groundwater_test` | 地下水数据 | 关联监测井、检测项目、检出值 |
| 农用地安全 | `agriculture_safe` | 安全利用 | 关联地块、农作物、超标元素 |
| 技术评审 | `tech_review` | 评审档案 | 评审项目、评审专家、评审意见 |
| 企业监管 | `enterprise_super` | 监管档案 | 企业名称、所属行业、监管地块 |
| 信息公开 | `public_disclose` | 公开档案 | 公开事项、公开内容、公开渠道 |
| 数据汇总 | `data_summary` | 汇总报表 | 汇总范围、时间周期、详查地块 |
| 质量控制 | `quality_control` | 质控记录 | 质控项目、质控措施、平行样 |
| 技术培训 | `training_record` | 培训记录 | 培训主题、培训对象、培训讲师 |

## 检测导入回单工作流（新增）

检测结果除逐条登记外，新增「检测导入回单」批量导入入口与一套以**原检测编号**为锚点的
版本、签发、留样闭环。前端入口：侧边栏「检测导入回单」（`/import-receipt`，五个页签：
回单导入 / 待签与签发 / 留样与耗样 / 复检登记 / 原编号回查）；「复检登记」导航直达
`/qc-recheck?tab=recheck`。

核心不变量（由 `backend/app/services/import_flow.py` 强制，`scripts/verify_import_flow.py`
按完整叙事回放并断言 78 项）：

- **批量导入与去重**：`POST /api/import-flow/receipts/import` 接收 CSV/TSV 文本（自动识别
  表头、保留来源文件与物理行号）或行数组；内容指纹一致的相同文件重送返回 `duplicated`，
  不重建回单/版本/管台账。短路径别名：`POST /api/import-receipts`、
  `POST /api/detect-import-receipts`。
- **两版表与修订**：同一检测编号的原表与「另一合格方法」补报分别生成 V1/V2 回单，
  `revision_record` 独立保留来源文件、行号清单与方法版本；已签发版本冻结在签发时的
  来源文件/方法，事后到达的新版本只形成修订与「有新修订」案件状态。
- **主样/平行样独立身份**：以 `检测编号 + 管号` 为身份键；即使样品名称与测值完全相同，
  不同管号（如 `LY-AS-01-M` / `LY-AS-01-P`）也分别建管、分别计列，绝不合并。
- **缺单位行拦截**：单位（或样品/管号/项目/测值）缺失的行在回单详情中可见并带
  `拦截原因`，但 `可签发=false`，不会进入签发结论；整单无可签行时签发被业务拒绝。
- **唯一签发**：`POST /api/import-flow/signings` 凭原检测编号提交；每个检测编号至多一笔
  `signing_record`，重复提交返回原签发单（`created:false`）。待签列表见
  `GET /api/import-flow/pending-signing`，签发历史见 `GET /api/import-flow/signings`。
- **留样按管号结清**：`POST /api/import-flow/tubes/{管号}/take|consume|return`
  分别登记取走、按实际管号结清耗样（实验室补发）、未消耗交回；
  `POST /api/import-flow/bench-confirmations` 送达检测台迟到确认回执并逐管结清。
  耗样流水（`consumption_record`）只增不改，旧事实永久可查；已消耗管不可交回。
- **复检核对方法版本**：`POST /api/import-flow/qc-rechecks` 关联回单建复检单，
  `.../verify-method` 按关联回单快照实际方法/版本并比对，`.../approve` 由质控员核准
  原检测编号（同步案件质控状态）。
- **原编号回查**：`GET /api/import-flow/cases/{检测编号}/trace`（别名 `/api/trace/{编号}`）
  汇总回单版本、修订、唯一签发、各管状态、耗样事实、确认回执、复检记录，并给出
  「实际消耗管号 / 已取用待确认 / 交回待办 / 何时可继续」的办件结论。

种子数据（`backend/app/flow_seed.py`）预置了任务叙述的中场状态：批次
`PC-AS-20261206-01`、原检测编号 `JC-AS-20261206-01`、原表回单 `HR-20261206-001`
（第 3 行为主样管 `LY-AS-01-M`，质控员王丽华已登记启用第一份留样并交检测台，
确认回执迟到）、第 4 行平行样 `LY-AS-01-P`（同名同值独立管）、第 5 行缺单位拦截行、
复检单 `FJ-20261206-001`；尚无签发与耗样事实，供回放「导入补报 → 待签提交 →
补发耗样 → 交回」全过程。

自检：启动后端（默认 `http://127.0.0.1:8000`）后执行
`python3 scripts/verify_import_flow.py http://127.0.0.1:8000`（脚本仅用标准库，
会自建三个检测编号覆盖主线、冻结版本与全拦截场景）。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
