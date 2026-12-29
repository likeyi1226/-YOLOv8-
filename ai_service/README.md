# AI 检测服务（ai_service）

本目录负责数据集、模型训练和 YOLOv8 检测推理服务。M2 已完成：

- 正式训练脚本（支持本地 GPU 与 AutoDL / AI Studio）
- 双模型推理封装：PPE 检测 `best.pt` + COCO 人员检测 `yolov8n.pt`
- FastAPI 推理服务（`/health`、`/detect/image`）
- 图片 / 视频命令行检测工具
- 单元测试

## 目录

```text
ai_service/
├─ app/
│  ├─ main.py                 # FastAPI 推理服务入口
│  ├─ cli.py                  # 命令行：models / image / video / wear
│  ├─ config.py               # 环境变量配置
│  ├─ schemas.py              # 检测结果数据结构
│  ├─ monitoring.py           # 实时监控会话、MJPEG、事件汇总
│  ├─ detectors/
│  │  ├─ yolo_detector.py     # ultralytics 封装
│  │  ├─ ppe_detector.py      # PPE 检测（best.pt，10 类）
│  │  ├─ person_detector.py   # 人员检测（COCO yolov8n.pt，只要 person）
│  │  └─ pipeline.py          # 双模型融合流水线
│  ├─ rules/
│  │  ├─ tracking.py          # 轻量 IoU 人员跟踪
│  │  ├─ ppe_rule.py          # 穿戴违规规则引擎（连续帧/冷却/事件）
│  │  ├─ intrusion_rule.py    # 危险区域入侵规则引擎
│  │  └─ access_rule.py       # 未登记进入规则引擎
│  └─ utils/                  # 标注绘制、视频抽样分析
├─ dataset/data.yaml          # 10 类 PPE 数据配置（图片/标签不入库）
├─ models/                    # best.pt、yolov8n.pt 等权重（不入库）
├─ scripts/
│  ├─ prepare_dataset.py      # 下载并解压数据集
│  ├─ coco_to_yolo.py         # COCO 标注转 YOLO 格式
│  ├─ train_trial.py          # 本地 CPU 小规模试跑
│  └─ train_cloud.py          # 正式训练（本地/云端 GPU，支持参数与环境变量）
├─ tests/
│  ├─ test_pipeline.py
│  └─ test_ppe_rules.py
├─ requirements.txt
└─ requirements-dev.txt
```

## 环境

```bash
cd ai_service
pip install -r requirements-dev.txt
```

正式训练建议使用带 CUDA 的 PyTorch；本机检测到 RTX 4060 Laptop（8GB）与 CUDA 12.6 环境，已可直接训练。

## 模型权重

权重文件体积较大，不进入 Git：

- `models/best.pt`：PPE 检测模型（本项目训练产出，10 类）
- `models/yolov8n.pt`：COCO 预训练人员检测模型（仅取 person 类）

> PPE 数据集没有 `person` 类，因此入侵检测必须用独立的人员模型；`best.pt` 只负责装备/未佩戴类别。

## 启动推理 API

```bash
cd ai_service
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

- Swagger：http://127.0.0.1:8001/docs
- 健康检查：`GET http://127.0.0.1:8001/health`
- 图片检测：`POST http://127.0.0.1:8001/detect/image`（multipart 字段 `file`，可选 `conf_ppe`、`conf_person`、`include_ppe`、`include_person`）

示例：

```bash
curl -X POST http://127.0.0.1:8001/detect/image -F "file=@test.jpg"
```

首次调用检测接口时会懒加载两个模型，之后复用。

## 命令行

```bash
cd ai_service

# 查看模型路径与加载状态
python -m app.cli models

# 单张图片检测，输出 JSON、带框图片
python -m app.cli image ../test.jpg --json-out runs/demo/image.json --save runs/demo/annotated.jpg

# 视频抽样检测（每 5 帧取 1 帧），输出逐帧 JSON 与带框视频
python -m app.cli video ../demo.mp4 --sample-every 5 --json-out runs/demo/video.json --save-video runs/demo/annotated.mp4

# 穿戴违规检测（规则引擎）：输出 event_count 和 events
python -m app.cli wear runs/demo/demo_input.mp4 --required-ppe goggles,glove --confirm-frames 2 --cooldown-sec 5 --sample-every 5 --conf-ppe 0.25 --json-out runs/demo/wear.json --save-video runs/demo/wear.mp4
```

也可以加 `--device cpu` 强制 CPU 推理，或 `--no-person` / `--no-ppe` 只跑单模型。

## 输出格式

```json
{
  "width": 640,
  "height": 480,
  "person_count": 1,
  "ppe_count": 2,
  "elapsed_ms": 42.5,
  "detections": [
    {
      "model": "person",
      "class_id": 0,
      "class_name": "person",
      "confidence": 0.92,
      "bbox": [120.0, 40.0, 380.0, 470.0]
    },
    {
      "model": "ppe",
      "class_id": 6,
      "class_name": "no_goggles",
      "confidence": 0.81,
      "bbox": [210.0, 80.0, 280.0, 140.0]
    }
  ]
}
```

`bbox` 为 `[x1, y1, x2, y2]` 像素坐标；`model` 区分人员检测与 PPE 检测。

## 穿戴违规规则引擎（M3）

`app/rules/ppe_rule.py` 实现 `PPERuleEngine`，逐帧消费检测结果并输出 `ViolationEvent`：

- **规则映射**：`goggles→no_goggles`、`glove→no_glove`、`mask→no_mask`、`shoes→no_shoes`、`helmet→no_helmet`、`coat→no_coat`；`required_ppe` 为空时不限装备类别。
- **连续帧确认**：同一人员（按跟踪 ID）的同一违规连续出现 `confirm_frames` 个已处理帧才确认事件；中间断开则重新计数。注意这是“已处理帧”，配合视频抽帧时实际原始帧数会更多。
- **冷却去重**：同一人员同一违规在 `cooldown_sec` 秒内不重复产出事件；冷却结束仍在违规可再次产出。
- **人员关联**：`app/rules/tracking.py` 用 IoU 为人员框分配稳定 `track_id`；PPE 负类框按中心点/重叠关联到最近人员。未检测到人员时仍可产出事件，`track_id=None`。
- **配置来源**：`RuleConfig.from_backend_dict(rule)` 可直接把后端 `detect_rule` 的一条记录（`id/lab_id/camera_id/required_ppe/conf_threshold/confirm_frames/cooldown_sec`）转为规则配置。
- **事件字段**：`violation_type`、`ppe_code`、`confidence`、`bbox`、`person_bbox`、`track_id`、`frame_index`、`timestamp_sec`、`rule_id/lab_id/camera_id`、`occurred_at`。

当前模型实测中，穿戴规则围绕 **goggles / glove**（`goggles`、`no_goggles`、`glove`、`no_glove`）使用；`mask/helmet/shoes` 等类别在当前 M2 模型中无有效检测效果，规则虽支持这些映射，但需补数据并重新训练后才建议演示。

## 实时监控与危险区域入侵（M4）

`app/monitoring.py` 提供按摄像头的实时监控会话；`app/rules/intrusion_rule.py` 负责多边形围栏入侵判断。

- 入侵判断点：默认取人员框**底部中心点**（`point_mode="bottom_center"`，引擎也支持 `center`），归一化到 0–1 后做点在多边形内判断（射线法）。
- 围栏来源：`RuleConfig.danger_zone_json`（归一化 `[[x,y], ...]`），`intrusion_enabled=true` 且至少 3 个顶点才启用。
- 入侵确认/冷却：与穿戴规则一致，同一 `track_id` 连续 `confirm_frames` 个处理帧在围栏内才产出 `intrusion` 事件，`cooldown_sec` 内不重复。
- 监控会话逐帧处理：检测 → 画围栏 → 画检测框 → PPE 规则 + 入侵规则 → 编码 JPEG；按视频 FPS 节流，本地视频默认循环播放。
- 接口：
  - `POST /monitor/start`：JSON `{camera_id, lab_id, stream_url, source_type, loop, rule}`，其中 `rule` 可直接传后端 `detect_rule` 记录；开始后同一摄像头旧会话会被替换。
  - `GET /monitor/stream/{camera_id}`：MJPEG 实时画面（`multipart/x-mixed-replace`）
  - `GET /monitor/snapshot/{camera_id}`：最新**未标注**快照 JPEG（供前端画围栏）
  - `GET /monitor/status/{camera_id}`：运行状态、已处理帧数、FPS、事件数、错误信息
  - `GET /monitor/events/{camera_id}`：最新事件列表（新→旧）
  - `POST /monitor/stop/{camera_id}`：停止监控
- `stream_url` 为相对路径时，会依次尝试当前目录、仓库根目录、`ai_service/` 目录解析；本地演示视频放在 `storage/sample.mp4`。
- 首次监控会懒加载两个模型，页面会显示“正在加载模型/连接视频流”；模型加载完成后本机实测约 10fps 运行。

### 未登记进入检测（M8）

- `POST /monitor/start` 支持 `check_access=true`；开启后 `MonitorSession` 约每秒查询后端内部接口
  `GET /api/v1/internal/labs/{lab_id}/access-status`（需 `X-Internal-Token`）。
- 当 `allowed=false`（实验室不在开放时段或当前没有有效预约）时，`AccessRuleEngine` 对人员框按
  `confirm_frames` 做连续帧确认、按 `cooldown_sec` 冷却，产出 `violation_type=unauthorized_entry`、
  `source=access` 的事件；事件沿用抓拍/上报流程，写入违规记录。
- 准入状态查询失败时按“允许”处理（fail-open），避免后端不可达造成误报；错误写入
  `/monitor/status/{id}` 的 `access_error`，状态中还会返回 `access_allowed`、`access_reason`。
- 前端实时监控页调用 `/monitor/start` 时已传入 `check_access=true`，并在准入异常时显示预警提示。

## 抓拍与违规上报（M5）

- `app/reporting.py` 的 `ViolationReporter` 在监控会话产出事件时：
  - 把当前带检测框/围栏的 JPEG 保存到 `storage/snapshots/YYYYMMDD/HHMMSS_cam{id}_{类型}_{短ID}.jpg`；
  - 把事件补上 `snapshot_path`，并 `POST {LAB_BACKEND_URL}/api/v1/internal/violations` 上报后端；
  - 上报失败不会中断监控线程，错误累计到 `/monitor/status/{id}` 的 `report_errors` 与 `last_report_error`。
- 事件 JSON（`/monitor/events/{id}`）中新增 `snapshot_path`，可配合后端 `/media/{snapshot_path}` 查看抓拍。
- 相关环境变量：

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `LAB_BACKEND_URL` | `http://127.0.0.1:8000` | 后端地址 |
| `LAB_INTERNAL_TOKEN` | `lab-safety-internal-token` | 后端内部接口令牌（需与后端 `INTERNAL_API_TOKEN` 一致） |
| `LAB_REPORT_VIOLATIONS` | `1` | 是否开启抓拍上报（`0` 关闭） |
| `LAB_STORAGE_DIR` | 仓库根目录 `storage` | 抓拍存储根目录 |

## 正式训练

数据准备（已有 `dataset/` 可跳过）：

```bash
python scripts/prepare_dataset.py
python scripts/coco_to_yolo.py
```

训练脚本 `scripts/train_cloud.py` 支持环境变量和命令行参数：

```bash
# 在 ai_service 目录下，使用本地 GPU 训练
python scripts/train_cloud.py \
  --model models/yolov8n.pt \
  --data dataset/data.yaml \
  --epochs 50 --imgsz 640 --batch 16 --workers 4 --device 0 \
  --name ppe_v1 --publish-best
```

常用参数：

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--data` | `dataset/data.yaml` 或 `LAB_SAFETY_DATA_YAML` | 数据集配置 |
| `--model` | `yolov8n.pt` | 预训练权重（本地路径可避免联网下载） |
| `--epochs` | 50 | 训练轮数 |
| `--imgsz` | 640 | 输入尺寸 |
| `--batch` | 16 | 批大小 |
| `--workers` | 4 | DataLoader 进程数 |
| `--device` | `0` | GPU 编号或 `cpu` |
| `--patience` | 15 | 早停耐心值 |
| `--publish-best` | 关 | 训练后复制 `best.pt` 到 `models/best.pt` |

本次正式训练的结果（mAP、权重大小、位置）见 `docs/M2-模型训练与推理服务.md`。

## 数据集与类别限制

公开数据集 `keremberke/protective-equipment-detection`（Apache 2.0）：

- 规模：train 6473 / valid 3570 / test 1935，共 11978 张标注图片
- 10 类：`glove`、`goggles`、`helmet`、`mask`、`shoes`、`no_glove`、`no_goggles`、`no_helmet`、`no_mask`、`no_shoes`
- **没有 `person` 类**：人员检测使用 COCO `yolov8n.pt` 的 person 类；
- **没有“实验服”类**：当前 PPE 模型先覆盖护目镜、手套、口罩、鞋、安全帽；实验服预留配置字段，后续补数据再训练。

## 测试

```bash
cd ai_service
python -m pytest -q
```

测试使用假检测器验证双模型融合、开关参数、标注绘制、视频抽样、API 与 JSON 序列化，规则引擎的连续帧确认、冷却、重置、置信度过滤、多人跟踪和事件输出，入侵围栏判断、监控会话/接口、快照与事件输出，以及抓拍存档与后台上报（mock HTTP），不依赖 GPU。
