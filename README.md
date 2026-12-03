# 美国算力情报站（US Compute Intel）

本地运行的情报台：定时抓取美国 AI 算力供给相关信息，做去重、分类、字段抽取与中文摘要，提供高密度看板、州级项目图、政策追踪、公司时间线，并自动生成可导出的日报 / 周报。

- 技术栈：Python 3.10+ · FastAPI · SQLite（FTS5）· Jinja2 · 原生 CSS/JS
- 部署形态：本机运行，默认监听 `127.0.0.1:8787`；定时任务用 Windows 计划任务或内置 APScheduler
- 数据边界：只存标题、摘要、来源、时间、结构化字段与原文链接，不存全文
- 免责声明：仅供参考，不构成投资建议

---

## 1. 快速开始

```bat
:: 1) 安装依赖到项目内 vendor 目录（不需要虚拟环境）
setup.bat

:: 2) 启动
start.bat
```

浏览器打开 http://127.0.0.1:8787

首次启动会自动建库、同步 `sources.json`、写入种子数据（政策 10 条、样例条目 10 条，仅当表为空）。

手动跑一次抓取与日报：

```bat
python scripts\fetch_once.py
python scripts\generate_report.py daily
```

> 本项目面向 Windows 自带的嵌入式 Python 做了适配：`app/bootstrap.py` 与 `run.py` 会把 `vendor/` 插入 `sys.path`，因此不依赖 `PYTHONPATH`。如果你使用常规 Python 并已全局安装依赖，也可以直接 `uvicorn app.main:app`。

---

## 2. 目录结构

```
us-compute-intel/
├─ app/
│  ├─ main.py            FastAPI 路由（页面 + JSON API + 本机管理接口）
│  ├─ config.py          环境变量与路径
│  ├─ db.py              SQLite schema / 连接 / FTS5
│  ├─ classify.py        相关性判断与六类分类
│  ├─ extract.py         公司、州、金额、MW、状态抽取
│  ├─ summarize.py       中文摘要（LLM 优先，规则兜底）
│  ├─ dedupe.py          URL 规范化 + 标题相似度 + 事件指纹
│  ├─ ingest.py          采集流水线
│  ├─ queries.py         页面/报告读取查询
│  ├─ reports.py         日报 / 周报生成
│  ├─ scheduler.py       APScheduler 任务
│  ├─ seed.py            种子政策与条目
│  ├─ collectors/        rss / federal_register / sec_edgar
│  ├─ templates/         Jinja2 页面
│  └─ static/            style.css / app.js
├─ scripts/
│  ├─ init_db.py         初始化数据库 + 种子
│  ├─ fetch_once.py      单次抓取
│  ├─ generate_report.py 生成日报/周报
│  ├─ reprocess.py       规则调整后重算分类与摘要
│  ├─ test_sources.py    数据源连通性探测
│  ├─ run_fetch.bat      计划任务：抓取
│  └─ run_report.bat     计划任务：日报/周报
├─ data/intel.db         SQLite 数据库（运行时生成）
├─ reports/              Markdown 报告归档
├─ sources.json          数据源配置
├─ requirements.txt
├─ .env.example          环境变量样例
├─ run.py / start.bat / setup.bat
└─ README.md
```

---

## 3. 数据源配置

编辑 `sources.json`，结构如下：

```json
{
  "sources": [
    {
      "id": "google_news_datacenter",
      "name": "Google News · 美国数据中心",
      "type": "news",
      "url": "https://news.google.com/rss/search?q=...&hl=en-US&gl=US&ceid=US%3Aen",
      "method": "rss",
      "category_hint": "project",
      "enabled": true
    }
  ]
}
```

字段说明：

| 字段 | 说明 |
|---|---|
| `id` | 唯一标识，不要与已有源重复 |
| `name` | 展示名称，也是默认来源名 |
| `type` | `official` / `official_news` / `industry` / `news`，用于展示与核验判断 |
| `url` | RSS 地址、Federal Register API 地址或 SEC 检索地址 |
| `method` | `rss` / `federal_register` / `sec_edgar` |
| `category_hint` | 分类提示（`policy/project/chip/power/company/risk`），参与分类打分 |
| `filter_terms` | 仅 `federal_register` 使用，标题/摘要命中任一即保留 |
| `enabled` | `false` 可临时停用，无需删除 |

内置数据源（16 个）：

- 官方：白宫总统行动 RSS、DOE 新闻 RSS、Federal Register（data center / export controls）、SEC EDGAR 全文检索
- 官方线索：Google News 站内检索 FERC / Congress.gov / White House（这些站点直连 RSS 常被 403）
- 行业媒体：Data Center Dynamics、CNBC Technology
- 聚合检索：Google News 的美国数据中心、AI 芯片与出口管制、数据中心电力、州级政策、超大规模资本开支、社区与诉讼

新增源后无需改代码，重启服务即会同步到 `sources` 表。

### 已验证的抓取方式

| 源 | 方式 | 备注 |
|---|---|---|
| White House | RSS `https://www.whitehouse.gov/presidential-actions/feed/` | `/feed/` 首页 404，用该路径 |
| DOE | RSS `https://www.energy.gov/rss/news` | 可用 |
| Federal Register | `documents.json` API | 术语检索范围很宽，本地再做 `filter_terms` 过滤 |
| SEC EDGAR | `efts.sec.gov/LATEST/search-index` | 需在 `.env` 配 `SEC_USER_AGENT` |
| FERC | 经 Google News `site:ferc.gov` | 直连 RSS 返回 403 |
| DCD / CNBC | 站内 RSS | 可用 |

---

## 4. 采集、去重与核验

### 4.1 流水线

```
采集 → 相关性过滤 → 分类 → 字段抽取 → 去重/合并 → 中文摘要 → 落库 → 更新源状态与日志
```

- 相关性：必须命中至少一个「算力强关键词」（data center、GPU、HBM、semiconductor、export control、ratepayer、capex 等）；纯模型评测、AI 应用、娱乐新闻被排除
- 分类：标题权重 ×2 + 摘要权重 ×1 + 源 `category_hint` +2；同分时优先 政策 > 芯片 > 电力 > 企业 > 项目 > 风险，避免摘要里一句 "data center" 把新闻全归到项目类
- 抽取：公司别名、50 州 + DC（只在标题里找，避免摘要末尾的媒体名被当成华盛顿州）、金额、MW/GW（GW 归一为 MW）、状态
- 摘要：配置 `LLM_API_KEY` 时调用 OpenAI 兼容接口生成 80–120 字中文摘要；未配置时用规则模板，页面会标注「规则模板」

### 4.2 去重

1. `canonical_url` 完全相同 → 合并
2. 事件指纹相同（规范化标题 + 州 + 主体 + 日期）→ 合并
3. 同分类、近 10 天内标题相似度 ≥ 0.88 → 合并

合并时把新来源追加到 `related_sources`；出现 2 个以上不同来源且尚未标记已核验时，升级为 `cross_checked`。

### 4.3 核验等级

| 等级 | 判定 |
|---|---|
| `verified` 已核验 | 来源为官方（`.gov` / `.mil` / `.us`，或白宫、DOE、Federal Register、SEC、FERC、Congress 等命名源） |
| `cross_checked` 多源交叉 | 同一事件被 ≥2 个不同来源报道 |
| `pending` 待核验 | 单一二手来源，或聚合器跳转链接 |

无原始链接的条目不入库。金额、MW、日期只在原文明确出现时填写，否则为空并在页面显示「待核验」。

### 4.4 失败处理

- 单源异常不影响其他源；异常写入 `fetch_logs`，并更新 `sources.last_status/last_error`
- HTTP 请求超时由 `REQUEST_TIMEOUT` 控制（默认 25s）
- 页面顶部与 `/sources` 展示失败源与最后更新时间；超过 6 小时未成功刷新标记「超时」

---

## 5. 数据库 schema

`data/intel.db`，SQLite，开启 WAL。

```sql
sources(
  id TEXT PK, name, type, url, method, category_hint,
  enabled INT, last_fetch_at, last_status, last_error, item_count INT
)

items(
  id INTEGER PK,
  canonical_url TEXT UNIQUE, url, title, original_title,
  source_name, source_id, published_at, fetched_at,
  category, tags, entities, state, amount, mw, status,
  confidence REAL, verification_status,
  summary_zh, summary_method, raw_summary,
  fingerprint, related_sources,
  created_at, updated_at
)

policies(
  id INTEGER PK, title, jurisdiction, policy_type, status, status_date,
  summary, source_name, source_url, last_checked, verification_status
)

reports(
  id INTEGER PK, report_date, kind, title, content_md, created_at,
  UNIQUE(report_date, kind)
)

fetch_logs(
  id INTEGER PK, source_id, source_name, started_at, finished_at,
  status, items_found, items_new, error
)

items_fts  -- FTS5 虚拟表，content='items'，由触发器同步
```

索引：`published_at`、`fetched_at`、`category`、`state`、`fingerprint`。

全文检索使用 FTS5；若当前 SQLite 构建不支持 FTS5，会自动跳过虚拟表与触发器，搜索降级为 `LIKE`。

---

## 6. 页面与接口

| 路径 | 说明 |
|---|---|
| `/` | 今日要闻、KPI、分类分布、州活跃度、14 天时间线、最新报告 |
| `/category/{policy\|project\|chip\|power\|company\|risk}` | 分类列表，支持 州 / 时间 / 来源 / 核验 / 关键词 筛选 |
| `/item/{id}` | 条目详情：中文摘要、原文摘要、结构化字段、多源关联、原文跳转 |
| `/map` | 州级方格图 + 明细表 + 按州展开条目 |
| `/policies` | 政策追踪表（提出 → 审议 → 通过 → 生效 → 被诉/暂停） |
| `/companies` `/company/{name}` | 公司热度与单公司动态时间线 |
| `/reports` `/reports/{id}` | 报告列表、在线 Markdown 渲染、一键复制 / 下载 `.md` |
| `/search` | 站内搜索（标题、摘要、主体） |
| `/sources` | 数据源健康状态、采集策略、版权说明 |
| `/api/stats` | 统计 JSON |
| `/api/items` | 条目 JSON，支持 `limit/category/state/days/source/verification/q/order` |
| `/api/sources` | 数据源 JSON |
| `/healthz` | 健康检查 |
| `/feed.md` | 今日日报 Markdown |
| `POST /admin/fetch` | 仅本机可调用，后台触发一次抓取 |
| `POST /admin/report/{daily\|weekly}` | 仅本机可调用，生成报告 |

---

## 7. 日报 / 周报

- 日报：每天 `REPORT_HOUR`（默认 08:00，`REPORT_TZ` 时区）生成，窗口为前一日 08:00 → 当日 08:00
- 周报：每周一同一时间生成，窗口为近 7 天
- 结构：一页结论 → 今日要点 → 六类分节 → 政策追踪 → 待核验 → 数据源状态 → 免责声明
- 排序：核验等级 > 置信度 > 发布时间
- 存储：写入 `reports` 表，同时落盘 `reports/YYYY-MM-DD-{daily\|weekly}.md`
- 导出：报告详情页「复制 Markdown」或「下载 .md」

手动生成：

```bat
python scripts\generate_report.py daily
python scripts\generate_report.py weekly --date 2026-11-26
```

---

## 8. 定时任务

### 方案一：Windows 计划任务（推荐，服务与抓取解耦）

以管理员身份打开命令提示符：

```bat
:: 每 2 小时抓取一次
schtasks /Create /TN "USComputeIntel-Fetch" /SC HOURLY /MO 2 ^
 /TR "\"C:\path\to\us-compute-intel\scripts\run_fetch.bat\"" /F

:: 每天 08:00 日报
schtasks /Create /TN "USComputeIntel-Daily" /SC DAILY /ST 08:00 ^
 /TR "\"C:\path\to\us-compute-intel\scripts\run_report.bat\" daily" /F

:: 每周一 08:00 周报
schtasks /Create /TN "USComputeIntel-Weekly" /SC WEEKLY /D MON /ST 08:00 ^
 /TR "\"C:\path\to\us-compute-intel\scripts\run_report.bat\" weekly" /F
```

查看 / 删除：

```bat
schtasks /Query /TN "USComputeIntel-Fetch"
schtasks /Delete /TN "USComputeIntel-Fetch" /F
```

日志在 `temporary/fetch.log` 与 `temporary/report.log`。

### 方案二：进程内 APScheduler

`.env` 中设置：

```
ENABLE_SCHEDULER=1
FETCH_INTERVAL_HOURS=2
REPORT_HOUR=8
```

然后 `start.bat`。服务必须在运行，任务才会触发；适合长期挂着的情报机。

### 修改更新频率

- 抓取频率：改 `FETCH_INTERVAL_HOURS`（APScheduler）或改计划任务的 `/MO`（Windows）
- 报告时间：改 `REPORT_HOUR`，或改计划任务的 `/ST`
- 时区：改 `REPORT_TZ`，例如 `America/New_York`

---

## 9. 中文摘要与 LLM（可选）

默认不依赖任何外部 API。要获得更通顺的摘要，在 `.env` 中填入 OpenAI 兼容接口：

```
LLM_API_KEY=sk-...
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
```

也支持 DeepSeek、Moonshot、通义等兼容 `/chat/completions` 的服务。配置后：

```bat
python scripts\reprocess.py
```

会重算已入库条目的分类与摘要（`summary_method=manual` 的人工条目会跳过）。

> API Key 只从环境变量 / `.env` 读取，不写进代码，也不会出现在前端。

---

## 10. 部署到 GitHub Pages（静态版）

GitHub Pages 只能托管静态文件，没有 Python 进程、没有 SQLite 写入、没有服务端路由。因此本项目提供一条独立的静态导出链路，**本机 FastAPI 版保持不变**：

```
GitHub Actions（定时）
  scripts/fetch_once.py          抓取 → SQLite（缓存跨运行保留）
  scripts/generate_report.py     日报 / 周报
  scripts/export_static.py       用同一套 Jinja 模板预渲染 → docs/
  actions/deploy-pages           发布 docs/
```

静态版与原版的差异只有这些：

| 能力 | 本机版 | 静态版 |
|---|---|---|
| 首页 / 分类 / 条目 / 州图 / 政策 / 公司 / 报告 / 来源 | 服务端渲染 | 预渲染，全量可访问 |
| 筛选（州 / 时间 / 来源 / 核验 / 关键词） | SQL 查询 | 浏览器读 `api/items.json` 就地隐藏行 |
| 站内搜索 | FTS5 / LIKE | 浏览器端匹配同一份 JSON |
| 「立即抓取」「生成报告」按钮 | 有 | 隐藏（改为 Actions 定时执行） |
| `POST /admin/*`、`/healthz` | 有 | 无 |
| 报告下载 | `/reports/{id}/download` | `/reports/{id}/download.md` |

链接全部使用相对路径（`./`、`../`、`../../`），因此同一份导出既能在本地 `python -m http.server` 预览，也能跑在 `https://<user>.github.io/<repo>/` 这类子路径下。

### 10.1 首次推送

本地仓库已经 `git init` 并完成首次提交，剩下的只有远端：

```bat
cd C:\path\to\us-compute-intel

:: 在 GitHub 上建一个空仓库（不要勾选 README / .gitignore / license），然后
git remote add origin https://github.com/<user>/<repo>.git
git branch -M main
git push -u origin main
```

如果换了机器或想从零重来：

```bat
git init
git add .
git commit -m "美国算力情报站：本地版 + 静态导出"
```

`.gitignore` 已排除 `data/*.db`、`vendor/`、`dist/`、`docs/`、`.env`。**数据库和密钥不会进仓库**；`docs/` 由 Actions 在运行时生成，作为 Pages 产物直接上传，不落 commit。仓库是公开的话，任何人都能看到 `sources.json` 与代码，但看不到你的数据库和 API Key。

### 10.2 打开 Pages

仓库 → Settings → Pages → **Build and deployment → Source** 选 **GitHub Actions**（不要选 “Deploy from a branch”，两种模式与本文的工作流不兼容）。保存后无需再配置，工作流会自己部署。

首次可手动触发验证：Actions → **Publish** → Run workflow → `report` 选 `none`。跑完后站点地址是 `https://<user>.github.io/<repo>/`。

### 10.3 配置 Secrets

仓库 → Settings → Secrets and variables → Actions → New repository secret。全部可选，缺省时行为如下：

| Secret | 缺省 | 作用 |
|---|---|---|
| `LLM_API_KEY` | 空 | 留空则摘要走规则模板，页面会标注「规则模板」 |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI 兼容接口基址，可换 DeepSeek / 通义 / Moonshot |
| `LLM_MODEL` | `gpt-4o-mini` | 摘要模型 |
| `SEC_USER_AGENT` | 内置字符串 | SEC EDGAR 要求可识别的 UA，建议填 `项目名 (联系邮箱)` |
| `USER_AGENT` | 内置字符串 | 抓取时的 UA，同样建议带联系方式 |

密钥只通过 `env:` 注入进程，不会写进代码，也不会出现在导出的 HTML 或 JSON 里。

### 10.4 定时策略

`on.schedule` 中的三条 cron（UTC）：

| cron | 对应北京时间 | 动作 |
|---|---|---|
| `30 */2 * * *` | 每 2 小时的 :30 | 抓取 → 导出 → 发布 |
| `0 0 * * *` | 每天 08:00 | 抓取 → 生成日报 → 导出 → 发布 |
| `15 0 * * 1` | 周一 08:15 | 抓取 → 生成周报 → 导出 → 发布 |

- GitHub 的定时任务在高峰期可能延迟几分钟到几十分钟，不能当作精确闹钟
- 仓库 60 天没有任何提交时，GitHub 会自动停用 `schedule`；需要的话到 Actions 页面重新 Enable
- 抓取失败不会阻断发布：单源错误写入 `fetch_logs` 与 `sources.last_error`，站点照旧更新，`/sources` 页面能看到哪个源挂了
- 数据库靠 `actions/cache` 跨运行保留：`restore-keys: intel-db-` 命中最近一份，每次运行结束用 `github.run_id` 存档一份。缓存超过 7 天未被访问会被 GitHub 回收；如果发现历史条目断层，多半是缓存过期，重新触发一次工作流即可

### 10.5 本地预览静态版

```bat
python scripts\export_static.py --force
python -m http.server 8000 --directory docs
```

打开 http://127.0.0.1:8000 。注意：

- 必须用 HTTP 服务器，直接双击 `docs/index.html` 会因 `file://` 协议限制导致 `fetch` 失败，筛选与搜索不工作
- 导出前先停掉占用 `docs/` 的进程，否则 Windows 会因目录被占用而 `PermissionError`
- `--limit` 控制导出多少条目页（默认 2000），`--force` 允许覆盖非本脚本生成的目录

### 10.6 静态版的取舍

- **不能实时抓取**：网页上没有「立即抓取」，数据新鲜度取决于 Actions 的运行间隔
- **不能站内提交**：没有登录、没有表单写库，所有写操作都在 Actions 里
- **筛选是客户端行为**：关掉 JavaScript 时，分类页只显示预渲染的首批条目（默认 300 条），搜索页为空。这是有意的降级，保证搜索引擎和无 JS 读者至少能读到内容
- **`api/items.json` 会变大**：当前 507 条约 524 KB，条目上万时建议给导出脚本加时间窗口（例如只导出近 180 天）

---

## 11. 部署到云（可选）

当前默认是本机形态。若需公网访问：

1. 用 `uvicorn app.main:app --host 0.0.0.0 --port 8787` 启动，前置 Nginx / Caddy 做 TLS
2. `POST /admin/*` 仅允许本机调用，公网部署时不要把管理接口暴露出去；如需远程触发，改成带 token 的鉴权或只保留计划任务
3. SQLite 适合单机；多实例部署需换成 Postgres（`db.py` 的连接层是唯一改动点）
4. 抓取任务建议放在独立进程 / 容器，避免和 Web 进程争用

---

## 12. 合规与数据边界

- 遵循目标站点 robots.txt 与付费墙限制，不绕过登录或反爬
- 只保存标题、摘要（压缩转述）、来源、时间、结构化字段与原文链接，不存储全文
- 中文媒体只作为线索，需回溯到原始英文来源后才计入
- 金额、MW、日期无法核验时留空并在 UI 标「待核验」，不做推测
- 页面显著位置展示「仅供参考，不构成投资建议」

---

## 13. 故障排查

| 现象 | 处理 |
|---|---|
| `ModuleNotFoundError` | 先跑 `setup.bat`；确认 `vendor/` 存在；用 `start.bat` 而非直接 `python app/main.py` |
| 端口被占用 | 改 `.env` 的 `PORT`，或 `netstat -ano | findstr :8787` 找到进程 |
| 某源一直失败 | 打开 `/sources` 看 `last_error`；`python scripts/test_sources.py` 探测连通性；必要时在 `sources.json` 里 `enabled:false` |
| 分类不准 | 调 `app/classify.py` 的 `KEYWORDS`，然后 `python scripts/reprocess.py` |
| 摘要太模板化 | 配置 `LLM_API_KEY` 后重新 `reprocess.py` |
| 报告为空 | 日报窗口是前一日 08:00 → 当日 08:00；确认该窗口内确有条目，或生成周报 |
| 搜索无结果 | 确认 FTS5 可用（`/healthz`）；不可用时自动降级 LIKE，检查关键词是否为停用词 |
| 中文乱码（命令行） | 用 `chcp 65001` 或 `set PYTHONIOENCODING=utf-8`；浏览器页面不受影响 |

---

## 14. 验收对照

| 验收项 | 实现位置 |
|---|---|
| 最近 24 小时新增可见，含来源与时间 | 首页 KPI + 「最新时间线」；每条显示来源、相对时间、原文链接 |
| 同一事件多源合并 | `app/dedupe.py`；详情页「来源与关联报道」 |
| 页面显示最后更新时间 | 顶栏「最后更新」+ 数据源健康状态 |
| 抓取失败有提示 | 顶部告警条 + `/sources` 状态表 |
| 日报可复制 Markdown | 报告详情页「复制 Markdown」/「下载 .md」 |
| 待核验明确标记 | 统一徽章（已核验 / 多源交叉 / 待核验） |
| README 覆盖配置、运行、部署、改频率 | 本文档 |

---

*本 README 由项目代码同步维护；如与页面文案冲突，以页面与代码为准。*