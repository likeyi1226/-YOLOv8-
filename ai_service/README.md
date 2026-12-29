# AI 检测服务（ai_service）

本目录负责数据集、模型训练和后续的 YOLOv8 检测推理服务。**M0 只做骨架与脚本迁移，M2 开始写推理服务。**

## 目录

```text
ai_service/
├─ dataset/data.yaml     # 10 类 PPE 数据配置（图片/标签不入库）
├─ models/               # best.pt、yolov8n.pt 等权重（不入库）
├─ scripts/
│  ├─ prepare_dataset.py # 下载并解压数据集
│  ├─ coco_to_yolo.py    # COCO 标注转 YOLO 格式
│  ├─ train_trial.py     # 本地 CPU 小规模试跑
│  └─ train_cloud.py     # 云端 GPU 正式训练
└─ runs/                 # 训练输出（不入库）
```

## 数据集

使用公开数据集 [keremberke/protective-equipment-detection](https://huggingface.co/datasets/keremberke/protective-equipment-detection)（Apache 2.0）：

- 规模：train 6473 / valid 3570 / test 1935，共 11978 张标注图片
- 类别（10）：glove、goggles、helmet、mask、shoes、no_glove、no_goggles、no_helmet、no_mask、no_shoes
- **没有 person 类，也没有实验服类**：人员检测另用 COCO 预训练 `yolov8n.pt`；实验服缺数据，后续补标

国内镜像下载地址：

```bash
https://hf-mirror.com/datasets/keremberke/protective-equipment-detection/resolve/main/data/train.zip
https://hf-mirror.com/datasets/keremberke/protective-equipment-detection/resolve/main/data/valid.zip
https://hf-mirror.com/datasets/keremberke/protective-equipment-detection/resolve/main/data/test.zip
```

## 数据目录覆盖（本机已有数据集时）

训练脚本支持环境变量：

| 环境变量 | 作用 |
|---|---|
| `LAB_SAFETY_DATASET_DIR` | 数据集根目录（`prepare_dataset.py` / `coco_to_yolo.py`） |
| `LAB_SAFETY_DATA_YAML` | 直接指定 `data.yaml` 路径（训练脚本） |
| `LAB_SAFETY_RUNS_DIR` | 训练输出目录 |

例如本机已有的 WorkBuddy 数据集可直接复用，不必再下载一份：

```powershell
$env:LAB_SAFETY_DATA_YAML = "C:/Users/Like一/WorkBuddy/2026-11-17-11-13-06/lab-safety-project/dataset/data.yaml"
python scripts/train_cloud.py
```

## 训练

```bash
pip install ultralytics

# 本地 CPU 小规模试跑（仅验证链路）
python scripts/train_trial.py

# 云端 GPU 正式训练（AutoDL / AI Studio，50 轮）
python scripts/train_cloud.py
```

> 本地无可用 CUDA，全量 6473 张 × 50 轮在 CPU 上不现实；正式训练请上云端 GPU。试跑权重 mAP50≈0.02 是预期值，不代表真实精度。
