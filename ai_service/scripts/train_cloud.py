# -*- coding: utf-8 -*-
"""
YOLOv8 正式训练脚本（本地 GPU 或 AutoDL / AI Studio 等云端 GPU 均可使用）

在 ai_service 目录下运行示例：
    python scripts/train_cloud.py --model models/yolov8n.pt --data dataset/data.yaml --epochs 50 --imgsz 640 --batch 16 --workers 4 --device 0 --name ppe_v1 --publish-best

也可用环境变量指定数据与输出目录：
    LAB_SAFETY_DATA_YAML   数据集 data.yaml 路径
    LAB_SAFETY_RUNS_DIR    训练输出根目录
    LAB_SAFETY_BASE_MODEL  预训练权重（默认 yolov8n.pt）
"""
import argparse
import os
import shutil
from pathlib import Path

from ultralytics import YOLO

AI_DIR = Path(__file__).resolve().parents[1]


def fix_data_yaml(data_yaml: Path) -> None:
    """把 data.yaml 的 path 改为当前数据集目录，兼容不同机器的路径。"""
    if not data_yaml.exists():
        raise FileNotFoundError(f"找不到 {data_yaml}，请先准备数据集")
    original_lines = data_yaml.read_text(encoding="utf-8").splitlines()
    dataset_dir = data_yaml.parent.as_posix()
    lines = [
        f"path: {dataset_dir}" if line.startswith("path:") else line
        for line in original_lines
    ]
    if lines == original_lines:
        return
    data_yaml.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="YOLOv8 PPE 检测模型正式训练")
    parser.add_argument(
        "--data",
        default=os.environ.get("LAB_SAFETY_DATA_YAML") or str(AI_DIR / "dataset" / "data.yaml"),
        help="数据集 data.yaml 路径",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("LAB_SAFETY_BASE_MODEL") or "yolov8n.pt",
        help="预训练权重路径（本地权重可避免联网下载）",
    )
    parser.add_argument("--epochs", type=int, default=int(os.environ.get("LAB_SAFETY_EPOCHS", 50)))
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--device", default="0", help="GPU 编号（如 0）或 cpu")
    parser.add_argument(
        "--project",
        default=os.environ.get("LAB_SAFETY_RUNS_DIR") or str(AI_DIR / "runs"),
        help="训练输出根目录",
    )
    parser.add_argument("--name", default="ppe_v1", help="本次训练名称")
    parser.add_argument("--patience", type=int, default=15)
    parser.add_argument("--fraction", type=float, default=1.0)
    parser.add_argument(
        "--publish-best",
        action="store_true",
        help="训练完成后把 best.pt 复制到 ai_service/models/best.pt",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    data_yaml = Path(args.data).resolve()
    fix_data_yaml(data_yaml)

    print(
        f"开始训练：model={args.model}, data={data_yaml}, "
        f"epochs={args.epochs}, imgsz={args.imgsz}, batch={args.batch}, "
        f"workers={args.workers}, device={args.device}, name={args.name}"
    )
    model = YOLO(args.model)
    results = model.train(
        data=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        workers=args.workers,
        device=args.device,
        project=args.project,
        name=args.name,
        patience=args.patience,
        fraction=args.fraction,
        save=True,
        verbose=True,
    )
    save_dir = Path(str(results.save_dir))
    best_path = save_dir / "weights" / "best.pt"
    print("训练完成, 结果目录:", save_dir)
    print("最佳权重:", best_path)
    if args.publish_best and best_path.exists():
        target = AI_DIR / "models" / "best.pt"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(best_path, target)
        print("已复制最佳权重到:", target)


if __name__ == "__main__":
    main()
