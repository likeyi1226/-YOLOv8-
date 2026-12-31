# 基于YOLOv8的明安实验室安全行为智能监测系统的设计与实现

本科毕业设计项目。系统以 YOLOv8 目标检测为核心，对实验室场景中的防护装备穿戴情况与危险区域入侵行为进行智能识别，并提供实验室准入登记、违规抓拍取证、整改复查闭环、人员安全积分、告警通知和统计分析报表等管理功能。

- 题目：基于YOLOv8的明安实验室安全行为智能监测系统的设计与实现
- 技术栈：Python · YOLOv8 (ultralytics) · OpenCV · FastAPI · MySQL · Vue 3 · ECharts

## 当前进度

- [x] 选题申报（题目、选题依据已通过；功能介绍已按要求改为 465 字 8 条）
- [x] 数据集准备与训练链路验证（详见 `ai_service/`）
- [x] **M0 项目骨架 + 数据库 + 初始化**
- [x] **M1 登录认证 + 角色权限 + 基础配置**
- [x] **M2 模型训练 + 推理封装**
- [x] **M3 穿戴违规检测规则引擎**
- [x] **M4 危险区域入侵检测 + 实时监控**
- [x] **M5 抓拍取证 + 违规记录**
- [x] **M6 整改复查闭环**
- [x] **M7 人员安全积分**
- [x] **M8 实验室准入登记**
- [x] **M9 告警通知**
- [x] **M10 统计分析与报表**
- [x] **M11 系统测试、演示数据与交付**
- [x] **M12 论文与答辩材料（论文工作稿、答辩 PPT、三问稿）**

## 目录结构

```text
lab-safety/
├─ ai_service/              # AI 检测服务与模型训练脚本（M2 起）
│  ├─ dataset/data.yaml    # YOLO 数据集配置（图片/标签不入库）
│  ├─ models/              # 模型权重放这里（不入库）
│  ├─ scripts/             # 数据准备、格式转换、训练脚本
│  └─ README.md
├─ backend/                # FastAPI 后端
│  ├─ app/
│  │  ├─ api/              # 路由
│  │  ├─ core/             # 配置、安全
│  │  ├─ db/               # 数据库会话
│  │  ├─ models/           # SQLAlchemy ORM 模型
│  │  └─ scripts/          # 种子数据等脚本
│  ├─ tests/
│  ├─ requirements.txt
│  └─ .env.example
├─ frontend/               # Vue 3 + Vite 管理端
├─ scripts/                # 一键启动脚本（start_all.ps1）
├─ database/init.sql       # MySQL 建库建表脚本
├─ storage/                # 运行期文件（抓拍图、上传文件）、demo/ 演示抓拍素材、sample.mp4 演示视频
└─ docs/
```

## 快速开始

### 1. 准备 MySQL 数据库

需要 MySQL 8.x。进入项目根目录，执行建库建表脚本：

```bash
mysql --default-character-set=utf8mb4 -u root -p -e "source database/init.sql"
```

然后创建应用账号（把密码换成你自己的）：

```sql
CREATE USER IF NOT EXISTS 'lab_user'@'localhost' IDENTIFIED BY 'lab_pass';
CREATE USER IF NOT EXISTS 'lab_user'@'127.0.0.1' IDENTIFIED BY 'lab_pass';
GRANT ALL PRIVILEGES ON lab_safety.* TO 'lab_user'@'localhost';
GRANT ALL PRIVILEGES ON lab_safety.* TO 'lab_user'@'127.0.0.1';
FLUSH PRIVILEGES;
```

### 2. 启动后端

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# 编辑 .env，确认 DATABASE_URL 与上面的数据库账号一致
python -m app.scripts.seed
python -m app.scripts.seed_demo   # 可选：写入演示数据（实验室/摄像头/规则/示例违规等）
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- 健康检查：http://127.0.0.1:8000/api/v1/health
- 接口文档：http://127.0.0.1:8000/docs

### 3. 启动前端

```powershell
cd frontend
pnpm install
pnpm dev
```

打开 http://localhost:5173 ，使用下方演示账号登录。登录后的工作台会自动显示后端与数据库健康状态；管理员和实验室管理员可以看到用户、实验室、摄像头、检测规则管理菜单。

### 4. 演示账号（种子数据）

| 用户名 | 密码 | 角色 |
|---|---|---|
| admin | admin123 | 系统管理员 |
| labadmin | labadmin123 | 实验室管理员 |
| student | student123 | 学生（李培强） |
| student2 | student123 | 学生（王小明，运行 `seed_demo` 后创建） |

> 以上仅用于本地开发演示；登录后可在右上角菜单修改密码，生产环境不要使用默认口令。

## 一键启动与演示数据（M11）

- 启动脚本（Windows PowerShell，会跳过已经监听的端口）：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1
# 没有 AI 环境时只启动后端和前端
powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1 -NoAi
# 仅查看将执行的命令，不实际启动
powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1 -DryRun
```

- 脚本默认后端使用 `backend\.venv\Scripts\python.exe`；AI 服务依次尝试环境变量 `LAB_AI_PYTHON`、`ai_service\.venv\Scripts\python.exe`、仓库同级的 `yolo_env\Scripts\python.exe`，也可用 `-AiPython <python.exe>` 指定；前端使用 PATH 中的 `pnpm`（可用 `-PnpmCommand` 指定）。
- 演示数据脚本（幂等，可重复执行；首次会生成 1 个账号、1 个实验室、2 个摄像头/规则、7 条演示违规、3 张不同状态整改单、积分台账、19 条通知、2 条准入记录）：

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.scripts.seed_demo
```

  `seed_demo` 在基础 `seed` 之上创建，演示违规的备注以 `[M11演示]` 开头，演示抓拍图来自 `storage/demo/evidence_intrusion.jpg`（脚本会复制到 `storage/snapshots/demo/` 供 `/media` 访问）；低分演示状态以 `[M11演示]` 积分台账/预警通知标记。
- 8 模块端到端演示脚本（要求后端已启动并执行过 `seed_demo`）：

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.scripts.e2e_demo
```

  脚本依次验证：准入申请/审批/签到 → 模拟 AI 上报穿戴违规与入侵 → 抓拍 `/media` 可访问、管理员确认绑定/忽略 → 自动生成整改单并完成开始/提交/复核 → 自动扣分与积分台账 → 通知未读数/内容/标记已读 → 统计分析总览与 CSV/XLSX 导出，全部通过后退出码为 0。脚本通过后端内部接口模拟 AI 上报；真实 YOLO 检测可结合 `ai_service/models/best.pt` + `yolov8n.pt` 在“实时监控”页播放 `storage/sample.mp4` 演示（权重不入 Git，需按 M2 文档训练或放置）。
- 系统测试用例、演示脚本说明与论文素材（功能结构图、运行截图索引）见 `docs/M11-系统测试、演示数据与交付.md`。

## AI 检测服务（M2 已完成）

- 正式训练：RTX 4060 Laptop（8GB）上以 YOLOv8n 训练 50 轮配置，实际早停于第 35 轮，保留第 20 轮最佳权重；10 类验证集 mAP50=0.332，mAP50-95=0.168。
- 双模型推理：`ai_service/models/best.pt`（PPE 10 类）+ `ai_service/models/yolov8n.pt`（COCO person）。
- 启动推理 API：

```powershell
cd ai_service
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

- 健康检查：http://127.0.0.1:8001/health；接口文档：http://127.0.0.1:8001/docs
- CLI：`python -m app.cli image <图片>`、`python -m app.cli video <视频> --save-video out.mp4`
- 训练与推理详细说明见 `ai_service/README.md`；本次训练指标、曲线和演示结果见 `docs/M2-模型训练与推理服务.md` 与 `docs/training/`。

> 数据集图片、模型权重和训练产物不进入 Git，权重文件只保存在本机 `ai_service/models/`。

## 实时监控（M4 已完成）

- 启动后端（8000）、AI 服务（8001）和前端（5173）后，用 `admin` / `labadmin` 登录，进入左侧“实时监控”。
- 页面自动加载摄像头与检测规则，通过 MJPEG 显示带检测框的实时画面；画面中的橙色多边形为危险区域围栏。
- 右侧显示当前规则与实时告警；点击“编辑危险区域”可在监控快照上逐点绘制多边形，保存会写入后端 `detect_rule.danger_zone_json` 并重启该摄像头监控。
- Vite 开发代理：`/api` → 8000，`/ai` → 8001。
- 演示资产：`storage/sample.mp4`（由 PPE 验证集图片拼接的 640×360、10fps 演示视频，数据集 Apache 2.0），本地数据库中的“A301 入口摄像头”已绑定该文件。
- 详细说明与验收截图见 `docs/M4-危险区域入侵与实时监控.md`。

## 抓拍取证与违规记录（M5 已完成）

- AI 监控会话确认违规后自动抓拍带框画面，保存到 `storage/snapshots/YYYYMMDD/`，并通过内部接口 `POST /api/v1/internal/violations` 上报后端。
- 后端新增违规记录接口：列表（按状态/类型/实验室/摄像头/时间筛选）、详情、确认并绑定责任人、忽略；系统管理员和实验室管理员按实验室权限访问。
- 抓拍文件由后端 `/media/...` 静态提供，Vite 已代理 `/media` → 8000。
- 前端新增“违规记录”页面：抓拍缩略图、违规信息、状态筛选、分页；详情弹窗可放大证据图、选择责任人、填写备注、确认违规或忽略。
- AI 与后端使用内部令牌：后端 `INTERNAL_API_TOKEN` 与 AI 服务 `LAB_INTERNAL_TOKEN` 需一致（默认 `lab-safety-internal-token`，生产环境请修改）。
- 详细记录与验收截图见 `docs/M5-抓拍取证与违规记录.md`。

## 整改复查闭环（M6 已完成）

- 违规记录确认（并绑定责任人）时自动生成整改单：编号形如 `ZG20261229-XXXXXXXX`，默认截止时间为确认后 3 天（`RECTIFICATION_DEADLINE_DAYS` 可配置）。
- 状态机：`待处理 pending → 处理中 processing → 已整改 rectified → 复核通过 reviewed`；复核驳回会退回 `processing` 重新整改，每一步都写入 `rectification_log`。
- 权限：管理员/实验室管理员（限自己负责的实验室）可指派责任人、修改截止时间、开始处理、提交整改、复核通过/驳回；学生只能查看并处理指派给自己的整改单。
- 前端菜单：管理员/实验室管理员看到“整改复查”，学生看到“我的整改”；详情弹窗含步骤条、违规抓拍证据、责任人/截止时间指派、整改措施填写、复核操作与操作记录时间线。
- 历史已确认但没有整改单的违规可执行补建脚本：

```powershell
cd backend
python -m app.scripts.backfill_rectifications
```

- 详细记录与验收截图见 `docs/M6-整改复查闭环.md`。

## 人员安全积分（M7 已完成）

- 违规确认并绑定责任人时按积分规则自动扣分；同一违规同一责任人只扣一次；已确认违规不能更换责任人（只可改备注）。
- 支持积分规则查看/修改（仅系统管理员可改）、学生积分列表/低分筛选、积分台账、学生“我的积分”页面。
- 逾期未整改追加扣分：`POST /api/v1/points/settle-overdue`（仅管理员）或脚本 `python -m app.scripts.process_overdue_points`，同一整改单只追加一次。
- 低分预警线默认 60 分（`LOW_POINTS_THRESHOLD`），跌破时写入站内通知（可在 M9 消息中心查看）。
- 历史违规补扣分脚本：

```powershell
cd backend
python -m app.scripts.backfill_points
```

- 详细记录与验收截图见 `docs/M7-人员安全积分.md`。

## 实验室准入登记（M8 已完成）

- 学生提交准入申请（实验室、事由、预约时段）→ 管理员/实验室管理员审批 → 审批通过后在预约时段内签到/签退；支持取消申请。
- 后端接口：`/api/v1/access-registrations`（列表/申请/审批/取消/签到/签退）与内部状态接口 `GET /api/v1/internal/labs/{lab_id}/access-status`（结合实验室开放时段和有效预约判断当前是否允许进入）。
- AI 监控会话支持 `check_access=true`：每秒读取准入状态；实验室未开放或没有有效预约时，人员连续被检测到会产出 `unauthorized_entry`（未登记进入）违规事件，按 `confirm_frames`/`cooldown_sec` 确认去重并自动抓拍上报后端。
- 前端菜单：学生“准入登记”，管理员/实验室管理员“准入审批”；监控页在准入异常时显示预警提示。
- 详细记录与验收截图见 `docs/M8-实验室准入登记.md`。

## 告警通知（M9 已完成）

- 通知表 `notification` 已有接收人、标题、内容、类型（`violation` 违规告警 / `rectification` 整改提醒 / `points` 积分预警 / `system` 系统消息）、关联业务 ID、已读时间等字段；本模块补齐服务、接口、事件触发和消息中心。
- 后端接口：`GET /api/v1/notifications`（分页、类型与只看未读筛选）、`GET /api/v1/notifications/unread-count`、`POST /api/v1/notifications/{id}/read`、`POST /api/v1/notifications/read-all`；所有登录角色只能访问自己的通知。
- 触发点：
  - 违规首次确认并绑定责任人 → 学生收到“违规确认通知”和“新的整改任务”（重复确认/只改备注不会重复通知，首次确认未绑定、后续补绑也会通知一次）。
  - 整改指派/改派 → 新责任人收到“新的整改任务”；调整截止时间 → 责任人收到“整改截止时间调整”。
  - 学生开始处理/提交整改 → 实验室负责人与系统管理员收到“整改已开始处理”/“整改待复核”（操作人自己除外）。
  - 复核通过/驳回 → 责任人收到“整改复核通过”/“整改复核驳回”（含复核意见）。
  - 积分跌破预警线 → 学生收到“安全积分预警”（`points`，由 M7 扣分逻辑写入，本模块展示）。
  - 整改逾期结算 → 责任人收到“整改单已逾期”，管理员收到“整改单逾期提醒”，同一整改单每人只通知一次。
- 前端：顶栏铃铛徽标显示未读数，每 8 秒轮询一次；新增“消息中心”页面（`/notifications`），支持按类型/未读筛选、分页、点击卡片或按钮标为已读、全部标为已读、跳转对应业务页面；消息中心列表同样每 8 秒自动刷新。
- 详细记录与验收截图见 `docs/M9-告警通知.md`。

## 统计分析与报表（M10 已完成）

- 后端接口：
  - `GET /api/v1/reports/dashboard`：总览卡片（今日/本周违规、待处理整改单、整改完成率、平均处理时长、低分人数）、违规/整改每日趋势、实验室分布、违规类型分布、整改状态分布、按实验室处置效率；支持 `lab_id`、`start_time`、`end_time` 筛选。
  - `GET /api/v1/reports/export/violations`、`/reports/export/rectifications`、`/reports/export/points`：违规记录、整改记录、积分台账导出，支持 `format=csv|xlsx`，CSV 带 UTF-8 BOM，Excel 使用 openpyxl 生成；整改记录支持状态、实验室、责任人、日期筛选，积分台账支持学生、日期筛选。
- 权限：统计与导出仅管理员/实验室管理员可用；实验室管理员只能查看/导出自己负责实验室的数据，显式请求其他实验室返回 403；学生 403。积分台账导出为账户口径，不按实验室过滤。
- 口径说明：总览卡片固定为“今日/本周”口径，不随图表时间范围变化；图表与整改状态按所选日期范围统计（当前默认近 14 天），整改单按创建时间归入范围；低分人数为全体学生口径；平均处理时长按已复核整改单的“创建→复核”时间计算。
- 前端：
  - 管理员/实验室管理员新增“统计分析”页面（`/analytics`）：总览卡片 + 5 个 ECharts 图表（趋势折线、实验室柱状、违规类型环形、整改状态环形、处置效率条形），支持实验室与日期范围筛选、重置、刷新，图表无数据时有空状态提示。
  - 新增“报表导出”页面（`/reports`）：实验室/日期筛选，三张导出卡片分别导出违规记录、整改记录、积分台账的 CSV 与 Excel，浏览器自动按后端返回的文件名保存。
- 依赖：`backend/requirements.txt` 新增 `openpyxl>=3.1,<4.0`。
- 详细记录与验收截图见 `docs/M10-统计分析与报表.md`。

## 论文与答辩材料（M12）

- 论文工作稿（Markdown）：`docs/thesis/毕业论文工作稿.md`
- 论文工作稿（Word，42 页，含封面、摘要、目录域、七章正文、9 张插图与附录）：`docs/thesis/毕业论文工作稿-明安实验室安全行为智能监测系统.docx`
- 答辩 PPT（20 页，16:9，含每页演讲备注与真实系统截图）：`docs/thesis/答辩PPT-明安实验室安全行为智能监测系统.pptx`
- 系统总体架构图：`docs/thesis/figures/architecture.png`
- 三问稿（特色/优势/每个功能为什么做）、答辩问答、PPT 使用说明与提交前清单：`docs/M12-论文与答辩.md`

> 论文为工作稿，封面学校/学院、指导教师姓名、目录页码、参考文献格式需按学校模板补充调整；Word 打开后请更新目录域并核对引用。

## 项目详细介绍文档

- [项目详细介绍 Word（32 页，含 11 张系统截图与架构图）](docs/项目详细介绍-明安实验室安全行为智能监测系统.docx)
- [项目详细介绍 Markdown 源稿](docs/项目详细介绍.md)

文档涵盖项目定位、八大功能模块、技术架构、数据库与权限设计、AI 模型与规则、界面与使用指南、交付物结构、测试结果、已知限制和常见问题，适合项目验收、答辩和后续维护使用。

- [代码审查与改进记录](docs/代码审查与改进记录.md)：摄像头源类型/地址校验、监控异常提示、摄像头迁移同步规则、导出公式注入防护、停用实验室准入约束、管理员违规告警、生产密钥校验等修复说明（当前后端 43 项、AI 36 项测试通过）。
- [功能核对与第二轮漏洞修复记录](docs/功能核对与第二轮漏洞修复记录.md)：按申报功能清单逐项核对实现情况、遗留限制和本轮修复结果。

## License

本项目代码以 Unlicense 开源；数据集版权归原作者所有（Apache 2.0）。
