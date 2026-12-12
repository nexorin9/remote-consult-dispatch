# 远程会诊受理派单系统

> 受理岗把基层提交的会诊申请拖进窗口，2 分钟内拿到一张固定列的会诊要素表（症状、病程、既往史、在用药物各归一行，每行带原文片段与字符偏移）、一条派单建议（归一科别 + 普通/急会诊）和一份缺件清单；逐条确认后一次写回区域远程会诊平台，形成正式受理结论，平台退回原因回流本机，下次同类申请直接标出「上次被退回的原因」。

本工具部署在远程医学中心受理岗工作站（桌面常驻小工具：主窗口 + 系统托盘 + 本机 SQLite），只对接区域远程会诊平台的三条 REST 路径，不直连 HIS / 电子病历。所有凭据从环境变量读取，不入库。

## 适用场景 / 目标岗位

| 岗位 | 什么时候用 | 得到什么 |
|------|------------|----------|
| 远程医学中心受理岗 / 会诊协调员 | 早班打开待受理队列，平台里堆着几十份基层提交的会诊申请 | 每份申请一张固定列要素表 + 派单建议 + 缺件清单，逐条确认后可一次写回 |
| 远程医学中心受理岗 | 基层原写法只写了「心内」，不确定归到哪个专科 | 归一后的科别、基层原文写法、支撑该判断的依据片段三列并列，人工一眼核对 |
| 远程医学中心受理岗 | 判断这份申请该按普通会诊还是急会诊受理 | 类别建议（只出「普通」「急」两种官方取值）+ 时限提示文案 |
| 远程医学中心受理岗 | 申请材料不齐，怕漏掉必填项 | 缺件清单：缺什么、依据哪条要求，逐条列出（进清单不等于拒收） |
| 基层申请医生 | 上一份申请被平台退回，不知道原因 | 下一次同类申请在窗口上直接标出「上次被退回的原因」 |
| 远程医学中心信息科运维 | 安装、配置凭据、排查异常 | 环境变量配置面 + 只增不改的审计链（按申请编号可反查） |

## 能力要点

- **一份申请变成一张能核对的要素表**：病情简介这段自由文本被拆成 8 类固定要素（主诉现症、病程演变、既往史、在用药物、过敏史、检查检验所见、专科线索、阴性否定所见），每行带原文片段与起止字符偏移，点一行就能跳回原文原位核对。
- **分得清「本人」还是「家属」**：像「其母有高血压史」这类叙述，通过指代归并判断这段既往史属于患者本人还是家属——家属的既往史不并进患者既往史，直接影响该派哪个专科。
- **写回前必须人工确认**：模型与规则产出的一律是待确认草稿，逐条勾选确认、改写或驳回之后才允许写回；只要还有一条没确认，提交按钮就是禁用的，模型永远不会自己把申请推出去。
- **退回原因会回流**：平台回执里的退回原因写进本机状态库并按机构与要素类目建索引，下次再遇到同类申请，窗口上直接标出上次被退回的原因，不用再打电话问一遍。
- **重复提交不会重复落单**：写回带幂等键（申请编号 + 请求体的规范化哈希），同一份申请重试永远用同一把键；写回失败按指数退避重试，超过次数转「待写回」并在托盘角标提示，既不静默丢弃也不重复落单。
- **模型不可达时照样能干活**：语义归类走不通时退回确定性分析（切句切词、词性、依存骨架、字符偏移、亲属与代词规则命中），每行标「未经模型归类」，顶栏常驻告警并禁用自动提交。

## 快速开始

### 依赖

- Python ≥ 3.10
- 桌面环境：Windows 10/11 或 macOS（Linux 需带图形环境）
- 中文分析底座：`spacy` + `zh_core_web_sm`（首次安装需联网下载一次）；模型不可用时自动切 `jieba` 兜底后端，偏移仍可用

### 安装

```bash
# 1. 进入项目目录并建虚拟环境
cd remote-consult-dispatch
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 2. 装依赖
python -m pip install -r requirements.txt
python -m spacy download zh_core_web_sm

# 3. 以可编辑方式安装本包（提供 python -m remote_consult_dispatch 入口）
python -m pip install -e .
```

### 配置

复制 `.env.example` 为 `.env` 后填入真实值（`.env` 已被 `.gitignore` 排除，不会入库）：

```bash
cp .env.example .env
```

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `TELECONSULT_BASE_URL` | 无（必填） | 区域远程会诊平台基地址，不带尾部斜杠；三条 REST 路径均以此为前缀 |
| `TELECONSULT_API_TOKEN` | 无（必填） | 平台 Bearer 凭据，请求头 `Authorization: Bearer $TELECONSULT_API_TOKEN` |
| `MODEL_BASE_URL` | 无（必填） | OpenAI-compatible 模型服务基地址，形如 `https://<host>/v1` |
| `MODEL_API_KEY` | 无（必填） | 模型服务凭据，请求头 `Authorization: Bearer $MODEL_API_KEY` |
| `MODEL_NAME` | 无（必填） | 使用的模型名，对应请求体 `model` 字段 |
| `MODEL_TIMEOUT` | 无（必填） | 模型调用总超时（秒），须为正数；超时后按退避重试，重试耗尽转确定性降级 |

### 构建与验证

```bash
# 跑测试
python -m pytest -q

# 打印版本与交付形态，确认环境可用
python -m remote_consult_dispatch --version

# 端到端跑一条最窄主路径：拉 1 份申请 → 生成要素表 → 确认 → 写回 → 读回执
python -m remote_consult_dispatch roundtrip
```

### 主命令速查

```bash
python -m remote_consult_dispatch --version      # 打印版本与交付形态
python -m remote_consult_dispatch run --date 2026-11-10                    # 只拉队列并出待确认草稿
python -m remote_consult_dispatch run --date 2026-11-10 --confirm --model  # 人工确认 + 模型网关 + 写回
python -m remote_consult_dispatch roundtrip       # 单份最小往返（联调用）
python -m remote_consult_dispatch plan --org 某机构   # 只读预览：这份申请会跑哪些分析
python -m remote_consult_dispatch stats --golden tests/data/golden/  # 要素类目一致率统计
python -m remote_consult_dispatch resume          # 重放「待写回」清单，仍用原幂等键
```

## 命令 / API / 配置说明

### 关键配置项

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `TELECONSULT_BASE_URL` | 无（必填，缺失即启动报错 `CONFIG_MISSING`） | 平台基地址；不默认指向 localhost 或 example 域 |
| `TELECONSULT_API_TOKEN` | 无（必填） | 平台 Bearer 凭据，只从环境变量读，不落配置文件 |
| `MODEL_BASE_URL` | 无（必填） | OpenAI-compatible 端点基地址 |
| `MODEL_API_KEY` | 无（必填） | 模型服务凭据 |
| `MODEL_NAME` | 无（必填） | 模型名 |
| `MODEL_TIMEOUT` | 无（必填） | 总超时（秒）；连接/读超时与总超时都受它约束 |
| `HTTP_PROXY` | 空 | 院内代理地址，留空表示不走代理 |

### CLI 子命令 / 接口端点

| 命令或路径 | 用途 | 关键参数 |
|------------|------|----------|
| `python -m remote_consult_dispatch run` | 拉队列 → 要素表 → 确认 → 写回 → 回执回流 | `--date`（yyyy-mm-dd）、`--confirm`（显式人工确认）、`--model`（启用模型网关）、`--limit`、`--out`、`--db`；不带 `--confirm` 只出草稿 |
| `python -m remote_consult_dispatch roundtrip` | 单份最小往返，打印可核对回执 | `--date`、`--request-id`、`--out`、`--db` |
| `python -m remote_consult_dispatch plan` | 只读预览执行计划，不拉队列、不写状态 | `--template`（模板版本）、`--org`（来源机构） |
| `python -m remote_consult_dispatch stats` | 打印要素类目一致率与归属一致率 | `--golden`（标注目录）、`--requests`（样例目录）、`--threshold` |
| `python -m remote_consult_dispatch resume` | 逐条重放「待写回」清单，沿用原幂等键 | `--db`、`--operator` |
| `python -m remote_consult_dispatch selftest` | 无需网络的轻量自检 | 无 |
| `python -m remote_consult_dispatch ui` | 启动桌面主窗口，关窗收托盘常驻 | 无 |
| `bash scripts/verify.sh` | 可重复验证：装依赖 → 258 项测试 → 单份往返 → 一致率 | 无 |
| `GET /api/v1/consult-requests` | 平台入站：拉待受理队列 | query：`status=submitted`、`received_date=yyyy-mm-dd`；头：`Authorization: Bearer` |
| `POST /api/v1/consult-requests/{request_id}/dispatch` | 平台出站：写回正式受理结论 | 头：`Authorization: Bearer` + `Idempotency-Key`（申请编号 + 请求体规范化哈希） |
| `GET /api/v1/consult-requests/{request_id}/receipt` | 平台入站：读回执与退回原因 | 头：`Authorization: Bearer` |

派单写回请求体字段：`request_id` / `source_org` / `patient_ref` / `specialty`（归一科别）/ `specialty_raw`（基层原文写法）/ `specialty_basis`（依据片段）/ `urgency`（`routine` / `urgent`）/ `elements[]`（要素表 9 列）/ `missing_docs[]`（`doc_code` + `doc_label` + `reason`）/ `submitter` / `operator` / `dispatched_at`。

### 错误与降级

| 场景 | 表现 | 处理方式 |
|------|------|----------|
| 环境变量缺失 | 启动即报错 `CONFIG_MISSING` | 指名缺哪个变量，不猜默认值、不默认连 localhost |
| 平台不可达 | 队列标「离线」，拉取任务进离线队列 | 不丢件，恢复后从游标续拉；本机导入的申请照常分析 |
| 平台 5xx / 429 | 写回失败 | 指数退避重试 ≤3 次；超次置 `pending_writeback`，托盘角标提示 |
| 平台 4xx | 写回失败 | 不重试，直接落错误码 |
| 重复写回 | 同申请编号再次提交 | 幂等键命中，返回既有回执，不产生第二次写回 |
| 模型不可达 / 超时 | 要素表照常产出，每行标「未经模型归类」 | 退回确定性分析 + 规则归类；顶栏常驻告警，自动提交禁用 |
| 模型返回非 JSON / 结构校验失败 | 该行标红并退回人工 | 只影响该行，其余行不受影响，不污染整份申请 |
| 要素枚举越界 / 偏移越界 | 该行判失败 | 记错误码，不静默纠正、不改写业务状态 |
| 申请编号缺失或格式不符 | 该份拒收 | 记 `REQUEST_ID_INVALID`，不猜号、不本地造号 |
| 非法状态跃迁（如未确认直接写回） | 提交被拒 | 停在「待确认」，记审计行 |

### 对接现有系统

本产品只有三条对外路径，全部指向区域远程会诊平台，不直连 HIS / 电子病历 / 区域主索引：

| 方向 | 方法与路径 | 凭据来源 | 说明 |
|------|------------|----------|----------|
| 入站读队列 | `GET {TELECONSULT_BASE_URL}/api/v1/consult-requests?status=submitted&received_date={yyyy-mm-dd}` | `TELECONSULT_API_TOKEN` | 按日增量拉取，返回申请单对象列表 |
| 出站写回 | `POST {TELECONSULT_BASE_URL}/api/v1/consult-requests/{request_id}/dispatch` | `TELECONSULT_API_TOKEN` | 带 `Idempotency-Key`；这是本产品唯一改变真实业务状态的写入 |
| 入站读回执 | `GET {TELECONSULT_BASE_URL}/api/v1/consult-requests/{request_id}/receipt` | `TELECONSULT_API_TOKEN` | 解析回执号、状态、退回原因码与退回原因文本 |

入站申请单字段（最小集）：`request_id`（必填，格式不符拒收）/ `source_org` / `patient_ref`（区域内伪引用，不含姓名、身份证、住址）/ `received_at` / `requester_name` / `requester_dept` / `specialty_requested`（基层原写法）/ `urgency_requested`（`routine` / `urgent`）/ `summary_text`（必填，主分析对象）/ `attachments[]`（病历摘要 / 检验报告 / 检查报告 / 影像资料 / 病理图文资料 / 知情同意书）/ `consent_signed`。

**实连边界**：区域远程会诊平台与真实模型端点在本环境均未实连。产品代码保留真实 REST 与 OpenAI-compatible 协议、Bearer 凭据位与错误分级；`scripts/local_platform.py`、`scripts/local_model.py` 只作为 `scripts/verify.sh` 与单测中的协议替身，脱敏替身数据只出现在 `tests/data/`，不是最终对接方式。真实上线时把 `.env` 中的基地址与凭据指向院内平台与模型服务即可，无需改代码。

## 典型场景

### 场景 1：早班一次性处理三十份待受理申请

受理岗早班打开托盘角标，看到待受理 30 份；点「立即拉取」，程序按当天日期增量拉回队列并逐份跑要素，批量产出 30 张要素表；过程中有一份解析失败，该份单独挂「分析失败」，其余 29 份照常出表，整批不中断。

```bash
# 按当天日期拉取并跑完全流程（不带 --confirm 时只出要素表，不写回）
python -m remote_consult_dispatch run --date 2026-11-10

# 导出当批要素表到 out/elements.csv（双行表头，Excel 可直接打开）
```

### 场景 2：逐条核对要素后写回形成受理结论

受理岗在窗口里打开一份申请，右侧看到要素表：主诉、病程、既往史各占一行，每行带原文片段；点其中一行，左侧原文区高亮对应片段核对；家属的既往史那行归属标的是「家属」，不会并进患者本人既往史。全部逐条勾选确认后，结论区填好归一科别与操作人，点提交，一次写回平台并弹出回执号。

```bash
# 只跑一份最小往返并打印回执号与状态（确认动作由该命令显式触发）
python -m remote_consult_dispatch roundtrip --date 2026-11-10 --request-id <申请编号>
```

### 场景 3：同类申请再次出现时直接看到上次被退回的原因

平台上一份申请因为「缺知情同意书」被退回，原因已回流本机状态库。今天又来一份同样没传同意书的申请，窗口在缺件面板上直接标出「上次被退回的原因：缺知情同意书」，受理岗直接按退回原因列出的缺件清单补料，不用再打电话回基层问一遍。

```bash
# 下一批同类申请照常跑，窗口的历史退回面板会带上回流原因
python -m remote_consult_dispatch run --date 2026-11-11 --confirm --model
```

## 输出样例

### 要素表（固定 9 列）

要素表以固定列 + 表头注释行落盘，可回读、可交接：

```
# table=consult_elements schema=v1 generated_at=2026-11-10T08:12:33
element_code	value	evidence_span	start_char	end_char	subject	coref_chain	confidence	status
history_present	反复发作3年	反复发作3年	12	18	patient	1	0.93	unconfirmed
past_history	母亲有高血压史	母亲有高血压史	19	27	family	2	0.88	unconfirmed
exam_result	心电图示ST段压低	心电图示ST段压低	28	37	patient	1	0.95	unconfirmed
```

### 派单结论

| 字段 | 取值 |
|------|------|
| 归一科别 | 心血管内科 |
| 基层原文写法 | 心内 |
| 依据片段 | 心电图示ST段压低 |
| 会诊类别 | 普通 |
| 操作人 | 受理岗账号 |

### 缺件清单

| doc_code | doc_label | reason |
|----------|-----------|--------|
| `consent_signed` | 知情同意书 | 受理前置材料缺失（国卫医发〔2018〕25号 第三部分 远程会诊） |
| `medical_record_summary` | 病历摘要 | 邀请事项须含患者相关病历摘要 |

### 终端回执

```bash
$ python -m remote_consult_dispatch roundtrip --request-id <申请编号>
回执号: RC-2026-11-10-0007
状态: dispatched
幂等键前 12 位: 9f2a7c1b4e60
```

## 概念 / 实测对照

### 视觉目标

视觉目标卡落在 `docs/concepts/visual-target.md`（结构化卡片，不含伪造图片），三态描述如下：

- **起始态**：深色侧栏 + 浅色内容区的双栏工作台，左侧待受理队列尚未拉取，中央主区显示空态提示「当前没有待受理申请，点击右上角『立即拉取』」与一个拉取按钮，托盘角标显示 0。
- **首个可用瞬间**：队列列表出现若干行（来源机构 / 接收时间 / 会诊类别 / 状态色标），中央切换为 9 列要素表视图，行色带随确认状态变化，右侧缺件面板列出缺什么、依据哪条要求。
- **成形态**：要素表逐条确认完成，结论区显示归一科别、基层原文写法、依据片段、普通/急与操作人，提交按钮可用；顶栏无降级告警条，托盘角标显示待写回数。

配色（具体色值）、字体层级、8px 间距栅格与「只允许当前依赖做得出来的元素」的约束清单，见 `docs/concepts/visual-target.md`。

### 实测证据

真实运行截图落在 `docs/screenshots/`，由程序以离屏渲染真实抓取（真实终端会话 / 真实界面渲染 / 真实导出报告片段），不使用设计稿或概念图冒充。

| 截图 | 这张图证明了什么 |
|------|------------------|
| ![1440 宽工作台：深色侧栏 + 9 列要素表主角](docs/screenshots/main_1440.png) | 1440 宽下主窗口只有要素表一个视觉主角，队列、缺件与历史退回退为次级面板；证明一屏一主角与中后台信息架构落地。 |
| ![1024 宽工作台：面板折叠仍不溢出](docs/screenshots/main_1024.png) | 1024 宽下侧栏与结论区按响应式档位收缩，9 列要素表仍是主区域；证明中等宽度不靠横向滚动硬撑。 |
| ![768 宽窄档](docs/screenshots/narrow_768.png) | 768 宽下侧栏收起、面板改为纵向堆叠，关键字段仍可见；证明窄档可用。 |
| ![模型降级告警条与禁用提交](docs/screenshots/degraded_alert.png) | 模型不可达时顶部常驻告警条可见、提交按钮禁用；证明降级态不会自动推进业务状态。 |
| ![错误态与可复制详情](docs/screenshots/error_state.png) | 错误态给出错误码与可复制详情，而非空白页或原生弹窗；证明异常可交接、可追溯。 |

> **诚实标注**：上侧为视觉目标（设计意图），下侧为实测证据（真实运行抓图）。目标与实现在视觉上必然有差距——例如实测截图中的真实申请数据来自脱敏样例，字体渲染与配色也会随操作系统不同而变化；本节不声称两者完全一致，也不生成「事后效果图」去抹平差距。

## 界面

界面为 PySide6 桌面常驻工作台，令牌由 `ui/theme.py` 单一生成并注入 `theme.qss`：深色侧栏、浅色内容区、语义色状态，表格数值列使用等宽数字对齐。七态在代码中可定位：加载态显示进度与已完成份数；空态说明「当前没有待受理申请」并给出拉取入口；错误态显示错误码与可复制详情；满态用真实脱敏样例铺满表格；禁用态用于降级与未确认闸门；焦点态有可见焦点环；离线态提示本地队列不丢件。

上面「实测证据」中的五张截图均由 `QWidget.grab()` 离屏真实渲染抓取，覆盖 1440 / 1024 / 768 三档宽度、模型降级告警与错误态。重新采集命令：

```bash
QT_QPA_PLATFORM=offscreen python scripts/capture_screenshots.py
```

## 架构与数据流

```
区域远程会诊平台
   │  GET /api/v1/consult-requests?status=submitted&received_date=...
   │  Authorization: Bearer $TELECONSULT_API_TOKEN
   ▼
[受理队列缓存 · 本机 SQLite]
   │
   ▼
[分析链装配]  按要素模板声明的 PROVIDES / REQUIRES 自动排出执行序
   ├─► [中文分析器] 分句 / 分词 / 词性 / 依存 / 实体 + 字符偏移
   ├─► [同指归并]   选出代表指代 + 零指代独立成链
   └─► [固定列表格] 9 列固定列 + 表头注释行 + 可回读
   │
   ▼
[ModelGateway · OpenAI-compatible]  自由文本 → 要素类目 / 要素值 / 依据片段 / 偏移 / 科别 / 类别 / 缺件
   │     └─ 降级：不可达 → 只出确定性分析与规则归类，每行标「未经模型归类」，禁止自动提交
   ▼
[守门层]  编码 6 位结构校验 · 禁写诊断与治疗建议词表 · 法定必填要素核对
   │
   ▼
[人工确认]  逐条 勾选 / 改写 / 驳回  →  存在未确认行则拒绝派单
   │
   ▼
POST /api/v1/consult-requests/{request_id}/dispatch
   │  Authorization: Bearer + Idempotency-Key: sha256(request_id | canonical_json(body))
   ▼
GET /api/v1/consult-requests/{request_id}/receipt
   │
   ▼
[本机状态库]  回执 + 退回原因回流 → 下次同类申请直接标出「上次被退回的原因」
```

### 关键不变量

- **幂等键**：写回幂等键 = `sha256(申请编号 + "|" + 规范化请求体)`；同一份申请同一请求体永远生成同一把键，重试不重复落单。
- **确认闸门**：要素表存在未确认行或被守门层拦截的行时，写回被拒，状态停在「待确认」；模型不得推进任何业务状态。
- **非法跃迁拒绝**：受理状态迁移表集中定义，越级跃迁（如未分析直接派单）直接拒绝并记审计行，不静默改数据。
- **失败不静默**：批内单份失败只挂该份，平台 5xx 退避重试超次转「待写回」，模型不可达转确定性降级——全部带错误码且在托盘角标与状态栏可见。
- **审计只增不改**：审计链记申请编号 / 操作人 / 时间 / 要素摘要（类目 + 偏移，不含原文全文）/ 模型调用元数据 / 幂等键；不记姓名、身份证、住址。

## 安全与合规边界

- 本产品只做**受理环节**的结构化整理与派单建议，**不出具诊断结论、不给治疗方案建议、不代医师签名**；诊疗意见仍由受邀方医师本人出具。
- 要素值与依据片段一律取自基层提交的原文，程序不新增疾病判断；输出中出现诊断结论词、治疗方案词、剂量调整词时由禁写词表拦下该行并记录原因。
- 会诊类别只映射官方既有取值「普通」「急」，时限（普通 24 小时安排 / 急会诊 6 小时完成）仅作提示文案，不作硬判定。
- 患者侧只用区域内伪引用 `patient_ref`，全流程不落姓名 / 身份证 / 住址；审计链只记要素类目与偏移，不记原文全文。
- 全部凭据从环境变量读取，不写入代码、不写入配置文件、不入库；数据只落本机 SQLite，随工作站账号目录存放。

## 验收与自检

| 验收项 | 命令 | 期望结果 |
|--------|------|----------|
| 版本与形态自述 | `python -m remote_consult_dispatch --version` | 打印「远程会诊受理派单系统 v0.1.0 · 桌面常驻小工具…」 |
| 测试全绿 | `python -m pytest -q` | 全部通过 |
| 最小往返 | `python -m remote_consult_dispatch roundtrip` | 打印回执号、状态与幂等键前 12 位 |
| 批量要素表 | `python -m remote_consult_dispatch run --date 2026-11-10` | 生成 `out/elements.csv`（双行表头，9 列）与 `out/receipt.json` |
| 一致率统计 | `python -m remote_consult_dispatch stats --golden tests/data/golden/` | 打印要素类目一致率（验收门槛 ≥ 0.8）与分错误码计数 |
| 幂等不重复落单 | 同申请编号重复提交两次 | 平台侧只落一条，本机回执表只有一条记录 |
| 降级不误推进 | 模型端点全部 5xx | 要素表照常产出、每行带「未经模型归类」、写回请求未发出 |

## 项目结构

```
remote-consult-dispatch/
├── README.md                      # 中文产品说明（本文件）
├── qrcode.jpg                     # 公众号二维码（关注区块引用，入库保留）
├── requirements.txt               # 依赖清单
├── pyproject.toml                 # 打包与 pytest 配置（src 布局）
├── .env.example                   # 环境变量模板（值留空，复制为 .env 后填）
├── .gitignore                     # 排除凭据、运行时数据与缓存
├── docs/
│   ├── concepts/
│   │   └── visual-target.md       # 结构化视觉目标卡（无伪造图片）
│   ├── screenshots/               # 真实运行截图（离屏渲染抓取）
│   ├── data-sources.md            # 数据来源、规模、字段贴合度与许可证
│   └── metrics.md                 # 要素类目一致率 / 归属一致率统计口径
├── scripts/
│   ├── fetch_public_data.py       # 公开评测集脚本化下载 + 完整性校验 + 断网降级
│   ├── generate_samples.py        # 30 份脱敏申请单 + 10 份标注基准生成
│   ├── local_platform.py          # 区域平台协议替身（仅验证用）
│   ├── local_model.py             # OpenAI-compatible 协议替身（仅验证用）
│   ├── capture_screenshots.py     # offscreen 真实渲染抓图
│   ├── verify.py / verify.sh      # 可重复验证：装依赖 → 测试 → 往返 → 统计
├── resources/                     # 外置可更新资源：线索词表 / 禁写词 / ICD 字典 / 提示版本
├── theme.qss                      # 由 ui/theme.py 令牌生成的 Qt 样式表
├── design-system/                 # tokens.css / tokens.json 令牌源文件
├── src/remote_consult_dispatch/
│   ├── __init__.py                # 版本与交付形态常量
│   ├── __main__.py                # CLI 入口：run / roundtrip / plan / stats / resume / ui
│   ├── common.py / config.py / errors.py / rules_data.py  # 共享工具与配置面
│   ├── pipeline.py                # 主干编排：分析 → 确认 → 写回 → 回执
│   ├── analysis_chain/            # 分析链依赖装配：注册表 / 拓扑求解 / 模板
│   ├── zh_analyzer/               # 中文分析执行器：分句分词词性依存实体 + 字符偏移
│   ├── coref_chain/               # 同指归并：mention 聚簇 / 代表选取 / 零指代独立
│   ├── element_table/             # 固定列要素表：schema / 写出 / 回读 / CSV / 统计
│   ├── model_gateway/             # 单一 OpenAI-compatible 网关：结构化输出 / 重试 / 元数据
│   ├── rule_guard/                # 守门层：编码结构校验 / 禁写词表 / 法定必填要素
│   ├── teleconsult_client/        # 平台对接层：队列读 / 派单写 / 回执读 / 契约常量
│   ├── dispatch_state/            # 受理状态机 + 幂等键 + 退避重试
│   ├── store/                     # 本机 SQLite：schema 与数据访问对象
│   ├── audit/                     # 只增不改审计链与模型调用元数据
│   └── ui/                        # 桌面界面：主题 token / 主窗口 / 要素表 / 面板 / 托盘
└── tests/                         # 契约测试 / 黄金样本对照 / 规模与一致率验收
```

## License

MIT

---

## 关注我们

欢迎扫码关注公众号，获取项目更新与交流加群：

![关注我们](qrcode.jpg)