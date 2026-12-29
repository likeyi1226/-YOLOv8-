# -*- coding: utf-8 -*-
"""
YOLOv8 训练试跑脚本（CPU 小规模验证）
目的: 验证数据格式、训练链路是否畅通，不追求精度
正式训练时: 去掉 fraction 限制、epochs 提到 50~100
"""
import os
from pathlib import Path

from ultralytics import YOLO

AI_DIR = Path(__file__).resolve().parents[1]
DATA_YAML = Path(
    os.environ.get("LAB_SAFETY_DATA_YAML") or AI_DIR / "dataset" / "data.yaml"
)
PROJECT_DIR = os.environ.get("LAB_SAFETY_RUNS_DIR") or str(AI_DIR / "runs")


def fix_data_yaml() -> None:
    """把 data.yaml 的 path 改为当前数据集目录，兼容不同机器的路径。"""
    if not DATA_YAML.exists():
        raise FileNotFoundError(f"找不到 {DATA_YAML}，请先准备数据集")
    lines = DATA_YAML.read_text(encoding="utf-8").splitlines()
    dataset_dir = DATA_YAML.parent.as_posix()
    lines = [
        f"path: {dataset_dir}" if line.startswith("path:") else line
        for line in lines
    ]
    DATA_YAML.write_text("\n".join(lines) + "\n", encoding="utf-8")

def main():
    fix_data_yaml()
    model = YOLO("yolov8n.pt")  # 自动使用已下载的预训练权重
    results = model.train(
        data=str(DATA_YAML),
        epochs=2,           # 试跑只跑 2 轮
        imgsz=640,
        batch=8,            # CPU 内存友好
        workers=2,          # Windows 下不宜过大
        device="cpu",
        fraction=0.02,      # 只用 2% 训练数据加速试跑
        project=PROJECT_DIR,
        name="trial",
        verbose=True,
    )
    print("试跑完成, 结果目录:", results.save_dir)

if __name__ == "__main__":
    main()
