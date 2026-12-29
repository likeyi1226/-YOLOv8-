from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

from app.config import get_settings
from app.detectors.pipeline import DetectionPipeline, load_image
from app.utils.annotate import annotate_frame
from app.utils.video import analyze_video


def _build_settings(args: argparse.Namespace):
    settings = get_settings()
    if getattr(args, "device", None):
        settings = replace(settings, device=args.device)
    return settings


def _add_common_detection_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--device", default=None, help="auto / cpu / 0")
    parser.add_argument("--conf-ppe", type=float, default=None)
    parser.add_argument("--conf-person", type=float, default=None)
    parser.add_argument("--no-ppe", action="store_true", help="跳过 PPE 检测")
    parser.add_argument("--no-person", action="store_true", help="跳过人员检测")


def command_models(args: argparse.Namespace) -> None:
    pipeline = DetectionPipeline(_build_settings(args))
    print(pipeline.health().model_dump_json(indent=2))


def command_image(args: argparse.Namespace) -> None:
    pipeline = DetectionPipeline(_build_settings(args))
    result = pipeline.detect_frame(
        args.image,
        conf_ppe=args.conf_ppe,
        conf_person=args.conf_person,
        include_ppe=not args.no_ppe,
        include_person=not args.no_person,
    )
    if args.save:
        import cv2

        out_path = Path(args.save)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        image = load_image(args.image)
        annotated = annotate_frame(image, result.detections)
        if not cv2.imwrite(str(out_path), annotated):
            raise RuntimeError(f"保存标注图片失败: {out_path}")
    payload = result.model_dump(mode="json")
    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            f"图片检测完成：检测框 {len(result.detections)} 个，"
            f"人员 {result.person_count}，PPE {result.ppe_count}"
        )
        print("检测结果:", out_path)
        if args.save:
            print("标注图片:", args.save)
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def command_video(args: argparse.Namespace) -> None:
    pipeline = DetectionPipeline(_build_settings(args))
    result = analyze_video(
        pipeline,
        args.video,
        sample_every=args.sample_every,
        max_frames=args.max_frames,
        save_video=args.save_video,
        conf_ppe=args.conf_ppe,
        conf_person=args.conf_person,
        include_ppe=not args.no_ppe,
        include_person=not args.no_person,
    )
    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            f"视频检测完成：抽样处理 {result['processed_frames']} 帧，"
            f"类别统计 {result['class_counts']}"
        )
        print("检测结果:", out_path)
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["annotated_video"]:
        print("带框视频:", result["annotated_video"])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="明安实验室 AI 检测服务命令行")
    subparsers = parser.add_subparsers(dest="command", required=True)

    models_parser = subparsers.add_parser("models", help="查看模型路径与加载状态")
    models_parser.add_argument("--device", default=None)
    models_parser.set_defaults(func=command_models)

    image_parser = subparsers.add_parser("image", help="对单张图片检测")
    image_parser.add_argument("image", help="图片路径")
    image_parser.add_argument("--json-out", help="检测结果 JSON 输出路径")
    image_parser.add_argument("--save", help="带框标注图片输出路径")
    _add_common_detection_args(image_parser)
    image_parser.set_defaults(func=command_image)

    video_parser = subparsers.add_parser("video", help="对视频抽样检测")
    video_parser.add_argument("video", help="视频路径")
    video_parser.add_argument("--sample-every", type=int, default=5)
    video_parser.add_argument("--max-frames", type=int, default=None)
    video_parser.add_argument("--json-out", help="逐帧检测结果 JSON 输出路径")
    video_parser.add_argument("--save-video", help="带框输出视频路径")
    _add_common_detection_args(video_parser)
    video_parser.set_defaults(func=command_video)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
