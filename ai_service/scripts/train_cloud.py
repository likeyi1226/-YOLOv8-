# -*- coding: utf-8 -*-
"""
云端正式训练脚本（AutoDL / AI Studio 等 GPU 环境使用）
使用方法:
  1. 在 ai_service 目录下上传 ppe_yolo_dataset.zip 到实例，解压到 dataset
     unzip ppe_yolo_dataset.zip -d dataset
  2. 安装依赖
     pip install ultralytics
  3. 启动训练
     python scripts/train_cloud.py
  4. 训练完成后下载 ai_service/runs/ppe_v1/weights/best.pt 回本机
"""
from ultralytics import YOLO
import os
from pathlib import Path

# 数据集配置：默认使用 ai_service/dataset/data.yaml，可用环境变量覆盖
AI_DIR = Path(__file__).resolve().parents[1]
DATA_YAML = Path(os.environ.get("LAB_SAFETY_DATA_YAML") or AI_DIR / "dataset" / "data.yaml")
PROJECT_DIR = os.environ.get("LAB_SAFETY_RUNS_DIR") or str(AI_DIR / "runs")

def fix_data_yaml():
    """data.yaml 里的 path 是本机 Windows 路径，云端运行前改写成实际数据集目录"""
    if not DATA_YAML.exists():
        raise FileNotFoundError(f"找不到 {DATA_YAML}，请先解压 ppe_yolo_dataset.zip 到脚本同级目录")
    lines = DATA_YAML.read_text(encoding="utf-8").splitlines()
    dataset_dir = DATA_YAML.parent.as_posix()
    lines = [
        f"path: {dataset_dir}" if line.startswith("path:") else line
        for line in lines
    ]
    DATA_YAML.write_text("\n".join(lines) + "\n", encoding="utf-8")

def main():
    fix_data_yaml()
    model = YOLO("yolov8n.pt")  # 首次运行自动下载预训练权重
    results = model.train(
        data=str(DATA_YAML),
        epochs=50,
        imgsz=640,
        batch=16,          # 3090/4090 显存够，可开到 32
        workers=4,
        device=0,          # 使用 GPU
        project=PROJECT_DIR,
        name="ppe_v1",
        patience=15,       # 15 轮无提升自动早停，省时间
        save=True,
        verbose=True,
    )
    print("训练完成, 结果目录:", results.save_dir)
    print("最佳权重:", os.path.join(str(results.save_dir), "weights", "best.pt"))

if __name__ == "__main__":
    main()
